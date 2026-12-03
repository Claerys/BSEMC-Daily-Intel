"""Near-duplicate detection: MinHash over character 4-grams of normalized headlines/text.

Syndicated copies ("TSMC sales jump 40% - Reuters" republished by ten outlets) differ only in
punctuation or a word; their estimated Jaccard is >= 0.8. 64 permutations, stored as 256 bytes.
"""

import hashlib
import re
import struct

N_PERM = 64
_MASK = (1 << 32) - 1
_SEEDS = [int(hashlib.sha256(f"bsemc-{i}".encode()).hexdigest()[:8], 16) for i in range(N_PERM)]


def normalize_title(title: str) -> str:
    t = title.lower()
    t = re.sub(r"\s+[-|–]\s+[^-|–]{2,40}$", "", t)  # trailing " - Publisher"
    t = re.sub(r"[^\w\s%$.]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def shingles(text: str, k: int = 4) -> set[str]:
    t = normalize_title(text)
    return {t[i : i + k] for i in range(max(1, len(t) - k + 1))}


def minhash(text: str) -> bytes:
    sh = shingles(text)
    hashes = [int.from_bytes(hashlib.blake2b(s.encode(), digest_size=4).digest(), "big") for s in sh]
    sig = [min(((h ^ seed) * 0x9E3779B1) & _MASK for h in hashes) for seed in _SEEDS]
    return struct.pack(f">{N_PERM}I", *sig)


def similarity(a: bytes, b: bytes) -> float:
    sa = struct.unpack(f">{N_PERM}I", a)
    sb = struct.unpack(f">{N_PERM}I", b)
    return float(sum(x == y for x, y in zip(sa, sb, strict=True)) / N_PERM)
