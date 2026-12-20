
"""
RAGService: orchestration layer for question -> answer + sources.

Pipeline:
1. Validate the question.
2. Retrieve relevant document chunks.
3. Build document context and conversation history.
4. Construct LLM messages using centralized prompts.
5. Generate a grounded answer using Gemini.
6. Return answer text and source metadata.

Both normal and streaming responses use the same retrieval
and prompt-construction logic.

Database persistence is handled by chat_service.
"""

import logging
from functools import lru_cache

from langchain_google_genai import ChatGoogleGenerativeAI

from app.core.config import settings

from app.rag.prompts import (
    NO_CONTEXT_FOUND_MESSAGE,
    RAG_SYSTEM_PROMPT,
    RAG_USER_PROMPT_TEMPLATE,
    build_context_block,
    build_history_block,
)

from app.rag.llm_utils import content_to_text
from app.rag.retriever import retrieve_relevant_chunks

from app.services.vector_service import (
    VectorStoreService,
    get_vector_service,
)


logger = logging.getLogger("campus_assistant.rag")


# ============================================================
# RAG SERVICE
# ============================================================

class RAGService:

    def __init__(self, vector_service: VectorStoreService):
        self.vector_service = vector_service

        self._llm = ChatGoogleGenerativeAI(
            model=settings.LLM_MODEL,
            google_api_key=settings.GEMINI_API_KEY,
            temperature=0.1,
            transport="rest",
            max_retries=2,
            timeout=60,
        )

    # ========================================================
    # DOCUMENT RETRIEVAL
    # ========================================================

    def _retrieve(
        self,
        question: str,
        history: list[dict],
    ) -> list[dict] | None:

        """
        Retrieve relevant document chunks.

        Returns:
            None: Retrieval failed.
            []: No relevant documents found.
            list: Retrieved document chunks.
        """

        try:
            return retrieve_relevant_chunks(
                self.vector_service,
                question,
                history,
                llm=self._llm,
            )

        except Exception:
            logger.exception(
                "RAG retrieval failed for question: %r",
                question,
            )
            return None

    # ========================================================
    # PROMPT CONSTRUCTION
    # ========================================================

    @staticmethod
    def _build_messages(
        question: str,
        relevant_chunks: list[dict],
        history: list[dict],
    ) -> list[tuple[str, str]]:

        """
        Construct the messages supplied to Gemini.

        Uses centralized prompt templates from app.rag.prompts.

        The same messages are used for normal and streaming
        generation to maintain consistent behavior.
        """

        context_block = build_context_block(relevant_chunks)

        history_limit = max(
            0,
            int(settings.CHAT_HISTORY_TURNS) * 2,
        )

        trimmed_history = (
            history[-history_limit:]
            if history_limit > 0
            else []
        )

        history_block = build_history_block(trimmed_history)

        user_prompt = RAG_USER_PROMPT_TEMPLATE.format(
            context=context_block,
            history=history_block,
            question=question,
        )

        return [
            ("system", RAG_SYSTEM_PROMPT),
            ("human", user_prompt),
        ]

    # ========================================================
    # SOURCE FORMATTING
    # ========================================================

    @staticmethod
    def _format_sources(
        relevant_chunks: list[dict],
    ) -> list[dict]:

        """
        Format source metadata for API responses.

        Keeps the existing response structure so that
        chat_service and the frontend remain compatible.
        """

        return [
            {
                "document_id": chunk["document_id"],
                "document_title": chunk["document_title"],
                "page_number": chunk["page_number"],
                "similarity_score": round(
                    float(chunk["score"]),
                    4,
                ),
            }
            for chunk in relevant_chunks
        ]

    # ========================================================
    # NORMAL ANSWER GENERATION
    # ========================================================

    def answer_question(
        self,
        question: str,
        history: list[dict],
    ) -> dict:

        """
        Generate a complete RAG answer.

        Returns:
        {
            "answer": str,
            "sources": [...],
            "debug": {
                "retrieved_chunks": [...]
            }
        }
        """

        question = question.strip()

        if not question:
            return {
                "answer": NO_CONTEXT_FOUND_MESSAGE,
                "sources": [],
                "debug": {
                    "retrieved_chunks": [],
                },
            }

        # Step 1: Retrieve relevant documents.

        relevant_chunks = self._retrieve(
            question,
            history,
        )

        if relevant_chunks is None:

            return {
                "answer": (
                    "Something went wrong while searching "
                    "college documents. Please try again shortly."
                ),
                "sources": [],
                "debug": {
                    "retrieved_chunks": [],
                },
            }

        # Step 2: Handle missing context.

        if not relevant_chunks:

            logger.info(
                "No sufficiently relevant chunks found "
                "for question: %r",
                question,
            )

            return {
                "answer": NO_CONTEXT_FOUND_MESSAGE,
                "sources": [],
                "debug": {
                    "retrieved_chunks": [],
                },
            }

        # Step 3: Build Gemini messages.

        messages = self._build_messages(
            question,
            relevant_chunks,
            history,
        )

        # Step 4: Generate the answer.

        try:

            response = self._llm.invoke(messages)

            answer_text = content_to_text(
                response.content
            ).strip()

            if not answer_text:

                logger.warning(
                    "LLM returned an empty response "
                    "for question: %r",
                    question,
                )

                answer_text = (
                    "I couldn't generate an answer at this time. "
                    "Please try asking your question again."
                )

        except Exception:

            logger.exception(
                "LLM call failed for question: %r",
                question,
            )

            return {
                "answer": (
                    "The assistant is temporarily unavailable. "
                    "Please try again shortly."
                ),
                "sources": [],
                "debug": {
                    "retrieved_chunks": relevant_chunks,
                },
            }

        # Step 5: Format sources.

        sources = self._format_sources(
            relevant_chunks
        )

        # Step 6: Return response.

        return {
            "answer": answer_text,
            "sources": sources,
            "debug": {
                "retrieved_chunks": relevant_chunks,
            },
        }

    # ========================================================
    # STREAMING ANSWER GENERATION
    # ========================================================

    def stream_answer(
        self,
        question: str,
        history: list[dict],
    ):

        """
        Generate an answer token by token.

        Yields:

            {"type": "sources", "sources": [...]}

            {"type": "token", "text": "..."}

            {"type": "done", "answer": "..."}

        The final answer is persisted by chat_service.
        """

        question = question.strip()

        if not question:

            yield {
                "type": "sources",
                "sources": [],
            }

            yield {
                "type": "token",
                "text": NO_CONTEXT_FOUND_MESSAGE,
            }

            yield {
                "type": "done",
                "answer": NO_CONTEXT_FOUND_MESSAGE,
            }

            return

        # Step 1: Retrieve relevant documents.

        relevant_chunks = self._retrieve(
            question,
            history,
        )

        if relevant_chunks is None:

            message = (
                "Something went wrong while searching "
                "college documents. Please try again shortly."
            )

            yield {
                "type": "sources",
                "sources": [],
            }

            yield {
                "type": "token",
                "text": message,
            }

            yield {
                "type": "done",
                "answer": message,
            }

            return

        # Step 2: Handle missing context.

        if not relevant_chunks:

            logger.info(
                "No sufficiently relevant chunks found "
                "for question: %r",
                question,
            )

            yield {
                "type": "sources",
                "sources": [],
            }

            yield {
                "type": "token",
                "text": NO_CONTEXT_FOUND_MESSAGE,
            }

            yield {
                "type": "done",
                "answer": NO_CONTEXT_FOUND_MESSAGE,
            }

            return

        # Step 3: Send source metadata before answer tokens.

        sources = self._format_sources(
            relevant_chunks
        )

        yield {
            "type": "sources",
            "sources": sources,
        }

        # Step 4: Construct the same messages used by
        # normal answer generation.

        messages = self._build_messages(
            question,
            relevant_chunks,
            history,
        )

        # Step 5: Stream Gemini response.

        full_answer = ""

        try:

            for chunk in self._llm.stream(messages):

                piece = content_to_text(
                    chunk.content
                )

                if not piece:
                    continue

                full_answer += piece

                yield {
                    "type": "token",
                    "text": piece,
                }

        except Exception:

            logger.exception(
                "Streaming LLM call failed "
                "for question: %r",
                question,
            )

            if not full_answer:

                full_answer = (
                    "The assistant is temporarily unavailable. "
                    "Please try again shortly."
                )

                yield {
                    "type": "token",
                    "text": full_answer,
                }

        # Step 6: Send final complete answer.

        yield {
            "type": "done",
            "answer": full_answer,
        }


# ============================================================
# RAG SERVICE FACTORY
# ============================================================

@lru_cache
def get_rag_service() -> RAGService:

    """
    Return a cached RAGService instance.
    """

    return RAGService(
        get_vector_service()
    )
