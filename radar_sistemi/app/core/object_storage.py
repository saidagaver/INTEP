"""
app/core/object_storage.py — Phase 1 audit finding (§17 "What is
MISSING"): `archive_worker.py` was ONLY a stub that logged intent, since
it had no real object storage (S3/MinIO) INTEGRATION — no DATA was
WRITTEN.

This module applies the "do the thing, don't SILENTLY fake the secret/
network" principle (see the SAME Adapter Pattern in this project's
`integrations/device_adapter.py`): `ObjectStorage` is a VENDOR-NEUTRAL
interface, and `LocalFilesystemObjectStorage` is a REAL, fully functional
(real disk I/O) implementation of it — usable as a WORKING REFERENCE
backend in testing/development.

**Production migration**: when a real cloud/S3-compatible object store
(MinIO/Ceph RGW/AWS S3/Azure Blob) is required, a NEW class implementing
the SAME `ObjectStorage` interface is written (e.g. `S3ObjectStorage`,
based on `boto3`), and `composition_root.py` will be the ONLY place that
needs to change — the calling code (`archive_worker.py`) does NOT CHANGE
DEPENDING ON the interface it USES. This is the precise integration point
where the requirement described in `docs/infrastructure.md` §5 (photos
live in a separate Object Storage, NOT in the DB; `Violation.photo_path`
holds only a REFERENCE) can be expressed in code.

NOTE (IMPORTANT, so as not to create a false sense of completeness): in
this prototype, raw photo BYTES do NOT exist ANYWHERE (there is no upload
stream, see the README "No image data needed") — `archive_worker.py` uses
this backend to archive evidence/metadata RECORDS, NOT RAW IMAGE FILES.
`LocalFilesystemObjectStorage` itself, however, is a FULLY WORKING
component that can genuinely write/read any byte array (`bytes`).
"""
from __future__ import annotations

import re
from abc import ABC, abstractmethod
from pathlib import Path


class ObjectStorageError(Exception):
    pass


class ObjectKeyError(ObjectStorageError):
    """Invalid/unsafe key (e.g. a path traversal attempt)."""


_UNSAFE_KEY_RE = re.compile(r"^[A-Za-z0-9._/\-]+$")


def _validate_key(key: str) -> None:
    if not key or key.startswith("/") or ".." in key or not _UNSAFE_KEY_RE.match(key):
        raise ObjectKeyError(f"Etibarsız object storage açarı: {key!r}")


class ObjectStorage(ABC):
    """Vendor-neutral interface — the SAME philosophy as the Adapter
    Pattern in `integrations/device_adapter.py`: calling code must NEVER
    depend on a specific backend (local disk/S3/MinIO)."""

    @abstractmethod
    def put(self, key: str, data: bytes) -> str:
        """Stores `data` under `key`, returns a REFERENCE to the storage
        LOCATION (a URI-like string)."""

    @abstractmethod
    def get(self, key: str) -> bytes:
        """Raises `FileNotFoundError` if not found."""

    @abstractmethod
    def exists(self, key: str) -> bool:
        ...

    @abstractmethod
    def delete(self, key: str) -> None:
        """Does nothing SILENTLY if it does not exist (idempotent)."""


class LocalFilesystemObjectStorage(ObjectStorage):
    """A REAL, fully functional local-disk implementation of
    `ObjectStorage`. Keys are turned into subfolders inside `base_dir`
    (e.g. `"archive/Violation/42.json"` ->
    `<base_dir>/archive/Violation/42.json`). Path traversal (`..`, an
    absolute path) is REJECTED by `_validate_key()`."""

    def __init__(self, base_dir: str):
        self.base_dir = Path(base_dir).resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _resolve(self, key: str) -> Path:
        _validate_key(key)
        path = (self.base_dir / key).resolve()
        if self.base_dir not in path.parents and path != self.base_dir:
            raise ObjectKeyError(f"Açar base_dir xaricinə çıxır: {key!r}")
        return path

    def put(self, key: str, data: bytes) -> str:
        path = self._resolve(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return f"file://{path}"

    def get(self, key: str) -> bytes:
        path = self._resolve(key)
        if not path.exists():
            raise FileNotFoundError(f"Object storage-da tapılmadı: {key!r}")
        return path.read_bytes()

    def exists(self, key: str) -> bool:
        return self._resolve(key).exists()

    def delete(self, key: str) -> None:
        path = self._resolve(key)
        path.unlink(missing_ok=True)
