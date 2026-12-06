"""Storage service abstracting local file uploads and Amazon S3 presigned URLs."""

import base64
import binascii
import re
import uuid
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from backend.config import settings
from backend.services.logger import log_event

ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg"}
ALLOWED_CONTENT_TYPES = {
    "image/png",
    "image/jpeg",
    "image/jpg",
    "image/webp",
    "image/gif",
    "image/svg+xml",
}
MAX_POSTER_BYTES = 5 * 1024 * 1024  # 5 MB hard limit
SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
S3_BUCKET_RE = re.compile(r"^(?!\d+\.\d+\.\d+\.\d+$)[a-z0-9][a-z0-9-]{1,61}[a-z0-9]$")


def validate_s3_bucket_name(bucket_name: str) -> Tuple[bool, str]:
    name = (bucket_name or "").strip()
    if not name:
        return False, "S3 bucket name cannot be empty."
    if ".." in name or "--" in name and name.startswith("xn--"):
        return False, f"Invalid S3 bucket name '{name}'."
    if not S3_BUCKET_RE.match(name):
        return (
            False,
            f"Invalid S3 bucket name '{name}': must be 3-63 lowercase alphanumeric characters or hyphens.",
        )
    return True, ""


def _validate_upload_request(
    filename: str, content_type: str, file_size: Optional[int] = None
) -> Tuple[str, str]:
    ext = Path(filename or "poster.png").suffix.lower() or ".png"
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError("Unsupported file type. Allowed: png, jpg, jpeg, webp, gif, svg.")
    ct = (content_type or "image/png").split(";")[0].strip().lower()
    if ct not in ALLOWED_CONTENT_TYPES:
        raise ValueError(
            "Unsupported content type. Allowed: image/png, image/jpeg, image/webp, image/gif, image/svg+xml."
        )
    if file_size is not None:
        if int(file_size) <= 0:
            raise ValueError("Uploaded file cannot be empty.")
        if int(file_size) > MAX_POSTER_BYTES:
            raise ValueError("Poster file exceeds 5 MB limit.")
    return ext, ct


def _decode_and_validate_base64(data_url_or_b64: str) -> Tuple[bytes, Optional[str]]:
    payload = (data_url_or_b64 or "").strip()
    inferred_ct: Optional[str] = None
    if "," in payload and payload.startswith("data:"):
        header, payload = payload.split(",", 1)
        if ";" in header:
            inferred_ct = header[5:].split(";", 1)[0].strip().lower()
    # Quick pre-check before decoding huge payloads
    if len(payload) > int(MAX_POSTER_BYTES * 1.4) + 1024:
        raise ValueError("Poster file exceeds 5 MB limit.")
    try:
        raw_bytes = base64.b64decode(payload, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("Invalid base64 image data.") from exc
    if not raw_bytes:
        raise ValueError("Poster image is empty.")
    if len(raw_bytes) > MAX_POSTER_BYTES:
        raise ValueError("Poster file exceeds 5 MB limit.")
    return raw_bytes, inferred_ct


class LocalStorageService:
    """Stores event posters in LOCAL_UPLOADS_DIR and mimics S3 presigned URLs."""

    def __init__(self, uploads_dir: Path) -> None:
        self.uploads_dir = uploads_dir
        self.uploads_dir.mkdir(parents=True, exist_ok=True)

    def create_presigned_upload(
        self,
        filename: str,
        content_type: str = "image/png",
        folder: str = "posters",
        file_size: Optional[int] = None,
    ) -> Dict[str, Any]:
        ext, ct = _validate_upload_request(filename, content_type, file_size)
        clean_stem = SAFE_NAME_RE.sub("-", Path(filename).stem)[:40] or "poster"
        key = f"{folder}/{uuid.uuid4().hex[:10]}-{clean_stem}{ext}"
        return {
            "mode": "LOCAL",
            "key": key,
            "upload_url": f"/api/events/poster/upload-local?key={key}",
            "public_url": f"/uploads/{key}",
            "content_type": ct,
            "max_size_bytes": MAX_POSTER_BYTES,
        }

    def save_local_file(self, key: str, raw_bytes: bytes) -> str:
        if len(raw_bytes) > MAX_POSTER_BYTES:
            raise ValueError("Poster file exceeds 5 MB limit.")
        normalized = Path(key)
        if normalized.is_absolute() or ".." in normalized.parts:
            raise ValueError("Invalid storage key.")
        target = (self.uploads_dir / normalized).resolve()
        if not str(target).startswith(str(self.uploads_dir.resolve())):
            raise ValueError("Invalid upload path.")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw_bytes)
        log_event("INFO", "storage", "UPLOAD_LOCAL", f"Saved poster locally at {key}")
        return f"/uploads/{key}"

    def save_base64_poster(
        self, filename: str, data_url_or_b64: str, content_type: Optional[str] = None
    ) -> Dict[str, Any]:
        raw_bytes, inferred_ct = _decode_and_validate_base64(data_url_or_b64)
        ct = content_type or inferred_ct or "image/png"
        meta = self.create_presigned_upload(
            filename, content_type=ct, file_size=len(raw_bytes)
        )
        url = self.save_local_file(meta["key"], raw_bytes)
        return {"key": meta["key"], "poster_url": url}

    def get_presigned_download_url(self, key_or_url: str) -> str:
        if key_or_url.startswith("/uploads/") or key_or_url.startswith("http"):
            return key_or_url
        return f"/uploads/{key_or_url}"


