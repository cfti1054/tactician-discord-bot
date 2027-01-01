"""먼종별 아일랜드 정적 웹 서비스와 봇 데이터 프록시."""

from __future__ import annotations

import asyncio
import hashlib
import math
import os
import socket
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
TIMEOUT = httpx.Timeout(10.0, connect=3.0)
WORLD = "/api/v1/island/world"
RANKINGS = "/api/v1/island/rankings"
ACTIVITY = "/api/v1/island/activity"
SHIP_COLOR = "/api/v1/island/ship-color"
WEATHER = "/api/v1/island/weather"
SEOUL = {
    "latitude": 37.5665, "longitude": 126.9780,
    "current": "weather_code,snowfall,snow_depth,rain,showers,wind_speed_10m",
    "timeformat": "unixtime", "wind_speed_unit": "kmh",
}


def _conditions(data: dict) -> dict:
    current = data["current"]
    stamp, code = current["time"], current["weather_code"]
    if type(code) not in (int, float) or code not in range(100) or type(stamp) is not int:
        raise ValueError("Invalid weather report")
    if not -900 <= time.time() - stamp <= 3600:
        raise ValueError("Expired weather report")
    result = {"time": stamp, "code": int(code)}
    for field in ("snowfall", "snow_depth", "rain", "showers", "wind_speed_10m"):
        value = current.get(field)
        result[field] = value if isinstance(value, (int, float)) and math.isfinite(value) and value > 0 else 0
    return result


def _bot_url() -> str:
    return os.getenv("BOT_API_URL", "").strip().rstrip("/")


def _entry_pages(directory: Path) -> dict[str, str]:
    """Discord 프록시에서 배포 전 파일을 재사용하지 않도록 내용별로 주소를 구분한다."""
    pages = {name: (directory / name).read_text(encoding="utf-8") for name in ("index.html", "ships.html")}
    for asset in directory.iterdir():
        if asset.suffix not in {".js", ".css", ".webp"}:
            continue
        version = hashlib.sha256(asset.read_bytes()).hexdigest()[:16]
        for name, html in pages.items():
            pages[name] = html.replace(f'="{asset.name}"', f'="{asset.name}?v={version}"')
    return pages


def create_app(bot_url: Optional[str] = None, transport: Optional[httpx.AsyncBaseTransport] = None) -> FastAPI:
    base = (bot_url if bot_url is not None else _bot_url()).rstrip("/")
    client = httpx.AsyncClient(timeout=TIMEOUT, transport=transport)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        yield
        await client.aclose()

    app = FastAPI(title="먼종별 아일랜드", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    pages = _entry_pages(Path(STATIC_DIR))
    weather_lock = asyncio.Lock()
    report = None
    next_check = 0.0

    @app.get(WEATHER)
    async def seoul_weather() -> Response:
        # One request per process, independent of the authenticated world poll.
        nonlocal report, next_check
        async with weather_lock:
            if time.monotonic() >= next_check:
                try:
                    res = await client.get("https://api.open-meteo.com/v1/forecast", params=SEOUL, timeout=4)
                    res.raise_for_status()
                    report = _conditions(res.json())
                    next_check = time.monotonic() + 300
                except (httpx.HTTPError, KeyError, TypeError, ValueError):
                    next_check = time.monotonic() + 60
        if not report or time.time() - report["time"] > 3600:
            return JSONResponse({"detail": "서울 날씨를 확인할 수 없습니다."}, status_code=503)
        return JSONResponse(report, headers={"Cache-Control": "no-store"})

    @app.get("/")
    @app.get("/index.html")
    async def index() -> HTMLResponse:
        return HTMLResponse(pages["index.html"], headers={"Cache-Control": "no-store"})

    @app.get("/ships.html")
    async def ships() -> HTMLResponse:
        return HTMLResponse(pages["ships.html"], headers={"Cache-Control": "no-store"})

    @app.get("/health", include_in_schema=False)
    async def health() -> dict:
        return {"status": "ok", "bot_api": bool(base)}

    @app.post(ACTIVITY)
    @app.post(SHIP_COLOR)
    @app.get(RANKINGS)
    @app.get(WORLD)
    async def proxy(request: Request) -> Response:
        if not base:
            return JSONResponse({"detail": "봇 주소(BOT_API_URL)가 설정되지 않았습니다."}, status_code=503)
        path = request.url.path
        headers = {}
        if path != ACTIVITY:
            token = request.headers.get("x-island-token", "")
            if not token or not token.isascii() or len(token) > 100:
                return JSONResponse({"detail": "개인 링크가 필요합니다."}, status_code=401)
            headers["X-Island-Token"] = token
        try:
            if request.method == "POST":
                body = bytearray()
                async for chunk in request.stream():
                    if len(body) + len(chunk) > 2048:
                        return Response(status_code=413)
                    body.extend(chunk)
                headers["Content-Type"] = "application/json"
                res = await client.post(base + (ACTIVITY if path == ACTIVITY else SHIP_COLOR),
                                        content=bytes(body), headers=headers)
            else:
                res = await client.get(base + (RANKINGS if path == RANKINGS else WORLD), headers=headers)
        except httpx.HTTPError:
            return JSONResponse({"detail": "봇 서버에 연결하지 못했습니다."}, status_code=502)
        return Response(res.content, status_code=res.status_code, media_type="application/json",
                        headers={"Cache-Control": "private, no-store"})

    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="island")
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
    print(f"먼종별 아일랜드 웹 서비스 시작 (포트 {port})")
    config = uvicorn.Config(app, log_level="info", proxy_headers=True, forwarded_allow_ips="*")
    uvicorn.Server(config).run(sockets=[sock])
