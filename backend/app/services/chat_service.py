
import logging

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.conversation import Conversation
from app.models.document import Document
from app.models.message import (
    Message,
    MessageFeedback,
    MessageRole,
    MessageSource,
)
from app.services.rag_service import get_rag_service

logger = logging.getLogger("campus_assistant.chat")


# --------------------------------------------------
# CONVERSATION MANAGEMENT
# --------------------------------------------------

def get_owned_conversation(
    db: Session,
    conversation_id: int,
    user_id: int,
) -> Conversation:
    """Fetch a conversation only if it belongs to the user."""

    conversation = db.get(Conversation, conversation_id)

    if conversation is None or conversation.user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found",
        )

    return conversation


def build_history(conversation: Conversation) -> list[dict]:
    """
    Build chronological conversation history.

    Messages are sorted by created_at and then ID to ensure
    deterministic ordering when timestamps are identical.
    """

    messages = sorted(
        conversation.messages,
        key=lambda message: (
            message.created_at is None,
            message.created_at,
            message.id or 0,
        ),
    )

    return [
        {
            "role": message.role.value,
            "content": message.content,
        }
        for message in messages
        if message.content
    ]


def _update_conversation_title(
    conversation: Conversation,
    first_question: str,
) -> None:
    """Set the conversation title using its first question."""

    if conversation.title == "New Conversation":
        title = first_question.strip()

        if title:
            conversation.title = title[:80]


# --------------------------------------------------
# ASSISTANT MESSAGE PERSISTENCE
# --------------------------------------------------

def _persist_assistant_message(
    db: Session,
    conversation: Conversation,
    answer: str,
    sources: list[dict],
) -> Message:
    """
    Save the assistant response and its source references.

    Source metadata includes:
    - document_id
    - page_number
    - chunk_identifier
    - similarity_score
    """

    assistant_message = Message(
        conversation_id=conversation.id,
        role=MessageRole.ASSISTANT,
        content=answer,
    )

    db.add(assistant_message)
    db.flush()

    candidate_ids: set[int] = set()
    for source in sources or []:
        raw_doc_id = source.get("document_id")
        if raw_doc_id is None:
            continue
        try:
            candidate_ids.add(int(raw_doc_id))
        except (TypeError, ValueError):
            continue

    existing_doc_ids: set[int] = set()
    if candidate_ids:
        existing_doc_ids = {
            row[0]
            for row in db.query(Document.id).filter(Document.id.in_(candidate_ids)).all()
        }

    for source in sources or []:

        raw_doc_id = source.get("document_id")

        if raw_doc_id is None:
            logger.warning(
                "Skipping source without document_id: %s",
                source,
            )
            continue

        try:
            document_id = int(raw_doc_id)
        except (TypeError, ValueError):
            logger.warning(
                "Skipping source with invalid document_id: %s",
                source,
            )
            continue

        if document_id not in existing_doc_ids:
            logger.warning(
                "Skipping stale source referencing missing document_id=%s "
                "(likely orphaned vectors in Pinecone)",
                document_id,
            )
            continue

        raw_page = source.get("page_number")
        page_number = int(raw_page) if raw_page is not None else None

        message_source = MessageSource(
            message_id=assistant_message.id,
            document_id=document_id,
            page_number=page_number,
            chunk_identifier=source.get("chunk_identifier"),
            similarity_score=source.get("similarity_score"),
        )

        db.add(message_source)

    try:
        db.commit()
        db.refresh(assistant_message)

    except Exception:
        db.rollback()
        logger.exception("Failed to persist assistant message")
        raise

    return assistant_message


# --------------------------------------------------
# NORMAL NON-STREAMING CHAT
# --------------------------------------------------

