"""발급받은 사이트 계정으로 로그인해 보는 테스트 페이지 (이 PC에서만 열림, 운영용 아님).

먼종별 사이트처럼 봇의 GET /api/v1/site-accounts만 읽고, PW는 Argon2id 해시로 확인한다.
봇(python src/main.py)을 먼저 띄운 뒤 실행한다:

    python tools/site_login/server.py   →  http://127.0.0.1:8090

.env의 SITE_ACCOUNT_SYNC_KEY를 쓴다. 다른 곳의 봇에 붙이려면 SITE_ACCOUNT_BOT_API_ORIGIN에 주소를 넣는다.
시도 횟수 제한 등 운영에 필요한 보호가 없으므로 실제 사이트에 그대로 쓰지 않는다.
"""

from __future__ import annotations

import json
import os
import secrets
import threading
import time
from typing import Dict, Optional
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request as UrlRequest, urlopen

import uvicorn
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from dotenv import load_dotenv
from fastapi import Cookie, FastAPI, HTTPException, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

HERE = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(os.path.dirname(os.path.dirname(HERE)), ".env"))

PORT = int(os.getenv("SITE_LOGIN_PORT", "").strip() or 8090)
BOT_ORIGIN = (
    os.getenv("SITE_ACCOUNT_BOT_API_ORIGIN", "").strip()
    or f"http://127.0.0.1:{os.getenv('PORT', '').strip() or 8000}"
).rstrip("/")
SYNC_KEY = os.getenv("SITE_ACCOUNT_SYNC_KEY", "").strip()
REFRESH_SECONDS = 5  # 로그인 중인 화면에 회수·재발급이 반영되는 간격 (실제 사이트는 30초)
COOKIE = "site_login_test"


class LoginRequest(BaseModel):
    login_id: str = Field(max_length=100)
    password: str = Field(max_length=200)


class Accounts:
    """봇에서 읽은 발급 목록 (login_id 기준)."""

    def __init__(self) -> None:
        self._items: Dict[str, dict] = {}
        self._fetched_at: Optional[float] = None
        self._lock = threading.Lock()

    def latest(self, max_age: float) -> Dict[str, dict]:
        with self._lock:
            if self._fetched_at is None or time.monotonic() - self._fetched_at >= max_age:
                self._items = self._fetch()
                self._fetched_at = time.monotonic()
            return self._items

    @staticmethod
    def _fetch() -> Dict[str, dict]:
        if not SYNC_KEY:
            raise HTTPException(503, ".env에 SITE_ACCOUNT_SYNC_KEY가 없습니다.")
        parts = urlsplit(BOT_ORIGIN)
        if parts.scheme != "https" and parts.hostname not in ("127.0.0.1", "localhost"):
            raise HTTPException(503, "이 PC가 아닌 봇 주소는 https:// 여야 합니다.")
        items: Dict[str, dict] = {}
        cursor = None
        while True:
            query = urlencode({"limit": 100, **({"cursor": cursor} if cursor else {})})
            request = UrlRequest(
                f"{BOT_ORIGIN}/api/v1/site-accounts?{query}",
                headers={"Authorization": f"Bearer {SYNC_KEY}"},
            )
            try:
                with urlopen(request, timeout=20) as response:
                    page = json.load(response)
            except HTTPError as exc:
                try:
                    detail = json.load(exc).get("detail")
                except (ValueError, AttributeError):
                    detail = None
                raise HTTPException(502, f"봇 API 오류 {exc.code}: {detail or '응답을 읽지 못했습니다.'}")
            except (URLError, OSError, ValueError):
                raise HTTPException(502, f"봇 API에 연결하지 못했습니다 ({BOT_ORIGIN}). 봇이 켜져 있는지 확인해 주세요.")
            items.update({item["login_id"]: item for item in page["items"]})
            cursor = page["next_cursor"]
            if cursor is None:
                return items


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
accounts = Accounts()
hasher = PasswordHasher()
# 세션 토큰 → (login_id, account_key, 로그인할 때의 PW 버전). 서버를 끄면 사라진다
sessions: Dict[str, tuple] = {}


def public(account: dict, total: int) -> dict:
    """화면에 보낼 값: 봇 API에서 받은 이 계정의 항목 그대로. PW 해시만 방식·설정 뒤를 가린다."""
    item = dict(account)
    if item["password_hash"]:
        item["password_hash"] = "$".join(item["password_hash"].split("$")[:4]) + "$...(가림)"
    return {"account": item, "request": f"GET {BOT_ORIGIN}/api/v1/site-accounts?limit=100", "total": total}


@app.get("/")
def page() -> FileResponse:
    return FileResponse(os.path.join(HERE, "index.html"), headers={"Cache-Control": "no-store"})


@app.post("/api/login")
def login(body: LoginRequest, response: Response) -> dict:
    # 테스트에서는 방금 발급·재발급한 PW가 바로 통하도록 로그인마다 목록을 새로 읽는다
    items = accounts.latest(0)
    account = items.get(body.login_id.strip())
    # 실제 사이트는 이유를 구분해 알려 주면 안 된다. 원인을 찾기 쉽도록 테스트 화면에서만 보여 준다
    if account is None:
        reason = "이 ID로 발급된 계정이 없습니다."
    elif account["password_hash"] is None:
        reason = "아직 PW를 받지 않은 계정입니다. Discord에서 [내 계정 확인]을 먼저 눌러 주세요."
    else:
        try:
            hasher.verify(account["password_hash"], body.password.strip())
            reason = "" if account["eligible"] else "PW는 맞지만 역할이 하나도 없는 계정입니다 (eligible=false)."
        except (VerificationError, InvalidHashError):
            reason = "PW가 다릅니다. 재발급했다면 가장 최근 PW를 입력해 주세요."
    if reason:
        raise HTTPException(401, reason)
    token = secrets.token_urlsafe(32)
    sessions[token] = (account["login_id"], account["account_key"], account["password_updated_at"])
    # http://127.0.0.1에서 쓰므로 Secure는 뺐다. 실제 사이트에서는 Secure도 설정한다
    response.set_cookie(COOKIE, token, httponly=True, samesite="strict")
    return public(account, len(items))


@app.get("/api/me")
def me(site_login_test: Optional[str] = Cookie(None)) -> dict:
    session = sessions.get(site_login_test or "")
    if session is None:
        raise HTTPException(401, "")
    login_id, account_key, version = session
    items = accounts.latest(REFRESH_SECONDS)
    account = items.get(login_id)
    if account is None or account["account_key"] != account_key:
        reason = "계정을 찾을 수 없어 로그아웃됐습니다."
    elif not account["eligible"]:
        reason = "역할이 모두 회수되어 로그아웃됐습니다."
    elif account["password_updated_at"] != version:
        reason = "PW가 재발급되어 로그아웃됐습니다. 새 PW로 다시 로그인해 주세요."
    else:
        return public(account, len(items))
    sessions.pop(site_login_test or "", None)
    raise HTTPException(401, reason)


@app.post("/api/logout")
def logout(response: Response, site_login_test: Optional[str] = Cookie(None)) -> dict:
    sessions.pop(site_login_test or "", None)
    response.delete_cookie(COOKIE)
    return {}


if __name__ == "__main__":
    print(f"테스트 로그인 페이지 : http://127.0.0.1:{PORT}  (봇 API: {BOT_ORIGIN})")
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")
