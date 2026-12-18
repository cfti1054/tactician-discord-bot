"""나무 정원 개인 링크.

`/정원` 명령이 멤버마다 서명된 키를 만들어 링크에 넣고, 정원 API는 그 키로
"어느 서버의 누구인지"만 확인한다. 키를 가진 사람은 그 멤버 한 명의 활동 기록만
볼 수 있다. 비밀값(GARDEN_SECRET, 없으면 API_KEY)을 바꾸면 이전 링크는 모두 무효가 된다.

키 형식: "{guild_id}.{user_id}.{서명 22자}"  (서명 = HMAC-SHA256 앞 16바이트, base64url)
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
from typing import Optional, Tuple

_CONTEXT = b"tactician-garden-v1:"


def garden_secret() -> str:
    return (os.getenv("GARDEN_SECRET") or os.getenv("API_KEY") or "").strip()


def _sign(secret: str, guild_id: int, user_id: int) -> str:
    mac = hmac.new(secret.encode(), _CONTEXT + f"{guild_id}.{user_id}".encode(), hashlib.sha256)
    return base64.urlsafe_b64encode(mac.digest()[:16]).decode().rstrip("=")


def make_token(guild_id: int, user_id: int, secret: Optional[str] = None) -> Optional[str]:
    secret = garden_secret() if secret is None else secret
    if not secret:
        return None
    return f"{guild_id}.{user_id}.{_sign(secret, guild_id, user_id)}"


def read_token(token: str, secret: Optional[str] = None) -> Optional[Tuple[int, int]]:
    """올바른 키면 (guild_id, user_id), 아니면 None."""
    secret = garden_secret() if secret is None else secret
    if not secret or not token:
        return None
    parts = token.strip().split(".")
    if len(parts) != 3 or not parts[0].isdigit() or not parts[1].isdigit():
        return None
    guild_id, user_id = int(parts[0]), int(parts[1])
    if not hmac.compare_digest(parts[2], _sign(secret, guild_id, user_id)):
        return None
    return guild_id, user_id


def garden_base_url() -> Optional[str]:
    """정원 페이지 주소. GARDEN_URL 우선, 없으면 Railway 공개 도메인 + /garden/."""
    explicit = os.getenv("GARDEN_URL", "").strip()
    if explicit:
        return explicit
    domain = os.getenv("RAILWAY_PUBLIC_DOMAIN", "").strip()
    if domain:
        return f"https://{domain}/garden/"
    return None


def garden_link(guild_id: int, user_id: int) -> Optional[str]:
    """개인 정원 링크. 키는 주소의 # 뒤에 두어 서버 접속 기록에 남지 않게 한다."""
    base, token = garden_base_url(), make_token(guild_id, user_id)
    if not base or not token:
        return None
    return f"{base.split('#')[0]}#me={token}"
