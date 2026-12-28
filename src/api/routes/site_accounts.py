"""먼종별 사이트가 발급 목록을 읽는 API. 조회만 있고, 사이트가 봇에 보내는 경로는 없다."""

from __future__ import annotations

import os
import secrets
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from api.deps import get_bot
from api.schemas import SiteAccountPage
from site_accounts.store import DB_ERRORS

NO_STORE = {"Cache-Control": "no-store"}

site_bearer = HTTPBearer(
    scheme_name="SiteAccountSyncKey",
    description="`.env`의 SITE_ACCOUNT_SYNC_KEY 값 (API_KEY와 별도)",
    auto_error=False,
)


async def verify_sync_key(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(site_bearer),
) -> None:
    expected = os.getenv("SITE_ACCOUNT_SYNC_KEY", "").strip()
    if not expected:
        raise HTTPException(
            status_code=503,
            detail="SITE_ACCOUNT_SYNC_KEY 환경 변수가 설정되지 않았습니다.",
            headers=NO_STORE,
        )
    token = credentials.credentials.strip() if credentials else ""
    if not secrets.compare_digest(token.encode(), expected.encode()):
        raise HTTPException(
            status_code=401,
            detail="유효하지 않은 사이트 연동 키입니다.",
            headers={"WWW-Authenticate": "Bearer", **NO_STORE},
        )


router = APIRouter(dependencies=[Depends(verify_sync_key)], tags=["site-accounts"])


@router.get("/site-accounts", response_model=SiteAccountPage, summary="사이트 계정 발급 목록")
async def list_site_accounts(
    response: Response,
    limit: int = Query(100, ge=1, le=100),
    cursor: Optional[UUID] = Query(None, description="이전 응답의 next_cursor"),
    bot=Depends(get_bot),
):
    response.headers.update(NO_STORE)
    cog = bot.get_cog("SiteAccounts") if bot is not None else None
    if cog is None:
        raise HTTPException(status_code=503, detail="사이트 계정 모듈이 꺼져 있습니다.", headers=NO_STORE)
    try:
        items, next_cursor = await cog.store.page(cog.config.guild_id, limit, cursor)
    except DB_ERRORS:
        raise HTTPException(status_code=503, detail="계정 DB를 읽지 못했습니다.", headers=NO_STORE)
    return SiteAccountPage(items=[item.__dict__ for item in items], next_cursor=next_cursor)
