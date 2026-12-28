from __future__ import annotations

from datetime import datetime
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class Period(BaseModel):
    from_date: str = Field(alias="from")
    to_date: str = Field(alias="to")

    model_config = {"populate_by_name": True}


class AttendanceCriteria(BaseModel):
    min_voice_seconds: int


class DailyActivity(BaseModel):
    date: str
    voice_joins: int
    voice_seconds: int
    voice_messages: int
    messages: int
    user_voice_mute: int = 0
    oper_voice_mute: int = 0
    attended: bool
    qualified: bool


class MemberPeriodSummary(BaseModel):
    user_id: str
    user_name: Optional[str] = None
    attendance_days: int
    qualified_days: int
    voice_joins: int
    voice_seconds: int
    voice_messages: int
    messages: int
    user_voice_mute: int = Field(0, description="음성 채널에서 본인이 마이크를 끈 초 (self_mute)")
    oper_voice_mute: int = Field(0, description="음성 채널에서 운영진에게 서버 음소거된 초 (mute)")
    in_guild: Optional[bool] = Field(
        None,
        description=(
            "지금 서버에 있으면 true, 나갔으면 false, 한 번도 확인된 적 없으면 null. "
            "봇의 최신 멤버 정보를 우선 쓰고, 봇이 서버 정보를 아직 못 불러왔으면 activity.json의 _in_guild 저장값."
        ),
    )
    role_ids: List[str] = Field(
        default_factory=list,
        description=(
            "가진 역할 ID 목록 (@everyone 제외, JS 정수 범위를 넘어 문자열). 서버에 없으면 빈 배열. "
            "activity.json에는 _role_ids로 저장."
        ),
    )


class MemberPeriodDetail(MemberPeriodSummary):
    daily: List[DailyActivity]


class AttendanceReport(BaseModel):
    guild_id: str
    guild_name: Optional[str] = None
    period: Period
    criteria: AttendanceCriteria
    timezone: str = "Asia/Seoul"
    members: List[MemberPeriodDetail]
    generated_at: str


class MemberSummaryReport(BaseModel):
    guild_id: str
    guild_name: Optional[str] = None
    period: Period
    criteria: AttendanceCriteria
    timezone: str = "Asia/Seoul"
    members: List[MemberPeriodSummary]
    generated_at: str


class SiteAccountItem(BaseModel):
    account_key: UUID
    guild_id: str
    discord_id: str
    login_id: str = Field(description="유저가 사이트에 입력하는 로그인 ID")
    status: str = Field(description="항상 issued (발급완료)")
    eligible: bool = Field(description="지금 역할이 하나라도 있으면 true. false면 로그인을 막아야 함")
    password_hash: Optional[str] = Field(None, description="Argon2id 해시. 유저가 아직 PW를 받지 않았으면 null")
    password_updated_at: Optional[datetime] = Field(None, description="바뀌면 이전 세션을 종료해야 함")
    username: str
    display_name: str
    avatar_url: Optional[str] = None
    role_ids: List[str]
    issued_at: datetime


class SiteAccountPage(BaseModel):
    items: List[SiteAccountItem]
    next_cursor: Optional[UUID] = None


class HealthResponse(BaseModel):
    status: str
    guild_id: Optional[str] = None
    bot_ready: bool
