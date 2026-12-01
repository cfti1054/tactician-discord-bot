from __future__ import annotations

import asyncio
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
    can_use_positions,
    parse_team_format,
)
from team.rating import (
    POSITION_LABELS,
    POSITIONS,
    TIER_LABELS,
    TIER_SHORT,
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
MEMBER_PICKER_COLS = 3
MEMBER_PICKER_ROWS = 4
MEMBERS_PER_PICKER_PAGE = MEMBER_PICKER_COLS * MEMBER_PICKER_ROWS
MAX_MEMBER_BUTTON_LABEL = 7
BUTTON_LABEL_PADDING = " "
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
def member_button_label(display_name: str) -> str:
    label = (
        display_name
        if len(display_name) <= MAX_MEMBER_BUTTON_LABEL
        else display_name[: MAX_MEMBER_BUTTON_LABEL - 1] + "…"
    )
    padding = MAX_MEMBER_BUTTON_LABEL - len(label)
    left = padding // 2
    right = padding - left
    return BUTTON_LABEL_PADDING * left + label + BUTTON_LABEL_PADDING * right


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


async def fetch_human_members(guild: discord.Guild) -> List[discord.Member]:
    if guild.chunked:
        members = [member for member in guild.members if not member.bot]
    else:
        members = [
            member async for member in guild.fetch_members(limit=None) if not member.bot
        ]
    members.sort(key=lambda member: member.display_name.casefold())
    return members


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
        await message.edit(view=view)
    except discord.HTTPException:
        pass


def get_cog(interaction: discord.Interaction) -> Optional["TeamFormation"]:
    client = interaction.client
    if isinstance(client, commands.Bot):
        cog = client.get_cog("TeamFormation")
        if isinstance(cog, TeamFormation):
            return cog
    return None


# ---------------------------------------------------------------------------- 모달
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

    async def on_submit(self, interaction: discord.Interaction) -> None:
        sizes = parse_team_format(self.format_input.value)
        if sizes is None:
            await interaction.response.send_message(
                "❌ 올바른 형식이 아닙니다. 2팀 이상을 `:`로 구분된 양의 정수(팀당 1~50명)로 입력해 주세요.\n"
                "예: `3:3:2`, `2:2:2:2`",
                ephemeral=True,
            )
            return
        self.parent_view.set_format(sizes, label=":".join(str(size) for size in sizes))
        self.parent_view.rebuild_items()
        await interaction.response.edit_message(view=self.parent_view)


class MemberSearchModal(discord.ui.Modal, title="멤버 검색"):
    search_input = discord.ui.TextInput(
        label="닉네임 또는 사용자명",
        placeholder="검색할 이름을 입력하세요",
        max_length=100,
        required=True,
    )

    def __init__(self, picker_view: "MemberPickerView") -> None:
        super().__init__()
        self.picker_view = picker_view

    async def on_submit(self, interaction: discord.Interaction) -> None:
        self.picker_view.set_query(self.search_input.value)
        self.picker_view.rebuild_items()
        await interaction.response.edit_message(view=self.picker_view)


# ---------------------------------------------------------------------------- 멤버 선택기 (비공개)
class MemberPickerView(discord.ui.LayoutView):
    def __init__(
        self,
        *,
        parent_view: "TeamFormationView",
        members: List[discord.Member],
        tiers: Dict[int, Optional[str]],
        owner_id: int,
        source_message: discord.Message,
    ) -> None:
        super().__init__(timeout=VIEW_TIMEOUT)
        self.parent_view = parent_view
        self.members = members
        self.tiers = tiers
        self.owner_id = owner_id
        self.source_message = source_message
        self.selected_ids: List[int] = list(parent_view.selected_ids)
        self.query = ""
        self._filtered_members = members
        self.page = 0
        self.rebuild_items()

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id == self.owner_id:
            return True
        await interaction.response.send_message(
            "❌ 이 멤버 선택 화면을 연 사용자만 조작할 수 있습니다.",
            ephemeral=True,
        )
        return False

    @property
    def filtered_members(self) -> List[discord.Member]:
        return self._filtered_members

    def set_query(self, query: str) -> None:
        self.query = query.strip()
        needle = self.query.casefold()
        if not needle:
            self._filtered_members = self.members
        else:
            self._filtered_members = [
                member
                for member in self.members
                if needle in member.display_name.casefold()
                or needle in member.name.casefold()
                or (member.global_name is not None and needle in member.global_name.casefold())
            ]
        self.page = 0

    @property
    def total_pages(self) -> int:
        return max(
            1,
            (len(self.filtered_members) + MEMBERS_PER_PICKER_PAGE - 1) // MEMBERS_PER_PICKER_PAGE,
        )

    def page_members(self) -> List[discord.Member]:
        start = self.page * MEMBERS_PER_PICKER_PAGE
        return self.filtered_members[start : start + MEMBERS_PER_PICKER_PAGE]

    def _header_text(self) -> str:
        query_text = f"`{self.query}`" if self.query else "전체 멤버"
        return (
            "## 👥 멤버 선택\n"
            "멤버 버튼을 눌러 선택하거나 해제하세요. 버튼 끝 글자는 등록한 티어입니다(`-` 미등록).\n"
            f"검색: **{query_text}** · 결과 **{len(self.filtered_members)}명** · "
            f"선택 **{len(self.selected_ids)}명** · "
            f"페이지 **{self.page + 1}/{self.total_pages}**"
        )

    def _selected_text(self) -> str:
        by_id = {member.id: member for member in self.members}
        mentions = [
            by_id[member_id].mention if member_id in by_id else f"<@{member_id}>"
            for member_id in self.selected_ids
        ]
        text = "  ".join(mentions)
        if len(text) > 900:
            text = text[:896] + "…"
        return f"**✅ 선택됨**\n{text}"

    def rebuild_items(self) -> None:
        self.clear_items()
        self.page = min(self.page, self.total_pages - 1)

        self.add_item(discord.ui.TextDisplay(content=self._header_text()))
        if self.selected_ids:
            self.add_item(discord.ui.TextDisplay(content=self._selected_text()))

        page = self.page_members()
        for row_index in range(MEMBER_PICKER_ROWS):
            row_members = page[row_index * MEMBER_PICKER_COLS : (row_index + 1) * MEMBER_PICKER_COLS]
            if not row_members:
                continue
            row = discord.ui.ActionRow()
            for member in row_members:
                selected = member.id in self.selected_ids
                tier = self.tiers.get(member.id)
                button = discord.ui.Button(
                    label=f"{member_button_label(member.display_name)} {TIER_SHORT.get(tier, '-') if tier else '-'}",
                    style=discord.ButtonStyle.success if selected else discord.ButtonStyle.secondary,
                )
                button.callback = self._make_member_callback(member.id)
                row.add_item(button)
            self.add_item(row)

        if not page:
            self.add_item(
                discord.ui.TextDisplay(
                    content="**검색 결과 없음**\n다른 이름으로 검색하거나 **검색 해제**를 눌러 주세요."
                )
            )

        self.add_item(section_separator())

        control_row = discord.ui.ActionRow()
        previous = discord.ui.Button(
            label="이전", emoji="◀", style=discord.ButtonStyle.secondary, disabled=self.page <= 0
        )
        previous.callback = self._previous_callback
        control_row.add_item(previous)

        following = discord.ui.Button(
            label="다음",
            emoji="▶",
            style=discord.ButtonStyle.secondary,
            disabled=self.page >= self.total_pages - 1,
        )
        following.callback = self._next_callback
        control_row.add_item(following)

        search = discord.ui.Button(label="검색", emoji="🔍", style=discord.ButtonStyle.primary)
        search.callback = self._search_callback
        control_row.add_item(search)

        clear_search = discord.ui.Button(
            label="검색 해제", style=discord.ButtonStyle.secondary, disabled=not self.query
        )
        clear_search.callback = self._clear_search_callback
        control_row.add_item(clear_search)

        submit = discord.ui.Button(label="선택 완료", emoji="✅", style=discord.ButtonStyle.success)
        submit.callback = self._submit_callback
        control_row.add_item(submit)
        self.add_item(control_row)

        self.add_item(discord.ui.TextDisplay(content="-# 서버의 현재 멤버만 보이며 봇은 제외됩니다."))

    def _make_member_callback(self, member_id: int):
        async def callback(interaction: discord.Interaction) -> None:
            if member_id in self.selected_ids:
                self.selected_ids.remove(member_id)
            else:
                self.selected_ids.append(member_id)
            self.rebuild_items()
            await interaction.response.edit_message(view=self)

        return callback

    async def _previous_callback(self, interaction: discord.Interaction) -> None:
        if self.page > 0:
            self.page -= 1
        self.rebuild_items()
        await interaction.response.edit_message(view=self)

    async def _next_callback(self, interaction: discord.Interaction) -> None:
        if self.page < self.total_pages - 1:
            self.page += 1
        self.rebuild_items()
        await interaction.response.edit_message(view=self)

    async def _search_callback(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_modal(MemberSearchModal(self))

    async def _clear_search_callback(self, interaction: discord.Interaction) -> None:
        self.set_query("")
        self.rebuild_items()
        await interaction.response.edit_message(view=self)

    async def _submit_callback(self, interaction: discord.Interaction) -> None:
        by_id = {member.id: member for member in self.members}
        self.selected_ids = [member_id for member_id in self.selected_ids if member_id in by_id]
        self.parent_view.selected_ids = list(self.selected_ids)
        self.parent_view.known_members.update(
            {member_id: by_id[member_id] for member_id in self.selected_ids}
        )
        self.parent_view.rebuild_items()
        done_view = discord.ui.LayoutView(timeout=None)
        done_view.add_item(
            discord.ui.TextDisplay(
                content=f"## ✅ 멤버 선택 완료\n총 **{len(self.selected_ids)}명**을 선택했습니다."
            )
        )
        self.stop()
        await interaction.response.edit_message(view=done_view)
        try:
            await self.source_message.edit(view=self.parent_view)
        except discord.HTTPException as exc:
            await interaction.followup.send(
                f"❌ 팀 정하기 화면을 갱신하지 못했습니다.\n`{exc}`",
                ephemeral=True,
            )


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


# ---------------------------------------------------------------------------- 팀 구성 화면
class TeamFormationView(HostOnlyLayout):
    def __init__(
        self,
        cog: "TeamFormation",
        guild: discord.Guild,
        host: discord.Member,
        *,
        selected_ids: Optional[Sequence[int]] = None,
        team_sizes: Optional[List[int]] = None,
        format_label: Optional[str] = None,
        mode: str = MODE_BALANCE,
        use_positions: bool = False,
        member_cache: Optional[List[discord.Member]] = None,
        known_members: Optional[Dict[int, discord.Member]] = None,
    ) -> None:
        super().__init__(cog, guild, host)
        self.selected_ids: List[int] = list(selected_ids or [])
        self.team_sizes = list(team_sizes) if team_sizes else None
        self.format_label = format_label
        self.mode = mode
        self.use_positions = use_positions
        self.member_cache = member_cache
        self.known_members: Dict[int, discord.Member] = dict(known_members or {})
        self.rebuild_items()

    def set_format(self, sizes: List[int], *, label: str) -> None:
        self.team_sizes = sizes
        self.format_label = label

    @property
    def required_count(self) -> int:
        return sum(self.team_sizes) if self.team_sizes else 0

    @property
    def positions_available(self) -> bool:
        return (
            self.mode == MODE_BALANCE
            and self.team_sizes is not None
            and can_use_positions(self.team_sizes, POSITIONS)
        )

    def _format_section_text(self) -> str:
        if self.format_label and self.team_sizes:
            format_text = f"**{self.format_label}** · 총 **{self.required_count}명** 필요"
        else:
            format_text = "아직 선택되지 않음"
        return f"### 1️⃣ 팀 구성\n{format_text}\n`2:2` `3:3` 등 버튼 또는 **직접입력**"

    def _mode_section_text(self) -> str:
        if self.mode == MODE_BALANCE:
            body = "⚖️ **밸런스** · 등록한 티어와 내전 포인트로 실력을 맞춘 안을 최대 3개 보여 줍니다."
            if self.positions_available:
                body += (
                    "\n🧭 포지션 반영 **켬** · `/티어등록`의 1·2지망을 반영합니다."
                    if self.use_positions
                    else "\n🧭 포지션 반영 **끔**"
                )
        else:
            body = "🎲 **랜덤** · 실력과 상관없이 무작위로 섞습니다."
        return f"### 🧮 나누는 방식\n{body}"

    def _member_section_text(self) -> str:
        selected_count = len(self.selected_ids)
        if self.team_sizes and selected_count == self.required_count:
            count_text = f"**{selected_count}명** · ✅ 팀 나누기 가능"
        elif self.team_sizes and selected_count < self.required_count:
            count_text = f"**{selected_count}명** · ⚠️ **{self.required_count - selected_count}명** 더 선택"
        elif self.team_sizes:
            count_text = f"**{selected_count}명** · ⚠️ **{selected_count - self.required_count}명** 초과"
        else:
            count_text = f"**{selected_count}명**"
        return (
            "### 2️⃣ 멤버 선택\n"
            f"{count_text}\n"
            "**👥 멤버 선택**으로 고르거나 **🎙️ 음성 채널 인원**으로 내 음성 채널 인원을 불러오세요. 봇은 제외됩니다."
        )

    def _selected_members_text(self) -> str:
        mentions = []
        for member_id in self.selected_ids:
            member = self.known_members.get(member_id) or self.guild.get_member(member_id)
            mentions.append(member.mention if member else f"<@{member_id}>")
        text = " ".join(mentions)
        if len(text) > 900:
            text = text[:896] + "…"
        return f"**선택된 멤버**\n{text}"

    def rebuild_items(self) -> None:
        self.clear_items()

        self.add_item(
            discord.ui.Section(
                "## 🎮 팀 정하기",
                f"주최: **{self.host.display_name}**",
                accessory=discord.ui.Thumbnail(self.host.display_avatar.url),
            )
        )
        self.add_item(discord.ui.TextDisplay(content=self._format_section_text()))

        preset_row = discord.ui.ActionRow()
        for label, sizes in FORMAT_PRESETS:
            selected = self.team_sizes == sizes and self.format_label == label
            button = discord.ui.Button(
                label=label,
                style=discord.ButtonStyle.primary if selected else discord.ButtonStyle.secondary,
            )
            button.callback = self._make_preset_callback(label, sizes)
            preset_row.add_item(button)
        self.add_item(preset_row)

        is_custom = bool(self.team_sizes) and not any(
            self.format_label == label and self.team_sizes == sizes for label, sizes in FORMAT_PRESETS
        )
        custom_row = discord.ui.ActionRow()
        custom_button = discord.ui.Button(
            label="직접입력",
            emoji="✏️",
            style=discord.ButtonStyle.primary if is_custom else discord.ButtonStyle.secondary,
        )
        custom_button.callback = self._custom_format_callback
        custom_row.add_item(custom_button)
        self.add_item(custom_row)

        self.add_item(section_separator())

        self.add_item(discord.ui.TextDisplay(content=self._mode_section_text()))
        mode_row = discord.ui.ActionRow()
        random_button = discord.ui.Button(
            label="랜덤",
            emoji="🎲",
            style=discord.ButtonStyle.primary if self.mode == MODE_RANDOM else discord.ButtonStyle.secondary,
        )
        random_button.callback = self._make_mode_callback(MODE_RANDOM)
        mode_row.add_item(random_button)
        balance_button = discord.ui.Button(
            label="밸런스",
            emoji="⚖️",
            style=discord.ButtonStyle.primary if self.mode == MODE_BALANCE else discord.ButtonStyle.secondary,
        )
        balance_button.callback = self._make_mode_callback(MODE_BALANCE)
        mode_row.add_item(balance_button)
        position_on = self.use_positions and self.positions_available
        position_button = discord.ui.Button(
            label=f"포지션 반영: {'켬' if position_on else '끔'}",
            emoji="🧭",
            style=discord.ButtonStyle.success if position_on else discord.ButtonStyle.secondary,
            disabled=not self.positions_available,
        )
        position_button.callback = self._toggle_positions_callback
        mode_row.add_item(position_button)
        self.add_item(mode_row)

        self.add_item(section_separator())

        self.add_item(discord.ui.TextDisplay(content=self._member_section_text()))
        member_row = discord.ui.ActionRow()
        picker_button = discord.ui.Button(label="멤버 선택", emoji="👥", style=discord.ButtonStyle.primary)
        picker_button.callback = self._member_picker_callback
        member_row.add_item(picker_button)
        voice_button = discord.ui.Button(
            label="음성 채널 인원", emoji="🎙️", style=discord.ButtonStyle.secondary
        )
        voice_button.callback = self._voice_callback
        member_row.add_item(voice_button)
        self.add_item(member_row)

        if self.selected_ids:
            self.add_item(discord.ui.TextDisplay(content=self._selected_members_text()))

        self.add_item(section_separator())

        self.add_item(
            discord.ui.TextDisplay(
                content="### 3️⃣ 실행\n인원이 맞으면 **팀 나누기** 버튼을 누르세요."
            )
        )
        action_row = discord.ui.ActionRow()
        split_button = discord.ui.Button(
            label="팀 나누기",
            emoji="⚖️" if self.mode == MODE_BALANCE else "🎲",
            style=discord.ButtonStyle.primary,
        )
        split_button.callback = self._split_callback
        action_row.add_item(split_button)
        clear_button = discord.ui.Button(label="선택 해제", style=discord.ButtonStyle.secondary)
        clear_button.callback = self._clear_members_callback
        action_row.add_item(clear_button)
        reset_button = discord.ui.Button(label="초기화", emoji="🔄", style=discord.ButtonStyle.danger)
        reset_button.callback = self._reset_callback
        action_row.add_item(reset_button)
        self.add_item(action_row)

        self.add_item(
            discord.ui.TextDisplay(
                content=f"-# 주최자·서버 관리자만 조작할 수 있습니다 · {int(VIEW_TIMEOUT // 60)}분 동안 사용이 없으면 만료"
            )
        )

    async def _refresh(self, interaction: discord.Interaction) -> None:
        self.rebuild_items()
        await interaction.response.edit_message(view=self)

    def _make_preset_callback(self, label: str, sizes: List[int]):
        async def callback(interaction: discord.Interaction) -> None:
            self.set_format(list(sizes), label=label)
            await self._refresh(interaction)

        return callback

    def _make_mode_callback(self, mode: str):
        async def callback(interaction: discord.Interaction) -> None:
            self.mode = mode
            await self._refresh(interaction)

        return callback

    async def _toggle_positions_callback(self, interaction: discord.Interaction) -> None:
        self.use_positions = not self.use_positions
        await self._refresh(interaction)

    async def _custom_format_callback(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_modal(CustomFormatModal(self))

    async def _member_picker_callback(self, interaction: discord.Interaction) -> None:
        if interaction.guild is None or interaction.message is None:
            await interaction.response.send_message(
                "❌ 서버의 팀 정하기 메시지에서만 사용할 수 있습니다.", ephemeral=True
            )
            return

        await interaction.response.defer(ephemeral=True)
        try:
            if self.member_cache is None:
                self.member_cache = await fetch_human_members(interaction.guild)
            members = self.member_cache
        except discord.HTTPException as exc:
            await interaction.followup.send(
                f"❌ 서버 멤버 목록을 불러오지 못했습니다.\n`{exc}`", ephemeral=True
            )
            return

        if not members:
            await interaction.followup.send("❌ 선택 가능한 일반 멤버가 없습니다.", ephemeral=True)
            return

        tiers = {
            member.id: self.cog.store.player(self.guild.id, member.id)["tier"] for member in members
        }
        picker = MemberPickerView(
            parent_view=self,
            members=members,
            tiers=tiers,
            owner_id=interaction.user.id,
            source_message=interaction.message,
        )
        await interaction.followup.send(view=picker, ephemeral=True)

    async def _voice_callback(self, interaction: discord.Interaction) -> None:
        clicker = self.guild.get_member(interaction.user.id)
        channel = clicker.voice.channel if clicker and clicker.voice else None
        if channel is None:
            await interaction.response.send_message(
                "❌ 먼저 음성 채널에 들어간 뒤 눌러 주세요. 지금 들어가 있는 음성 채널의 인원을 불러옵니다.",
                ephemeral=True,
            )
            return
        humans = [member for member in channel.members if not member.bot]
        if not humans:
            await interaction.response.send_message("❌ 음성 채널에 일반 멤버가 없습니다.", ephemeral=True)
            return
        self.known_members.update({member.id: member for member in humans})
        ids = [member.id for member in humans]
        if self.host.id in ids:
            ids.remove(self.host.id)
            ids.insert(0, self.host.id)
        self.selected_ids = ids
        await self._refresh(interaction)

    async def _clear_members_callback(self, interaction: discord.Interaction) -> None:
        self.selected_ids.clear()
        await self._refresh(interaction)

    async def _reset_callback(self, interaction: discord.Interaction) -> None:
        self.selected_ids.clear()
        self.team_sizes = None
        self.format_label = None
        self.mode = MODE_BALANCE
        self.use_positions = False
        await self._refresh(interaction)

    def _resolve_member(self, member_id: int) -> Optional[discord.Member]:
        member = self.known_members.get(member_id) or self.guild.get_member(member_id)
        if member is None and self.member_cache:
            member = next((m for m in self.member_cache if m.id == member_id), None)
        return member

    async def _split_callback(self, interaction: discord.Interaction) -> None:
        resolved = []
        for member_id in self.selected_ids:
            member = self._resolve_member(member_id)
            if member is not None and not member.bot:
                resolved.append(member)
        self.selected_ids = [member.id for member in resolved]
        self.known_members.update({member.id: member for member in resolved})

        if not self.team_sizes or not self.format_label:
            await interaction.response.send_message("❌ 먼저 팀 구성을 선택해 주세요.", ephemeral=True)
            return
        if len(self.selected_ids) != self.required_count:
            await interaction.response.send_message(
                f"❌ 선택 인원이 맞지 않습니다.\n"
                f"**{self.format_label}** 구성은 **{self.required_count}명**이 필요합니다. "
                f"(현재 {len(self.selected_ids)}명 선택)",
                ephemeral=True,
            )
            return

        await interaction.response.defer()
        ordered = self.cog.ordered_ids(self.selected_ids, self.host.id)
        try:
            result = await self.cog.compute(
                self.guild,
                ordered,
                self.team_sizes,
                mode=self.mode,
                use_positions=self.use_positions,
            )
        except ValueError as exc:
            await interaction.followup.send(f"❌ 팀을 나누지 못했습니다.\n`{exc}`", ephemeral=True)
            return

        result_view = TeamResultView(
            self.cog,
            self.guild,
            self.host,
            team_sizes=self.team_sizes,
            format_label=self.format_label,
            mode=self.mode,
            use_positions=self.use_positions,
            selected_ids=ordered,
            member_cache=self.member_cache,
            known_members=self.known_members,
            result=result,
        )
        result_view.message = interaction.message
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
        team_sizes: List[int],
        format_label: str,
        mode: str,
        use_positions: bool,
        selected_ids: List[int],
        member_cache: Optional[List[discord.Member]],
        known_members: Dict[int, discord.Member],
        result: BalanceResult,
    ) -> None:
        super().__init__(cog, guild, host)
        self.team_sizes = team_sizes
        self.format_label = format_label
        self.mode = mode
        self.use_positions = use_positions
        self.selected_ids = selected_ids
        self.member_cache = member_cache
        self.known_members = known_members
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
            f"**{self.format_label}** · {sum(self.team_sizes)}명 · 주최 **{self.host.display_name}**"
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
        edit = discord.ui.Button(label="멤버 수정", emoji="✏️", style=discord.ButtonStyle.primary)
        edit.callback = self._edit_members_callback
        action_row.add_item(edit)
        confirm = discord.ui.Button(label="이 팀으로 확정", emoji="✅", style=discord.ButtonStyle.success)
        confirm.callback = self._confirm_callback
        action_row.add_item(confirm)
        self.add_item(action_row)

        note = (
            "확정하면 승패 버튼이 생기고, 결과를 누르면 내전 포인트에 반영됩니다."
            if len(self.team_sizes) == 2
            else "3팀 이상 구성은 승패를 기록하지 않고 확정만 합니다."
        )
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

    async def _edit_members_callback(self, interaction: discord.Interaction) -> None:
        formation_view = TeamFormationView(
            self.cog,
            self.guild,
            self.host,
            selected_ids=self.selected_ids,
            team_sizes=self.team_sizes,
            format_label=self.format_label,
            mode=self.mode,
            use_positions=self.use_positions,
            member_cache=self.member_cache,
            known_members=self.known_members,
        )
        formation_view.message = interaction.message
        self.stop()
        await interaction.response.edit_message(view=formation_view)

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

    if status == MATCH_PENDING:
        header = f"## ✅ 내전 확정 · #{match_id}"
        sub = "경기가 끝나면 주최자나 서버 관리자가 이긴 팀을 눌러 주세요. 내전 포인트에 바로 반영됩니다."
    elif status == MATCH_RECORDED:
        header = f"## 🏆 내전 결과 · #{match_id}"
        sub = f"{team_title(int(match['winner']), total)} **승리** · 기록 <@{match.get('recorded_by')}>"
    elif status == MATCH_UNDONE:
        header = f"## ↩️ 기록이 취소된 내전 · #{match_id}"
        sub = "서버 관리자가 이 경기의 결과 기록을 되돌렸습니다. 포인트도 원래대로 돌아갔습니다."
    else:
        header = f"## ❌ 취소된 내전 · #{match_id}"
        sub = "결과를 기록하지 않고 취소했습니다."

    lines = [header, f"**{match.get('format')}** · 주최 <@{match.get('host_id')}>", sub]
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
    view.add_item(discord.ui.TextDisplay(content=f"-# 내전 #{match_id} · 시즌 {match.get('season', 1)}"))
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
            ranks_before = self.current_ranks(guild)
            teams = [
                [RatedPlayer(row["user_id"], row["elo"], row["games"]) for row in rows]
                for rows in self.store.rated_inputs(guild.id, match)
            ]
            changes = team_elo_updates(teams, team)
            match = await self.store.record_result(
                guild.id,
                match_id,
                winner=team,
                changes=changes,
                recorded_by=interaction.user.id,
            )
            await self.store.update_board_state(
                guild.id, previous_ranks=ranks_before, last_match_id=match_id
            )

        await interaction.response.edit_message(view=build_match_view(self, guild, match))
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
        view = TeamFormationView(
            self,
            guild,
            interaction.user,
            selected_ids=[member_id for member_id in ids if guild.get_member(member_id) is not None],
            team_sizes=sizes,
            format_label=match.get("format") or ":".join(str(size) for size in sizes),
            mode=match.get("mode") or MODE_BALANCE,
            use_positions=any(slot.get("position") for team in match["teams"] for slot in team),
        )
        await interaction.response.send_message(view=view, allowed_mentions=NO_MENTIONS)
        view.message = await interaction.original_response()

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
    @app_commands.command(name="팀정하기", description="팀 구성과 멤버를 골라 랜덤 또는 실력 밸런스로 팀을 나눕니다.")
    async def team_formation(self, interaction: discord.Interaction) -> None:
        guild = await self._guard_guild(interaction)
        if guild is None:
            return
        host = interaction.user
        if not isinstance(host, discord.Member):
            await interaction.response.send_message("❌ 멤버 정보를 확인할 수 없습니다.", ephemeral=True)
            return

        view = TeamFormationView(self, guild, host)
        await interaction.response.send_message(view=view, allowed_mentions=NO_MENTIONS)
        view.message = await interaction.original_response()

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
