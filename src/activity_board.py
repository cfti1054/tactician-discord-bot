"""실시간 활동 현황판 — 고정 채널 메시지 1개를 네 칸으로 보여 준다.

  📊 오늘의 활동      — 지금 음성 채널 인원·음소거 상태, 오늘 합계
  🏆 오늘 활동 순위   — 오늘(KST) 음성 시간 → 채팅 수, 10명씩 ◀ ▶
  📈 전체 통계 순위   — 서버에 있는 멤버의 한 달(1일~말일, KST) 5개 항목, 📅 월 선택 + 10명씩 ◀ ▶
  🏝️ 먼종별 아일랜드 — 누른 멤버의 지도 열기

아일랜드 입장 외의 버튼·드롭다운은 현황판 메시지 자체를 수정한다.
화면 계산은 순수 함수로 두고(테스트 용이), 메시지 게시·수정은 ActivityTracker Cog가 맡는다.
"""

from __future__ import annotations

import calendar
import math
from dataclasses import dataclass
from datetime import datetime
from typing import Callable, Dict, Iterable, List, Optional, Sequence

import discord

BOARD_KEY = "_live_board"
BOARD_DEBOUNCE_SECONDS = 5.0  # 이 시간 안에 몰린 변동은 한 번만 수정
BOARD_REFRESH_COOLDOWN = 10.0  # 새로고침 버튼 서버 전체 재사용 대기 (대기 중에는 조용히 무시)
BOARD_IDLE_REFRESH_SECONDS = 300.0  # 음성에 사람이 있으면 변동이 없어도 이 간격으로 시간 갱신
BOARD_PAGE_RESET_SECONDS = 180.0  # 넘긴 페이지는 이 시간 동안 아무도 안 넘기면 첫 페이지로
BOARD_MAX_VOICE_ROWS = 15
PAGE_SIZE = 10  # 순위 박스 한 페이지 인원

# 메시지 전체 텍스트 4000자 제한을 네 칸과 하단 문구가 나눠 쓴다
TODAY_TEXT_LIMIT = 1350
TODAY_RANK_TEXT_LIMIT = 1000
TOTAL_RANK_TEXT_LIMIT = 1450

SECTION_TODAY = "today"
SECTION_TOTAL = "total"
SECTIONS = (SECTION_TODAY, SECTION_TOTAL)

TODAY_COLOR = discord.Colour.green()
RANK_COLOR = discord.Colour.gold()
TOTAL_COLOR = discord.Colour.blurple()
ISLAND_COLOR = discord.Colour.teal()
MEDALS = ("🥇", "🥈", "🥉")
WEEKDAYS = ("월", "화", "수", "목", "금", "토", "일")
NO_MENTIONS = discord.AllowedMentions.none()


@dataclass
class VoiceRow:
    name: str
    channel_name: str
    joined_at: Optional[datetime]
    self_mute: bool
    server_mute: bool


@dataclass
class RankRow:
    """오늘 활동 순위 한 줄."""

    user_id: str
    name: str
    voice_seconds: int
    messages: int
    voice_messages: int


@dataclass
class TotalRow:
    """전체(누적) 통계 순위 한 줄."""

    user_id: str
    name: str
    voice_joins: int
    voice_seconds: int
    voice_messages: int
    messages: int
    mute_seconds: int


# ---------------------------------------------------------------------------- 공용
def format_duration(total_seconds: int) -> str:
    hours, remainder = divmod(max(0, int(total_seconds)), 3600)
    minutes = remainder // 60
    if hours:
        return f"{hours:,}시간 {minutes}분"
    if minutes:
        return f"{minutes}분"
    return "1분 미만" if total_seconds > 0 else "0분"


def clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def date_label(moment: datetime) -> str:
    return f"{moment.month}월 {moment.day}일 ({WEEKDAYS[moment.weekday()]}), KST"


def page_count(total_rows: int) -> int:
    return max(1, math.ceil(total_rows / PAGE_SIZE))


def clamp_page(page: int, total_rows: int) -> int:
    return max(0, min(page, page_count(total_rows) - 1))


def _escape(name: str) -> str:
    return discord.utils.escape_markdown(name)


def _badge(index: int) -> str:
    return MEDALS[index] if index < len(MEDALS) else f"`{index + 1:>2}`"


