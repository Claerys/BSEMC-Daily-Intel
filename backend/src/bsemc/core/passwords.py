"""Admin password hashing and signed session tokens (stdlib only: scrypt and HMAC-SHA256).

The hash format avoids `$` so it survives docker compose env-file interpolation:
    scrypt:<n>:<r>:<p>:<salt b64url>:<hash b64url>
"""

import base64
import hashlib
import hmac
import secrets
import time

N, R, P = 2**14, 8, 1


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=N, r=R, p=P, dklen=32)
    return f"scrypt:{N}:{R}:{P}:{_b64(salt)}:{_b64(dk)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, n, r, p, salt, want = stored.split(":")
        if algo != "scrypt":
            return False
        dk = hashlib.scrypt(
            password.encode(), salt=_unb64(salt), n=int(n), r=int(r), p=int(p), dklen=len(_unb64(want))
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(dk, _unb64(want))


def sign_session(user: str, key: bytes, ttl_seconds: int, now: float | None = None) -> str:
    """`<user b64>.<expiry>.<mac>`; changing the key (or the password hash it includes) logs everyone out."""
    exp = int((now or time.time()) + ttl_seconds)
    body = f"{_b64(user.encode())}.{exp}"
    return f"{body}.{_b64(hmac.new(key, body.encode(), hashlib.sha256).digest())}"


def verify_session(token: str, key: bytes, now: float | None = None) -> str | None:
    try:
        u, exp, mac = token.split(".")
        body = f"{u}.{exp}"
        good = hmac.compare_digest(_unb64(mac), hmac.new(key, body.encode(), hashlib.sha256).digest())
        if not good or int(exp) < (now or time.time()):
            return None
        return _unb64(u).decode()
    except (ValueError, TypeError):
        return None
