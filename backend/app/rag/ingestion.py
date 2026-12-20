"""
Document ingestion pipeline: PDF / scanned PDF / image -> per-page text -> cleaned text -> chunks.

Kept independent of Pinecone/DB so it can be unit-tested with plain bytes or temp files.
"""
import logging
import os
import re
from dataclasses import dataclass

from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.core.config import settings
from app.rag.ocr import (
    extract_text_from_image_bytes,
    extract_text_from_pdf_page,
    extract_text_from_pil_image,
    get_ocr_status,
    page_needs_ocr,
)
from app.utils.file_utils import get_media_type, is_image_file

logger = logging.getLogger("campus_assistant.ingestion")


class DocumentExtractionError(Exception):
    """Raised when a document or image has no extractable text (even after OCR attempts)."""


# Backwards-compatible alias used across existing services/tests.
PdfExtractionError = DocumentExtractionError


@dataclass
class ExtractedPage:
    page_number: int  # 1-indexed, human-friendly
    text: str
    is_ocr: bool = False


@dataclass
class Chunk:
    chunk_index: int
    page_number: int | None
    text: str
    is_ocr: bool = False


def _no_text_error_message(doc_kind: str) -> str:
    status = get_ocr_status()
    active_engine = status["active_engine"]
    if active_engine == "unavailable":
        return (
            f"No extractable text was found in this {doc_kind}, and no OCR engine is available. "
            "Install Tesseract (`brew install tesseract`) with `pytesseract`/`Pillow` or "
            "configure `GEMINI_API_KEY` for automatic Gemini Vision OCR."
        )
    if active_engine == "disabled":
        return (
            f"No extractable text was found in this {doc_kind}. "
            "OCR is currently disabled (set `OCR_ENABLED=true` to process scanned files and images)."
        )
    return (
        f"No extractable text was found in this {doc_kind}. "
        f"Text extraction and OCR (engine: {active_engine}) could not detect readable text."
    )


def extract_pages_from_pdf(file_path: str) -> list[ExtractedPage]:
    """
    Extract text per page from a normal or scanned PDF, preserving page numbers for citations.
    Automatically detects scanned/image-based pages and triggers OCR.
    """
    import fitz  # PyMuPDF

    pages: list[ExtractedPage] = []
    with fitz.open(file_path) as doc:
        for i, page in enumerate(doc, start=1):
            raw_text = (page.get_text("text") or "").strip()

            if page_needs_ocr(page, raw_text):
                ocr_text = extract_text_from_pdf_page(page, i).strip()
                if ocr_text and len(ocr_text) >= len(raw_text):
                    pages.append(ExtractedPage(page_number=i, text=ocr_text, is_ocr=True))
                    continue

            if raw_text:
                pages.append(ExtractedPage(page_number=i, text=raw_text, is_ocr=False))

    if not pages:
        raise DocumentExtractionError(_no_text_error_message("PDF"))
    return pages


def extract_pages_from_image(file_path: str) -> list[ExtractedPage]:
    """
    Extract text from a standalone image (JPG, JPEG, PNG, WEBP, BMP, TIFF).
    Multi-page TIFF files are processed frame-by-frame with 1-indexed page numbers.
    Falls back to PyMuPDF or raw-bytes Gemini Vision OCR if Pillow is not installed.
    """
    pages: list[ExtractedPage] = []
    mime_type = get_media_type(file_path)
    filename = os.path.basename(file_path)

    # Prefer Pillow when installed (supports EXIF rotation + multi-page TIFF frames).
    try:
        from PIL import Image, ImageSequence, UnidentifiedImageError
    except ImportError:
        logger.debug("Pillow not installed; attempting direct byte/PyMuPDF image OCR for %s", filename)
        with open(file_path, "rb") as f:
            raw_bytes = f.read()
        text = extract_text_from_image_bytes(raw_bytes, mime_type=mime_type, label=filename).strip()
        if text:
            pages.append(ExtractedPage(page_number=1, text=text, is_ocr=True))
    else:
        try:
            with Image.open(file_path) as img:
                frames = list(ImageSequence.Iterator(img))
                total_frames = len(frames)
                for idx, frame in enumerate(frames, start=1):
                    label = f"{filename} (page {idx}/{total_frames})" if total_frames > 1 else filename
                    text = extract_text_from_pil_image(frame.copy(), label=label).strip()
                    if text:
                        pages.append(ExtractedPage(page_number=idx, text=text, is_ocr=True))
        except (UnidentifiedImageError, OSError) as exc:
            raise DocumentExtractionError(
                f"Could not read image file '{filename}'. Please upload a valid image."
            ) from exc

    if not pages:
        raise DocumentExtractionError(_no_text_error_message("image"))
    return pages


def extract_pages_from_document(file_path: str) -> list[ExtractedPage]:
    """Dispatch extraction based on file type (image vs PDF)."""
    if is_image_file(file_path):
        return extract_pages_from_image(file_path)
    return extract_pages_from_pdf(file_path)


def clean_text(text: str) -> str:
    """
    Conservative cleaning: collapse excessive whitespace/blank lines and strip
    obvious extraction artifacts, without altering numbers, dates, or wording.
    """
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # Collapse 3+ blank lines into a single blank line
    text = re.sub(r"\n{3,}", "\n\n", text)
    # Collapse repeated spaces/tabs (but not newlines)
    text = re.sub(r"[ \t]{2,}", " ", text)
    # Strip trailing whitespace per line
    text = "\n".join(line.rstrip() for line in text.split("\n"))
    return text.strip()


def chunk_pages(pages: list[ExtractedPage]) -> list[Chunk]:
    """
    Chunk cleaned page text using a recursive character splitter, tracking
    which page each chunk primarily came from and whether it came from OCR.
    """
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=settings.CHUNK_SIZE,
        chunk_overlap=settings.CHUNK_OVERLAP,
        separators=["\n\n", "\n", ". ", " ", ""],
    )

    chunks: list[Chunk] = []
    chunk_index = 0
    for page in pages:
        cleaned = clean_text(page.text)
        if not cleaned:
            continue
        for piece in splitter.split_text(cleaned):
            piece = piece.strip()
            if not piece:
                continue
            chunks.append(
                Chunk(
                    chunk_index=chunk_index,
                    page_number=page.page_number,
                    text=piece,
                    is_ocr=page.is_ocr,
                )
            )
            chunk_index += 1

    return chunks


def process_document_file(file_path: str) -> tuple[list[ExtractedPage], list[Chunk]]:
    """Full ingestion for PDF, scanned PDF, or image: extract -> chunk."""
    pages = extract_pages_from_document(file_path)
    chunks = chunk_pages(pages)
    return pages, chunks


def process_pdf(file_path: str) -> tuple[list[ExtractedPage], list[Chunk]]:
    """Backwards-compatible alias for process_document_file."""
    return process_document_file(file_path)
