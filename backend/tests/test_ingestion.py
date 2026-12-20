from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.rag import ingestion, ocr
from app.rag.ingestion import (
    DocumentExtractionError,
    ExtractedPage,
    chunk_pages,
    clean_text,
    extract_pages_from_document,
    extract_pages_from_image,
    extract_pages_from_pdf,
)


def test_clean_text_collapses_blank_lines_and_spaces():
    dirty = "Line one\n\n\n\nLine two   with    spaces\n\n\n"
    cleaned = clean_text(dirty)
    assert "\n\n\n" not in cleaned
    assert "Line two with spaces" in cleaned


def test_clean_text_preserves_numbers_and_percentages():
    dirty = "Minimum attendance is   75%   as of 01/06/2026."
    cleaned = clean_text(dirty)
    assert "75%" in cleaned
    assert "01/06/2026" in cleaned


def test_chunk_pages_tracks_page_numbers_and_ocr_flag():
    pages = [
        ExtractedPage(page_number=1, text="A" * 50, is_ocr=False),
        ExtractedPage(page_number=2, text="B" * 50, is_ocr=True),
    ]
    chunks = chunk_pages(pages)
    assert {c.page_number for c in chunks} == {1, 2}
    assert {c.page_number: c.is_ocr for c in chunks} == {1: False, 2: True}
    assert all(c.text for c in chunks)


def test_chunk_pages_skips_empty_pages():
    pages = [ExtractedPage(page_number=1, text="   \n\n  ")]
    chunks = chunk_pages(pages)
    assert chunks == []


def test_page_needs_ocr_on_short_text():
    fake_page = SimpleNamespace(rect=SimpleNamespace(width=600, height=800), get_image_info=lambda: [])
    assert ocr.page_needs_ocr(fake_page, "") is True
    assert ocr.page_needs_ocr(fake_page, "Page 1") is True


def test_page_needs_ocr_on_sparse_text_with_large_embedded_image():
    fake_page = SimpleNamespace(
        rect=SimpleNamespace(width=600, height=800),
        get_image_info=lambda: [{"bbox": (0, 0, 580, 760)}],
    )
    assert ocr.page_needs_ocr(fake_page, "Confidential Notice - Page 1") is True


def test_page_does_not_need_ocr_for_normal_text_page():
    fake_page = SimpleNamespace(
        rect=SimpleNamespace(width=600, height=800),
        get_image_info=lambda: [{"bbox": (0, 0, 580, 760)}],
    )
    long_text = "Official circular content explaining attendance rules. " * 5
    assert ocr.page_needs_ocr(fake_page, long_text) is False


def test_extract_text_from_pdf_page_falls_back_to_gemini(monkeypatch):
    fake_pix = SimpleNamespace(tobytes=lambda fmt="png": b"fake-png-bytes")
    fake_page = SimpleNamespace(get_pixmap=lambda dpi=300: fake_pix)

    monkeypatch.setattr(ocr.settings, "OCR_ENABLED", True)
    monkeypatch.setattr(ocr.settings, "OCR_ENGINE", "auto")
    monkeypatch.setattr(ocr, "_run_pymupdf_ocr", lambda page, page_num: "")
    monkeypatch.setattr(ocr, "_run_pytesseract_on_pil_image", lambda img, label: "")
    monkeypatch.setattr(
        ocr,
        "_run_gemini_vision_ocr",
        lambda data, mime, label: "Exam starts on 15 May 2026",
    )

    text = ocr.extract_text_from_pdf_page(fake_page, 1)
    assert text == "Exam starts on 15 May 2026"


def test_extract_text_from_image_bytes_falls_back_to_gemini(monkeypatch):
    monkeypatch.setattr(ocr.settings, "OCR_ENABLED", True)
    monkeypatch.setattr(ocr.settings, "OCR_ENGINE", "auto")
    monkeypatch.setattr(
        ocr,
        "_run_gemini_vision_ocr",
        lambda data, mime, label: "Minimum attendance is 75%.",
    )

    text = ocr.extract_text_from_image_bytes(b"fake-jpg", mime_type="image/jpeg", label="notice.jpg")
    assert text == "Minimum attendance is 75%."


