"""Content-addressed blob store for raw fetched bytes (local directory; S3-compatible later)."""

import hashlib
from pathlib import Path

from ..core.config import get_settings


class BlobStore:
    def __init__(self, root: Path | None = None) -> None:
        self.root = root or get_settings().blob_dir

    def put(self, data: bytes) -> str:
        key = hashlib.sha256(data).hexdigest()
        path = self.root / key[:2] / key
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_bytes(data)
            tmp.replace(path)  # atomic: a crash never leaves a half-written blob under its key
        return key

    def get(self, key: str) -> bytes:
        return (self.root / key[:2] / key).read_bytes()
