from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional, Sequence

import discord
from discord import app_commands
from discord.ext import commands

from team.balance import (
    BalanceOption,
    BalancePlayer,
    BalanceResult,
    build_options,
    parse_team_format,
)
from team.rating import (
    POSITION_LABELS,
    POSITIONS,
    TIER_LABELS,
    TIERS,
    RatedPlayer,
    compute_skill,
    team_elo_updates,
)
from team.store import (
    MATCH_CANCELLED,
    MATCH_PENDING,
    MATCH_RECORDED,
    MATCH_UNDONE,
    ScrimStore,
    is_ranked,
)

FORMAT_PRESETS: List[tuple] = [
    ("2:2", [2, 2]),
    ("3:3", [3, 3]),
    ("4:4", [4, 4]),
    ("5:5", [5, 5]),
    ("2:2:2:2", [2, 2, 2, 2]),
]

VIEW_TIMEOUT = 1800.0
CONFIRM_TIMEOUT = 60.0
BOARD_MAX_ROWS = 40
BOARD_DEBOUNCE_SECONDS = 1.5

MODE_RANDOM = "random"
MODE_BALANCE = "balance"

TEAM_EMOJIS = ("🔵", "🔴", "🟢", "🟡", "🟣", "🟠", "⚪", "🟤")
TWO_TEAM_NAMES = ("블루팀", "레드팀")
MEDALS = ("🥇", "🥈", "🥉")
NO_MENTIONS = discord.AllowedMentions.none()

TIER_CHOICES = [app_commands.Choice(name=TIER_LABELS[tier], value=tier) for tier in TIERS]
POSITION_CHOICES = [
    app_commands.Choice(name=POSITION_LABELS[position], value=position) for position in POSITIONS
]


# ---------------------------------------------------------------------------- 공용 도우미
def section_separator() -> discord.ui.Separator:
    return discord.ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small)


def team_title(index: int, total: int) -> str:
    if total == 2:
        return f"{TEAM_EMOJIS[index]} {TWO_TEAM_NAMES[index]}"
    letter = chr(ord("A") + index) if index < 26 else str(index + 1)
    return f"{TEAM_EMOJIS[index % len(TEAM_EMOJIS)]} {letter}팀"


def tier_text(tier: Optional[str]) -> str:
    return TIER_LABELS.get(tier, "미등록") if tier else "미등록"


def delta_text(delta: int) -> str:
    return f"+{delta}" if delta > 0 else str(delta)


TEXT_DISPLAY_LIMIT = 3900


def clip(text: str, limit: int = TEXT_DISPLAY_LIMIT) -> str:
    """메시지 하나의 텍스트 제한(4000자)을 넘지 않게 자른다."""
    return text if len(text) <= limit else text[: limit - 1] + "…"


def odds_bar(probability: float, width: int = 10) -> str:
    filled = max(0, min(width, round(probability * width)))
    return "▰" * filled + "▱" * (width - filled)


def is_manager(user: discord.abc.User) -> bool:
    permissions = getattr(user, "guild_permissions", None)
    return bool(permissions and permissions.manage_guild)


def discord_time(moment: Optional[datetime] = None, style: str = "f") -> str:
    moment = moment or discord.utils.utcnow()
    return discord.utils.format_dt(moment, style)


def disable_all(view: discord.ui.BaseView) -> None:
    for item in view.walk_children():
        if isinstance(item, (discord.ui.Button, discord.ui.Select)):
            item.disabled = True


async def expire_layout(view: discord.ui.LayoutView) -> None:
    """시간이 지난 화면의 버튼을 잠그고 안내를 붙인다."""
    message = getattr(view, "message", None)
    if message is None:
        return
    disable_all(view)
    view.add_item(
        discord.ui.TextDisplay(
            content="-# ⏱️ 시간이 지나 만료되었습니다. `/팀정하기`를 다시 실행해 주세요."
        )
    )
    try:
        # 상호작용 토큰은 15분이면 만료되므로 봇 토큰으로 채널 메시지를 직접 수정한다
        await message.channel.get_partial_message(message.id).edit(view=view)
    except (discord.HTTPException, AttributeError):
        pass


def get_cog(interaction: discord.Interaction) -> Optional["TeamFormation"]:
    client = interaction.client
    if isinstance(client, commands.Bot):
        cog = client.get_cog("TeamFormation")
        if isinstance(cog, TeamFormation):
            return cog
    return None


# ---------------------------------------------------------------------------- 팀 정하기 설정
FORMAT_AUTO = "auto"
FORMAT_CUSTOM = "custom"
MODE_KEY_BALANCE = "balance"
MODE_KEY_BALANCE_POSITIONS = "balance_positions"
MODE_KEY_RANDOM = "random"
MEMBERS_PER_PAGE = 25  # 드롭다운 한 개에 넣을 수 있는 최대 항목 수(전체 인원 제한 아님, 페이지로 넘김)

FORMAT_OPTIONS = [
    (FORMAT_AUTO, "자동 2팀", "고른 인원을 둘로 나눔 (10명 → 5:5, 9명 → 5:4)"),
    *[(label, label, f"총 {sum(sizes)}명") for label, sizes in FORMAT_PRESETS],
    (FORMAT_CUSTOM, "직접 입력", "3:3:2처럼 직접 적기"),
]
MODE_OPTIONS = [
    (MODE_KEY_BALANCE, "⚖️ 밸런스", "티어·내전 포인트로 실력을 맞춘 3안"),
    (MODE_KEY_BALANCE_POSITIONS, "⚖️ 밸런스 + 포지션", "/티어등록 1·2지망까지 반영 (2팀, 한 팀 5명 이하)"),
    (MODE_KEY_RANDOM, "🎲 랜덤", "실력과 상관없이 무작위로 섞기"),
]


@dataclass
class SetupState:
    """팀 정하기에서 고른 값. 결과 화면의 '설정 바꾸기'와 '같은 멤버로 새 판'에서 그대로 이어 쓴다."""

    member_ids: List[int] = field(default_factory=list)
    format_key: str = FORMAT_AUTO
    custom_text: str = ""
    mode_key: str = MODE_KEY_BALANCE
    ranked: bool = True  # True: 승패가 내전 포인트에 반영, False: 친선전(포인트 없음)

    @property
    def mode(self) -> str:
        return MODE_RANDOM if self.mode_key == MODE_KEY_RANDOM else MODE_BALANCE

    @property
    def use_positions(self) -> bool:
        return self.mode_key == MODE_KEY_BALANCE_POSITIONS

    def copy(self) -> "SetupState":
        return SetupState(list(self.member_ids), self.format_key, self.custom_text, self.mode_key, self.ranked)


def ranked_text(ranked: bool) -> str:
    return "🏆 내전 (포인트 반영)" if ranked else "🎉 친선전 (포인트 없음)"


def resolve_format(state: SetupState, count: int) -> tuple:
    """(sizes, label) 또는 (None, 오류 문구)."""
    custom = state.custom_text.strip()
    if state.format_key == FORMAT_CUSTOM or custom:
        if not custom:
            return None, "팀 구성을 '직접 입력'으로 골랐다면 `3:3:2`처럼 구성을 적어 주세요."
        sizes = parse_team_format(custom)
        if sizes is None:
            return None, "직접 입력은 `3:3:2`처럼 2팀 이상을 `:`로 구분해 주세요(팀당 1~50명)."
        return sizes, ":".join(str(size) for size in sizes)
    if state.format_key == FORMAT_AUTO:
        if count < 2:
            return None, "참가자를 2명 이상 골라 주세요."
        first = (count + 1) // 2
        sizes = [first, count - first]
        return sizes, f"{sizes[0]}:{sizes[1]}"
    for label, sizes in FORMAT_PRESETS:
        if label == state.format_key:
            return list(sizes), label
    return None, "팀 구성을 다시 골라 주세요."


def state_from_format(label: Optional[str]) -> tuple:
    """저장된 구성 문자열 → (format_key, custom_text)."""
    if label and any(label == preset for preset, _ in FORMAT_PRESETS):
        return label, ""
    return FORMAT_CUSTOM, label or ""


