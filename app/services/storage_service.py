"""File storage abstraction.

Production uses private S3 objects; development and tests use a local
directory. Keys are relative paths such as ``cases/<uuid>/<uuid>.pdf``.
"""

from __future__ import annotations

import asyncio
from functools import lru_cache
from pathlib import Path
from typing import Protocol

from app.config import settings
from app.integrations.aws_s3 import S3StorageBackend
from app.utils.errors import NotFoundError, UnprocessableError
from app.utils.logger import get_logger
from app.utils.validators import ensure_within_dir

logger = get_logger(__name__)


class StorageBackendProtocol(Protocol):
    def save(self, key: str, data: bytes, content_type: str) -> str: ...
    def load(self, key: str) -> bytes: ...
    def delete(self, key: str) -> None: ...
    def presigned_url(self, key: str, expires_in: int = 300) -> str | None: ...


class LocalStorageBackend:
    def __init__(self, base_dir: str) -> None:
        self.base_dir = Path(base_dir).expanduser().resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _path_for(self, key: str) -> Path:
        if not key or key.startswith("/") or "\\" in key or ".." in key.split("/"):
            raise UnprocessableError("Invalid storage key")
        return ensure_within_dir(self.base_dir, self.base_dir / key)

    def save(self, key: str, data: bytes, content_type: str) -> str:
        path = self._path_for(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return f"local://{key}"

    def load(self, key: str) -> bytes:
        path = self._path_for(key)
        if not path.is_file():
            raise NotFoundError("Stored file not found")
        return path.read_bytes()

    def delete(self, key: str) -> None:
        path = self._path_for(key)
        path.unlink(missing_ok=True)

    def presigned_url(self, key: str, expires_in: int = 300) -> str | None:
        # Local files are never exposed directly; live mail requires S3.
        return None


class StorageService:
    def __init__(self, backend: StorageBackendProtocol) -> None:
        self.backend = backend

    async def save(self, key: str, data: bytes, content_type: str) -> str:
        return await asyncio.to_thread(self.backend.save, key, data, content_type)

    async def load(self, key: str) -> bytes:
        return await asyncio.to_thread(self.backend.load, key)

    async def delete(self, key: str) -> None:
        await asyncio.to_thread(self.backend.delete, key)

    async def presigned_url(self, key: str, expires_in: int = 300) -> str | None:
        method = getattr(self.backend, "presigned_url", None)
        if method is None:
            return None
        return await asyncio.to_thread(method, key, expires_in)


@lru_cache
def get_storage() -> StorageService:
    if settings.storage_backend == "s3":
        return StorageService(S3StorageBackend())
    return StorageService(LocalStorageBackend(settings.local_storage_dir))
