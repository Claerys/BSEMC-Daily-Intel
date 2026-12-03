"""Text embeddings. Default: bge-m3 on local Ollama (multilingual, free). Tests and machines
without Ollama use HashEmbedder, a deterministic bag-of-words projection (weaker, but stable)."""

import hashlib
import math
import re
from typing import Protocol

import httpx

from ..core.config import get_settings
from ..core.errors import RetryableError
from ..core.logging import get_logger

log = get_logger(__name__)
DIM = 1024


class Embedder(Protocol):
    model: str

    def embed(self, texts: list[str]) -> list[list[float]]: ...


class OllamaEmbedder:
    def __init__(self, base_url: str, model: str = "bge-m3") -> None:
        self.base, self.model = base_url.rstrip("/").removesuffix("/v1"), model
        self._h = httpx.Client(timeout=120)

    def embed(self, texts: list[str]) -> list[list[float]]:
        try:
            r = self._h.post(f"{self.base}/api/embed", json={"model": self.model, "input": texts})
            r.raise_for_status()
        except httpx.HTTPError as e:
            raise RetryableError(f"embedding failed: {e}") from e
        return [list(map(float, v)) for v in r.json()["embeddings"]]


class HashEmbedder:
    model = "hash-bow-v1"

    def embed(self, texts: list[str]) -> list[list[float]]:
        out = []
        for t in texts:
            v = [0.0] * DIM
            for tok in re.findall(r"\w+", t.lower()):
                h = int(hashlib.md5(tok.encode(), usedforsecurity=False).hexdigest(), 16)
                v[h % DIM] += 1.0 if (h >> 20) & 1 else -1.0
            n = math.sqrt(sum(x * x for x in v)) or 1.0
            out.append([x / n for x in v])
        return out


def default_embedder() -> Embedder:
    s = get_settings()
    if s.embed_provider == "ollama":
        try:
            httpx.get(s.llm_base_url.rstrip("/").removesuffix("/v1") + "/", timeout=2)
            return OllamaEmbedder(s.llm_base_url, s.embed_model)
        except httpx.HTTPError:
            log.warning("embed.ollama_unreachable_using_hash")
    return HashEmbedder()


def cosine(a: list[float], b: list[float]) -> float:
    num = sum(x * y for x, y in zip(a, b, strict=True))
    da = math.sqrt(sum(x * x for x in a))
    db = math.sqrt(sum(y * y for y in b))
    return num / (da * db) if da and db else 0.0