def month_prefix(moment: datetime) -> str:
    """activity.json 날짜 키(YYYY-MM-DD)에서 이번 달을 고르는 접두사."""
    return moment.strftime("%Y-%m-")


def month_start(moment: datetime) -> datetime:
    return moment.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def month_range_label(moment: datetime) -> str:
    last_day = calendar.monthrange(moment.year, moment.month)[1]
    return f"{moment.month}/1 ~ {moment.month}/{last_day}"


def month_key(moment: datetime) -> str:
    """월 선택 값 (YYYY-MM)."""
    return moment.strftime("%Y-%m")


def parse_month_key(key: str, tz) -> Optional[datetime]:
    """'YYYY-MM' → 그 달 1일 0시. 형식이 틀리면 None."""
    try:
        year, month = (int(part) for part in key.split("-"))
        return datetime(year, month, 1, tzinfo=tz)
    except (ValueError, TypeError):
        return None


def month_title(month: datetime, now: datetime) -> str:
    return f"{month.month}월" if month.year == now.year else f"{month.year}년 {month.month}월"


def available_months(guild_users: Dict[str, dict], now: datetime, limit: int = 25) -> List[str]:
    """기록이 있는 달(YYYY-MM)을 최신순으로. 이번 달은 기록이 없어도 항상 포함. 드롭다운 최대 25개."""
    months = {month_key(now)}
    for user_data in guild_users.values():
        for key in user_data or {}:
            if len(key) == 10 and key[4] == "-" and key[7] == "-" and key[:4].isdigit():
                months.add(key[:7])
    return sorted(months, reverse=True)[:limit]


def _day_entries(user_data: dict, prefix: str = "") -> Iterable[dict]:
    for key, value in user_data.items():
        if not key.startswith("_") and key.startswith(prefix) and isinstance(value, dict):
            yield value


# ---------------------------------------------------------------------------- 순위 계산
def build_rank_rows(
    guild_users: Dict[str, dict],
    date_key: str,
    live_voice_seconds: Dict[str, int],
    name_of: Callable[[str], str],
) -> List[RankRow]:
    """오늘 활동이 있는 멤버를 음성 시간 → 채팅 수 순으로 정렬한다.

    live_voice_seconds: 아직 음성 채널에 있는 멤버의 오늘 진행 중인 초 (저장값에 더함).
    """
    user_ids = set(guild_users) | {uid for uid, sec in live_voice_seconds.items() if sec > 0}
    rows: List[RankRow] = []
    for user_id in user_ids:
        day = (guild_users.get(user_id) or {}).get(date_key) or {}
        voice = int(day.get("voice_seconds", 0)) + int(live_voice_seconds.get(user_id, 0))
        messages = int(day.get("messages", 0))
        voice_messages = int(day.get("voice_messages", 0))
        if voice <= 0 and messages <= 0 and voice_messages <= 0 and not day.get("voice_joins"):
            continue
        rows.append(RankRow(user_id, name_of(user_id), voice, messages, voice_messages))
    rows.sort(key=lambda r: (-r.voice_seconds, -(r.messages + r.voice_messages), r.name.lower()))
    return rows


def build_total_rows(
    guild_users: Dict[str, dict],
    in_guild: Callable[[str], bool],
    live_voice_seconds: Dict[str, int],
    live_mute_seconds: Dict[str, int],
    name_of: Callable[[str], str],
    date_prefix: str = "",
) -> List[TotalRow]:
    """서버에 지금 있는 멤버의 기간 통계. 음성 시간 → 채팅 수 → 입장 횟수 순.

    date_prefix: 날짜 키 접두사로 기간을 고른다 (예: "2026-12-" = 12월). 비우면 전체 기간.
    live_*: 아직 끝나지 않은 음성·음소거 구간 중 그 기간에 해당하는 초 (저장값에 더함).
    """
    user_ids = set(guild_users) | set(live_voice_seconds) | set(live_mute_seconds)
    rows: List[TotalRow] = []
    for user_id in user_ids:
        if not in_guild(user_id):
            continue
        totals = {"voice_joins": 0, "voice_seconds": 0, "voice_messages": 0, "messages": 0, "user_voice_mute": 0}
        for day in _day_entries(guild_users.get(user_id) or {}, date_prefix):
            for field in totals:
                totals[field] += int(day.get(field, 0))
        totals["voice_seconds"] += int(live_voice_seconds.get(user_id, 0))
        totals["user_voice_mute"] += int(live_mute_seconds.get(user_id, 0))
        if not any(totals.values()):
            continue
        rows.append(
            TotalRow(
                user_id=user_id,
                name=name_of(user_id),
                voice_joins=totals["voice_joins"],
                voice_seconds=totals["voice_seconds"],
                voice_messages=totals["voice_messages"],
                messages=totals["messages"],
                mute_seconds=totals["user_voice_mute"],
            )
        )
    rows.sort(
        key=lambda r: (-r.voice_seconds, -(r.voice_messages + r.messages), -r.voice_joins, r.name.lower())
    )
    return rows


