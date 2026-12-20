"""
Retriever: turns a raw student question into the final set of context
chunks handed to the LLM. Four responsibilities, in order:

1. Query rewriting - a short follow-up ("lowest one?") has almost no
   semantic content on its own, so it's rewritten into a standalone
   question using recent conversation history before embedding.
2. Dense (semantic) search - the existing Pinecone vector search.
3. Hybrid re-ranking - dense search alone can miss exact terms (a CGPA
   number, a specific circular code). We fetch a larger candidate pool
   and boost candidates that also share keywords with the question, then
   re-sort by the combined score. This is retrieve-then-rerank hybrid
   search, not true sparse+dense fusion, but needs no extra
   infrastructure (no BM25 index, no new dependency) while still meaningfully
   improving exact-term recall.
4. Cross-document diversity - for comparison-style questions ("compare X
   and Y", "difference between..."), dense search alone tends to return
   many near-duplicate chunks from a single document. We cap how many
   chunks any one document can contribute so multiple sources have a
   chance to appear together in the context.

The relevance threshold (RAG_MIN_SCORE) is applied last, against the
original dense similarity score - re-ranking only changes ORDER, never
what counts as "relevant enough to trust".
"""
import logging
import math
import re
from collections import Counter
from app.rag.llm_utils import content_to_text
from app.core.config import settings
from app.services.vector_service import VectorStoreService

logger = logging.getLogger("campus_assistant.rag")

_STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "of", "in", "on", "for", "to",
    "and", "or", "what", "when", "where", "which", "who", "how", "does", "do",
    "did", "i", "me", "my", "please", "tell", "about", "with", "this", "that",
}

_COMPARISON_PATTERN = re.compile(r"\b(compare|comparison|versus|vs\.?|difference between|both)\b", re.IGNORECASE)

QUERY_REWRITE_PROMPT = """Rewrite the question below into the best possible search query for finding it in
official college documents. Two things to fix, if needed:

1. Resolve context from the conversation (e.g. "it", "that", "the lowest one" into what they refer to).
2. Expand common abbreviations into their full form, since documents usually spell things out
   (e.g. "VC" -> "Vice Chancellor", "JMI" -> "Jamia Millia Islamia", "CGPA" -> "CGPA cumulative grade point average").

Rules:
- Output ONLY the rewritten question, nothing else - no preamble, no quotes.
- If the question is already clear and standalone, output it unchanged.
- Never answer the question - only rewrite it for search purposes.

Conversation history:
{history}

Question: {question}

Search query:"""


def _keywords(text: str) -> set[str]:
    words = re.findall(r"[a-zA-Z0-9]+", text.lower())
    return {w for w in words if w not in _STOPWORDS and len(w) > 1}


class BM25Scorer:
    """
    BM25 (Best Matching 25) implementation for exact keyword ranking.
    Provides term frequency saturation (k1=1.5) and document length normalization (b=0.75).
    """

    def __init__(self, corpus_texts: list[str], k1: float = 1.5, b: float = 0.75):
        self.k1 = k1
        self.b = b
        self.corpus_size = len(corpus_texts)
        self.doc_lengths = []
        self.doc_term_freqs = []
        self.doc_freqs = Counter()

        for text in corpus_texts:
            tokens = [w for w in re.findall(r"[a-zA-Z0-9]+", text.lower()) if w not in _STOPWORDS and len(w) > 1]
            self.doc_lengths.append(len(tokens))
            tf = Counter(tokens)
            self.doc_term_freqs.append(tf)
            for token in tf.keys():
                self.doc_freqs[token] += 1

        self.avg_doc_len = sum(self.doc_lengths) / max(self.corpus_size, 1)

    def score(self, query_tokens: list[str], doc_idx: int) -> float:
        score = 0.0
        doc_len = self.doc_lengths[doc_idx]
        tf_dict = self.doc_term_freqs[doc_idx]

        for token in query_tokens:
            if token not in tf_dict:
                continue
            f = tf_dict[token]
            df = self.doc_freqs.get(token, 0)
            idf = math.log(1.0 + (self.corpus_size - df + 0.5) / (df + 0.5))
            numerator = f * (self.k1 + 1.0)
            denominator = f + self.k1 * (1.0 - self.b + self.b * (doc_len / max(self.avg_doc_len, 1.0)))
            score += idf * (numerator / max(denominator, 1e-6))

        return score


