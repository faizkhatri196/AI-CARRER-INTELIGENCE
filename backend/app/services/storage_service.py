import hashlib
import os
import re
from typing import Optional
from app.core.config import settings


ALLOWED_RESUME_EXTENSIONS = {".pdf", ".docx", ".txt"}
ALLOWED_CONTENT_TYPES = {
    ".pdf": {"application/pdf", "application/octet-stream"},
    ".docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/octet-stream",
    },
    ".txt": {"text/plain", "application/octet-stream"},
}


def sanitize_filename(filename: str) -> str:
    base = os.path.basename(filename or "resume.txt")
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    return cleaned[:120] or "resume.txt"


class PrivateObjectStorage:
    """
    Private document storage abstraction.
    Uses S3-compatible storage when OBJECT_STORAGE_* env vars are configured (with boto3),
    and falls back to a private local directory in non-production development/testing.
    """

    def __init__(self) -> None:
        self.bucket = settings.OBJECT_STORAGE_BUCKET
        self.endpoint = settings.OBJECT_STORAGE_ENDPOINT
        self.access_key = settings.OBJECT_STORAGE_ACCESS_KEY
        self.secret_key = settings.OBJECT_STORAGE_SECRET_KEY
        self.local_root = os.path.abspath(settings.LOCAL_STORAGE_DIR)
        os.makedirs(self.local_root, exist_ok=True)

    @property
    def is_s3_configured(self) -> bool:
        return bool(self.bucket and self.endpoint and self.access_key and self.secret_key)

    def _s3_client(self):
        import boto3  # optional dependency for S3-compatible storage
        return boto3.client(
            "s3",
            endpoint_url=self.endpoint,
            aws_access_key_id=self.access_key,
            aws_secret_access_key=self.secret_key,
        )

    def _safe_local_path(self, object_key: str) -> str:
        normalized = object_key.lstrip("/\\")
        target = os.path.abspath(os.path.join(self.local_root, normalized))
        if not target.startswith(self.local_root + os.sep) and target != self.local_root:
            raise ValueError("Invalid object key path.")
        return target

    def put_object(self, object_key: str, data: bytes, content_type: Optional[str] = None) -> dict:
        checksum = hashlib.sha256(data).hexdigest()
        if self.is_s3_configured:
            client = self._s3_client()
            extra = {"ContentType": content_type} if content_type else {}
            client.put_object(Bucket=self.bucket, Key=object_key, Body=data, **extra)
            backend = "s3"
        else:
            target = self._safe_local_path(object_key)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, "wb") as f:
                f.write(data)
            backend = "local_private"

        return {
            "object_key": object_key,
            "storage_backend": backend,
            "size_bytes": len(data),
            "sha256": checksum,
        }

    def get_object(self, object_key: str) -> Optional[bytes]:
        if self.is_s3_configured:
            try:
                client = self._s3_client()
                resp = client.get_object(Bucket=self.bucket, Key=object_key)
                return resp["Body"].read()
            except Exception:
                return None

        target = self._safe_local_path(object_key)
        if not os.path.exists(target):
            return None
        with open(target, "rb") as f:
            return f.read()

    def delete_object(self, object_key: str) -> bool:
        if self.is_s3_configured:
            try:
                client = self._s3_client()
                client.delete_object(Bucket=self.bucket, Key=object_key)
                return True
            except Exception:
                return False

        target = self._safe_local_path(object_key)
        if os.path.exists(target):
            os.remove(target)
            return True
        return False


object_storage = PrivateObjectStorage()
