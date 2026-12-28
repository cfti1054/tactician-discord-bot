"""사이트 계정 저장소 (PostgreSQL).

- 계정은 봇이 저장하는 순간 발급완료(issued)이고, 그 뒤 상태가 바뀌지 않는다.
- 역할 보유 여부는 eligible로 따로 둔다. 역할을 잃어도 행과 PW 해시는 남는다.
- 처음 쓸 때 연결하고 테이블을 만든다. DB가 잠시 꺼져 있어도 봇은 뜨고, 다음 사용 때 다시 연결한다.
"""

from __future__ import annotations

import asyncio
import re
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, Iterable, List, Optional, Tuple

import asyncpg

STATUS_ISSUED = "issued"
# 다른 멤버의 대체 ID(mj_<discord_id>)와 겹칠 수 있는 사용자명은 그대로 쓰지 않는다
RESERVED_LOGIN_ID = re.compile(r"mj_\d+")
DB_ERRORS = (asyncpg.PostgresError, asyncpg.InterfaceError, OSError, asyncio.TimeoutError)
SCHEMA_LOCK_ID = 7203114501  # 재배포 때 두 봇이 동시에 테이블을 만들지 않게 하는 잠금 번호

SCHEMA = """
CREATE TABLE IF NOT EXISTS site_accounts (
    account_key         uuid PRIMARY KEY,
    guild_id            text NOT NULL,
    discord_id          text NOT NULL,
    login_id            text NOT NULL,
    password_hash       text,
    password_updated_at timestamptz,
    username            text NOT NULL,
    display_name        text NOT NULL,
    avatar_url          text,
    role_ids            text[] NOT NULL,
    eligible            boolean NOT NULL,
    status              text NOT NULL DEFAULT 'issued' CHECK (status = 'issued'),
    issued_at           timestamptz NOT NULL DEFAULT now(),
    updated_at          timestamptz NOT NULL DEFAULT now(),
    UNIQUE (guild_id, discord_id),
    UNIQUE (guild_id, login_id)
);
CREATE TABLE IF NOT EXISTS site_account_panels (
    guild_id   text PRIMARY KEY,
    channel_id text NOT NULL,
    message_id text NOT NULL
);
"""


@dataclass(frozen=True)
class MemberSnapshot:
    """저장에 필요한 멤버 정보. eligible은 지정 역할을 지금 갖고 있는지."""

    discord_id: int
    username: str
    display_name: str
    avatar_url: Optional[str]
    role_ids: Tuple[str, ...]
    eligible: bool


@dataclass(frozen=True)
class SiteAccount:
    account_key: uuid.UUID
    guild_id: str
    discord_id: str
    login_id: str
    password_hash: Optional[str]
    password_updated_at: Optional[datetime]
    username: str
    display_name: str
    avatar_url: Optional[str]
    role_ids: List[str]
    eligible: bool
    status: str
    issued_at: datetime
    updated_at: datetime


def _profile(row: SiteAccount | MemberSnapshot) -> tuple:
    return (row.username, row.display_name, row.avatar_url, list(row.role_ids), row.eligible)


