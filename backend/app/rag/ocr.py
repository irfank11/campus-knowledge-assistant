"""
Multi-engine Optical Character Recognition (OCR) helper for scanned PDFs and images.

Engine priority in "auto" mode:
1. Local Tesseract via PyMuPDF (`page.get_textpage_ocr`) for PDF pages (if tesseract is installed)
2. Local Tesseract via `pytesseract` on preprocessed images (if tesseract + Pillow + pytesseract are installed)
3. Gemini Vision OCR fallback via `langchain-google-genai` (if GEMINI_API_KEY is configured and OCR_USE_GEMINI_FALLBACK=True)

Optional heavy dependencies (`PIL`, `pytesseract`, `fitz`, `langchain_google_genai`)
are imported lazily so missing local tools degrade gracefully instead of crashing.
"""
import base64
import io
import logging
import os
import shutil

from app.core.config import settings
from app.rag.llm_utils import content_to_text

logger = logging.getLogger("campus_assistant.ocr")

_PLACEHOLDER_GEMINI_KEYS = {"", "your-gemini-api-key", "changeme"}
_COMMON_TESSERACT_PATHS = (
    "/opt/homebrew/bin/tesseract",
    "/usr/local/bin/tesseract",
    "/usr/bin/tesseract",
)
_WARNED_MISSING_TESSERACT = False

_GEMINI_OCR_PROMPT = (
    "Extract ALL readable text from this document image accurately and verbatim. "
    "Preserve headings, bullet points, paragraphs, tables, dates, numbers, percentages, "
    "and official notices. Do NOT summarize, explain, or add commentary. "
    "If there is no readable text in the image, reply with exactly: [NO_TEXT]"
)

_MIN_OCR_CHARS = 5
_MAX_GEMINI_IMAGE_DIM = 2048


def _find_tesseract_binary() -> str | None:
    found = shutil.which("tesseract")
    if found:
        return found
    for candidate in _COMMON_TESSERACT_PATHS:
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    return None


def _warn_missing_tesseract_once() -> None:
    global _WARNED_MISSING_TESSERACT
    if not _WARNED_MISSING_TESSERACT:
        _WARNED_MISSING_TESSERACT = True
        logger.warning(
            "Local Tesseract binary was not found on this system. "
            "Install it (e.g. `brew install tesseract`) for offline OCR, "
            "or rely on the Gemini Vision OCR fallback when GEMINI_API_KEY is configured."
        )


def _is_module_available(module_name: str) -> bool:
    import importlib.util
    import sys

    if module_name in sys.modules:
        return sys.modules[module_name] is not None
    try:
        return importlib.util.find_spec(module_name) is not None
    except (ImportError, ValueError):
        return False


def _gemini_ocr_configured() -> bool:
    key = (settings.GEMINI_API_KEY or "").strip()
    return (
        bool(settings.OCR_USE_GEMINI_FALLBACK)
        and key not in _PLACEHOLDER_GEMINI_KEYS
        and _is_module_available("langchain_google_genai")
    )


def get_ocr_status() -> dict:
    """Report which OCR engines and dependencies are currently available."""
    tesseract_bin = _find_tesseract_binary()
    has_pillow = _is_module_available("PIL")
    has_pytesseract = _is_module_available("pytesseract")
    has_fitz = _is_module_available("fitz")
    pymupdf_ocr_ready = bool(has_fitz and tesseract_bin)
    pytesseract_ready = bool(has_pillow and has_pytesseract and tesseract_bin)
    gemini_ready = _gemini_ocr_configured()

    configured = (settings.OCR_ENGINE or "auto").lower()
    if not settings.OCR_ENABLED:
        active_engine = "disabled"
    elif configured == "pymupdf":
        active_engine = "pymupdf" if pymupdf_ocr_ready else "unavailable"
    elif configured == "tesseract":
        active_engine = "tesseract" if pytesseract_ready else "unavailable"
    elif configured == "gemini":
        active_engine = "gemini" if gemini_ready else "unavailable"
    else:
        if pymupdf_ocr_ready:
            active_engine = "pymupdf"
        elif pytesseract_ready:
            active_engine = "tesseract"
        elif gemini_ready:
            active_engine = "gemini"
        else:
            active_engine = "unavailable"

    return {
        "ocr_enabled": bool(settings.OCR_ENABLED),
        "configured_engine": configured,
        "active_engine": active_engine,
        "language": settings.OCR_LANGUAGE,
        "dpi": settings.OCR_DPI,
        "gemini_fallback_enabled": bool(settings.OCR_USE_GEMINI_FALLBACK),
        "engines": {
            "pymupdf_ocr": pymupdf_ocr_ready,
            "pytesseract": pytesseract_ready,
            "gemini_vision": gemini_ready,
        },
        "dependencies": {
            "tesseract_binary": tesseract_bin,
            "pillow": has_pillow,
            "pytesseract_package": has_pytesseract,
            "pymupdf_package": has_fitz,
        },
    }


