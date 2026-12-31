"""Private local storage for sensitive prescriptions and POD assets."""

from dataclasses import dataclass
import hashlib
from io import BytesIO
from pathlib import Path
import uuid

from PIL import Image, ImageOps
import pymupdf

from app.core.config import get_settings
from app.core.exceptions import MediBridgeError, NotFoundError

MAX_PRESCRIPTION_BYTES = 10 * 1024 * 1024  # 10 MB
ALLOWED_RX_MIME_TYPES: dict[str, str] = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "application/pdf": ".pdf",
}
ALLOWED_MEDICINE_IMAGE_MIME_TYPES: dict[str, str] = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}
_EXT_TO_MIME = {".jpg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}
MAX_MEDICINE_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB


@dataclass(frozen=True, slots=True)
class StoredFileResult:
    storage_key: str
    mime_type: str
    size_bytes: int
    sha256_hash: str


def _detect_magic_mime(data: bytes) -> str | None:
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    return None


class PrivateFileStorage:
    """Stores sensitive files outside public static directories."""

    def __init__(self, base_dir: str | None = None) -> None:
        root = Path(base_dir or get_settings().private_storage_dir).resolve()
        self.base_dir = root
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def save_prescription_bytes(
        self,
        *,
        data: bytes,
        declared_mime: str | None,
    ) -> StoredFileResult:
        if not data:
            raise MediBridgeError("Uploaded prescription file is empty.")
        if len(data) > MAX_PRESCRIPTION_BYTES:
            raise MediBridgeError(
                "Prescription file exceeds maximum allowed size of 10 MB.",
                status_code=413,
                error_code="FILE_TOO_LARGE",
            )

        detected_mime = _detect_magic_mime(data)
        norm_declared = (declared_mime or "").lower().split(";")[0].strip()
        if norm_declared == "image/jpg":
            norm_declared = "image/jpeg"

        if detected_mime is None or detected_mime not in ALLOWED_RX_MIME_TYPES:
            raise MediBridgeError(
                "Unsupported file format. Upload a JPEG, PNG, WEBP image or PDF document.",
                status_code=415,
                error_code="UNSUPPORTED_MEDIA_TYPE",
            )
        if norm_declared and norm_declared in ALLOWED_RX_MIME_TYPES and norm_declared != detected_mime:
            # Trust actual magic bytes if client mislabeled e.g. png vs jpeg, reject unrelated spoofed types
            pass
        elif norm_declared and norm_declared not in ALLOWED_RX_MIME_TYPES:
            raise MediBridgeError(
                "Unsupported Content-Type. Allowed: JPEG, PNG, WEBP, PDF.",
                status_code=415,
                error_code="UNSUPPORTED_MEDIA_TYPE",
            )

        ext = ALLOWED_RX_MIME_TYPES[detected_mime]
        rel_key = f"prescriptions/{uuid.uuid4()}{ext}"
        dest = (self.base_dir / rel_key).resolve()
        if not str(dest).startswith(str(self.base_dir)):
            raise MediBridgeError("Invalid storage destination.")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)

        digest = hashlib.sha256(data).hexdigest()
        return StoredFileResult(
            storage_key=rel_key,
            mime_type=detected_mime,
            size_bytes=len(data),
            sha256_hash=digest,
        )

    def save_pod_signature_bytes(
        self, *, delivery_id: uuid.UUID, data: bytes
    ) -> str:
        """Persist optional proof-of-delivery signature privately."""
        if not data:
            raise MediBridgeError("Uploaded POD signature payload is empty.")
        if len(data) > 512 * 1024:
            raise MediBridgeError("POD signature exceeds 512 KB limit.", status_code=413)
        rel_key = f"pod_signatures/{delivery_id}/{uuid.uuid4()}.sig"
        dest = (self.base_dir / rel_key).resolve()
        if not str(dest).startswith(str(self.base_dir)):
            raise MediBridgeError("Invalid storage destination.")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        return rel_key

    def save_medicine_image_bytes(self, *, data: bytes) -> str:
        """Persist validated medicine product photo and return safe filename."""
        if not data:
            raise MediBridgeError("Uploaded image file is empty.")
        if len(data) > MAX_MEDICINE_IMAGE_BYTES:
            raise MediBridgeError(
                "Medicine photo exceeds maximum allowed size of 5 MB.",
                status_code=413,
            )
        detected_mime = _detect_magic_mime(data)
        if detected_mime not in ALLOWED_MEDICINE_IMAGE_MIME_TYPES:
            raise MediBridgeError(
                "Unsupported photo format. Allowed: JPEG, PNG, or WebP.",
                status_code=415,
            )
        ext = ALLOWED_MEDICINE_IMAGE_MIME_TYPES[detected_mime]
        filename = f"{uuid.uuid4()}{ext}"
        dest = (self.base_dir / "medicine_images" / filename).resolve()
        if not str(dest).startswith(str(self.base_dir)):
            raise MediBridgeError("Invalid storage destination.")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        return filename

    def read_medicine_image(self, filename: str) -> tuple[bytes, str]:
        """Read validated medicine image bytes safely without traversal."""
        safe_name = Path(filename).name
        if safe_name != filename or not safe_name:
            raise NotFoundError("Medicine image not found.")
        ext = Path(safe_name).suffix.lower()
        mime = _EXT_TO_MIME.get(ext)
        if not mime:
            raise NotFoundError("Medicine image not found.")
        target = (self.base_dir / "medicine_images" / safe_name).resolve()
        if not str(target).startswith(str(self.base_dir)) or not target.is_file():
            raise NotFoundError("Medicine image not found.")
        return target.read_bytes(), mime

    def read_bytes(self, storage_key: str) -> bytes:
        path = self.resolve_path(storage_key)
        return path.read_bytes()

    def resolve_path(self, storage_key: str) -> Path:
        target = (self.base_dir / storage_key).resolve()
        if not str(target).startswith(str(self.base_dir)) or not target.is_file():
            raise NotFoundError("Stored prescription file not found.")
        return target

    def delete_key(self, storage_key: str | None) -> None:
        if not storage_key:
            return
        target = (self.base_dir / storage_key).resolve()
        if str(target).startswith(str(self.base_dir)) and target.is_file():
            target.unlink(missing_ok=True)

    def render_prescription_preview_png(
        self,
        storage_key: str,
        mime_type: str,
        *,
        page: int = 1,
        max_width: int = 1280,
    ) -> tuple[bytes, int]:
        """Return resized PNG preview bytes and total page count (for mobile OOM safety)."""
        raw = self.read_bytes(storage_key)
        if mime_type == "application/pdf":
            with pymupdf.open(stream=raw, filetype="pdf") as doc:
                total_pages = max(1, len(doc))
                page_idx = max(0, min(page - 1, total_pages - 1))
                pix = doc[page_idx].get_pixmap(dpi=160)
                img = Image.open(BytesIO(pix.tobytes("png")))
        else:
            total_pages = 1
            img = Image.open(BytesIO(raw))
            img = ImageOps.exif_transpose(img)

        if img.mode not in ("RGB", "RGBA"):
            img = img.convert("RGB")
        if img.width > max_width:
            ratio = max_width / float(img.width)
            new_h = max(1, int(round(img.height * ratio)))
            img = img.resize((max_width, new_h), Image.Resampling.LANCZOS)

        buf = BytesIO()
        img.save(buf, format="PNG", optimize=True)
        return buf.getvalue(), total_pages