def total_joins_today(guild_users: Dict[str, dict], date_key: str) -> int:
    return sum(int(((data or {}).get(date_key) or {}).get("voice_joins", 0)) for data in guild_users.values())


def iter_voice_members(guild: discord.Guild) -> Iterable[tuple]:
    for channel in list(guild.voice_channels) + list(guild.stage_channels):
        for member in channel.members:
            if not member.bot:
                yield channel, member


# ---------------------------------------------------------------------------- 칸별 텍스트
def build_today_text(
    now: datetime,
    voice_rows: List[VoiceRow],
    rank_rows: List[RankRow],
    total_joins: int,
) -> str:
    lines = [f"## 📊 오늘의 활동 ({date_label(now)})", f"### 🎙️ 지금 음성 채널 ({len(voice_rows)}명)"]
    if not voice_rows:
        lines.append("지금 음성 채널에 아무도 없습니다.")
    for row in voice_rows[:BOARD_MAX_VOICE_ROWS]:
        parts = [f"• **{_escape(row.name)}** — {_escape(row.channel_name)}"]
        if row.server_mute:
            parts.append("🔈 서버 음소거")
        elif row.self_mute:
            parts.append("🔇 마이크 끔")
        if row.joined_at is not None:
            parts.append(f"{discord.utils.format_dt(row.joined_at, 'R')} 입장")
        lines.append(" · ".join(parts))
    if len(voice_rows) > BOARD_MAX_VOICE_ROWS:
        lines.append(f"-# 외 {len(voice_rows) - BOARD_MAX_VOICE_ROWS}명")

    total_voice = sum(r.voice_seconds for r in rank_rows)
    total_messages = sum(r.messages for r in rank_rows)
    total_voice_messages = sum(r.voice_messages for r in rank_rows)
    lines.append(
        f"\n오늘 합계: 활동 {len(rank_rows)}명 · 음성 {format_duration(total_voice)} · "
        f"입장 {total_joins:,}회 · 메시지 {total_messages:,}개 · 음성채팅 {total_voice_messages:,}개"
    )
    return clip("\n".join(lines), TODAY_TEXT_LIMIT)


def _page_text(
    header: Sequence[str],
    rows: Sequence,
    page: int,
    line_of: Callable[[int, object], str],
    empty_text: str,
    limit: int,
) -> str:
    page = clamp_page(page, len(rows))
    pages = page_count(len(rows))
    start = page * PAGE_SIZE
    lines = list(header)
    if not rows:
        lines.append(empty_text)
    for index, row in enumerate(rows[start : start + PAGE_SIZE], start=start):
        lines.append(line_of(index, row))
    if pages > 1:
        lines.append(f"-# {page + 1} / {pages} 페이지 · 전체 {len(rows)}명")
    return clip("\n".join(lines), limit)


def build_rank_text(rank_rows: List[RankRow], page: int = 0) -> str:
    """오늘 활동 순위 page(0부터). 순위 번호는 페이지를 넘어도 이어진다."""

    def line_of(index: int, row: RankRow) -> str:
        stats = [f"음성 {format_duration(row.voice_seconds)}"]
        if row.messages:
            stats.append(f"메시지 {row.messages:,}")
        if row.voice_messages:
            stats.append(f"음성채팅 {row.voice_messages:,}")
        return f"{_badge(index)} **{_escape(row.name)}** — {' · '.join(stats)}"

    return _page_text(
        ["## 🏆 오늘 활동 순위", "-# 음성 시간 → 채팅 수 순"],
        rank_rows,
        page,
        line_of,
        "아직 오늘 활동한 멤버가 없습니다.",
        TODAY_RANK_TEXT_LIMIT,
    )


