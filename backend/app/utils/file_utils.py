import os
import uuid

from fastapi import HTTPException, UploadFile, status

from app.core.config import settings

PDF_EXTENSIONS = {".pdf"}
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}
ALLOWED_EXTENSIONS = PDF_EXTENSIONS | IMAGE_EXTENSIONS

EXTENSION_TO_MIME_TYPES: dict[str, set[str]] = {
    ".pdf": {"application/pdf"},
    ".jpg": {"image/jpeg", "image/jpg", "image/pjpeg"},
    ".jpeg": {"image/jpeg", "image/jpg", "image/pjpeg"},
    ".png": {"image/png", "image/x-png"},
    ".webp": {"image/webp"},
    ".bmp": {"image/bmp", "image/x-ms-bmp", "image/x-bmp"},
    ".tif": {"image/tiff", "image/x-tiff"},
    ".tiff": {"image/tiff", "image/x-tiff"},
}

CANONICAL_MIME_TYPES: dict[str, str] = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".bmp": "image/bmp",
    ".tif": "image/tiff",
    ".tiff": "image/tiff",
}

# Kept for backwards compatibility with any external imports.
ALLOWED_EXTENSION = ".pdf"
ALLOWED_MIME_TYPES = {"application/pdf"} | set().union(*EXTENSION_TO_MIME_TYPES.values())

SUPPORTED_FORMATS_LABEL = "PDF, JPG, JPEG, PNG, WEBP, BMP, TIFF"


def get_file_extension(filename: str | None) -> str:
    return os.path.splitext(filename or "")[1].lower()


def is_image_file(path_or_name: str | None) -> bool:
    return get_file_extension(path_or_name) in IMAGE_EXTENSIONS


def get_media_type(path_or_name: str | None) -> str:
    ext = get_file_extension(path_or_name)
    return CANONICAL_MIME_TYPES.get(ext, "application/octet-stream")


def safe_filename(original_name: str) -> str:
    """Never trust the original filename - generate a random server-side name with validated extension."""
    ext = get_file_extension(original_name)
    if ext not in ALLOWED_EXTENSIONS:
        ext = ".pdf"
    return f"{uuid.uuid4().hex}{ext}"


def validate_document_upload(file: UploadFile, content: bytes) -> str:
    """
    Validate an uploaded PDF or image file (extension, MIME type, non-empty, size limit).
    Returns the normalized lowercase file extension.
    """
    ext = get_file_extension(file.filename)
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file format. Supported formats: {SUPPORTED_FORMATS_LABEL}",
        )

    allowed_mimes = EXTENSION_TO_MIME_TYPES[ext]
    content_type = (file.content_type or "").split(";", 1)[0].strip().lower()
    if content_type not in allowed_mimes:
        expected = CANONICAL_MIME_TYPES[ext]
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid file type '{file.content_type}' for {ext}; expected {expected}",
        )

    if len(content) == 0:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty")

    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    if len(content) > max_bytes:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail=f"File exceeds maximum size of {settings.MAX_UPLOAD_SIZE_MB}MB",
        )

    return ext


def validate_pdf_upload(file: UploadFile, content: bytes) -> None:
    """Backwards-compatible alias for validate_document_upload."""
    validate_document_upload(file, content)


def save_upload(content: bytes, filename: str) -> str:
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
    path = os.path.join(settings.UPLOAD_DIR, filename)
    with open(path, "wb") as f:
        f.write(content)
    return path
