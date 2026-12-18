from __future__ import annotations

import os

from discord.ext import commands
from fastapi import FastAPI
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from api.routes import attendance, garden as garden_routes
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
    app.include_router(garden_routes.router, prefix="/api/v1")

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

    # 나무 정원 (인증 없음, 공개). 페이지·Blender 모델(GLB)·Draco 디코더를 그대로 내준다.
    @app.get("/garden", include_in_schema=False)
    async def garden() -> RedirectResponse:
        return RedirectResponse(url="/garden/")

    app.mount("/garden", StaticFiles(directory=os.path.join(STATIC_DIR, "garden"), html=True), name="garden")

    return app