def build_total_text(
    total_rows: List[TotalRow],
    month: datetime,
    page: int = 0,
    now: Optional[datetime] = None,
) -> str:
    """month(그 달 아무 시각) 통계 순위 page(0부터). 다섯 항목을 0이어도 모두 보여 준다.

    now: 이번 달인지 판단용 (기본 month와 같음 = 이번 달).
    """
    now = now or month
    is_current = month_key(month) == month_key(now)
    note = "매월 1일 새로 집계" if is_current else "지난 달 기록"

    def line_of(index: int, row: TotalRow) -> str:
        return (
            f"{_badge(index)} **{_escape(row.name)}**\n"
            f"-# 입장 {row.voice_joins:,}회 · 음성 {format_duration(row.voice_seconds)} · "
            f"음성채팅 {row.voice_messages:,}개 · 메시지 {row.messages:,}개 · "
            f"음소거 {format_duration(row.mute_seconds)}"
        )

    return _page_text(
        [
            f"## 📈 전체 통계 순위 ({month_title(month, now)})",
            f"-# {month_range_label(month)} · 지금 서버에 있는 멤버 · 음성 시간 순 · {note}",
        ],
        total_rows,
        page,
        line_of,
        f"{'아직 ' if is_current else ''}{month_title(month, now)}에 기록된 활동이 없습니다.",
        TOTAL_RANK_TEXT_LIMIT,
    )


# ---------------------------------------------------------------------------- 버튼
def _get_cog(interaction: discord.Interaction):
    return interaction.client.get_cog("ActivityTracker")


class BoardIslandButton(
    discord.ui.DynamicItem[discord.ui.Button],
    template=r"activity:board:island",
):
    def __init__(self) -> None:
        super().__init__(
            discord.ui.Button(
                label="아일랜드 입장하기",
                emoji="🏝️",
                style=discord.ButtonStyle.primary,
                custom_id="activity:board:island",
            )
        )

    @classmethod
    async def from_custom_id(cls, interaction: discord.Interaction, item: discord.ui.Button, match):
        return cls()

    async def callback(self, interaction: discord.Interaction) -> None:
        cog = _get_cog(interaction)
        if cog is None:
            await interaction.response.send_message("아일랜드를 준비 중입니다. 잠시 후 다시 눌러 주세요.", ephemeral=True)
            return
        await cog.handle_board_island(interaction)


class BoardRefreshButton(
    discord.ui.DynamicItem[discord.ui.Button],
    template=r"activity:board:refresh",
):
    """재시작 후에도 동작하는 새로고침 버튼. 누구나 누를 수 있고 서버마다 재사용 대기가 있다."""

    def __init__(self) -> None:
        super().__init__(
            discord.ui.Button(
                label="새로고침",
                emoji="🔄",
                style=discord.ButtonStyle.secondary,
                custom_id="activity:board:refresh",
            )
        )

    @classmethod
    async def from_custom_id(cls, interaction: discord.Interaction, item: discord.ui.Button, match):
        return cls()

    async def callback(self, interaction: discord.Interaction) -> None:
        cog = _get_cog(interaction)
        if cog is None:
            await interaction.response.defer()
            return
        await cog.handle_board_refresh(interaction)


class BoardPageButton(
    discord.ui.DynamicItem[discord.ui.Button],
    template=r"activity:board:(?P<section>today|total):(?P<direction>prev|next)",
):
    """순위 박스의 ◀ ▶ — 현황판 메시지 자체의 페이지를 넘긴다 (모두에게 같은 페이지)."""

    def __init__(self, section: str, direction: str, disabled: bool = False) -> None:
        super().__init__(
            discord.ui.Button(
                emoji="◀️" if direction == "prev" else "▶️",
                style=discord.ButtonStyle.secondary,
                custom_id=f"activity:board:{section}:{direction}",
                disabled=disabled,
            )
        )
        self.section = section
        self.direction = direction

    @classmethod
    async def from_custom_id(cls, interaction: discord.Interaction, item: discord.ui.Button, match):
        return cls(match["section"], match["direction"])

    async def callback(self, interaction: discord.Interaction) -> None:
        cog = _get_cog(interaction)
        if cog is None:
            await interaction.response.defer()
            return
        await cog.handle_board_page(interaction, self.section, -1 if self.direction == "prev" else 1)


