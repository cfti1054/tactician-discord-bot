from __future__ import annotations

from typing import List, Optional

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


class HealthResponse(BaseModel):
    status: str
    guild_id: Optional[str] = None
    bot_ready: bool