def ask_question(
    db: Session,
    conversation: Conversation,
    question: str,
) -> tuple[Message, list[dict]]:
    """
    Process a normal chat request.

    Flow:
    1. Build previous conversation history.
    2. Persist the new user message.
    3. Generate an answer using the RAG service.
    4. Persist the assistant response and sources.
    """

    # Build history BEFORE adding the current question.
    history = build_history(conversation)

    user_message = Message(
        conversation_id=conversation.id,
        role=MessageRole.USER,
        content=question,
    )

    try:
        db.add(user_message)
        db.commit()

    except Exception:
        db.rollback()
        logger.exception("Failed to persist user message")
        raise

    # Generate response outside the database transaction.
    try:
        rag_service = get_rag_service()

        result = rag_service.answer_question(
            question,
            history,
        )

        if not isinstance(result, dict):
            raise ValueError("Invalid RAG response format")

        answer = result.get("answer", "")
        sources = result.get("sources", [])

        if not isinstance(answer, str) or not answer.strip():
            raise ValueError("RAG returned an empty answer")

        if not isinstance(sources, list):
            sources = []

    except Exception:
        logger.exception(
            "RAG service failed while answering question"
        )

        answer = (
            "The assistant is temporarily unavailable. "
            "Please try again in a moment."
        )

        sources = []

    # Update title before saving assistant response.
    _update_conversation_title(conversation, question)

    assistant_message = _persist_assistant_message(
        db,
        conversation,
        answer,
        sources,
    )

    return assistant_message, sources


# --------------------------------------------------
# STREAMING CHAT - START
# --------------------------------------------------

def start_question(
    db: Session,
    conversation: Conversation,
    question: str,
) -> tuple[Message, list[dict]]:
    """
    Used by the streaming endpoint.

    Persists the user question and returns:
        (user_message, previous_conversation_history)

    History does not contain the current question.
    """

    history = build_history(conversation)

    user_message = Message(
        conversation_id=conversation.id,
        role=MessageRole.USER,
        content=question,
    )

    try:
        db.add(user_message)
        db.commit()
        db.refresh(user_message)

    except Exception:
        db.rollback()
        logger.exception(
            "Failed to persist user message before streaming"
        )
        raise

    return user_message, history


# --------------------------------------------------
# STREAMING CHAT - FINISH
# --------------------------------------------------

def finish_streamed_answer(
    db: Session,
    conversation_id: int,
    answer: str,
    sources: list[dict],
    first_question: str,
) -> Message:
    """
    Persist the completed streamed assistant response.

    This function should be called only after the streaming
    endpoint has successfully completed answer generation.
    """

    conversation = db.get(Conversation, conversation_id)

    if conversation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found",
        )

    if not answer or not answer.strip():
        raise ValueError("Cannot persist an empty assistant response")

    _update_conversation_title(
        conversation,
        first_question,
    )

    assistant_message = _persist_assistant_message(
        db,
        conversation,
        answer,
        sources or [],
    )

    return assistant_message


# --------------------------------------------------
# MESSAGE FEEDBACK
# --------------------------------------------------

def set_message_feedback(
    db: Session,
    user_id: int,
    message_id: int,
    is_helpful: bool,
) -> MessageFeedback:
    """
    Record or update feedback for an assistant message.

    Users can only rate messages belonging to their
    own conversations.
    """

    message = db.get(Message, message_id)

    if message is None or message.role != MessageRole.ASSISTANT:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Message not found",
        )

    conversation = db.get(
        Conversation,
        message.conversation_id,
    )

    if conversation is None or conversation.user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Message not found",
        )

    existing_feedback = (
        db.query(MessageFeedback)
        .filter(
            MessageFeedback.message_id == message_id
        )
        .first()
    )

    try:
        if existing_feedback:
            existing_feedback.is_helpful = is_helpful
            feedback = existing_feedback

        else:
            feedback = MessageFeedback(
                message_id=message_id,
                is_helpful=is_helpful,
            )

            db.add(feedback)

        db.commit()
        db.refresh(feedback)

    except Exception:
        db.rollback()
        logger.exception("Failed to save message feedback")
        raise

    return feedback

