from app.rag.retriever import BM25Scorer, _hybrid_rerank


def test_bm25_scorer_ranks_exact_keyword_match_highest():
    corpus = [
        "General college hostel mess rules and timings for evening.",
        "Examination regulations: Students with less than 75% attendance are debarred.",
        "Scholarship application submission deadline for national merit.",
    ]
    scorer = BM25Scorer(corpus)
    query_tokens = ["attendance", "75"]

    score_doc_0 = scorer.score(query_tokens, 0)
    score_doc_1 = scorer.score(query_tokens, 1)
    score_doc_2 = scorer.score(query_tokens, 2)

    assert score_doc_1 > score_doc_0
    assert score_doc_1 > score_doc_2


def test_hybrid_rerank_boosts_keyword_hit():
    matches = [
        {
            "score": 0.76,
            "document_id": 1,
            "document_title": "Hostel Manual",
            "page_number": 2,
            "text": "General code of conduct in residential dormitories.",
        },
        {
            "score": 0.74,
            "document_id": 2,
            "document_title": "Attendance Policy",
            "page_number": 5,
            "text": "Minimum attendance required is 75% across all courses.",
        },
    ]

    reranked = _hybrid_rerank(matches, "What is the 75% attendance rule?", alpha=0.5)

    # Document 2 should be boosted above Document 1 because of exact BM25 keyword match for '75' and 'attendance'
    assert reranked[0]["document_id"] == 2
    assert "hybrid_combined_score" in reranked[0]
    assert "bm25_score" in reranked[0]
    assert "rrf_score" in reranked[0]
