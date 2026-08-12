"""
app/validators/file_security.py — File Security.

For radar photo/video files: MIME type allow-list check, size limit,
filename sanitization (path traversal/special character risk). NOTE: in
this prototype, raw file BYTES are not accepted (see README "No need for
photos") — these validators operate on the METADATA
(`photo_resolution`, `photo_file_size_bytes`, `photo_camera_model`, etc.)
arriving in `PassEventDTO`; once a real file-upload API is built, the
SAME functions can also be applied directly to the file stream.
"""
import re
from typing import Optional

from ..exceptions import ValidationException

ALLOWED_PHOTO_MIME_TYPES = {"image/jpeg", "image/png", "image/webp"}
ALLOWED_VIDEO_MIME_TYPES = {"video/mp4", "video/webm"}
MAX_PHOTO_SIZE_BYTES = 15 * 1024 * 1024   # 15 MB
MAX_VIDEO_SIZE_BYTES = 200 * 1024 * 1024  # 200 MB

_UNSAFE_FILENAME_RE = re.compile(r'[^A-Za-z0-9._-]')


def validate_mime_type(mime_type: str, allowed: set) -> None:
    if mime_type not in allowed:
        raise ValidationException(
            "mime_type", f"file type not allowed (allowed: {sorted(allowed)})", mime_type
        )


def validate_file_size(size_bytes: int, max_bytes: int) -> None:
    if size_bytes <= 0:
        raise ValidationException("file_size_bytes", "must not be zero or negative", size_bytes)
    if size_bytes > max_bytes:
        raise ValidationException(
            "file_size_bytes", f"exceeds the maximum allowed size ({max_bytes} bytes)", size_bytes
        )


def sanitize_filename(filename: str) -> str:
    """Strips path traversal (`../`) and special characters — ONLY
    letters/digits/`.`/`_`/`-` are kept. Raises `ValidationException` if
    nothing remains."""
    base = filename.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]  # discard the directory portion
    cleaned = _UNSAFE_FILENAME_RE.sub("_", base)
    if not cleaned or cleaned in (".", ".."):
        raise ValidationException("filename", "no valid name remained after sanitization", filename)
    return cleaned


def validate_photo_upload(mime_type: str, size_bytes: int, filename: Optional[str] = None) -> Optional[str]:
    """Performs ALL checks for a photo, returns the sanitized filename
    (if provided)."""
    validate_mime_type(mime_type, ALLOWED_PHOTO_MIME_TYPES)
    validate_file_size(size_bytes, MAX_PHOTO_SIZE_BYTES)
    return sanitize_filename(filename) if filename else None


def validate_video_upload(mime_type: str, size_bytes: int, filename: Optional[str] = None) -> Optional[str]:
    validate_mime_type(mime_type, ALLOWED_VIDEO_MIME_TYPES)
    validate_file_size(size_bytes, MAX_VIDEO_SIZE_BYTES)
    return sanitize_filename(filename) if filename else None
