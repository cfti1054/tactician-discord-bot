"""나무 정원 서버 (Railway에서 봇과 따로 띄우는 서비스).

- `/` : 정원 페이지, Blender 모델(GLB), Draco 디코더를 그대로 내준다.
- `/api/v1/garden/*` : 브라우저 요청을 봇 서비스로 넘긴다. 활동 기록과 지금 음성 채널에 있는
  시간은 봇 프로세스에만 있으므로 정원 서버는 데이터를 갖지 않는다.

환경 변수
- BOT_API_URL : 봇 API 주소. Railway 내부망이면 `http://<봇 서비스 이름>.railway.internal:<봇 PORT>`
- PORT        : Railway가 넣어 준다 (로컬 기본 8080)
"""
from __future__ import annotations

import os
import socket
from contextlib import asynccontextmanager
from typing import Optional

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
MAX_BODY = 64 * 1024          # 정원 상태 저장 요청 한 번의 최대 크기
TIMEOUT = httpx.Timeout(10.0, connect=3.0)
# 봇으로 넘기는 요청·응답 헤더 (그 밖의 헤더는 넘기지 않는다)
FORWARD_REQ = ("x-garden-token", "content-type")
FORWARD_RES = ("content-type",)


def _bot_url() -> str:
    return os.getenv("BOT_API_URL", "").strip().rstrip("/")


def create_app(bot_url: Optional[str] = None, transport: Optional[httpx.AsyncBaseTransport] = None) -> FastAPI:
    base = (bot_url if bot_url is not None else _bot_url()).rstrip("/")
    client = httpx.AsyncClient(timeout=TIMEOUT, transport=transport)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        yield
        await client.aclose()

    app = FastAPI(title="Tactician Garden", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)

    @app.get("/health", include_in_schema=False)
    async def health() -> dict:
        return {"status": "ok", "bot_api": bool(base)}

    @app.api_route("/api/v1/garden/{path:path}", methods=["GET", "PUT"], include_in_schema=False)
    async def proxy(path: str, request: Request) -> Response:
        if not base:
            return JSONResponse({"detail": "정원 서버에 봇 주소(BOT_API_URL)가 설정되지 않았습니다."}, status_code=503)
        body = await request.body()
        if len(body) > MAX_BODY:
            return JSONResponse({"detail": "요청이 너무 큽니다."}, status_code=413)
        headers = {k: v for k, v in request.headers.items() if k.lower() in FORWARD_REQ}
        try:
            res = await client.request(
                request.method,
                f"{base}/api/v1/garden/{path}",
                params=request.query_params,
                headers=headers,
                content=body or None,
            )
        except httpx.HTTPError:
            return JSONResponse({"detail": "봇 서버에 연결하지 못했습니다. 잠시 뒤 다시 열어 주세요."}, status_code=502)
        out = {k: v for k, v in res.headers.items() if k.lower() in FORWARD_RES}
        out["Cache-Control"] = "no-store"
        return Response(content=res.content, status_code=res.status_code, headers=out)

    # 예전 봇 주소(/garden/)로 받은 링크도 열리게
    @app.get("/garden", include_in_schema=False)
    @app.get("/garden/", include_in_schema=False)
    async def old_path() -> RedirectResponse:
        return RedirectResponse(url="/")

    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="garden")
    return app


def listen_socket(port: int) -> socket.socket:
    """IPv4·IPv6를 함께 받는 소켓. Railway 내부망은 IPv6, 외부·로컬 접속은 IPv4로 들어올 수 있다.
    (uvicorn에 host='::'만 주면 asyncio가 IPv6 전용으로 열어 IPv4 접속을 못 받는다)"""
    try:
        sock = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
        try:
            sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(("::", port))
            return sock
        except (OSError, AttributeError):
            sock.close()
    except OSError:
        pass
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("0.0.0.0", port))
    return sock


app = create_app()

if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("PORT", "8080"))
    sock = listen_socket(port)
    print(f"정원 서버 시작 : 포트 {port}  →  봇 API {_bot_url() or '(BOT_API_URL 없음)'}")
    config = uvicorn.Config(app, log_level="info", proxy_headers=True, forwarded_allow_ips="*")
    uvicorn.Server(config).run(sockets=[sock])
