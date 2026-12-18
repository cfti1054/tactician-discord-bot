"""나무 정원 API. API_KEY 대신 `/정원`이 준 개인 키(X-Garden-Token)로 본인 기록만 돌려준다."""
from __future__ import annotations

import os
from datetime import datetime
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field

from activity_tracker import KST, ActivityTracker, today_key
from api.deps import get_bot
from garden_link import read_token

router = APIRouter(prefix="/garden", tags=["garden"])

SPECIES = ("apple", "cherry", "citrus", "ginkgo")
MAX_CHOICES = 200
MAX_COLLECTED = 100_000
# 정원 꾸미기 소품. 칸 좌표는 가운데(0,0)에서 -7~7, 회전은 90도 단위 0~3
DECOR = ("path", "rock", "flower", "bush", "bench", "lamp", "pond", "fence")
MAX_LAYOUT = 300
GRID = 7


class Collected(BaseModel):
    date: str = ""
    voice: int = Field(0, ge=0, le=MAX_COLLECTED)
    chat: int = Field(0, ge=0, le=MAX_COLLECTED)
    attend: int = Field(0, ge=0, le=MAX_COLLECTED)


class Placed(BaseModel):
    k: str = Field(..., max_length=24)
    x: int = Field(..., ge=-GRID, le=GRID)
    z: int = Field(..., ge=-GRID, le=GRID)
    r: int = Field(0, ge=0, le=3)


def _known_item(key: str) -> bool:
    if key in DECOR:
        return True
    kind, _, species = key.partition(":")
    return kind == "tree" and species in SPECIES


class GardenState(BaseModel):
    # 수확할 때마다 고른 다음 씨앗 (n번째 나무의 소재). 안 고른 자리는 null
    choices: List[Optional[str]] = Field(default_factory=list, max_length=MAX_CHOICES)
    collected: Collected = Field(default_factory=Collected)
    # 정원에 놓은 소품과 완성한 나무. null이면 아직 꾸민 적 없음(페이지가 기본 정원을 깐다)
    layout: Optional[List[Placed]] = Field(None, max_length=MAX_LAYOUT)


class GardenDay(BaseModel):
    date: str
    voice_joins: int = 0
    voice_seconds: int = 0
    voice_messages: int = 0
    messages: int = 0
    user_voice_mute: int = 0
    oper_voice_mute: int = 0


class GardenResponse(BaseModel):
    user_id: str
    user_name: Optional[str]
    guild_name: Optional[str]
    today: str
    days: List[GardenDay]
    choices: List[Optional[str]]
    collected: Collected
    layout: Optional[List[Placed]] = None
    generated_at: str


def _member(token: Optional[str] = Header(None, alias="X-Garden-Token")) -> tuple:
    who = read_token(token or "")
    if who is None:
        raise HTTPException(status_code=401, detail="정원 링크가 올바르지 않습니다. 디스코드에서 /정원으로 다시 받아 주세요.")
    allowed = os.getenv("GUILD_ID", "").strip()
    if allowed and allowed != str(who[0]):
        raise HTTPException(status_code=403, detail="이 서버의 정원이 아닙니다.")
    return who


def _tracker(bot=Depends(get_bot)) -> ActivityTracker:
    cog = bot.get_cog("ActivityTracker") if bot is not None else None
    if cog is None:
        raise HTTPException(status_code=503, detail="활동 집계 모듈이 아직 준비되지 않았습니다.")
    return cog


def _clean_state(raw: Dict, today: str) -> GardenState:
    try:
        state = GardenState.model_validate(raw or {})
    except Exception:
        state = GardenState()
    state.choices = [c if c in SPECIES else None for c in state.choices]
    if state.collected.date != today:
        state.collected = Collected(date=today)
    if state.layout is not None:
        state.layout = [p for p in state.layout if _known_item(p.k)]
    return state


@router.get("/me", response_model=GardenResponse, summary="내 정원 기록 (개인 링크 키)")
def garden_me(who: tuple = Depends(_member), tracker: ActivityTracker = Depends(_tracker)):
    guild_id, user_id = who
    store = tracker.store
    if not store.has_user(guild_id, user_id):
        raise HTTPException(status_code=404, detail="아직 활동 기록이 없습니다. 음성 채널에 들어가거나 채팅하면 기록이 시작됩니다.")
    now = datetime.now(KST)
    today = today_key(now)
    state = _clean_state(store.get_garden(guild_id, user_id), today)
    return GardenResponse(
        user_id=str(user_id),
        user_name=store.get_user_name(guild_id, user_id),
        guild_name=store.get_guild_name(guild_id),
        today=today,
        days=tracker.garden_days(guild_id, user_id, now),
        choices=state.choices,
        collected=state.collected,
        layout=state.layout,
        generated_at=now.isoformat(timespec="seconds"),
    )


@router.put("/me/state", response_model=GardenState, summary="내 정원 진행 상태 저장")
async def garden_save(
    body: GardenState,
    who: tuple = Depends(_member),
    tracker: ActivityTracker = Depends(_tracker),
):
    """모은 이슬, 고른 씨앗, 정원 배치를 저장한다. 모은 양은 페이지가 그날 실제 경험치까지만 인정하므로
    큰 값을 보내도 경험치가 늘지 않는다."""
    guild_id, user_id = who
    today = today_key(datetime.now(KST))
    state = _clean_state(body.model_dump(), today)
    if body.collected.date == today:
        state.collected = body.collected
    if not await tracker.store.set_garden(guild_id, user_id, state.model_dump()):
        raise HTTPException(status_code=404, detail="아직 활동 기록이 없습니다.")
    return state
