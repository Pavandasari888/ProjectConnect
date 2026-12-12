from abc import ABC, abstractmethod
from dataclasses import dataclass
import hashlib
from pathlib import Path
import re
from typing import BinaryIO, Set
import uuid

from fastapi import HTTPException, UploadFile, status

from app.core.config import settings


BLOCKED_EXTENSIONS: Set[str] = {
    ".exe", ".bat", ".cmd", ".ps1", ".vbs", ".js", ".msi", ".dll", ".sh", ".php", ".scr", ".com",
}


@dataclass
class StoredFileResult:
    storage_key: str
    original_filename: str
    file_size: int
    mime_type: str
    checksum_sha256: str


class StorageBackend(ABC):
    """Abstract storage interface allowing seamless swap to S3/object storage."""

    @abstractmethod
    def save_upload(self, upload_file: UploadFile, subdir: str) -> StoredFileResult:
        raise NotImplementedError

    @abstractmethod
    def save_bytes(self, content: bytes, filename: str, mime_type: str, subdir: str) -> StoredFileResult:
        raise NotImplementedError

    @abstractmethod
    def open_file(self, storage_key: str) -> BinaryIO:
        raise NotImplementedError

    @abstractmethod
    def resolve_path(self, storage_key: str) -> Path:
        raise NotImplementedError

    @abstractmethod
    def exists(self, storage_key: str) -> bool:
        raise NotImplementedError


def sanitize_filename(filename: str) -> str:
    base = Path(filename or "unnamed.bin").name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    return cleaned[:160] or "file.bin"


def validate_upload_extension(filename: str) -> str:
    ext = Path(filename).suffix.lower()
    if ext in BLOCKED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File extension '{ext}' is blocked for security reasons.",
        )
    return ext


class LocalFileStorage(StorageBackend):
    """Protected local filesystem storage (never exposed as static public URLs)."""

    def __init__(self, root_dir: Path):
        self.root_dir = root_dir.resolve()
        self.root_dir.mkdir(parents=True, exist_ok=True)

    def _safe_subdir(self, subdir: str) -> Path:
        clean = re.sub(r"[^A-Za-z0-9/_-]", "_", subdir).strip("/")
        target = (self.root_dir / clean).resolve()
        if not str(target).startswith(str(self.root_dir)):
            raise HTTPException(status_code=400, detail="Invalid storage path.")
        target.mkdir(parents=True, exist_ok=True)
        return target

    def save_upload(self, upload_file: UploadFile, subdir: str) -> StoredFileResult:
        original_name = sanitize_filename(upload_file.filename or "document.bin")
        validate_upload_extension(original_name)
        max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024

        upload_file.file.seek(0)
        data = upload_file.file.read(max_bytes + 1)
        if len(data) == 0:
            raise HTTPException(status_code=400, detail="Uploaded file is empty.")
        if len(data) > max_bytes:
            raise HTTPException(
                status_code=413,
                detail=f"File exceeds maximum allowed size of {settings.MAX_UPLOAD_MB} MB.",
            )

        mime_type = upload_file.content_type or "application/octet-stream"
        return self.save_bytes(data, original_name, mime_type, subdir)

    def save_bytes(self, content: bytes, filename: str, mime_type: str, subdir: str) -> StoredFileResult:
        original_name = sanitize_filename(filename)
        validate_upload_extension(original_name)
        target_dir = self._safe_subdir(subdir)
        unique_name = f"{uuid.uuid4().hex}_{original_name}"
        full_path = (target_dir / unique_name).resolve()
        if not str(full_path).startswith(str(self.root_dir)):
            raise HTTPException(status_code=400, detail="Invalid file destination.")

        full_path.write_bytes(content)
        checksum = hashlib.sha256(content).hexdigest()
        storage_key = full_path.relative_to(self.root_dir).as_posix()
        return StoredFileResult(
            storage_key=storage_key,
            original_filename=original_name,
            file_size=len(content),
            mime_type=mime_type or "application/octet-stream",
            checksum_sha256=checksum,
        )

    def resolve_path(self, storage_key: str) -> Path:
        resolved = (self.root_dir / storage_key).resolve()
        if not str(resolved).startswith(str(self.root_dir)):
            raise HTTPException(status_code=403, detail="Unauthorized file path access.")
        return resolved

    def exists(self, storage_key: str) -> bool:
        return self.resolve_path(storage_key).is_file()

    def open_file(self, storage_key: str) -> BinaryIO:
        path = self.resolve_path(storage_key)
        if not path.is_file():
            raise HTTPException(status_code=404, detail="Stored file not found.")
        return open(path, "rb")


storage_service: StorageBackend = LocalFileStorage(settings.storage_path)
