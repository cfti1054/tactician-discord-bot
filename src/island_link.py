"""서버와 멤버에 묶인 24시간 한정 아일랜드 링크."""

import base64
import hashlib
import hmac
import os
import time

_CONTEXT = b"tactician-island-v1:"
LIFETIME = 24 * 60 * 60


def island_secret() -> str:
    return (os.getenv("ISLAND_SECRET", "").strip() or os.getenv("API_KEY", "").strip())


def _sign(secret: str, payload: str) -> str:
    mac = hmac.new(secret.encode(), _CONTEXT + payload.encode(), hashlib.sha256)
    return base64.urlsafe_b64encode(mac.digest()[:16]).decode().rstrip("=")


def make_token(guild_id: int, user_id: int) -> str | None:
    secret = island_secret()
    if not secret:
        return None
    payload = f"{guild_id}.{user_id}.{int(time.time()) + LIFETIME}"
    return f"{payload}.{_sign(secret, payload)}"


def read_token(token: str) -> tuple[int, int] | None:
    secret = island_secret()
    if not secret or len(token) > 100 or not token.isascii():
        return None
    payload, _, signature = token.rpartition(".")
    if not hmac.compare_digest(signature, _sign(secret, payload)):
        return None
    parts = payload.split(".")
    if len(parts) != 3 or not all(part.isdigit() for part in parts):
        return None
    guild_id, user_id, expires = map(int, parts)
    if expires <= time.time():
        return None
    return guild_id, user_id


def island_link(guild_id: int, user_id: int) -> str | None:
    base = os.getenv("ISLAND_URL", "").strip().split("#")[0]
    token = make_token(guild_id, user_id)
    return f"{base}#me={token}" if base and token else None