def _selected_engines() -> list[str]:
    if not settings.OCR_ENABLED:
        return []
    configured = (settings.OCR_ENGINE or "auto").lower()
    if configured in {"pymupdf", "tesseract", "gemini"}:
        return [configured]
    return ["pymupdf", "tesseract", "gemini"]


def preprocess_image_for_tesseract(image):
    """
    Improve OCR readability for phone photos and low-contrast scans:
    - Apply EXIF orientation (so rotated phone photos are upright)
    - Convert to grayscale
    - Upscale small images so Tesseract gets enough glyph detail
    - Auto-contrast to sharpen faded text against paper background
    """
    from PIL import Image, ImageOps

    img = ImageOps.exif_transpose(image)
    if img.mode != "L":
        img = img.convert("L")

    width, height = img.size
    if width > 0 and height > 0 and max(width, height) < 1200:
        scale = min(2.0, 1200.0 / max(width, height))
        new_size = (max(1, int(width * scale)), max(1, int(height * scale)))
        resampling = getattr(Image, "Resampling", Image).LANCZOS
        img = img.resize(new_size, resampling)

    img = ImageOps.autocontrast(img, cutoff=1)
    return img


def _prepare_image_bytes_for_gemini(image_bytes: bytes, mime_type: str = "image/png") -> tuple[bytes, str]:
    """
    Normalize orientation and resize oversized images before sending to Gemini Vision.
    If Pillow is not installed, returns the original bytes and MIME type unchanged.
    """
    try:
        from PIL import Image, ImageOps

        with Image.open(io.BytesIO(image_bytes)) as img:
            img = ImageOps.exif_transpose(img)
            if max(img.size) > _MAX_GEMINI_IMAGE_DIM:
                resampling = getattr(Image, "Resampling", Image).LANCZOS
                img.thumbnail((_MAX_GEMINI_IMAGE_DIM, _MAX_GEMINI_IMAGE_DIM), resampling)

            buf = io.BytesIO()
            if img.mode in {"RGBA", "LA", "P"}:
                img = img.convert("RGB")
                img.save(buf, format="PNG", optimize=True)
                return buf.getvalue(), "image/png"
            if img.mode != "RGB":
                img = img.convert("RGB")
            img.save(buf, format="JPEG", quality=90)
            return buf.getvalue(), "image/jpeg"
    except Exception:
        return image_bytes, mime_type


def _run_pymupdf_ocr(page, page_num: int) -> str:
    tesseract_bin = _find_tesseract_binary()
    if not tesseract_bin:
        _warn_missing_tesseract_once()
        return ""
    try:
        ocr_tp = page.get_textpage_ocr(
            language=settings.OCR_LANGUAGE,
            dpi=settings.OCR_DPI,
            full=True,
        )
        text = page.get_text("text", textpage=ocr_tp) or ""
        if len(text.strip()) >= _MIN_OCR_CHARS:
            logger.info("Page %d extracted via PyMuPDF OCR", page_num)
            return text.strip()
    except Exception as exc:
        logger.warning("PyMuPDF OCR failed for page %d: %s", page_num, exc)
    return ""


def _run_pytesseract_on_pil_image(image, label: str) -> str:
    tesseract_bin = _find_tesseract_binary()
    if not tesseract_bin:
        _warn_missing_tesseract_once()
        return ""
    try:
        import pytesseract

        pytesseract.pytesseract.tesseract_cmd = tesseract_bin
        processed = preprocess_image_for_tesseract(image)
        text = pytesseract.image_to_string(
            processed,
            lang=settings.OCR_LANGUAGE,
            config="--oem 3 --psm 3",
        ) or ""
        if len(text.strip()) >= _MIN_OCR_CHARS:
            logger.info("%s extracted via pytesseract OCR", label)
            return text.strip()
    except Exception as exc:
        logger.warning("pytesseract OCR failed for %s: %s", label, exc)
    return ""


def _run_gemini_vision_ocr(image_bytes: bytes, mime_type: str, label: str) -> str:
    if not _gemini_ocr_configured():
        return ""
    try:
        from langchain_core.messages import HumanMessage
        from langchain_google_genai import ChatGoogleGenerativeAI

        prepared_bytes, prepared_mime = _prepare_image_bytes_for_gemini(image_bytes, mime_type)
        b64 = base64.b64encode(prepared_bytes).decode("ascii")

        llm = ChatGoogleGenerativeAI(
            model=settings.LLM_MODEL,
            google_api_key=settings.GEMINI_API_KEY,
            temperature=0,
            transport="rest",
            max_retries=2,
            timeout=60,
        )
        message = HumanMessage(
            content=[
                {"type": "text", "text": _GEMINI_OCR_PROMPT},
                {"type": "image_url", "image_url": {"url": f"data:{prepared_mime};base64,{b64}"}},
            ]
        )
        response = llm.invoke([message])
        text = content_to_text(response.content).strip()
        if not text or text == "[NO_TEXT]":
            return ""
        if len(text) >= _MIN_OCR_CHARS:
            logger.info("%s extracted via Gemini Vision OCR", label)
            return text
    except Exception as exc:
        logger.warning("Gemini Vision OCR failed for %s: %s", label, exc)
    return ""