def rewrite_query(llm, question: str, history: list[dict]) -> str:
    """
    Uses the LLM to turn the question into a better search query - both for
    context-dependent follow-ups ("lowest one?") AND for the very first
    message in a conversation, where common abbreviations ("VC", "JMI")
    often don't match the source documents' actual wording closely enough
    for dense embedding search to find them. This only affects what gets
    embedded for search; the original question (unmodified) is still what
    the LLM answers from - see rag_service.py.

    Falls back to the raw question (never blocks the request) if the
    rewrite call fails for any reason - this is a search-quality
    improvement, not a critical-path dependency.
    """
    recent = history[-(settings.CHAT_HISTORY_TURNS * 2):]
    history_text = "\n".join(f"{h['role']}: {h['content']}" for h in recent) if recent else "(no previous messages)"

    try:
        response = llm.invoke(QUERY_REWRITE_PROMPT.format(history=history_text, question=question))
        rewritten = content_to_text(response.content).strip().strip('"')
        return rewritten if rewritten else question
    except Exception:
        logger.warning("Query rewrite failed, falling back to raw question", exc_info=True)
        return question


def _hybrid_rerank(matches: list[dict], question: str, alpha: float = 0.65) -> list[dict]:
    """
    Performs true Hybrid Search combining dense vector similarity scores
    with BM25 keyword matching via Reciprocal Rank Fusion (RRF) and weighted hybrid scoring.

    Combined score re-orders the candidate pool prior to top_k selection,
    giving candidates with exact keyword hits (course codes, numbers, specific phrases)
    the necessary boost while preserving semantic similarity.
    """
    if not matches:
        return matches

    q_words = [w for w in re.findall(r"[a-zA-Z0-9]+", question.lower()) if w not in _STOPWORDS and len(w) > 1]
    if not q_words:
        return matches

    corpus_texts = [m.get("text", "") for m in matches]
    bm25 = BM25Scorer(corpus_texts)

    bm25_scores = [bm25.score(q_words, idx) for idx in range(len(matches))]
    max_bm25 = max(bm25_scores) if bm25_scores and max(bm25_scores) > 0 else 1.0

    bm25_ranked_indices = sorted(range(len(matches)), key=lambda i: bm25_scores[i], reverse=True)
    bm25_ranks = {idx: rank for rank, idx in enumerate(bm25_ranked_indices)}
    dense_ranks = {idx: rank for rank, idx in enumerate(range(len(matches)))}

    rrf_k = 60.0
    for idx, match in enumerate(matches):
        dense_rank = dense_ranks[idx]
        bm25_rank = bm25_ranks[idx]
        rrf_score = (1.0 / (rrf_k + dense_rank + 1.0)) + (1.0 / (rrf_k + bm25_rank + 1.0))

        normalized_bm25 = bm25_scores[idx] / max_bm25 if max_bm25 > 0 else 0.0
        hybrid_score = (alpha * match["score"]) + ((1.0 - alpha) * normalized_bm25)

        match["bm25_score"] = round(normalized_bm25, 4)
        match["rrf_score"] = round(rrf_score, 5)
        match["hybrid_combined_score"] = round(hybrid_score, 4)

    return sorted(matches, key=lambda m: m.get("hybrid_combined_score", m["score"]), reverse=True)


def _diversify_by_document(matches: list[dict], top_k: int, max_per_document: int = 2) -> list[dict]:
    """Cap chunks per document so cross-document questions (comparisons)
    can surface more than one source, instead of one document dominating
    every slot in the context window."""
    per_doc_count: dict = {}
    diversified = []
    leftovers = []

    for m in matches:
        doc_id = m.get("document_id")
        if per_doc_count.get(doc_id, 0) < max_per_document:
            diversified.append(m)
            per_doc_count[doc_id] = per_doc_count.get(doc_id, 0) + 1
        else:
            leftovers.append(m)

    diversified.extend(leftovers)
    return diversified[:top_k]


def retrieve_relevant_chunks(
    vector_service: VectorStoreService,
    question: str,
    history: list[dict] | None = None,
    llm=None,
) -> list[dict]:
    history = history or []
    search_query = rewrite_query(llm, question, history) if llm is not None else question

    is_comparison = bool(_COMPARISON_PATTERN.search(question))
    top_k = settings.RAG_TOP_K
    # Fetch a larger candidate pool so hybrid re-ranking and diversity have
    # something to work with beyond just the top_k dense matches.
    fetch_k = max(top_k * 4, 20)

    raw_matches = vector_service.similarity_search(search_query, top_k=top_k, fetch_k=fetch_k)

    reranked = _hybrid_rerank(raw_matches, search_query)

    max_per_document = 2 if is_comparison else 3
    diversified = _diversify_by_document(reranked, top_k, max_per_document=max_per_document)

    # NOTE: RAG_MIN_SCORE=0.70 is a starting point, not a universal constant -
    # it should be tuned against real college documents and real student
    # questions during testing. Cosine similarity behaves differently across
    # embedding models, so re-tune this if EMBEDDING_MODEL changes. Filtering
    # happens on the ORIGINAL dense score, not the reranked/boosted one.
    relevant = [m for m in diversified if m["score"] >= settings.RAG_MIN_SCORE]
    return relevant