def test_extract_pages_from_image_reads_bytes_when_pillow_missing(tmp_path, monkeypatch):
    import sys

    img_path = tmp_path / "circular.jpg"
    img_path.write_bytes(b"\xff\xd8\xff\xe0fake-jpeg")

    monkeypatch.setitem(sys.modules, "PIL", None)
    monkeypatch.setattr(
        ingestion,
        "extract_text_from_image_bytes",
        lambda raw, mime_type, label: "Hostel gate closes at 10:00 PM.",
    )

    pages = extract_pages_from_image(str(img_path))
    assert len(pages) == 1
    assert pages[0].page_number == 1
    assert pages[0].is_ocr is True
    assert "10:00 PM" in pages[0].text


def test_extract_pages_from_image_raises_when_no_text(tmp_path, monkeypatch):
    from PIL import Image

    img_path = tmp_path / "blank.png"
    Image.new("RGB", (100, 60), color="white").save(img_path, format="PNG")

    monkeypatch.setattr(ingestion, "extract_text_from_pil_image", lambda img, label: "")
    monkeypatch.setattr(
        ingestion,
        "get_ocr_status",
        lambda: {"active_engine": "unavailable"},
    )

    with pytest.raises(DocumentExtractionError, match="no OCR engine is available"):
        extract_pages_from_image(str(img_path))


def test_extract_pages_from_image_handles_corrupt_file(tmp_path):
    img_path = tmp_path / "corrupt.png"
    img_path.write_bytes(b"not-a-valid-image")

    with pytest.raises(DocumentExtractionError, match="Could not read image file"):
        extract_pages_from_image(str(img_path))


def test_extract_pages_from_multipage_tiff(tmp_path, monkeypatch):
    from PIL import Image

    img_path = tmp_path / "notice.tiff"
    frame1 = Image.new("RGB", (80, 40), color="white")
    frame2 = Image.new("RGB", (80, 40), color="white")
    frame1.save(img_path, format="TIFF", save_all=True, append_images=[frame2])

    responses = iter(["Page one text from TIFF.", "Page two text from TIFF."])
    monkeypatch.setattr(ingestion, "extract_text_from_pil_image", lambda img, label: next(responses))

    pages = extract_pages_from_image(str(img_path))
    assert [(p.page_number, p.is_ocr, p.text) for p in pages] == [
        (1, True, "Page one text from TIFF."),
        (2, True, "Page two text from TIFF."),
    ]


def test_extract_pages_from_document_dispatches_image_vs_pdf(monkeypatch):
    monkeypatch.setattr(
        ingestion,
        "extract_pages_from_image",
        lambda path: [ExtractedPage(page_number=1, text="from image", is_ocr=True)],
    )
    monkeypatch.setattr(
        ingestion,
        "extract_pages_from_pdf",
        lambda path: [ExtractedPage(page_number=1, text="from pdf", is_ocr=False)],
    )

    img_pages = extract_pages_from_document("/tmp/scan.jpeg")
    pdf_pages = extract_pages_from_document("/tmp/handbook.pdf")
    assert img_pages[0].text == "from image"
    assert img_pages[0].is_ocr is True
    assert pdf_pages[0].text == "from pdf"
    assert pdf_pages[0].is_ocr is False


def test_extract_pages_from_pdf_mixes_text_and_ocr_pages(monkeypatch):
    page1 = SimpleNamespace(
        get_text=lambda mode="text": "Regular text page with plenty of selectable content here.",
        rect=SimpleNamespace(width=600, height=800),
        get_image_info=lambda: [],
    )
    page2 = SimpleNamespace(
        get_text=lambda mode="text": "",
        rect=SimpleNamespace(width=600, height=800),
        get_image_info=lambda: [],
    )

    fake_doc = MagicMock()
    fake_doc.__enter__.return_value = [page1, page2]
    fake_doc.__exit__.return_value = False

    fake_fitz = SimpleNamespace(open=lambda path: fake_doc)
    monkeypatch.setitem(__import__("sys").modules, "fitz", fake_fitz)
    monkeypatch.setattr(
        ingestion,
        "extract_text_from_pdf_page",
        lambda page, page_num: "Scanned notice text from page two.",
    )

    pages = extract_pages_from_pdf("/tmp/mixed.pdf")
    assert len(pages) == 2
    assert pages[0].is_ocr is False
    assert pages[1].is_ocr is True
    assert pages[1].page_number == 2
    assert "Scanned notice" in pages[1].text
