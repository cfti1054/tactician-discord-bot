"""요청 멤버에게 보이는 공개 음성 채널과 정박한 배의 현재 상태."""

import asyncio
import os
from datetime import datetime

import aiohttp
from fastapi import APIRouter, Depends, Header, HTTPException, Response
from pydantic import BaseModel, Field

from activity_tracker import KST
from api.deps import get_bot
from island_link import make_token, read_token

router = APIRouter(prefix="/island", tags=["island"])


class ActivityLogin(BaseModel):
    code: str = Field(min_length=1, max_length=1024)
    guild_id: str = Field(pattern=r"^[0-9]{1,20}$")


def _guild(bot, guild_id: int):
    allowed = os.getenv("GUILD_ID", "").strip()
    if allowed and allowed != str(guild_id):
        raise HTTPException(403, "이 서버의 링크가 아닙니다.")
    tracker = bot.get_cog("ActivityTracker") if bot and bot.is_ready() else None
    if tracker is None:
        raise HTTPException(503, "봇이 아직 준비되지 않았습니다.")
    guild = bot.get_guild(guild_id)
    if guild is None or guild.unavailable:
        raise HTTPException(403, "이 서버에서 사용할 수 없습니다.")
    return guild, tracker


def _member(guild, tracker, user_id: int):
    viewer = guild.get_member(user_id)
    if viewer is None or viewer.bot or not tracker.can_enter_island(viewer):
        raise HTTPException(403, "현재 서버 멤버만 볼 수 있습니다.")
    return viewer


async def _discord_identity(app_id: int, secret: str, code: str) -> tuple[int, str]:
    """클라이언트가 보낸 사용자 ID 대신 Discord가 확인한 본인 계정을 사용한다."""
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8)) as client:
            async with client.post("https://discord.com/api/v10/oauth2/token", data={
                "client_id": str(app_id),
                "client_secret": secret,
                "grant_type": "authorization_code",
                "code": code,
            }, allow_redirects=False) as result:
                if result.status != 200:
                    raise HTTPException(401, "디스코드 인증을 다시 진행해 주세요.")
                access = (await result.json())["access_token"]
            async with client.get("https://discord.com/api/v10/users/@me",
                                  headers={"Authorization": f"Bearer {access}"}, allow_redirects=False) as result:
                if result.status != 200:
                    raise HTTPException(401, "디스코드 계정을 확인할 수 없습니다.")
                return int((await result.json())["id"]), access
    except (aiohttp.ClientError, asyncio.TimeoutError, ValueError, KeyError, TypeError):
        raise HTTPException(502, "디스코드 연결을 확인해 주세요.") from None


@router.post("/activity")
async def activity(login: ActivityLogin, response: Response, bot=Depends(get_bot)):
    guild_id = int(login.guild_id)
    guild, tracker = _guild(bot, guild_id)
    secret = os.getenv("DISCORD_CLIENT_SECRET", "").strip()
    if not secret or not bot.application_id:
        raise HTTPException(503, "디스코드 활동 인증이 설정되지 않았습니다.")
    user_id, access = await _discord_identity(bot.application_id, secret, login.code)
    _member(guild, tracker, user_id)
    token = make_token(guild_id, user_id)
    if not token:
        raise HTTPException(503, "아일랜드 서명 키가 설정되지 않았습니다.")
    response.headers["Cache-Control"] = "private, no-store"
    return {"access_token": access, "token": token}


@router.get("/world")
async def world(response: Response, token: str = Header("", alias="X-Island-Token"), bot=Depends(get_bot)):
    identity = read_token(token)
    if identity is None:
        raise HTTPException(401, "디스코드에서 /아일랜드 링크를 다시 받아 주세요.")
    guild_id, user_id = identity
    guild, tracker = _guild(bot, guild_id)
    viewer = _member(guild, tracker, user_id)

    response.headers["Cache-Control"] = "private, no-store"
    now = datetime.now(KST)
    totals = tracker.store.voice_totals(guild_id)
    server_seconds = sum(totals.values())
    channels = []
    members = {}

    def live_seconds(member):
        joined = tracker.voice_sessions.get((guild_id, member.id))
        return max(0, int((now - joined).total_seconds())) if joined else 0

    def ship(member, channel_id, elapsed):
        voice = member.voice if channel_id is not None else None
        return {
            "id": str(member.id),
            "name": member.display_name,
            "channel_id": channel_id,
            "seconds": totals.get(member.id, 0) + elapsed,
            "muted": bool(voice and (voice.self_mute or voice.mute)),
            "stream": bool(voice and voice.self_stream),
        }

    # 비공개 방에 있는 본인에게는 위치와 음성 상태 없이 선박 성장만 보여 준다.
    members[user_id] = ship(viewer, None, live_seconds(viewer))
    hidden = tracker.store.hidden_island_channels(guild_id)
    for channel in guild.voice_channels:
        # 관리자나 예외 역할도 비공개 채널의 섬과 접속자를 볼 수 없다.
        if (not channel.permissions_for(guild.default_role).view_channel
                or not channel.permissions_for(viewer).view_channel):
            continue
        channel_id = str(channel.id)
        if channel_id in hidden:
            channel_id = None
        else:
            channels.append({"id": channel_id, "name": channel.name})
        for member in channel.members:
            if member.bot:
                continue
            elapsed = live_seconds(member)
            server_seconds += elapsed
            if channel_id is not None:
                members[member.id] = ship(member, channel_id, elapsed)

    return {
        "guild": guild.name,
        "server_time_ms": int(now.timestamp() * 1000),
        "self_id": str(user_id),
        "seconds": server_seconds,
        "channels": channels,
        "members": list(members.values()),
    }
