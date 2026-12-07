"""실시간 활동 현황판 — 고정 채널 메시지 1개를 두 칸(오늘의 활동 / 오늘 활동 순위)으로 보여 준다.

화면 계산은 순수 함수로 두고(테스트 용이), 메시지 게시·수정은 ActivityTracker Cog가 맡는다.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from typing import Callable, Dict, Iterable, List, Optional

import discord

BOARD_KEY = "_live_board"
BOARD_DEBOUNCE_SECONDS = 5.0  # 이 시간 안에 몰린 변동은 한 번만 수정
BOARD_REFRESH_COOLDOWN = 10.0  # 새로고침 버튼 서버 전체 재사용 대기
BOARD_IDLE_REFRESH_SECONDS = 300.0  # 음성에 사람이 있으면 변동이 없어도 이 간격으로 시간 갱신
BOARD_MAX_VOICE_ROWS = 25
BOARD_MAX_RANK_ROWS = 20  # 순위 한 페이지 인원 (현황판은 항상 1페이지)
PAGER_TIMEOUT = 600.0  # 나만 보기 순위 창 버튼 유지 시간
TOP_TEXT_LIMIT = 1700
BOTTOM_TEXT_LIMIT = 1900  # 메시지 전체 텍스트 4000자 제한 안에서 두 칸을 나눠 쓴다

TODAY_COLOR = discord.Colour.green()
RANK_COLOR = discord.Colour.gold()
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
    user_id: str
    name: str
    voice_seconds: int
    messages: int
    voice_messages: int


def format_duration(total_seconds: int) -> str:
    hours, remainder = divmod(max(0, int(total_seconds)), 3600)
    minutes = remainder // 60
    if hours:
        return f"{hours}시간 {minutes}분"
    if minutes:
        return f"{minutes}분"
    return "1분 미만" if total_seconds > 0 else "0분"


def clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def date_label(moment: datetime) -> str:
    return f"{moment.month}월 {moment.day}일 ({WEEKDAYS[moment.weekday()]}), KST"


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


def _escape(name: str) -> str:
    return discord.utils.escape_markdown(name)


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
        f"입장 {total_joins}회 · 메시지 {total_messages}개 · 음성채팅 {total_voice_messages}개"
    )
    return clip("\n".join(lines), TOP_TEXT_LIMIT)


def page_count(total_rows: int) -> int:
    return max(1, math.ceil(total_rows / BOARD_MAX_RANK_ROWS))


def clamp_page(page: int, total_rows: int) -> int:
    return max(0, min(page, page_count(total_rows) - 1))


def build_rank_text(rank_rows: List[RankRow], page: int = 0) -> str:
    """page(0부터)에 해당하는 20명. 순위 번호는 페이지를 넘어도 이어진다."""
    page = clamp_page(page, len(rank_rows))
    pages = page_count(len(rank_rows))
    start = page * BOARD_MAX_RANK_ROWS
    lines = ["## 🏆 오늘 활동 순위", "-# 음성 시간 → 채팅 수 순"]
    if not rank_rows:
        lines.append("아직 오늘 활동한 멤버가 없습니다.")
    for index, row in enumerate(rank_rows[start : start + BOARD_MAX_RANK_ROWS], start=start):
        badge = MEDALS[index] if index < len(MEDALS) else f"`{index + 1:>2}`"
        stats = [f"음성 {format_duration(row.voice_seconds)}"]
        if row.messages:
            stats.append(f"메시지 {row.messages}")
        if row.voice_messages:
            stats.append(f"음성채팅 {row.voice_messages}")
        lines.append(f"{badge} **{_escape(row.name)}** — {' · '.join(stats)}")
    if pages > 1:
        lines.append(f"-# {page + 1} / {pages} 페이지 · 전체 {len(rank_rows)}명")
    return clip("\n".join(lines), BOTTOM_TEXT_LIMIT)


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
        cog = interaction.client.get_cog("ActivityTracker")
        if cog is None:
            await interaction.response.send_message("❌ 활동 집계 모듈이 아직 준비되지 않았습니다.", ephemeral=True)
            return
        await cog.handle_board_refresh(interaction)


class BoardNextButton(
    discord.ui.DynamicItem[discord.ui.Button],
    template=r"activity:board:next",
):
    """현황판의 ▶ — 누른 사람에게만 21위부터 보이는 순위 창을 연다 (현황판은 그대로)."""

    def __init__(self, disabled: bool = False) -> None:
        super().__init__(
            discord.ui.Button(
                emoji="▶️",
                style=discord.ButtonStyle.secondary,
                custom_id="activity:board:next",
                disabled=disabled,
            )
        )

    @classmethod
    async def from_custom_id(cls, interaction: discord.Interaction, item: discord.ui.Button, match):
        return cls()

    async def callback(self, interaction: discord.Interaction) -> None:
        cog = interaction.client.get_cog("ActivityTracker")
        if cog is None:
            await interaction.response.send_message("❌ 활동 집계 모듈이 아직 준비되지 않았습니다.", ephemeral=True)
            return
        await cog.handle_rank_pager(interaction)


class RankPagerView(discord.ui.LayoutView):
    """나만 보기 순위 창. 넘길 때마다 최신 순위를 다시 계산한다."""

    def __init__(self, rows_provider: Callable[[], List[RankRow]], page: int) -> None:
        super().__init__(timeout=PAGER_TIMEOUT)
        self.rows_provider = rows_provider
        rows = rows_provider()
        self.page = clamp_page(page, len(rows))
        pages = page_count(len(rows))

        prev_button = discord.ui.Button(emoji="◀️", style=discord.ButtonStyle.secondary, disabled=self.page == 0)
        next_button = discord.ui.Button(
            emoji="▶️", style=discord.ButtonStyle.secondary, disabled=self.page >= pages - 1
        )
        prev_button.callback = self._go(-1)
        next_button.callback = self._go(1)

        self.add_item(
            discord.ui.Container(
                discord.ui.TextDisplay(content=build_rank_text(rows, self.page)),
                accent_colour=RANK_COLOR,
            )
        )
        self.add_item(discord.ui.ActionRow(prev_button, next_button))
        self.add_item(discord.ui.TextDisplay(content="-# 나에게만 보이는 순위입니다. 넘길 때마다 최신 순위로 바뀝니다."))

    def _go(self, step: int):
        async def callback(interaction: discord.Interaction) -> None:
            view = RankPagerView(self.rows_provider, self.page + step)
            await interaction.response.edit_message(view=view, allowed_mentions=NO_MENTIONS)

        return callback


def build_board_view(
    now: datetime,
    voice_rows: List[VoiceRow],
    rank_rows: List[RankRow],
    total_joins: int,
) -> discord.ui.LayoutView:
    view = discord.ui.LayoutView(timeout=None)
    view.add_item(
        discord.ui.Container(
            discord.ui.TextDisplay(content=build_today_text(now, voice_rows, rank_rows, total_joins)),
            accent_colour=TODAY_COLOR,
        )
    )
    view.add_item(
        discord.ui.Container(
            discord.ui.TextDisplay(content=build_rank_text(rank_rows)),
            accent_colour=RANK_COLOR,
        )
    )
    has_more = page_count(len(rank_rows)) > 1
    view.add_item(
        discord.ui.ActionRow(
            # 현황판은 항상 1페이지라 ◀는 잠가 둔다 (화살표 위치를 나만 보기 창과 맞춤)
            discord.ui.Button(
                emoji="◀️", style=discord.ButtonStyle.secondary, custom_id="activity:board:prev", disabled=True
            ),
            BoardNextButton(disabled=not has_more),
            BoardRefreshButton(),
        )
    )
    footer = f"-# 마지막 갱신 {discord.utils.format_dt(now, 'T')} · 활동이 생기면 자동으로 바뀌고, 🔄로 바로 최신화할 수 있습니다."
    if has_more:
        footer += f" ▶를 누르면 {BOARD_MAX_RANK_ROWS + 1}위부터 나에게만 보입니다."
    view.add_item(discord.ui.TextDisplay(content=footer))
    return view


def total_joins_today(guild_users: Dict[str, dict], date_key: str) -> int:
    return sum(int(((data or {}).get(date_key) or {}).get("voice_joins", 0)) for data in guild_users.values())


def iter_voice_members(guild: discord.Guild) -> Iterable[tuple]:
    for channel in list(guild.voice_channels) + list(guild.stage_channels):
        for member in channel.members:
            if not member.bot:
                yield channel, member