def page_needs_ocr(page, raw_text: str) -> bool:
    """
    Determine whether a PDF page is likely scanned / image-based.
    Triggers OCR when:
    - Extracted text is shorter than OCR_MIN_TEXT_CHARS, OR
    - Extracted text is still sparse (< 100 chars) AND the page contains a large
      embedded image covering at least 25% of the page area (e.g. a scanned notice
      with a short typed header/footer/watermark).
    """
    stripped = (raw_text or "").strip()
    if len(stripped) < settings.OCR_MIN_TEXT_CHARS:
        return True
    if len(stripped) >= 100:
        return False

    try:
        page_rect = page.rect
        page_area = float(page_rect.width * page_rect.height)
        if page_area <= 0:
            return False

        image_infos = page.get_image_info()
        for info in image_infos:
            bbox = info.get("bbox")
            if not bbox or len(bbox) != 4:
                continue
            img_area = abs(bbox[2] - bbox[0]) * abs(bbox[3] - bbox[1])
            if img_area >= 0.25 * page_area:
                return True
    except Exception:
        try:
            if page.get_images():
                return True
        except Exception:
            pass
    return False


def extract_text_from_pdf_page(page, page_num: int) -> str:
    """Run configured OCR engines on a scanned PDF page and return extracted text."""
    engines = _selected_engines()
    if not engines:
        return ""

    # 1. Try PyMuPDF native OCR (no raster round-trip needed)
    if "pymupdf" in engines:
        text = _run_pymupdf_ocr(page, page_num)
        if text:
            return text

    # Render page once for pytesseract / Gemini Vision fallbacks
    pix_bytes: bytes | None = None
    if "tesseract" in engines or "gemini" in engines:
        try:
            pix = page.get_pixmap(dpi=settings.OCR_DPI)
            pix_bytes = pix.tobytes("png")
        except Exception as exc:
            logger.warning("Failed to render PDF page %d to image for OCR: %s", page_num, exc)
            return ""

    # 2. Try pytesseract
    if "tesseract" in engines and pix_bytes:
        try:
            from PIL import Image

            with Image.open(io.BytesIO(pix_bytes)) as img:
                text = _run_pytesseract_on_pil_image(img, f"Page {page_num}")
                if text:
                    return text
        except ImportError:
            logger.debug("Pillow not installed; skipping pytesseract for page %d", page_num)
        except Exception as exc:
            logger.warning("Could not decode rendered PDF page %d for pytesseract: %s", page_num, exc)

    # 3. Try Gemini Vision OCR fallback
    if "gemini" in engines and pix_bytes:
        text = _run_gemini_vision_ocr(pix_bytes, "image/png", f"Page {page_num}")
        if text:
            return text

    return ""


def extract_text_from_image_bytes(
    image_bytes: bytes,
    mime_type: str = "image/png",
    label: str = "Image",
) -> str:
    """Run configured OCR engines on raw image bytes and return extracted text."""
    engines = _selected_engines()
    if not engines:
        return ""

    # 1. Try pytesseract
    if "tesseract" in engines:
        try:
            from PIL import Image

            with Image.open(io.BytesIO(image_bytes)) as img:
                text = _run_pytesseract_on_pil_image(img, label)
                if text:
                    return text
        except ImportError:
            logger.debug("Pillow not installed; skipping pytesseract for %s", label)
        except Exception as exc:
            logger.warning("Could not open %s for pytesseract: %s", label, exc)

    # 2. Try Gemini Vision OCR fallback
    if "gemini" in engines:
        text = _run_gemini_vision_ocr(image_bytes, mime_type, label)
        if text:
            return text

    return ""


def extract_text_from_pil_image(image, label: str = "Image") -> str:
    """Run configured OCR engines on an already-opened PIL Image."""
    engines = _selected_engines()
    if not engines:
        return ""

    if "tesseract" in engines:
        text = _run_pytesseract_on_pil_image(image, label)
        if text:
            return text

    if "gemini" in engines:
        buf = io.BytesIO()
        try:
            save_img = image if image.mode in {"RGB", "L"} else image.convert("RGB")
            save_img.save(buf, format="PNG")
            text = _run_gemini_vision_ocr(buf.getvalue(), "image/png", label)
            if text:
                return text
        except Exception as exc:
            logger.warning("Failed to serialize %s for Gemini Vision OCR: %s", label, exc)

    return ""