def voice_member_ids(member: discord.Member) -> List[int]:
    """주최자가 있는 음성 채널의 일반 멤버(주최자 맨 앞). 음성 채널에 없으면 빈 목록."""
    channel = member.voice.channel if member.voice else None
    if channel is None:
        return []
    ids = [m.id for m in channel.members if not m.bot]
    if member.id in ids:
        ids.remove(member.id)
        ids.insert(0, member.id)
    return ids


async def fetch_human_members(guild: discord.Guild) -> List[discord.Member]:
    """서버의 현재 멤버 전체(봇 제외), 이름순."""
    if guild.chunked:
        members = [member for member in guild.members if not member.bot]
    else:
        members = [member async for member in guild.fetch_members(limit=None) if not member.bot]
    members.sort(key=lambda member: member.display_name.casefold())
    return members


class CustomFormatModal(discord.ui.Modal, title="팀 구성 직접 입력"):
    format_input = discord.ui.TextInput(
        label="팀 구성",
        placeholder="예: 3:3:2 또는 2:2:2:2",
        max_length=50,
        required=True,
    )

    def __init__(self, parent_view: "TeamFormationView") -> None:
        super().__init__()
        self.parent_view = parent_view
        if parent_view.setup.custom_text:
            self.format_input.default = parent_view.setup.custom_text

    async def on_submit(self, interaction: discord.Interaction) -> None:
        sizes = parse_team_format(self.format_input.value)
        if sizes is None:
            await interaction.response.send_message(
                "❌ 올바른 형식이 아닙니다. 2팀 이상을 `:`로 구분된 양의 정수(팀당 1~50명)로 입력해 주세요.\n"
                "예: `3:3:2`, `2:2:2:2`",
                ephemeral=True,
            )
            return
        self.parent_view.setup.format_key = FORMAT_CUSTOM
        self.parent_view.setup.custom_text = ":".join(str(size) for size in sizes)
        await self.parent_view.refresh(interaction)


class MemberSearchModal(discord.ui.Modal, title="멤버 검색"):
    search_input = discord.ui.TextInput(
        label="닉네임 또는 사용자명",
        placeholder="검색할 이름 (비우면 전체 멤버)",
        max_length=100,
        required=False,
    )

    def __init__(self, parent_view: "TeamFormationView") -> None:
        super().__init__()
        self.parent_view = parent_view
        if parent_view.query:
            self.search_input.default = parent_view.query

    async def on_submit(self, interaction: discord.Interaction) -> None:
        self.parent_view.set_query(self.search_input.value or "")
        await self.parent_view.refresh(interaction)


# ---------------------------------------------------------------------------- 주최자 전용 화면 기반
class HostOnlyLayout(discord.ui.LayoutView):
    """주최자와 서버 관리자만 조작할 수 있고, 시간이 지나면 버튼을 잠그는 화면."""

    def __init__(self, cog: "TeamFormation", guild: discord.Guild, host: discord.Member) -> None:
        super().__init__(timeout=VIEW_TIMEOUT)
        self.cog = cog
        self.guild = guild
        self.host = host
        self.message: Optional[discord.Message] = None

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id == self.host.id or is_manager(interaction.user):
            return True
        await interaction.response.send_message(
            f"❌ 이 팀 정하기는 주최자 **{self.host.display_name}**님(또는 서버 관리자)만 조작할 수 있습니다.",
            ephemeral=True,
        )
        return False

    async def on_timeout(self) -> None:
        await expire_layout(self)


