"""Signed, expiring camera URLs.

TVs cannot log in, so VA's relay URLs carry no session. That is tolerable for a
movie and not for a camera feed, so camera relay URLs carry `exp` and `sig`
(HMAC-SHA256 over source, stream name and expiry). The secret is generated once
and kept in the KV table. Anyone who is handed a URL can use it until it
expires; they cannot make URLs for other cameras.
"""
import hashlib
import hmac
import secrets
import time

from sqlmodel import Session

from .db import KV, engine

TTL = 12 * 3600
_KEY = "camera:secret"


def _secret() -> bytes:
    with Session(engine) as db:
        row = db.get(KV, _KEY)
        if not row or not row.value:
            row = KV(key=_KEY, value=secrets.token_hex(32))
            db.merge(row)
            db.commit()
        return row.value.encode()


def _mac(src_id: int, name: str, exp: int) -> str:
    msg = f"{int(src_id)}\n{name}\n{int(exp)}".encode()
    return hmac.new(_secret(), msg, hashlib.sha256).hexdigest()


def sign(src_id: int, name: str, ttl: int = TTL, now: float | None = None) -> tuple[int, str]:
    exp = int((time.time() if now is None else now) + ttl)
    return exp, _mac(src_id, name, exp)


def verify(src_id: int, name: str, exp: int, sig: str, now: float | None = None) -> bool:
    if (time.time() if now is None else now) > int(exp):
        return False
    return hmac.compare_digest(_mac(src_id, name, exp), sig or "")
