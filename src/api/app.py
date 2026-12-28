from __future__ import annotations

import os

from discord.ext import commands
from fastapi import FastAPI
from fastapi.responses import FileResponse, RedirectResponse

from api.routes import attendance, garden as garden_routes, site_accounts
from api.schemas import HealthResponse

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")


def create_app(bot: commands.Bot) -> FastAPI:
    app = FastAPI(
        title="Tactician Bot API",
        description="Discord 멤버 활동·출결 조회 API.",
        version="1.0.0",
    )
    app.state.bot = bot
    app.include_router(attendance.router, prefix="/api/v1")
    # 정원 페이지만 쓰는 API라 /docs에는 보이지 않게 한다
    app.include_router(garden_routes.router, prefix="/api/v1", include_in_schema=False)
    app.include_router(site_accounts.router, prefix="/api/v1")

    @app.get("/health", response_model=HealthResponse, tags=["health"])
    async def health() -> HealthResponse:
        return HealthResponse(
            status="ok",
            guild_id=os.getenv("GUILD_ID") or None,
            bot_ready=bot.is_ready(),
        )

    # 명령어 사용법 페이지 (인증 없음, 공개)
    @app.get("/", include_in_schema=False)
    async def root() -> RedirectResponse:
        return RedirectResponse(url="/guide")

    @app.get("/guide", include_in_schema=False)
    async def guide() -> FileResponse:
        return FileResponse(
            os.path.join(STATIC_DIR, "guide.html"),
            media_type="text/html; charset=utf-8",
            headers={"Cache-Control": "public, max-age=300"},
        )

    @app.get("/guide/bot.png", include_in_schema=False)
    async def guide_logo() -> FileResponse:
        return FileResponse(
            os.path.join(STATIC_DIR, "bot.png"),
            media_type="image/png",
            headers={"Cache-Control": "public, max-age=86400"},
        )

    # 나무 정원 페이지는 별도 서비스(garden/)가 내주고, 여기서는 /api/v1/garden 데이터만 맡는다.
    return app