# ---------------------------------------------------------------------------- 팀 정하기 화면 (메시지 하나 안에서 모두 처리)
class TeamFormationView(HostOnlyLayout):
    """팀 구성·방식 드롭다운과 서버 전체 멤버 목록(25명씩 페이지)을 한 메시지에 담는다.

    모든 선택은 이 메시지를 그 자리에서 고치므로 새 메시지·알림이 생기지 않는다.
    새로 올라오는 것은 오류 안내(나만 보기)뿐이다.
    """

    def __init__(
        self,
        cog: "TeamFormation",
        guild: discord.Guild,
        host: discord.Member,
        members: List[discord.Member],
        setup: Optional[SetupState] = None,
    ) -> None:
        super().__init__(cog, guild, host)
        self.members = members
        self.member_by_id = {member.id: member for member in members}
        self.setup = setup.copy() if setup else SetupState()
        self.setup.member_ids = [m for m in dict.fromkeys(self.setup.member_ids) if m in self.member_by_id]
        self.query = ""
        self.filtered = members
        self.page = 0
        self.rebuild_items()

    # ---------------------------------------------------------------- 상태
    def set_query(self, query: str) -> None:
        self.query = query.strip()
        needle = self.query.casefold()
        if not needle:
            self.filtered = self.members
        else:
            self.filtered = [
                member
                for member in self.members
                if needle in member.display_name.casefold()
                or needle in member.name.casefold()
                or (member.global_name is not None and needle in member.global_name.casefold())
            ]
        self.page = 0

    @property
    def total_pages(self) -> int:
        return max(1, (len(self.filtered) + MEMBERS_PER_PAGE - 1) // MEMBERS_PER_PAGE)

    def page_members(self) -> List[discord.Member]:
        start = self.page * MEMBERS_PER_PAGE
        return self.filtered[start : start + MEMBERS_PER_PAGE]

    def _status_text(self) -> str:
        count = len(self.setup.member_ids)
        sizes, label = resolve_format(self.setup, count)
        mode_label = next(text for key, text, _ in MODE_OPTIONS if key == self.setup.mode_key)
        if sizes is None:
            format_text = "자동 2팀" if self.setup.format_key == FORMAT_AUTO else "⚠️ 구성을 정해 주세요"
            need_text = f"**{count}명** 선택"
        else:
            format_text = f"**{label}**" + (" (자동)" if self.setup.format_key == FORMAT_AUTO else "")
            need = sum(sizes)
            if count == need:
                need_text = f"**{count}명** 선택 · ✅ 팀 나누기 가능"
            elif count < need:
                need_text = f"**{count}명** 선택 · ⚠️ **{need - count}명** 더 필요"
            else:
                need_text = f"**{count}명** 선택 · ⚠️ **{count - need}명** 초과"

        lines = [f"구성 {format_text} · 방식 **{mode_label}** · **{ranked_text(self.setup.ranked)}**", need_text]
        if self.setup.member_ids:
            mentions = " ".join(f"<@{member_id}>" for member_id in self.setup.member_ids)
            lines.append(clip(mentions, 1500))
        return "\n".join(lines)

    # ---------------------------------------------------------------- 화면
    def rebuild_items(self) -> None:
        self.clear_items()
        self.page = min(self.page, self.total_pages - 1)

        self.add_item(
            discord.ui.Section(
                "## 🎮 팀 정하기",
                f"주최: **{self.host.display_name}**",
                accessory=discord.ui.Thumbnail(self.host.display_avatar.url),
            )
        )

        ranked_row = discord.ui.ActionRow()
        for value, label, emoji in ((True, "내전 (포인트 반영)", "🏆"), (False, "친선전 (포인트 없음)", "🎉")):
            selected = self.setup.ranked == value
            button = discord.ui.Button(
                label=label,
                emoji=emoji,
                style=(
                    (discord.ButtonStyle.success if value else discord.ButtonStyle.primary)
                    if selected
                    else discord.ButtonStyle.secondary
                ),
            )
            button.callback = self._make_ranked_callback(value)
            ranked_row.add_item(button)
        self.add_item(ranked_row)

        self.add_item(discord.ui.TextDisplay(content=self._status_text()))

        format_row = discord.ui.ActionRow()
        format_select = discord.ui.Select(
            placeholder="팀 구성",
            options=[
                discord.SelectOption(
                    label=(f"직접 입력: {self.setup.custom_text}" if value == FORMAT_CUSTOM and self.setup.custom_text else label),
                    value=value,
                    description=description,
                    default=value == self.setup.format_key,
                )
                for value, label, description in FORMAT_OPTIONS
            ],
            min_values=1,
            max_values=1,
        )
        format_select.callback = self._format_callback
        format_row.add_item(format_select)
        self.add_item(format_row)

        mode_row = discord.ui.ActionRow()
        mode_select = discord.ui.Select(
            placeholder="나누는 방식",
            options=[
                discord.SelectOption(label=label, value=value, description=description, default=value == self.setup.mode_key)
                for value, label, description in MODE_OPTIONS
            ],
            min_values=1,
            max_values=1,
        )
        mode_select.callback = self._mode_callback
        mode_row.add_item(mode_select)
        self.add_item(mode_row)

        self.add_item(section_separator())

        query_text = f"`{self.query}` 검색 결과" if self.query else "서버 전체 멤버"
        self.add_item(
            discord.ui.TextDisplay(
                content=(
                    f"**👥 멤버 선택** · {query_text} **{len(self.filtered)}명** · "
                    f"페이지 **{self.page + 1}/{self.total_pages}**\n"
                    "-# 목록을 열어 여러 명을 한 번에 체크하세요. 다른 페이지에서 고른 멤버도 유지됩니다."
                )
            )
        )

        page = self.page_members()
        if page:
            member_row = discord.ui.ActionRow()
            selected = set(self.setup.member_ids)
            member_select = discord.ui.Select(
                placeholder=f"멤버 선택 ({self.page + 1}/{self.total_pages} 페이지)",
                options=[
                    discord.SelectOption(
                        label=member.display_name[:100],
                        value=str(member.id),
                        description=self._member_description(member)[:100],
                        default=member.id in selected,
                    )
                    for member in page
                ],
                min_values=0,
                max_values=len(page),
            )
            member_select.callback = self._make_member_callback([member.id for member in page])
            member_row.add_item(member_select)
            self.add_item(member_row)
        else:
            self.add_item(
                discord.ui.TextDisplay(content="검색 결과가 없습니다. 다른 이름으로 검색하거나 **검색 해제**를 눌러 주세요.")
            )

        nav_row = discord.ui.ActionRow()
        previous = discord.ui.Button(label="이전", emoji="◀", style=discord.ButtonStyle.secondary, disabled=self.page <= 0)
        previous.callback = self._previous_callback
        nav_row.add_item(previous)
        following = discord.ui.Button(
            label="다음", emoji="▶", style=discord.ButtonStyle.secondary, disabled=self.page >= self.total_pages - 1
        )
        following.callback = self._next_callback
        nav_row.add_item(following)
        search = discord.ui.Button(label="검색", emoji="🔍", style=discord.ButtonStyle.secondary)
        search.callback = self._search_callback
        nav_row.add_item(search)
        clear_search = discord.ui.Button(label="검색 해제", style=discord.ButtonStyle.secondary, disabled=not self.query)
        clear_search.callback = self._clear_search_callback
        nav_row.add_item(clear_search)
        voice = discord.ui.Button(label="음성 채널 인원", emoji="🎙️", style=discord.ButtonStyle.secondary)
        voice.callback = self._voice_callback
        nav_row.add_item(voice)
        self.add_item(nav_row)

        self.add_item(section_separator())

        action_row = discord.ui.ActionRow()
        split = discord.ui.Button(
            label="팀 나누기",
            emoji="🎲" if self.setup.mode_key == MODE_KEY_RANDOM else "⚖️",
            style=discord.ButtonStyle.primary,
        )
        split.callback = self._split_callback
        action_row.add_item(split)
        custom = discord.ui.Button(label="구성 직접 입력", emoji="✏️", style=discord.ButtonStyle.secondary)
        custom.callback = self._custom_callback
        action_row.add_item(custom)
        clear = discord.ui.Button(label="선택 해제", style=discord.ButtonStyle.secondary, disabled=not self.setup.member_ids)
        clear.callback = self._clear_callback
        action_row.add_item(clear)
        reset = discord.ui.Button(label="초기화", emoji="🔄", style=discord.ButtonStyle.danger)
        reset.callback = self._reset_callback
        action_row.add_item(reset)
        self.add_item(action_row)

        self.add_item(
            discord.ui.TextDisplay(
                content=f"-# 주최자·서버 관리자만 조작할 수 있습니다 · {int(VIEW_TIMEOUT // 60)}분 동안 사용이 없으면 만료"
            )
        )

    def _member_description(self, member: discord.Member) -> str:
        tier = self.cog.store.player(self.guild.id, member.id)["tier"]
        return f"{tier_text(tier)} · @{member.name}"

    async def refresh(self, interaction: discord.Interaction) -> None:
        self.rebuild_items()
        await interaction.response.edit_message(view=self)

    # ---------------------------------------------------------------- 동작
    async def _format_callback(self, interaction: discord.Interaction) -> None:
        value = (interaction.data or {}).get("values", [FORMAT_AUTO])[0]
        if value == FORMAT_CUSTOM:
            await interaction.response.send_modal(CustomFormatModal(self))
            return
        self.setup.format_key = value
        self.setup.custom_text = ""
        await self.refresh(interaction)

    async def _mode_callback(self, interaction: discord.Interaction) -> None:
        self.setup.mode_key = (interaction.data or {}).get("values", [MODE_KEY_BALANCE])[0]
        await self.refresh(interaction)

    def _make_ranked_callback(self, ranked: bool):
        async def callback(interaction: discord.Interaction) -> None:
            self.setup.ranked = ranked
            await self.refresh(interaction)

        return callback

    def _make_member_callback(self, page_ids: List[int]):
        async def callback(interaction: discord.Interaction) -> None:
            chosen = [int(value) for value in (interaction.data or {}).get("values", [])]
            page_set = set(page_ids)
            kept = [member_id for member_id in self.setup.member_ids if member_id not in page_set or member_id in chosen]
            added = [member_id for member_id in chosen if member_id not in kept]
            self.setup.member_ids = kept + added
            await self.refresh(interaction)

        return callback

    async def _previous_callback(self, interaction: discord.Interaction) -> None:
        self.page = max(0, self.page - 1)
        await self.refresh(interaction)

    async def _next_callback(self, interaction: discord.Interaction) -> None:
        self.page = min(self.total_pages - 1, self.page + 1)
        await self.refresh(interaction)

    async def _search_callback(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_modal(MemberSearchModal(self))

    async def _clear_search_callback(self, interaction: discord.Interaction) -> None:
        self.set_query("")
        await self.refresh(interaction)

    async def _custom_callback(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_modal(CustomFormatModal(self))

    async def _voice_callback(self, interaction: discord.Interaction) -> None:
        clicker = self.guild.get_member(interaction.user.id)
        ids = voice_member_ids(clicker) if clicker else []
        ids = [member_id for member_id in ids if member_id in self.member_by_id]
        if not ids:
            await interaction.response.send_message(
                "❌ 먼저 음성 채널에 들어간 뒤 눌러 주세요. 지금 들어가 있는 음성 채널의 인원을 참가자에 더합니다.",
                ephemeral=True,
            )
            return
        self.setup.member_ids = list(dict.fromkeys(self.setup.member_ids + ids))
        await self.refresh(interaction)

    async def _clear_callback(self, interaction: discord.Interaction) -> None:
        self.setup.member_ids = []
        await self.refresh(interaction)

    async def _reset_callback(self, interaction: discord.Interaction) -> None:
        self.setup = SetupState()
        self.set_query("")
        await self.refresh(interaction)

    async def _split_callback(self, interaction: discord.Interaction) -> None:
        # 그사이 서버를 나간 멤버는 뺀다
        self.setup.member_ids = [m for m in self.setup.member_ids if self.guild.get_member(m) is not None or not self.guild.chunked]
        count = len(self.setup.member_ids)
        sizes, label = resolve_format(self.setup, count)
        if sizes is None:
            await interaction.response.send_message(f"❌ {label}", ephemeral=True)
            return
        if sum(sizes) != count:
            await interaction.response.send_message(
                f"❌ **{label}** 구성은 **{sum(sizes)}명**이 필요한데 지금 **{count}명**을 골랐습니다.",
                ephemeral=True,
            )
            return

        await interaction.response.defer()
        ordered = self.cog.ordered_ids(self.setup.member_ids, self.host.id)
        try:
            result = await self.cog.compute(
                self.guild, ordered, sizes, mode=self.setup.mode, use_positions=self.setup.use_positions
            )
        except ValueError as exc:
            await interaction.followup.send(f"❌ 팀을 나누지 못했습니다.\n`{exc}`", ephemeral=True)
            return

        result_view = TeamResultView(
            self.cog,
            self.guild,
            self.host,
            setup=self.setup.copy(),
            team_sizes=sizes,
            format_label=label,
            selected_ids=ordered,
            result=result,
            members=self.members,
        )
        result_view.message = self.message or interaction.message
        self.stop()
        await interaction.edit_original_response(view=result_view)


# ---------------------------------------------------------------------------- 팀 결과 화면
class TeamResultView(HostOnlyLayout):
    def __init__(
        self,
        cog: "TeamFormation",
        guild: discord.Guild,
        host: discord.Member,
        *,
        setup: SetupState,
        team_sizes: List[int],
        format_label: str,
        selected_ids: List[int],
        result: BalanceResult,
        members: Optional[List[discord.Member]] = None,
    ) -> None:
        super().__init__(cog, guild, host)
        self.members = members
        self.apply(setup, team_sizes, format_label, selected_ids, result)

    def apply(
        self,
        setup: SetupState,
        team_sizes: List[int],
        format_label: str,
        selected_ids: List[int],
        result: BalanceResult,
    ) -> None:
        self.setup = setup
        self.team_sizes = team_sizes
        self.format_label = format_label
        self.mode = setup.mode
        self.use_positions = setup.use_positions
        self.selected_ids = selected_ids
        self.result = result
        self.pick = 0
        self.rebuild_items()

    @property
    def option(self) -> BalanceOption:
        return self.result.options[self.pick]

    def _result_text(self) -> str:
        option = self.option
        total = len(option.teams)
        header = "## ⚖️ 팀 밸런스 결과" if self.mode == MODE_BALANCE else "## 🎲 팀 배정 결과"
        summary = (
            f"**{self.format_label}** · {sum(self.team_sizes)}명 · **{ranked_text(self.setup.ranked)}** · "
            f"주최 **{self.host.display_name}**"
        )
        if self.mode == MODE_BALANCE:
            summary += (
                f" · {len(self.result.options)}안 중 **{self.pick + 1}안** "
                f"({self.result.method} {self.result.evaluated:,}개)"
            )
        lines = [header, summary]
        for note in self.result.notes:
            lines.append(f"-# ℹ️ {note}")

        unregistered = [
            self.cog.display_name(self.guild, int(member.user_id))
            for team in option.teams
            for member in team.members
            if not self.cog.store.player(self.guild.id, member.user_id)["tier"]
        ]
        if self.mode == MODE_BALANCE and unregistered:
            lines.append(
                f"⚠️ 티어 미등록 {len(unregistered)}명({', '.join(unregistered)})은 실력값 1000으로 계산했습니다. "
                "`/티어등록`으로 등록할 수 있습니다."
            )

        if total == 2 and option.win_probability is not None:
            probability = option.win_probability
            detail = f"전력차 {round(option.power_diff)}"
            if self.result.used_positions:
                detail += f" · 포지션 비용 {option.position_cost}"
            lines.append(
                f"🔵 **{round(probability * 100)}%** {odds_bar(probability)} "
                f"**{100 - round(probability * 100)}%** 🔴 · {detail}"
            )
        elif total > 2:
            lines.append(f"팀 평균 최대-최소 차 {round(option.power_diff)}")

        for index, team in enumerate(option.teams):
            team_lines = []
            for member in team.members:
                player = self.cog.store.player(self.guild.id, member.user_id)
                prefix = f"`{POSITION_LABELS[member.position]}` " if member.position else ""
                suffix = f" · {tier_text(player['tier'])}"
                if self.mode == MODE_BALANCE:
                    suffix += f" {self.cog.skill_of(self.guild.id, member.user_id)}"
                if member.preference == "second":
                    suffix += " · 2지망"
                elif member.preference == "other":
                    suffix += " · 지망 외"
                team_lines.append(f"• {prefix}<@{member.user_id}>{suffix}")
            lines.append(
                f"### {team_title(index, total)} · 평균 {round(team.skill_avg)}\n" + "\n".join(team_lines)
            )
        return "\n".join(lines)

    def rebuild_items(self) -> None:
        self.clear_items()
        self.add_item(discord.ui.TextDisplay(content=clip(self._result_text())))
        self.add_item(section_separator())

        if self.mode == MODE_BALANCE and len(self.result.options) > 1:
            option_row = discord.ui.ActionRow()
            for index, option in enumerate(self.result.options):
                button = discord.ui.Button(
                    label=f"{index + 1}안 · 차 {round(option.power_diff)}",
                    style=discord.ButtonStyle.primary if index == self.pick else discord.ButtonStyle.secondary,
                )
                button.callback = self._make_pick_callback(index)
                option_row.add_item(button)
            self.add_item(option_row)

        action_row = discord.ui.ActionRow()
        reshuffle = discord.ui.Button(
            label="다시 섞기" if self.mode == MODE_RANDOM else "랜덤으로 섞기",
            emoji="🔀" if self.mode == MODE_RANDOM else "🎲",
            style=discord.ButtonStyle.secondary,
        )
        reshuffle.callback = self._reshuffle_callback
        action_row.add_item(reshuffle)
        edit = discord.ui.Button(label="설정 바꾸기", emoji="⚙️", style=discord.ButtonStyle.primary)
        edit.callback = self._edit_setup_callback
        action_row.add_item(edit)
        confirm = discord.ui.Button(label="이 팀으로 확정", emoji="✅", style=discord.ButtonStyle.success)
        confirm.callback = self._confirm_callback
        action_row.add_item(confirm)
        self.add_item(action_row)

        if len(self.team_sizes) != 2:
            note = "3팀 이상 구성은 승패를 기록하지 않고 확정만 합니다."
        elif self.setup.ranked:
            note = "확정하면 승패 버튼이 생기고, 결과를 누르면 내전 포인트에 반영됩니다."
        else:
            note = "친선전이라 승패를 눌러도 내전 포인트·전적에는 반영되지 않습니다. '설정 바꾸기'에서 내전으로 바꿀 수 있습니다."
        self.add_item(
            discord.ui.TextDisplay(
                content=f"-# {note} · {int(VIEW_TIMEOUT // 60)}분 동안 사용이 없으면 만료"
            )
        )

    def _make_pick_callback(self, index: int):
        async def callback(interaction: discord.Interaction) -> None:
            self.pick = index
            self.rebuild_items()
            await interaction.response.edit_message(view=self)

        return callback

    async def _reshuffle_callback(self, interaction: discord.Interaction) -> None:
        self.mode = MODE_RANDOM
        self.result = await self.cog.compute(
            self.guild, self.selected_ids, self.team_sizes, mode=MODE_RANDOM, use_positions=False
        )
        self.pick = 0
        self.rebuild_items()
        await interaction.response.edit_message(view=self)

    async def _edit_setup_callback(self, interaction: discord.Interaction) -> None:
        """같은 메시지를 팀 정하기 화면으로 되돌린다(고른 값 유지, 새 메시지 없음)."""
        state = self.setup.copy()
        state.member_ids = list(self.selected_ids)
        members = self.members
        if members is None:
            await interaction.response.defer()
            members = await fetch_human_members(self.guild)
        formation = TeamFormationView(self.cog, self.guild, self.host, members, state)
        formation.message = self.message or interaction.message
        self.stop()
        if interaction.response.is_done():
            await interaction.edit_original_response(view=formation)
        else:
            await interaction.response.edit_message(view=formation)

    async def _confirm_callback(self, interaction: discord.Interaction) -> None:
        option = self.option
        if len(option.teams) == 2:
            match = await self.cog.store.create_match(
                self.guild.id,
                host_id=self.host.id,
                format_label=self.format_label,
                mode=self.mode,
                teams=[
                    [
                        {"user_id": member.user_id, "position": member.position}
                        for member in team.members
                    ]
                    for team in option.teams
                ],
                channel_id=interaction.channel_id,
                message_id=interaction.message.id if interaction.message else None,
                ranked=self.setup.ranked,
            )
            view = build_match_view(self.cog, self.guild, match)
        else:
            view = discord.ui.LayoutView(timeout=None)
            view.add_item(
                discord.ui.TextDisplay(
                    content=clip(self._result_text()).replace(
                        "## ⚖️ 팀 밸런스 결과", "## ✅ 팀 확정"
                    ).replace("## 🎲 팀 배정 결과", "## ✅ 팀 확정")
                )
            )
            view.add_item(
                discord.ui.TextDisplay(
                    content=f"-# {self.host.display_name}님이 확정했습니다 · {discord_time()}"
                )
            )
        self.stop()
        await interaction.response.edit_message(view=view)


# ---------------------------------------------------------------------------- 확정된 경기 메시지 (재시작 후에도 동작)
def build_match_view(cog: "TeamFormation", guild: discord.Guild, match: dict) -> discord.ui.LayoutView:
    view = discord.ui.LayoutView(timeout=None)
    status = match.get("status")
    match_id = int(match["id"])
    total = len(match["teams"])
    changes = match.get("elo_changes") or {}
    ranked = is_ranked(match)
    kind = "내전" if ranked else "친선전"

    if status == MATCH_PENDING:
        header = f"## ✅ {kind} 확정 · #{match_id}"
        sub = (
            "경기가 끝나면 주최자나 서버 관리자가 이긴 팀을 눌러 주세요. 내전 포인트에 바로 반영됩니다."
            if ranked
            else "경기가 끝나면 이긴 팀을 눌러 주세요. 친선전이라 내전 포인트·전적에는 반영되지 않습니다."
        )
    elif status == MATCH_RECORDED:
        header = f"## {'🏆' if ranked else '🎉'} {kind} 결과 · #{match_id}"
        sub = f"{team_title(int(match['winner']), total)} **승리** · 기록 <@{match.get('recorded_by')}>"
    elif status == MATCH_UNDONE:
        header = f"## ↩️ 기록이 취소된 {kind} · #{match_id}"
        sub = "서버 관리자가 이 경기의 결과 기록을 되돌렸습니다. 포인트도 원래대로 돌아갔습니다."
    else:
        header = f"## ❌ 취소된 {kind} · #{match_id}"
        sub = "결과를 기록하지 않고 취소했습니다."

    lines = [header, f"**{match.get('format')}** · {ranked_text(ranked)} · 주최 <@{match.get('host_id')}>", sub]
    for index, team in enumerate(match["teams"]):
        won = status == MATCH_RECORDED and int(match["winner"]) == index
        team_lines = []
        for slot in team:
            user_id = str(slot["user_id"])
            position = slot.get("position")
            prefix = f"`{POSITION_LABELS[position]}` " if position else ""
            change = changes.get(user_id)
            if change and status == MATCH_RECORDED:
                after = int(change["before"]) + int(change["delta"])
                suffix = f" · **{delta_text(int(change['delta']))}** → {after}점"
            else:
                suffix = f" · {tier_text(cog.store.player(guild.id, user_id)['tier'])}"
            team_lines.append(f"• {prefix}<@{user_id}>{suffix}")
        lines.append(f"### {team_title(index, total)}{' 🏆' if won else ''}\n" + "\n".join(team_lines))
    view.add_item(discord.ui.TextDisplay(content=clip("\n".join(lines))))
    view.add_item(section_separator())

    row = discord.ui.ActionRow()
    if status == MATCH_PENDING:
        for index in range(total):
            row.add_item(MatchWinButton(match_id, index))
        row.add_item(MatchCancelButton(match_id))
    else:
        row.add_item(MatchRematchButton(match_id))
    view.add_item(row)
    footer = f"-# 내전 #{match_id} · 시즌 {match.get('season', 1)}" if ranked else f"-# 친선전 #{match_id} · 포인트 미반영"
    view.add_item(discord.ui.TextDisplay(content=footer))
    return view


class MatchWinButton(
    discord.ui.DynamicItem[discord.ui.Button],
    template=r"scrim:win:(?P<match_id>[0-9]+):(?P<team>[0-9]+)",
):
    def __init__(self, match_id: int, team: int) -> None:
        super().__init__(
            discord.ui.Button(
                label=f"{TWO_TEAM_NAMES[team] if team < 2 else chr(65 + team) + '팀'} 승리",
                emoji=TEAM_EMOJIS[team % len(TEAM_EMOJIS)],
                style=discord.ButtonStyle.primary if team == 0 else discord.ButtonStyle.danger,
                custom_id=f"scrim:win:{match_id}:{team}",
            )
        )
        self.match_id = match_id
        self.team = team

    @classmethod
    async def from_custom_id(cls, interaction: discord.Interaction, item: discord.ui.Button, match):
        return cls(int(match["match_id"]), int(match["team"]))

    async def callback(self, interaction: discord.Interaction) -> None:
        cog = get_cog(interaction)
        if cog is not None:
            await cog.handle_win(interaction, self.match_id, self.team)


class MatchCancelButton(
    discord.ui.DynamicItem[discord.ui.Button],
    template=r"scrim:cancel:(?P<match_id>[0-9]+)",
):
    def __init__(self, match_id: int) -> None:
        super().__init__(
            discord.ui.Button(
                label="경기 취소",
                emoji="❌",
                style=discord.ButtonStyle.secondary,
                custom_id=f"scrim:cancel:{match_id}",
            )
        )
        self.match_id = match_id

    @classmethod
    async def from_custom_id(cls, interaction: discord.Interaction, item: discord.ui.Button, match):
        return cls(int(match["match_id"]))

    async def callback(self, interaction: discord.Interaction) -> None:
        cog = get_cog(interaction)
        if cog is not None:
            await cog.handle_cancel(interaction, self.match_id)


class MatchRematchButton(
    discord.ui.DynamicItem[discord.ui.Button],
    template=r"scrim:again:(?P<match_id>[0-9]+)",
):
    def __init__(self, match_id: int) -> None:
        super().__init__(
            discord.ui.Button(
                label="같은 멤버로 새 판",
                emoji="🔁",
                style=discord.ButtonStyle.primary,
                custom_id=f"scrim:again:{match_id}",
            )
        )
        self.match_id = match_id

    @classmethod
    async def from_custom_id(cls, interaction: discord.Interaction, item: discord.ui.Button, match):
        return cls(int(match["match_id"]))

    async def callback(self, interaction: discord.Interaction) -> None:
        cog = get_cog(interaction)
        if cog is not None:
            await cog.handle_rematch(interaction, self.match_id)


# ---------------------------------------------------------------------------- 확인 버튼 (비공개)
class ConfirmView(discord.ui.View):
    def __init__(self, owner_id: int, confirm_label: str) -> None:
        super().__init__(timeout=CONFIRM_TIMEOUT)
        self.owner_id = owner_id
        self.value: Optional[bool] = None
        self.interaction: Optional[discord.Interaction] = None
        self.confirm_button.label = confirm_label

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return interaction.user.id == self.owner_id

    @discord.ui.button(label="확인", style=discord.ButtonStyle.danger)
    async def confirm_button(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        self.value = True
        self.interaction = interaction
        self.stop()

    @discord.ui.button(label="그만두기", style=discord.ButtonStyle.secondary)
    async def cancel_button(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        self.value = False
        self.interaction = interaction
        self.stop()


# ---------------------------------------------------------------------------- Cog
class TeamFormation(commands.Cog):
    def __init__(self, bot: commands.Bot, guild_id: Optional[str] = None) -> None:
        self.bot = bot
        self.guild_id = guild_id
        self.store = ScrimStore()
        self._record_locks: Dict[int, asyncio.Lock] = {}
        self._board_tasks: Dict[int, asyncio.Task] = {}
        self._board_dirty: Dict[int, bool] = {}

    async def cog_load(self) -> None:
        self.store.load()
        self.bot.add_dynamic_items(MatchWinButton, MatchCancelButton, MatchRematchButton)
        print(f"내전 모듈 로드 완료 (저장 경로: {self.store.filepath})")

    async def cog_unload(self) -> None:
        self.bot.remove_dynamic_items(MatchWinButton, MatchCancelButton, MatchRematchButton)
        for task in self._board_tasks.values():
            task.cancel()

    def _target_guild_ok(self, guild: Optional[discord.Guild]) -> bool:
        if guild is None:
            return False
        if self.guild_id is None:
            return True
        return str(guild.id) == str(self.guild_id)

    async def _guard_guild(self, interaction: discord.Interaction) -> Optional[discord.Guild]:
        if interaction.guild is None:
            await interaction.response.send_message("❌ 서버에서만 사용할 수 있습니다.", ephemeral=True)
            return None
        if not self._target_guild_ok(interaction.guild):
            await interaction.response.send_message("❌ 이 서버에서는 사용할 수 없습니다.", ephemeral=True)
            return None
        return interaction.guild

    # ---------------------------------------------------------------- 계산
    def display_name(self, guild: discord.Guild, user_id: int) -> str:
        member = guild.get_member(int(user_id))
        if member is not None:
            return member.display_name
        stored = self.store.player(guild.id, user_id).get("name")
        return stored or str(user_id)

    def skill_of(self, guild_id: int, user_id: int | str) -> int:
        player = self.store.player(guild_id, user_id)
        games = self.store.games_of(player)
        return compute_skill(int(player["elo"]) if games else None, games, player["tier"])

    @staticmethod
    def ordered_ids(selected_ids: Sequence[int], host_id: int) -> List[int]:
        """주최자를 맨 앞에, 나머지는 선택 순서대로(같은 입력이면 같은 결과)."""
        ids = list(dict.fromkeys(selected_ids))
        if host_id in ids:
            ids.remove(host_id)
            ids.insert(0, host_id)
        return ids

    async def compute(
        self,
        guild: discord.Guild,
        member_ids: Sequence[int],
        sizes: Sequence[int],
        *,
        mode: str,
        use_positions: bool,
    ) -> BalanceResult:
        players = []
        for member_id in member_ids:
            player = self.store.player(guild.id, member_id)
            players.append(
                BalancePlayer(
                    user_id=str(member_id),
                    skill=self.skill_of(guild.id, member_id),
                    preferred=tuple(player.get("positions") or ()),
                )
            )
        return await asyncio.to_thread(
            build_options,
            players,
            list(sizes),
            mode=mode,
            use_positions=use_positions,
            positions=POSITIONS,
        )

    def _member_filter(self, guild: discord.Guild):
        if not guild.chunked:
            return None
        return lambda user_id: guild.get_member(user_id) is not None

    def current_ranks(self, guild: discord.Guild) -> Dict[str, int]:
        rows = self.store.ranking(guild.id, self._member_filter(guild))
        return {row["user_id"]: index + 1 for index, row in enumerate(rows)}

    def _lock(self, guild_id: int) -> asyncio.Lock:
        lock = self._record_locks.get(guild_id)
        if lock is None:
            lock = asyncio.Lock()
            self._record_locks[guild_id] = lock
        return lock

    def _can_manage_match(self, user: discord.abc.User, match: dict) -> bool:
        return str(user.id) == str(match.get("host_id")) or is_manager(user)

    # ---------------------------------------------------------------- 경기 버튼
    async def handle_win(self, interaction: discord.Interaction, match_id: int, team: int) -> None:
        guild = interaction.guild
        if guild is None:
            return
        match = self.store.get_match(guild.id, match_id)
        if match is None:
            await interaction.response.send_message("❌ 이 경기 기록을 찾을 수 없습니다.", ephemeral=True)
            return
        if not self._can_manage_match(interaction.user, match):
            await interaction.response.send_message(
                f"❌ 결과는 주최자 <@{match.get('host_id')}>님이나 서버 관리자만 기록할 수 있습니다.",
                ephemeral=True,
                allowed_mentions=NO_MENTIONS,
            )
            return
        if len(match["teams"]) != 2 or team not in (0, 1):
            await interaction.response.send_message("❌ 2팀 경기만 결과를 기록할 수 있습니다.", ephemeral=True)
            return

        async with self._lock(guild.id):
            match = self.store.get_match(guild.id, match_id)
            if match is None:
                await interaction.response.send_message("❌ 이 경기 기록을 찾을 수 없습니다.", ephemeral=True)
                return
            if match.get("status") != MATCH_PENDING:
                await interaction.response.edit_message(view=build_match_view(self, guild, match))
                await interaction.followup.send("ℹ️ 이미 처리된 경기입니다.", ephemeral=True)
                return
            ranked = is_ranked(match)
            if ranked:
                ranks_before = self.current_ranks(guild)
                teams = [
                    [RatedPlayer(row["user_id"], row["elo"], row["games"]) for row in rows]
                    for rows in self.store.rated_inputs(guild.id, match)
                ]
                changes = team_elo_updates(teams, team)
            else:
                changes = []  # 친선전: 승리 팀만 기록
            match = await self.store.record_result(
                guild.id,
                match_id,
                winner=team,
                changes=changes,
                recorded_by=interaction.user.id,
            )
            if ranked:
                await self.store.update_board_state(
                    guild.id, previous_ranks=ranks_before, last_match_id=match_id
                )

        await interaction.response.edit_message(view=build_match_view(self, guild, match))
        if ranked:
            self.schedule_board_update(guild)

    async def handle_cancel(self, interaction: discord.Interaction, match_id: int) -> None:
        guild = interaction.guild
        if guild is None:
            return
        match = self.store.get_match(guild.id, match_id)
        if match is None:
            await interaction.response.send_message("❌ 이 경기 기록을 찾을 수 없습니다.", ephemeral=True)
            return
        if not self._can_manage_match(interaction.user, match):
            await interaction.response.send_message(
                "❌ 주최자나 서버 관리자만 경기를 취소할 수 있습니다.", ephemeral=True
            )
            return
        async with self._lock(guild.id):
            current = self.store.get_match(guild.id, match_id)
            if current is not None and current.get("status") == MATCH_PENDING:
                match = await self.store.cancel_match(guild.id, match_id)
            elif current is not None:
                match = current
        await interaction.response.edit_message(view=build_match_view(self, guild, match))

    async def handle_rematch(self, interaction: discord.Interaction, match_id: int) -> None:
        guild = interaction.guild
        if guild is None or not isinstance(interaction.user, discord.Member):
            return
        match = self.store.get_match(guild.id, match_id)
        if match is None:
            await interaction.response.send_message("❌ 이 경기 기록을 찾을 수 없습니다.", ephemeral=True)
            return
        ids = [int(slot["user_id"]) for team in match["teams"] for slot in team]
        sizes = [len(team) for team in match["teams"]]
        format_key, custom_text = state_from_format(
            match.get("format") or ":".join(str(size) for size in sizes)
        )
        if match.get("mode") == MODE_RANDOM:
            mode_key = MODE_KEY_RANDOM
        elif any(slot.get("position") for team in match["teams"] for slot in team):
            mode_key = MODE_KEY_BALANCE_POSITIONS
        else:
            mode_key = MODE_KEY_BALANCE
        state = SetupState(
            member_ids=[member_id for member_id in ids if guild.get_member(member_id) is not None],
            format_key=format_key,
            custom_text=custom_text,
            mode_key=mode_key,
            ranked=is_ranked(match),
        )
        await self.open_formation(interaction, interaction.user, state)

    async def open_formation(
        self,
        interaction: discord.Interaction,
        host: discord.Member,
        state: SetupState,
    ) -> None:
        """팀 정하기 메시지 하나를 올린다. 멤버 목록을 불러오는 동안 응답 시간이 지나지 않게 먼저 defer."""
        await interaction.response.defer()
        try:
            members = await fetch_human_members(interaction.guild)
        except discord.HTTPException as exc:
            await interaction.followup.send(f"❌ 서버 멤버 목록을 불러오지 못했습니다.\n`{exc}`", ephemeral=True)
            return
        if not members:
            await interaction.followup.send("❌ 선택할 수 있는 일반 멤버가 없습니다.", ephemeral=True)
            return
        view = TeamFormationView(self, interaction.guild, host, members, state)
        view.message = await interaction.followup.send(view=view, allowed_mentions=NO_MENTIONS, wait=True)

    # ---------------------------------------------------------------- 랭킹 채널
    def build_ranking_view(self, guild: discord.Guild, *, for_board: bool) -> discord.ui.LayoutView:
        view = discord.ui.LayoutView(timeout=None)
        rows = self.store.ranking(guild.id, self._member_filter(guild))
        guild_data = self.store.guild(guild.id)
        board = self.store.ranking_board(guild.id) or {}
        previous = board.get("previous_ranks")  # {}도 유효(첫 경기 전 순위 없음 → 모두 🆕)
        last_match = None
        if board.get("last_match_id") is not None:
            candidate = self.store.get_match(guild.id, int(board["last_match_id"]))
            if candidate and candidate.get("status") == MATCH_RECORDED:
                last_match = candidate
        last_changes = (last_match or {}).get("elo_changes") or {}

        lines = [
            "## 🏆 내전 랭킹",
            f"시즌 {guild_data['season']} · 포인트 순 · 1판 이상 · 서버 현재 멤버",
        ]
        if not rows:
            lines.append("\n아직 기록된 경기가 없습니다. `/팀정하기`로 팀을 나누고 확정한 뒤 이긴 팀을 눌러 주세요.")
        for index, row in enumerate(rows[:BOARD_MAX_ROWS]):
            rank = index + 1
            badge = MEDALS[index] if index < len(MEDALS) else f"`{rank:>2}`"
            move = ""
            if previous is not None:
                before = previous.get(row["user_id"])
                if before is None:
                    move = " 🆕"
                elif before > rank:
                    move = f" ▲{before - rank}"
                elif before < rank:
                    move = f" ▼{rank - before}"
            games = int(row["wins"]) + int(row["losses"])
            rate = round(int(row["wins"]) / games * 100) if games else 0
            change = last_changes.get(row["user_id"])
            delta = f" ({delta_text(int(change['delta']))})" if change else ""
            name = self.display_name(guild, int(row["user_id"]))
            lines.append(
                f"{badge}{move} **{discord.utils.escape_markdown(name)}** · {tier_text(row['tier'])} — "
                f"**{row['elo']}**점{delta} · {row['wins']}승 {row['losses']}패 · {rate}%"
            )
        if len(rows) > BOARD_MAX_ROWS:
            lines.append(f"-# 외 {len(rows) - BOARD_MAX_ROWS}명은 `/내전랭킹`으로 확인할 수 있습니다.")
        if last_match is not None:
            total = len(last_match["teams"])
            lines.append(
                f"\n최근 경기: #{last_match['id']} · {last_match.get('format')} · "
                f"{team_title(int(last_match['winner']), total)} 승리"
            )
        view.add_item(discord.ui.TextDisplay(content=clip("\n".join(lines))))
        footer = f"-# 마지막 갱신 {discord_time()}"
        if for_board:
            footer += " · 결과가 기록되면 이 메시지가 자동으로 바뀝니다."
        view.add_item(discord.ui.TextDisplay(content=footer))
        return view

    def schedule_board_update(self, guild: discord.Guild) -> None:
        """짧은 시간에 여러 번 요청되면 모아서 한 번만 수정한다."""
        if self.store.ranking_board(guild.id) is None:
            return
        self._board_dirty[guild.id] = True
        task = self._board_tasks.get(guild.id)
        if task is not None and not task.done():
            return
        self._board_tasks[guild.id] = asyncio.create_task(self._board_worker(guild))

    async def _board_worker(self, guild: discord.Guild) -> None:
        while self._board_dirty.get(guild.id):
            self._board_dirty[guild.id] = False
            await asyncio.sleep(BOARD_DEBOUNCE_SECONDS)
            try:
                await self.refresh_board(guild)
            except Exception as exc:  # 랭킹 갱신 실패가 결과 기록을 막지 않게 한다
                print(f"내전 랭킹 채널 갱신 실패 (guild={guild.id}): {exc}")

    async def refresh_board(self, guild: discord.Guild) -> Optional[discord.Message]:
        board = self.store.ranking_board(guild.id)
        if board is None:
            return None
        channel = guild.get_channel(int(board["channel_id"]))
        if not isinstance(channel, discord.TextChannel):
            print(f"내전 랭킹 채널을 찾을 수 없습니다 (guild={guild.id}, channel={board['channel_id']})")
            return None
        view = self.build_ranking_view(guild, for_board=True)
        message_id = board.get("message_id")
        if message_id:
            try:
                return await channel.get_partial_message(int(message_id)).edit(
                    view=view, allowed_mentions=NO_MENTIONS
                )
            except discord.NotFound:
                pass  # 지워졌으면 새로 올린다
        message = await channel.send(view=view, allowed_mentions=NO_MENTIONS)
        try:
            await message.pin(reason="내전 랭킹 고정")
        except discord.HTTPException:
            pass
        await self.store.set_ranking_board(guild.id, channel.id, message.id)
        return message

    # ---------------------------------------------------------------- 명령
    @app_commands.command(name="팀정하기", description="팀 구성·방식과 참가자를 골라 랜덤 또는 실력 밸런스로 팀을 나눕니다.")
    async def team_formation(self, interaction: discord.Interaction) -> None:
        guild = await self._guard_guild(interaction)
        if guild is None:
            return
        host = interaction.user
        if not isinstance(host, discord.Member):
            await interaction.response.send_message("❌ 멤버 정보를 확인할 수 없습니다.", ephemeral=True)
            return

        await self.open_formation(interaction, host, SetupState(member_ids=voice_member_ids(host)))

    @app_commands.command(name="티어등록", description="내전 팀 밸런스에 쓸 티어와 선호 포지션을 등록합니다.")
    @app_commands.rename(tier="티어", position1="포지션1", position2="포지션2", member="멤버")
    @app_commands.describe(
        tier="현재 솔로랭크 티어",
        position1="1지망 포지션 (선택)",
        position2="2지망 포지션 (선택)",
        member="다른 멤버를 등록할 때 선택 (서버 관리자만)",
    )
    @app_commands.choices(tier=TIER_CHOICES, position1=POSITION_CHOICES, position2=POSITION_CHOICES)
    async def register_tier(
        self,
        interaction: discord.Interaction,
        tier: app_commands.Choice[str],
        position1: Optional[app_commands.Choice[str]] = None,
        position2: Optional[app_commands.Choice[str]] = None,
        member: Optional[discord.Member] = None,
    ) -> None:
        guild = await self._guard_guild(interaction)
        if guild is None:
            return
        target = member or interaction.user
        if not isinstance(target, discord.Member):
            await interaction.response.send_message("❌ 멤버 정보를 확인할 수 없습니다.", ephemeral=True)
            return
        if target.bot:
            await interaction.response.send_message("❌ 봇은 등록할 수 없습니다.", ephemeral=True)
            return
        if target.id != interaction.user.id and not is_manager(interaction.user):
            await interaction.response.send_message(
                "❌ 다른 멤버의 티어는 서버 관리자만 등록할 수 있습니다.", ephemeral=True
            )
            return

        positions = [choice.value for choice in (position1, position2) if choice is not None]
        if len(positions) == 2 and positions[0] == positions[1]:
            await interaction.response.send_message(
                "❌ 1지망과 2지망을 서로 다른 포지션으로 골라 주세요.", ephemeral=True
            )
            return

        await self.store.set_profile(
            guild.id, target.id, name=target.display_name, tier=tier.value, positions=positions
        )
        position_text = (
            " · ".join(f"{index + 1}지망 {POSITION_LABELS[p]}" for index, p in enumerate(positions))
            or "포지션 미지정"
        )
        await interaction.response.send_message(
            f"✅ **{target.display_name}**님의 티어를 **{TIER_LABELS[tier.value]}**로 등록했습니다. ({position_text})\n"
            f"팀 밸런스 실력값: **{self.skill_of(guild.id, target.id)}**",
            ephemeral=True,
        )
        self.schedule_board_update(guild)

    @app_commands.command(name="내전랭킹", description="내전 포인트 순위를 봅니다.")
    async def ranking(self, interaction: discord.Interaction) -> None:
        guild = await self._guard_guild(interaction)
        if guild is None:
            return
        await interaction.response.send_message(
            view=self.build_ranking_view(guild, for_board=False),
            ephemeral=True,
            allowed_mentions=NO_MENTIONS,
        )

    @app_commands.command(name="내전전적", description="멤버의 내전 포인트와 최근 경기를 봅니다.")
    @app_commands.rename(member="멤버")
    @app_commands.describe(member="조회할 멤버 (미입력 시 본인)")
    async def history(self, interaction: discord.Interaction, member: Optional[discord.Member] = None) -> None:
        guild = await self._guard_guild(interaction)
        if guild is None:
            return
        target = member or interaction.user
        player = self.store.player(guild.id, target.id)
        games = self.store.games_of(player)
        ranks = self.current_ranks(guild)
        rank = ranks.get(str(target.id))
        positions = " · ".join(POSITION_LABELS[p] for p in player.get("positions") or []) or "미지정"

        embed = discord.Embed(title=f"📋 {target.display_name} 내전 전적", color=discord.Color.blurple())
        embed.add_field(name="티어", value=tier_text(player["tier"]), inline=True)
        embed.add_field(name="선호 포지션", value=positions, inline=True)
        embed.add_field(name="실력값", value=str(self.skill_of(guild.id, target.id)), inline=True)
        embed.add_field(name="내전 포인트", value=f"{player['elo']}점", inline=True)
        embed.add_field(
            name="전적",
            value=f"{player['wins']}승 {player['losses']}패"
            + (f" · {round(player['wins'] / games * 100)}%" if games else ""),
            inline=True,
        )
        embed.add_field(name="순위", value=f"{rank}위 / {len(ranks)}명" if rank else "-", inline=True)

        recent_lines = []
        for match in self.store.recent_matches(guild.id, target.id):
            change = match["elo_changes"][str(target.id)]
            won = any(
                str(slot["user_id"]) == str(target.id) for slot in match["teams"][int(match["winner"])]
            )
            recent_lines.append(
                f"#{match['id']} · {match.get('format')} · {'승' if won else '패'} "
                f"**{delta_text(int(change['delta']))}** · {match.get('recorded_at', '')[:10]}"
            )
        embed.add_field(
            name="최근 경기",
            value="\n".join(recent_lines) if recent_lines else "이번 시즌 기록이 없습니다.",
            inline=False,
        )
        if not player["tier"]:
            embed.set_footer(text="티어가 등록되지 않아 실력값 1000으로 계산합니다. /티어등록으로 등록할 수 있습니다.")
        await interaction.response.send_message(embed=embed, ephemeral=True)

    async def _finish_unconfirmed(self, interaction: discord.Interaction, confirm: ConfirmView) -> bool:
        """확인 버튼을 누르지 않았으면 안내로 바꾸고 False."""
        if confirm.value and confirm.interaction is not None:
            return True
        if confirm.interaction is not None:
            await confirm.interaction.response.edit_message(content="그만두었습니다.", view=None)
        else:
            try:
                await interaction.edit_original_response(content="⏱️ 시간이 지나 취소되었습니다.", view=None)
            except discord.HTTPException:
                pass
        return False

    @app_commands.command(name="내전기록취소", description="이번 시즌의 마지막 내전 결과 기록을 되돌립니다.")
    @app_commands.default_permissions(manage_guild=True)
    async def undo_result(self, interaction: discord.Interaction) -> None:
        guild = await self._guard_guild(interaction)
        if guild is None:
            return
        match = self.store.last_recorded_match(guild.id)
        if match is None:
            await interaction.response.send_message("ℹ️ 되돌릴 결과 기록이 없습니다.", ephemeral=True)
            return
        total = len(match["teams"])
        confirm = ConfirmView(interaction.user.id, "되돌리기")
        await interaction.response.send_message(
            f"내전 **#{match['id']}** ({match.get('format')}, {team_title(int(match['winner']), total)} 승리) "
            "결과를 되돌릴까요? 참가자 포인트와 승패가 기록 전으로 돌아갑니다.",
            view=confirm,
            ephemeral=True,
        )
        await confirm.wait()
        if not await self._finish_unconfirmed(interaction, confirm):
            return

        async with self._lock(guild.id):
            undone = await self.store.undo_last_result(guild.id)
            if undone is not None:
                await self.store.update_board_state(guild.id, previous_ranks=None, last_match_id=None)
        if undone is None:
            await confirm.interaction.response.edit_message(content="ℹ️ 되돌릴 결과 기록이 없습니다.", view=None)
            return
        await confirm.interaction.response.edit_message(
            content=f"↩️ 내전 **#{undone['id']}** 결과를 되돌렸습니다.", view=None
        )
        await self._edit_match_message(guild, undone)
        self.schedule_board_update(guild)

    async def _edit_match_message(self, guild: discord.Guild, match: dict) -> None:
        if not match.get("channel_id") or not match.get("message_id"):
            return
        channel = guild.get_channel(int(match["channel_id"]))
        if not isinstance(channel, (discord.TextChannel, discord.Thread, discord.VoiceChannel)):
            return
        try:
            await channel.get_partial_message(int(match["message_id"])).edit(
                view=build_match_view(self, guild, match), allowed_mentions=NO_MENTIONS
            )
        except discord.HTTPException:
            pass

    @app_commands.command(name="내전초기화", description="내전 포인트와 승패를 초기화하고 새 시즌을 시작합니다.")
    @app_commands.default_permissions(manage_guild=True)
    async def reset_season(self, interaction: discord.Interaction) -> None:
        guild = await self._guard_guild(interaction)
        if guild is None:
            return
        season = self.store.guild(guild.id)["season"]
        confirm = ConfirmView(interaction.user.id, "초기화")
        await interaction.response.send_message(
            f"⚠️ 시즌 {season}을 마치고 시즌 {season + 1}을 시작할까요?\n"
            "모든 멤버의 포인트가 1000, 승패가 0으로 돌아갑니다. 티어·포지션과 지난 경기 기록은 남습니다. "
            "결과를 기록하지 않은 확정 경기는 취소됩니다.",
            view=confirm,
            ephemeral=True,
        )
        await confirm.wait()
        if not await self._finish_unconfirmed(interaction, confirm):
            return
        async with self._lock(guild.id):
            new_season = await self.store.reset_season(guild.id)
        await confirm.interaction.response.edit_message(
            content=f"✅ 시즌 {new_season}을 시작했습니다.", view=None
        )
        self.schedule_board_update(guild)

    @app_commands.command(name="내전랭킹채널", description="내전 랭킹을 자동으로 갱신해 보여 줄 채널을 지정합니다.")
    @app_commands.rename(channel="채널")
    @app_commands.describe(channel="랭킹 채널 (비우면 자동 갱신을 끕니다)")
    @app_commands.default_permissions(manage_guild=True)
    async def ranking_channel(
        self,
        interaction: discord.Interaction,
        channel: Optional[discord.TextChannel] = None,
    ) -> None:
        guild = await self._guard_guild(interaction)
        if guild is None:
            return
        if channel is None:
            await self.store.set_ranking_board(guild.id, None)
            await interaction.response.send_message(
                "✅ 랭킹 채널 자동 갱신을 껐습니다. 기존 메시지는 그대로 남습니다.", ephemeral=True
            )
            return

        me = guild.me
        permissions = channel.permissions_for(me) if me else None
        missing = []
        if permissions is None or not permissions.view_channel:
            missing.append("채널 보기")
        if permissions is None or not permissions.send_messages:
            missing.append("메시지 보내기")
        if permissions is None or not permissions.read_message_history:
            missing.append("메시지 기록 보기")
        if missing:
            await interaction.response.send_message(
                f"❌ {channel.mention}에서 봇에게 **{', '.join(missing)}** 권한이 필요합니다.",
                ephemeral=True,
            )
            return

        await interaction.response.defer(ephemeral=True)
        await self.store.set_ranking_board(guild.id, channel.id, None)
        try:
            message = await self.refresh_board(guild)
        except discord.HTTPException as exc:
            await interaction.followup.send(f"❌ 랭킹 메시지를 올리지 못했습니다.\n`{exc}`", ephemeral=True)
            return
        pin_note = ""
        if message is not None and not message.pinned:
            pin_note = "\n📌 고정 권한이 없어 메시지를 고정하지 못했습니다. 필요하면 직접 고정해 주세요."
        await interaction.followup.send(
            f"✅ {channel.mention}을 내전 랭킹 채널로 지정했습니다. 결과가 기록될 때마다 랭킹 메시지가 자동으로 바뀝니다."
            f"{pin_note}\n-# 멤버가 채팅하지 못하도록 채널 권한을 읽기 전용으로 두는 것을 추천합니다.",
            ephemeral=True,
        )

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member) -> None:
        if not self._target_guild_ok(member.guild):
            return
        player = self.store.guild(member.guild.id)["players"].get(str(member.id))
        if isinstance(player, dict) and self.store.games_of(player) > 0:
            self.schedule_board_update(member.guild)