class AwsS3StorageService:
    """Amazon S3 private bucket storage using presigned URLs via Boto3."""

    def __init__(self) -> None:
        import boto3

        self.s3 = boto3.client("s3", region_name=settings.AWS_REGION)
        self.bucket = settings.S3_BUCKET_NAME

    def create_presigned_upload(
        self,
        filename: str,
        content_type: str = "image/png",
        folder: str = "posters",
        file_size: Optional[int] = None,
    ) -> Dict[str, Any]:
        ext, ct = _validate_upload_request(filename, content_type, file_size)
        clean_stem = SAFE_NAME_RE.sub("-", Path(filename).stem)[:40] or "poster"
        key = f"{folder}/{uuid.uuid4().hex[:10]}-{clean_stem}{ext}"
        upload_url = self.s3.generate_presigned_url(
            "put_object",
            Params={"Bucket": self.bucket, "Key": key, "ContentType": ct},
            ExpiresIn=300,
        )
        download_url = self.get_presigned_download_url(key)
        return {
            "mode": "AWS",
            "key": key,
            "upload_url": upload_url,
            "public_url": download_url,
            "content_type": ct,
            "max_size_bytes": MAX_POSTER_BYTES,
        }

    def save_base64_poster(
        self, filename: str, data_url_or_b64: str, content_type: Optional[str] = None
    ) -> Dict[str, Any]:
        raw_bytes, inferred_ct = _decode_and_validate_base64(data_url_or_b64)
        ct = content_type or inferred_ct or "image/png"
        meta = self.create_presigned_upload(
            filename, content_type=ct, file_size=len(raw_bytes)
        )
        self.s3.put_object(
            Bucket=self.bucket,
            Key=meta["key"],
            Body=raw_bytes,
            ContentType=meta["content_type"],
        )
        log_event("INFO", "storage", "UPLOAD_S3", f"Uploaded poster to s3://{self.bucket}/{meta['key']}")
        return {"key": meta["key"], "poster_url": self.get_presigned_download_url(meta["key"])}

    def get_presigned_download_url(self, key_or_url: str) -> str:
        if not key_or_url:
            return ""
        if key_or_url.startswith("http"):
            return key_or_url
        return self.s3.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": key_or_url},
            ExpiresIn=3600,
        )


class StorageService:
    def __init__(self) -> None:
        self._impl: Any = None

    @property
    def impl(self):
        if settings.is_aws:
            if not isinstance(self._impl, AwsS3StorageService):
                self._impl = AwsS3StorageService()
        else:
            if not isinstance(self._impl, LocalStorageService):
                self._impl = LocalStorageService(settings.UPLOADS_DIR)
        return self._impl

    def __getattr__(self, name: str):
        return getattr(self.impl, name)


storage_service = StorageService()
