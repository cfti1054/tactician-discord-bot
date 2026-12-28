"""사이트 계정 발급 설정 (환경 변수)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Optional, Tuple
from urllib.parse import urlsplit


@dataclass(frozen=True)
class SiteAccountConfig:
    guild_id: int
    role_id: int
    site_url: str
    db_dsn: str = field(repr=False)  # DB 비밀번호가 들어 있어 출력하지 않는다


def _env(name: str) -> str:
    return os.getenv(name, "").strip()


def load_config(default_guild_id: Optional[str] = None) -> Tuple[Optional[SiteAccountConfig], str]:
    """(설정, "") 또는 (None, 켜지 않은 이유)."""
    ids = {
        "SITE_ACCOUNT_GUILD_ID": _env("SITE_ACCOUNT_GUILD_ID") or (default_guild_id or "").strip(),
        "SITE_ACCOUNT_ROLE_ID": _env("SITE_ACCOUNT_ROLE_ID"),
    }
    invalid = [name for name, value in ids.items() if not (value.isascii() and value.isdigit())]
    if invalid:
        return None, f"{', '.join(invalid)} 값이 없거나 숫자가 아닙니다."

    site_url = _env("SITE_ACCOUNT_SITE_ORIGIN")
    parts = urlsplit(site_url)
    if parts.scheme != "https" or not parts.netloc:
        return None, "SITE_ACCOUNT_SITE_ORIGIN에 https:// 로 시작하는 사이트 주소가 필요합니다."

    db_dsn = _env("SITE_ACCOUNT_DB_DSN")
    if not db_dsn.startswith(("postgresql://", "postgres://")):
        return None, "SITE_ACCOUNT_DB_DSN에 postgresql:// 로 시작하는 DB 주소가 필요합니다."

    return (
        SiteAccountConfig(
            guild_id=int(ids["SITE_ACCOUNT_GUILD_ID"]),
            role_id=int(ids["SITE_ACCOUNT_ROLE_ID"]),
            site_url=site_url,
            db_dsn=db_dsn,
        ),
        "",
    )