class SiteAccountStore:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn
        self._pool: Optional[asyncpg.Pool] = None
        self._open_lock = asyncio.Lock()

    async def pool(self) -> asyncpg.Pool:
        if self._pool is not None:
            return self._pool
        async with self._open_lock:
            if self._pool is None:
                pool = await asyncpg.create_pool(
                    self._dsn, min_size=0, max_size=5, timeout=10, command_timeout=15
                )
                try:
                    async with pool.acquire() as db, db.transaction():
                        await db.execute("SELECT pg_advisory_xact_lock($1)", SCHEMA_LOCK_ID)
                        await db.execute(SCHEMA)
                except BaseException:
                    pool.terminate()
                    raise
                self._pool = pool
        return self._pool

    async def close(self) -> None:
        if self._pool is not None:
            pool, self._pool = self._pool, None
            await pool.close()

    # ------------------------------------------------------------------ 계정
    @staticmethod
    async def _get(db, guild_id: int, discord_id: int) -> Optional[SiteAccount]:
        row = await db.fetchrow(
            "SELECT * FROM site_accounts WHERE guild_id = $1 AND discord_id = $2",
            str(guild_id), str(discord_id),
        )
        return SiteAccount(**row) if row else None

    async def get(self, guild_id: int, discord_id: int) -> Optional[SiteAccount]:
        return await self._get(await self.pool(), guild_id, discord_id)

    async def _issue(self, db, guild_id: int, member: MemberSnapshot) -> bool:
        """새 계정을 저장한다. 같은 유저의 계정이 이미 있으면 False."""
        login_ids = [f"mj_{member.discord_id}"]
        if not RESERVED_LOGIN_ID.fullmatch(member.username):
            login_ids.insert(0, member.username)
        for login_id in login_ids:
            # 유저가 겹치면 두 번 다, 로그인 ID만 겹치면 첫 번째만 저장되지 않는다
            created = await db.fetchval(
                "INSERT INTO site_accounts (account_key, guild_id, discord_id, login_id, username,"
                " display_name, avatar_url, role_ids, eligible)"
                " VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)"
                " ON CONFLICT DO NOTHING RETURNING account_key",
                uuid.uuid4(), str(guild_id), str(member.discord_id), login_id, *_profile(member),
            )
            if created is not None:
                return True
        return False

    @staticmethod
    async def _update_profile(db, account_key: uuid.UUID, member: MemberSnapshot) -> None:
        await db.execute(
            "UPDATE site_accounts SET username = $2, display_name = $3, avatar_url = $4,"
            " role_ids = $5, eligible = $6, updated_at = now() WHERE account_key = $1",
            account_key, *_profile(member),
        )

    async def sync_member(
        self, guild_id: int, member: MemberSnapshot
    ) -> Tuple[Optional[SiteAccount], bool]:
        """역할이 있으면 발급하고, 이미 발급했으면 프로필과 역할 보유 여부만 맞춘다.

        (계정, 새로 발급했는지). 역할도 기록도 없으면 (None, False).
        """
        async with (await self.pool()).acquire() as db, db.transaction():
            account = await self._get(db, guild_id, member.discord_id)
            created = False
            if account is None:
                if not member.eligible:
                    return None, False
                created = await self._issue(db, guild_id, member)
                account = await self._get(db, guild_id, member.discord_id)
            if account is not None and _profile(account) != _profile(member):
                await self._update_profile(db, account.account_key, member)
                account = await self._get(db, guild_id, member.discord_id)
            return account, created

    async def revoke(self, guild_id: int, discord_ids: Iterable[int | str]) -> int:
        """서버를 나간 멤버. 계정은 남기고 사용만 막는다. 바뀐 수를 돌려준다."""
        return await self._revoke(await self.pool(), guild_id, discord_ids)

    @staticmethod
    async def _revoke(db, guild_id: int, discord_ids: Iterable[int | str]) -> int:
        rows = await db.fetch(
            "UPDATE site_accounts SET eligible = false, role_ids = '{}', updated_at = now()"
            " WHERE guild_id = $1 AND discord_id = ANY($2::text[])"
            " AND (eligible OR role_ids <> '{}') RETURNING 1",
            str(guild_id), [str(value) for value in discord_ids],
        )
        return len(rows)

    async def sync_all(self, guild_id: int, members: Iterable[MemberSnapshot]) -> Tuple[int, int]:
        """서버 전체 멤버와 맞춘다. (새로 발급한 수, 서버에 없어 막은 수). 바뀐 것만 쓴다."""
        issued = 0
        async with (await self.pool()).acquire() as db, db.transaction():
            rows = await db.fetch("SELECT * FROM site_accounts WHERE guild_id = $1", str(guild_id))
            missing: Dict[str, SiteAccount] = {row["discord_id"]: SiteAccount(**row) for row in rows}
            for member in members:
                account = missing.pop(str(member.discord_id), None)
                if account is None:
                    if member.eligible:
                        issued += await self._issue(db, guild_id, member)
                elif _profile(account) != _profile(member):
                    await self._update_profile(db, account.account_key, member)
            revoked = await self._revoke(db, guild_id, missing)
        return issued, revoked

    async def set_password(
        self,
        guild_id: int,
        discord_id: int,
        password_hash: str,
        expected_version: Optional[datetime],
    ) -> Optional[datetime]:
        """PW 해시를 저장하고 새 버전(password_updated_at)을 돌려준다.

        지금 버전이 expected_version(첫 발급은 None)과 다르거나 자격이 없으면 저장하지 않고 None.
        같은 버전을 본 요청이 여러 개 겹쳐도 하나만 성공한다.
        """
        return await (await self.pool()).fetchval(
            "UPDATE site_accounts SET password_hash = $3, password_updated_at = clock_timestamp(),"
            " updated_at = now() WHERE guild_id = $1 AND discord_id = $2 AND eligible"
            " AND password_updated_at IS NOT DISTINCT FROM $4::timestamptz"
            " RETURNING password_updated_at",
            str(guild_id), str(discord_id), password_hash, expected_version,
        )

    async def page(
        self, guild_id: int, limit: int, after: Optional[uuid.UUID] = None
    ) -> Tuple[List[SiteAccount], Optional[uuid.UUID]]:
        """account_key 순 한 페이지와 다음 커서(마지막이면 None)."""
        rows = await (await self.pool()).fetch(
            "SELECT * FROM site_accounts WHERE guild_id = $1 AND ($2::uuid IS NULL OR account_key > $2)"
            " ORDER BY account_key LIMIT $3",
            str(guild_id), after, limit + 1,
        )
        accounts = [SiteAccount(**row) for row in rows[:limit]]
        return accounts, accounts[-1].account_key if len(rows) > limit else None

    # ------------------------------------------------------------------ 안내 패널
    async def get_panel(self, guild_id: int) -> Optional[Tuple[int, int]]:
        """(channel_id, message_id)."""
        row = await (await self.pool()).fetchrow(
            "SELECT channel_id, message_id FROM site_account_panels WHERE guild_id = $1", str(guild_id)
        )
        return (int(row["channel_id"]), int(row["message_id"])) if row else None

    async def set_panel(self, guild_id: int, channel_id: int, message_id: int) -> None:
        await (await self.pool()).execute(
            "INSERT INTO site_account_panels (guild_id, channel_id, message_id) VALUES ($1, $2, $3)"
            " ON CONFLICT (guild_id) DO UPDATE SET channel_id = excluded.channel_id,"
            " message_id = excluded.message_id",
            str(guild_id), str(channel_id), str(message_id),
        )