class BoardMonthSelect(
    discord.ui.DynamicItem[discord.ui.Select],
    template=r"activity:board:month",
):
    """📈 박스의 월 선택 — 현황판 메시지 자체를 고른 달의 통계로 바꾼다 (모두에게 공통)."""

    def __init__(self, select: discord.ui.Select) -> None:
        super().__init__(select)

    @classmethod
    def build(cls, months: Sequence[str], selected: str, now: datetime) -> "BoardMonthSelect":
        options = []
        for key in months:
            month = parse_month_key(key, now.tzinfo)
            if month is None:
                continue
            label = f"{month.year}년 {month.month}월"
            if key == month_key(now):
                label += " (이번 달)"
            options.append(discord.SelectOption(label=label, value=key, default=key == selected, emoji="📅"))
        return cls(
            discord.ui.Select(
                custom_id="activity:board:month",
                placeholder="📅 볼 달 선택",
                options=options,
                min_values=1,
                max_values=1,
            )
        )

    @classmethod
    async def from_custom_id(cls, interaction: discord.Interaction, item: discord.ui.Select, match):
        return cls(item)

    async def callback(self, interaction: discord.Interaction) -> None:
        cog = _get_cog(interaction)
        values = self.item.values
        if cog is None or not values:
            await interaction.response.defer()
            return
        await cog.handle_board_month(interaction, values[0])


def _page_row(section: str, page: int, total_rows: int) -> discord.ui.ActionRow:
    page = clamp_page(page, total_rows)
    return discord.ui.ActionRow(
        BoardPageButton(section, "prev", disabled=page <= 0),
        BoardPageButton(section, "next", disabled=page >= page_count(total_rows) - 1),
    )


# ---------------------------------------------------------------------------- 화면
def build_board_view(
    now: datetime,
    voice_rows: List[VoiceRow],
    rank_rows: List[RankRow],
    total_rows: List[TotalRow],
    total_joins: int,
    pages: Optional[Dict[str, int]] = None,
    total_month: Optional[datetime] = None,
    months: Optional[Sequence[str]] = None,
) -> discord.ui.LayoutView:
    """total_month: 📈 박스가 보여 주는 달 (기본 이번 달). months: 월 선택지 (기본 이번 달만)."""
    pages = pages or {}
    today_page = clamp_page(pages.get(SECTION_TODAY, 0), len(rank_rows))
    total_page = clamp_page(pages.get(SECTION_TOTAL, 0), len(total_rows))
    total_month = total_month or now
    months = list(months or [month_key(now)])

    view = discord.ui.LayoutView(timeout=None)
    view.add_item(
        discord.ui.Container(
            discord.ui.TextDisplay(content=build_today_text(now, voice_rows, rank_rows, total_joins)),
            accent_colour=TODAY_COLOR,
        )
    )
    view.add_item(
        discord.ui.Container(
            discord.ui.TextDisplay(content=build_rank_text(rank_rows, today_page)),
            _page_row(SECTION_TODAY, today_page, len(rank_rows)),
            accent_colour=RANK_COLOR,
        )
    )
    view.add_item(
        discord.ui.Container(
            discord.ui.TextDisplay(content=build_total_text(total_rows, total_month, total_page, now)),
            discord.ui.ActionRow(BoardMonthSelect.build(months, month_key(total_month), now)),
            _page_row(SECTION_TOTAL, total_page, len(total_rows)),
            accent_colour=TOTAL_COLOR,
        )
    )
    view.add_item(
        discord.ui.Container(
            discord.ui.TextDisplay(
                content="## 🏝️ 먼종별 아일랜드\n공개 음성 채널마다 섬이 생겨요. 내 배와 친구들이 정박한 섬을 찾아보세요."
            ),
            discord.ui.ActionRow(BoardIslandButton()),
            accent_colour=ISLAND_COLOR,
        )
    )
    view.add_item(discord.ui.ActionRow(BoardRefreshButton()))
    view.add_item(
        discord.ui.TextDisplay(
            content=(
                f"-# 마지막 갱신 {discord.utils.format_dt(now, 'T')} · 활동이 생기면 자동으로 바뀝니다. "
                f"넘긴 페이지·고른 달은 {int(BOARD_PAGE_RESET_SECONDS // 60)}분 뒤 처음(이번 달 1페이지)으로 돌아갑니다."
            )
        )
    )
    return view
