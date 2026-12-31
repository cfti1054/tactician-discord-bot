from __future__ import annotations

import asyncio
import io
import json
import os
import time
from datetime import datetime, timedelta
from typing import Dict, Optional
from zoneinfo import ZoneInfo

import discord
from discord import app_commands
from discord.ext import commands, tasks
from dotenv import load_dotenv

from island_link import island_link

from activity_board import (
    BOARD_DEBOUNCE_SECONDS,
    BOARD_IDLE_REFRESH_SECONDS,
    BOARD_KEY,
    BOARD_PAGE_RESET_SECONDS,
    BOARD_REFRESH_COOLDOWN,
    NO_MENTIONS,
    SECTION_TODAY,
    SECTION_TOTAL,
    SECTIONS,
    BoardIslandButton,
    BoardMonthSelect,
    BoardPageButton,
    BoardRefreshButton,
    RankRow,
    TotalRow,
    VoiceRow,
    build_board_view,
    build_rank_rows,
    clamp_page,
    build_total_rows,
    available_months,
    iter_voice_members,
    month_key,
    month_prefix,
    month_start,
    parse_month_key,
    total_joins_today,
)

KST = ZoneInfo("Asia/Seoul")
SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
load_dotenv(os.path.join(PROJECT_ROOT, ".env"))
ACTIVITY_FILE = os.getenv(
    "ACTIVITY_FILE",
    os.path.join(PROJECT_ROOT, "data", "activity.json"),
)
ATTENDANCE_FIELDS = ("voice_joins", "voice_seconds", "voice_messages", "messages")
# 음성 채널 안에서 마이크가 꺼져 있던 초. 출석 판정에는 쓰지 않는다.
#   user_voice_mute — 본인이 마이크를 끈 시간 (VoiceState.self_mute)
#   oper_voice_mute — 운영진이 서버 음소거한 시간 (VoiceState.mute)
MUTE_FIELDS = {
    "user_voice_mute": lambda state: state.self_mute,
    "oper_voice_mute": lambda state: state.mute,
}
TRACKED_FIELDS = ATTENDANCE_FIELDS + tuple(MUTE_FIELDS)
GUILD_NAME_KEY = "_guild_name"
ISLAND_HIDDEN_KEY = "_island_hidden_channel_ids"
ISLAND_COLORS_KEY = "_island_ship_colors"
ISLAND_CREATION_WINDOW = 5.0  # 진입 → 새 방 생성 → 첫 이동까지의 최대 초
USER_NAME_KEY = "_user_name"
# 서버 소속 정보 (API의 in_guild·role_ids로 나감). "_"로 시작해야 날짜 키로 읽히지 않는다.
IN_GUILD_KEY = "_in_guild"  # 지금 서버에 있으면 true, 나갔으면 false
ROLE_IDS_KEY = "_role_ids"  # @everyone 제외 역할 ID 문자열 목록, 서버에 없으면 []


def is_user_id_key(key: str) -> bool:
    return key.isdigit()


def member_role_ids(member: discord.Member) -> list:
    """@everyone을 뺀 역할 ID 문자열 목록 (JS 정수 범위를 넘으므로 문자열)."""
    return [str(role.id) for role in member.roles if not role.is_default()]


def filter_daily_stats(user_data: dict) -> dict:
    return {
        key: value
        for key, value in user_data.items()
        if not key.startswith("_")
    }


def filter_guild_users(guild_data: dict) -> dict:
    return {
        key: value
        for key, value in guild_data.items()
        if is_user_id_key(key)
    }


def today_key(when: Optional[datetime] = None) -> str:
    moment = when or datetime.now(KST)
    return moment.astimezone(KST).strftime("%Y-%m-%d")


def distribute_seconds(start: datetime, end: datetime) -> Dict[str, int]:
    start = start.astimezone(KST)
    end = end.astimezone(KST)
    if end <= start:
        return {}

    result: Dict[str, int] = {}
    current = start
    while current < end:
        next_midnight = (
            current.replace(hour=0, minute=0, second=0, microsecond=0)
            + timedelta(days=1)
        )
        segment_end = min(end, next_midnight)
        seconds = int((segment_end - current).total_seconds())
        if seconds > 0:
            date_key = current.strftime("%Y-%m-%d")
            result[date_key] = result.get(date_key, 0) + seconds
        current = segment_end
    return result


def format_duration(total_seconds: int) -> str:
    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    if hours:
        return f"{hours}시간 {minutes}분"
    if minutes:
        return f"{minutes}분 {seconds}초"
    return f"{seconds}초"


def is_attendance_day(day_stats: dict) -> bool:
    return any(day_stats.get(field, 0) > 0 for field in ATTENDANCE_FIELDS)


class ActivityStore:
    def __init__(self, filepath: str = ACTIVITY_FILE):
        self.filepath = filepath
        self.data: dict = {}
        self.lock = asyncio.Lock()
        self._voice_totals: dict[int, dict[int, int]] = {}

    def load(self) -> None:
        self._voice_totals.clear()
        if not os.path.exists(self.filepath):
            self.data = {}
            return

        with open(self.filepath, "r", encoding="utf-8") as file:
            self.data = json.load(file)

    async def save(self) -> None:
        async with self.lock:
            directory = os.path.dirname(self.filepath)
            if directory:
                os.makedirs(directory, exist_ok=True)
            with open(self.filepath, "w", encoding="utf-8") as file:
                json.dump(self.data, file, indent=4, ensure_ascii=False)

    def _update_names(
        self,
        guild_id: int,
        guild_name: str,
        user_id: int,
        user_name: str,
    ) -> None:
        guild_key = str(guild_id)
        user_key = str(user_id)
        guild_data = self.data.setdefault(guild_key, {})
        guild_data[GUILD_NAME_KEY] = guild_name
        user_data = guild_data.setdefault(user_key, {})
        user_data[USER_NAME_KEY] = user_name

    def set_membership(
        self,
        guild_id: int,
        user_id: int,
        in_guild: bool,
        role_ids: list,
    ) -> bool:
        """이미 기록이 있는 멤버의 소속 정보를 바꾼다(저장은 하지 않음). 바뀌었으면 True.

        활동 기록이 없는 멤버는 항목을 새로 만들지 않는다.
        """
        user_data = self.data.get(str(guild_id), {}).get(str(user_id))
        if not isinstance(user_data, dict):
            return False
        role_ids = list(role_ids) if in_guild else []
        if user_data.get(IN_GUILD_KEY) == in_guild and user_data.get(ROLE_IDS_KEY) == role_ids:
            return False
        user_data[IN_GUILD_KEY] = in_guild
        user_data[ROLE_IDS_KEY] = role_ids
        return True

    def get_membership(self, guild_id: int, user_id: int) -> tuple:
        """저장된 (in_guild, role_ids). 아직 저장된 적이 없으면 (None, [])."""
        user_data = self.data.get(str(guild_id), {}).get(str(user_id), {})
        in_guild = user_data.get(IN_GUILD_KEY)
        role_ids = user_data.get(ROLE_IDS_KEY)
        return (
            in_guild if isinstance(in_guild, bool) else None,
            [str(r) for r in role_ids] if isinstance(role_ids, list) else [],
        )

    def voice_totals(self, guild_id: int) -> dict[int, int]:
        """지도 조회마다 전체 날짜를 순회하지 않도록 완료된 음성 기록을 캐시한다."""
        if guild_id not in self._voice_totals:
            self._voice_totals[guild_id] = {
                int(uid): sum(day.get("voice_seconds", 0) for day in filter_daily_stats(user).values())
                for uid, user in self.get_guild_stats(guild_id).items()
            }
        return self._voice_totals[guild_id].copy()

    def _day_stats(self, guild_id: int, user_id: int, date_key: str) -> dict:
        guild_key = str(guild_id)
        user_key = str(user_id)
        guild_data = self.data.setdefault(guild_key, {})
        user_data = guild_data.setdefault(user_key, {})
        day_stats = user_data.setdefault(date_key, {})
        for field in TRACKED_FIELDS:
            day_stats.setdefault(field, 0)
        return day_stats

    async def record(
        self,
        guild_id: int,
        guild_name: str,
        user_id: int,
        user_name: str,
        field: str,
        amount: int = 1,
        date_key: Optional[str] = None,
    ) -> None:
        self._update_names(guild_id, guild_name, user_id, user_name)
        day_stats = self._day_stats(guild_id, user_id, date_key or today_key())
        day_stats[field] += amount
        if field == "voice_seconds":
            self._voice_totals.pop(guild_id, None)
        await self.save()

    async def add_seconds(
        self,
        guild_id: int,
        user_id: int,
        field: str,
        seconds_by_day: Dict[str, int],
        guild_name: str = "",
        user_name: str = "",
    ) -> None:
        if guild_name and user_name:
            self._update_names(guild_id, guild_name, user_id, user_name)
        for date_key, seconds in seconds_by_day.items():
            if seconds <= 0:
                continue
            day_stats = self._day_stats(guild_id, user_id, date_key)
            day_stats[field] += seconds
            if field == "voice_seconds" and guild_id in self._voice_totals:
                totals = self._voice_totals[guild_id]
                totals[user_id] = totals.get(user_id, 0) + seconds
        await self.save()

    async def add_voice_seconds(
        self,
        guild_id: int,
        user_id: int,
        seconds_by_day: Dict[str, int],
        guild_name: str = "",
        user_name: str = "",
    ) -> None:
        await self.add_seconds(
            guild_id,
            user_id,
            "voice_seconds",
            seconds_by_day,
            guild_name=guild_name,
            user_name=user_name,
        )

    def get_user_stats(self, guild_id: int, user_id: int) -> dict:
        user_data = self.data.get(str(guild_id), {}).get(str(user_id), {})
        return filter_daily_stats(user_data)

    def get_guild_stats(self, guild_id: int) -> dict:
        guild_data = self.data.get(str(guild_id), {})
        return filter_guild_users(guild_data)

    def get_user_name(self, guild_id: int, user_id: int) -> Optional[str]:
        user_data = self.data.get(str(guild_id), {}).get(str(user_id), {})
        name = user_data.get(USER_NAME_KEY)
        return name if isinstance(name, str) else None

    def get_guild_name(self, guild_id: int) -> Optional[str]:
        name = self.data.get(str(guild_id), {}).get(GUILD_NAME_KEY)
        return name if isinstance(name, str) else None

    def has_guild(self, guild_id: int) -> bool:
        return str(guild_id) in self.data

    def hidden_island_channels(self, guild_id: int) -> set[str]:
        return set(self.data.get(str(guild_id), {}).get(ISLAND_HIDDEN_KEY, []))

    def ship_color(self, guild_id: int, user_id: int) -> Optional[str]:
        return self.data.get(str(guild_id), {}).get(ISLAND_COLORS_KEY, {}).get(str(user_id))

    async def set_ship_color(self, guild_id: int, user_id: int, color: Optional[str]) -> None:
        # A cosmetic preference must not create an activity record.
        previous = self.ship_color(guild_id, user_id)
        if previous == color:
            return
        guild = self.data.setdefault(str(guild_id), {})

        def update(value):
            if value is not None:
                guild.setdefault(ISLAND_COLORS_KEY, {})[str(user_id)] = value
            else:
                colors = guild.get(ISLAND_COLORS_KEY, {})
                colors.pop(str(user_id), None)
                if not colors:
                    guild.pop(ISLAND_COLORS_KEY, None)

        update(color)
        try:
            await self.save()
        except OSError:
            update(previous)
            raise

    async def set_island_hidden(self, guild_id: int, channel_id: int, hidden: bool) -> None:
        """섬을 만들지 않을 채널(명령어 지정·자동 감지한 진입 채널)을 저장하거나 지운다."""
        ids = self.hidden_island_channels(guild_id)
        key = str(channel_id)
        if (key in ids) == hidden:
            return
        if hidden:
            ids.add(key)
        else:
            ids.remove(key)
        guild_data = self.data.setdefault(str(guild_id), {})
        if ids:
            guild_data[ISLAND_HIDDEN_KEY] = sorted(ids)
        else:
            guild_data.pop(ISLAND_HIDDEN_KEY, None)
        await self.save()

    def get_board(self, guild_id: int) -> Optional[dict]:
        board = self.data.get(str(guild_id), {}).get(BOARD_KEY)
        return board if isinstance(board, dict) and board.get("channel_id") else None

    def board_guild_ids(self) -> list:
        return [int(key) for key in self.data if is_user_id_key(key) and self.get_board(int(key))]

    async def set_board(
        self,
        guild_id: int,
        channel_id: Optional[int],
        message_id: Optional[int] = None,
    ) -> None:
        guild_data = self.data.setdefault(str(guild_id), {})
        if channel_id is None:
            guild_data.pop(BOARD_KEY, None)
        else:
            guild_data[BOARD_KEY] = {
                "channel_id": str(channel_id),
                "message_id": str(message_id) if message_id else None,
            }
        await self.save()

    def has_user(self, guild_id: int, user_id: int) -> bool:
        guild_data = self.data.get(str(guild_id), {})
        return str(user_id) in filter_guild_users(guild_data)

    def summarize_user(self, guild_id: int, user_id: int) -> dict:
        daily_stats = self.get_user_stats(guild_id, user_id)
        totals = {field: 0 for field in TRACKED_FIELDS}
        attendance_days = 0

        for day_stats in daily_stats.values():
            if is_attendance_day(day_stats):
                attendance_days += 1
            for field in TRACKED_FIELDS:
                totals[field] += day_stats.get(field, 0)

        return {
            "attendance_days": attendance_days,
            "daily_stats": daily_stats,
            **totals,
        }

    def summarize_user_period(
        self,
        guild_id: int,
        user_id: int,
        from_date: str,
        to_date: str,
        min_voice_seconds: int = 0,
        include_daily: bool = True,
    ) -> dict:
        daily_stats = self.get_user_stats(guild_id, user_id)
        totals = {field: 0 for field in TRACKED_FIELDS}
        attendance_days = 0
        qualified_days = 0
        daily = []

        for date_key in sorted(daily_stats.keys()):
            if date_key < from_date or date_key > to_date:
                continue
            day = daily_stats[date_key]
            attended = is_attendance_day(day)
            qualified = day.get("voice_seconds", 0) >= min_voice_seconds
            if attended:
                attendance_days += 1
            if qualified:
                qualified_days += 1
            for field in TRACKED_FIELDS:
                totals[field] += day.get(field, 0)
            if include_daily:
                daily.append(
                    {
                        "date": date_key,
                        **{field: day.get(field, 0) for field in TRACKED_FIELDS},
                        "attended": attended,
                        "qualified": qualified,
                    }
                )

        result = {
            "user_id": str(user_id),
            "user_name": self.get_user_name(guild_id, user_id),
            "attendance_days": attendance_days,
            "qualified_days": qualified_days,
            **totals,
        }
        if include_daily:
            result["daily"] = daily
        return result

    def summarize_guild_period(
        self,
        guild_id: int,
        from_date: str,
        to_date: str,
        min_voice_seconds: int = 0,
        include_daily: bool = True,
        skip_empty: bool = True,
    ) -> list:
        members = []
        for user_id in self.get_guild_stats(guild_id):
            summary = self.summarize_user_period(
                guild_id,
                int(user_id),
                from_date,
                to_date,
                min_voice_seconds,
                include_daily=include_daily,
            )
            if skip_empty and summary["attendance_days"] == 0:
                continue
            members.append(summary)

        members.sort(key=lambda row: (row.get("user_name") or row["user_id"]).lower())
        return members


class ActivityTracker(commands.Cog):
    def __init__(self, bot: commands.Bot, guild_id: Optional[str] = None):
        self.bot = bot
        self.guild_id = int(guild_id) if guild_id else None
        self.store = ActivityStore()
        self.voice_sessions: dict[tuple[int, int], datetime] = {}
        # 재접속 시 복구하는 음성 시간과 구분해 실제로 관찰한 입장·생성 이벤트만 비교한다.
        self._island_arrivals: dict[tuple[int, int], tuple[int, float]] = {}
        self._new_voice_channels: dict[tuple[int, int], float] = {}
        # (guild_id, user_id, field) → 음소거 시작 시각
        self.mute_sessions: dict[tuple[int, int, str], datetime] = {}
        # 활동 현황판 (guild_id 기준)
        self._board_tasks: Dict[int, asyncio.Task] = {}
        self._board_dirty: Dict[int, bool] = {}
        self._board_locks: Dict[int, asyncio.Lock] = {}
        self._board_last_edit: Dict[int, float] = {}  # time.monotonic()
        self._board_date: Dict[int, str] = {}  # 마지막으로 그린 날짜 (자정 넘김 감지)
        self._board_pages: Dict[int, Dict[str, int]] = {}  # 순위 박스별 현재 페이지 (모두에게 공통)
        self._board_paged_at: Dict[int, float] = {}  # 마지막으로 페이지를 넘기거나 달을 고른 시각
        self._board_month: Dict[int, str] = {}  # 📈 박스에서 고른 달 (YYYY-MM, 없으면 이번 달)

    async def cog_load(self) -> None:
        self.store.load()
        self.bot.add_dynamic_items(BoardRefreshButton, BoardPageButton, BoardMonthSelect, BoardIslandButton)
        self.board_ticker.start()
        print(f"활동 집계 모듈 로드 완료 (저장 경로: {self.store.filepath})")

    async def cog_unload(self) -> None:
        self.board_ticker.cancel()
        self.bot.remove_dynamic_items(BoardRefreshButton, BoardPageButton, BoardMonthSelect, BoardIslandButton)
        for task in self._board_tasks.values():
            task.cancel()

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        self._island_arrivals.clear()
        self._new_voice_channels.clear()
        synced = 0
        for guild in self.bot.guilds:
            if not self._should_track(guild.id):
                continue
            for channel in guild.voice_channels:
                for member in channel.members:
                    if member.bot:
                        continue
                    session_key = (guild.id, member.id)
                    if session_key not in self.voice_sessions:
                        self.voice_sessions[session_key] = datetime.now(KST)
                        synced += 1
                    await self._sync_mute(member, member.voice)
        if synced:
            print(f"음성 세션 동기화 완료 : {synced}명")
        await self._backfill_names()
        for guild_id in self.store.board_guild_ids():
            guild = self.bot.get_guild(guild_id)
            if guild is not None and self._should_track(guild_id):
                self.schedule_board_update(guild)

    async def _backfill_names(self) -> None:
        updated = False
        for guild_key, guild_data in self.store.data.items():
            if not is_user_id_key(guild_key):
                continue

            guild = self.bot.get_guild(int(guild_key))
            if guild and guild_data.get(GUILD_NAME_KEY) != guild.name:
                guild_data[GUILD_NAME_KEY] = guild.name
                updated = True

            for user_key, user_data in filter_guild_users(guild_data).items():
                if not isinstance(user_data, dict):
                    continue
                if guild is None:
                    continue
                member = guild.get_member(int(user_key))
                if member and user_data.get(USER_NAME_KEY) != member.display_name:
                    user_data[USER_NAME_KEY] = member.display_name
                    updated = True
                # 멤버 목록을 다 받은(chunked) 서버에서만 '없음'을 나간 것으로 본다
                if member is not None:
                    updated |= self.store.set_membership(guild.id, member.id, True, member_role_ids(member))
                elif guild.chunked:
                    updated |= self.store.set_membership(guild.id, int(user_key), False, [])

        if updated:
            await self.store.save()

    async def _save_membership(self, member: discord.Member, in_guild: bool) -> None:
        """기록이 있는 멤버의 _in_guild·_role_ids를 바꾸고, 바뀌었을 때만 저장한다."""
        if member.bot or not self._should_track(member.guild.id):
            return
        roles = member_role_ids(member) if in_guild else []
        if self.store.set_membership(member.guild.id, member.id, in_guild, roles):
            await self.store.save()

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member) -> None:
        if before.roles != after.roles:
            await self._save_membership(after, True)

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        await self._save_membership(member, True)

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member) -> None:
        await self._save_membership(member, False)

    def _should_track(self, guild_id: Optional[int]) -> bool:
        if guild_id is None:
            return False
        if self.guild_id is None:
            return True
        return guild_id == self.guild_id

    async def _record_voice_join(self, member: discord.Member) -> None:
        await self.store.record(
            member.guild.id,
            member.guild.name,
            member.id,
            member.display_name,
            "voice_joins",
        )

    async def _record_voice_leave(
        self, member: discord.Member, joined_at: datetime, left_at: datetime
    ) -> None:
        seconds_by_day = distribute_seconds(joined_at, left_at)
        await self.store.add_voice_seconds(
            member.guild.id,
            member.id,
            seconds_by_day,
            guild_name=member.guild.name,
            user_name=member.display_name,
        )

    @commands.Cog.listener()
    async def on_guild_channel_create(self, channel: discord.abc.GuildChannel) -> None:
        if not isinstance(channel, discord.VoiceChannel) or not self._should_track(channel.guild.id):
            return
        now = time.monotonic()
        self._new_voice_channels = {
            key: created for key, created in self._new_voice_channels.items()
            if now - created <= ISLAND_CREATION_WINDOW
        }
        self._new_voice_channels[(channel.guild.id, channel.id)] = now

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel: discord.abc.GuildChannel) -> None:
        if not isinstance(channel, discord.VoiceChannel) or not self._should_track(channel.guild.id):
            return
        self._new_voice_channels.pop((channel.guild.id, channel.id), None)
        await self.store.set_island_hidden(channel.guild.id, channel.id, False)

    def _island_creator(self, member: discord.Member, source, destination) -> Optional[int]:
        """같은 사람이 진입 직후 같은 카테고리에 생긴 새 방으로 옮겨진 경우만 감지한다."""
        key = (member.guild.id, member.id)
        arrival = self._island_arrivals.pop(key, None)
        if not isinstance(destination, discord.VoiceChannel):
            return None

        now = time.monotonic()
        # 새 방에 처음 들어간 사람에 한해서만 진입 채널을 추정한다.
        created = self._new_voice_channels.pop((member.guild.id, destination.id), None)
        if destination.category_id is None:
            return None
        self._island_arrivals[key] = (destination.id, now)
        if arrival is None or created is None or not isinstance(source, discord.VoiceChannel):
            return None
        channel_id, joined = arrival
        if channel_id != source.id or source.category_id != destination.category_id:
            return None
        if created < joined or now - joined > ISLAND_CREATION_WINDOW:
            return None
        if any(not other.bot and other.id != member.id for other in source.members):
            return None
        return source.id

    @commands.Cog.listener()
    async def on_voice_state_update(
        self,
        member: discord.Member,
        before: discord.VoiceState,
        after: discord.VoiceState,
    ):
        if member.bot or not self._should_track(member.guild.id):
            return

        session_key = (member.guild.id, member.id)

        if before.channel != after.channel:
            creator = self._island_creator(member, before.channel, after.channel)
            now = datetime.now(KST)
            joined_at = self.voice_sessions.pop(session_key, None)
            if after.channel is not None:
                self.voice_sessions[session_key] = now
            if before.channel is not None and joined_at is not None:
                await self._record_voice_leave(member, joined_at, now)
            if after.channel is not None:
                await self._record_voice_join(member)
            if creator is not None:
                await self.store.set_island_hidden(member.guild.id, creator, True)

        # 음소거 토글·입장·퇴장 모두 여기서 처리 (채널 이동은 음소거 구간을 끊지 않음)
        await self._sync_mute(member, after)
        await self._save_membership(member, True)  # 처음 기록된 멤버도 소속 정보를 바로 채움
        self.schedule_board_update(member.guild)

    async def _sync_mute(
        self,
        member: discord.Member,
        state: Optional[discord.VoiceState],
    ) -> None:
        in_voice = state is not None and state.channel is not None
        now = datetime.now(KST)
        for field, is_muted in MUTE_FIELDS.items():
            key = (member.guild.id, member.id, field)
            active = in_voice and is_muted(state)
            if active and key not in self.mute_sessions:
                self.mute_sessions[key] = now
            elif not active and key in self.mute_sessions:
                started_at = self.mute_sessions.pop(key)
                await self.store.add_seconds(
                    member.guild.id,
                    member.id,
                    field,
                    distribute_seconds(started_at, now),
                    guild_name=member.guild.name,
                    user_name=member.display_name,
                )

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or message.guild is None:
            return
        if not self._should_track(message.guild.id):
            return

        in_voice_chat = isinstance(message.channel, (discord.VoiceChannel, discord.StageChannel))
        await self.store.record(
            message.guild.id,
            message.guild.name,
            message.author.id,
            message.author.display_name,
            "voice_messages" if in_voice_chat else "messages",
        )
        if isinstance(message.author, discord.Member):
            await self._save_membership(message.author, True)
        self.schedule_board_update(message.guild)

    # ---------------------------------------------------------------- 활동 현황판
    def _live_voice_seconds(
        self, guild_id: int, now: datetime, since: Optional[datetime] = None
    ) -> Dict[str, int]:
        """아직 음성에 있는 멤버의 진행 중인 초 중 since 이후분. 기본 since = 오늘 KST 0시."""
        since = since or now.replace(hour=0, minute=0, second=0, microsecond=0)
        live: Dict[str, int] = {}
        for (session_guild, user_id), joined_at in self.voice_sessions.items():
            if session_guild != guild_id:
                continue
            seconds = int((now - max(joined_at, since)).total_seconds())
            if seconds > 0:
                live[str(user_id)] = seconds
        return live

    def _live_mute_seconds(self, guild_id: int, now: datetime, since: datetime) -> Dict[str, int]:
        """아직 끝나지 않은 본인 마이크 음소거(user_voice_mute) 구간 중 since 이후분의 초."""
        live: Dict[str, int] = {}
        for (session_guild, user_id, field), started_at in self.mute_sessions.items():
            if session_guild != guild_id or field != "user_voice_mute":
                continue
            seconds = int((now - max(started_at, since)).total_seconds())
            if seconds > 0:
                live[str(user_id)] = seconds
        return live

    def _name_of(self, guild: discord.Guild):
        def name_of(user_id: str) -> str:
            member = guild.get_member(int(user_id))
            if member is not None:
                return member.display_name
            return self.store.get_user_name(guild.id, int(user_id)) or user_id

        return name_of

    def rank_rows(self, guild: discord.Guild, now: Optional[datetime] = None) -> list[RankRow]:
        now = now or datetime.now(KST)
        return build_rank_rows(
            self.store.get_guild_stats(guild.id),
            today_key(now),
            self._live_voice_seconds(guild.id, now),
            self._name_of(guild),
        )

    def total_rows(
        self,
        guild: discord.Guild,
        now: Optional[datetime] = None,
        month: Optional[datetime] = None,
    ) -> list[TotalRow]:
        """서버에 지금 있는 멤버만, month(기본 이번 달, KST 1일~말일) 집계.

        이번 달이면 진행 중인 음성·음소거 구간의 1일 0시 이후분을 더하고, 지난 달은 저장값만 쓴다.
        """
        now = now or datetime.now(KST)
        month = month or now
        if month_key(month) == month_key(now):
            since = month_start(now)
            live_voice = self._live_voice_seconds(guild.id, now, since=since)
            live_mute = self._live_mute_seconds(guild.id, now, since=since)
        else:
            live_voice, live_mute = {}, {}
        return build_total_rows(
            self.store.get_guild_stats(guild.id),
            lambda user_id: guild.get_member(int(user_id)) is not None,
            live_voice,
            live_mute,
            self._name_of(guild),
            date_prefix=month_prefix(month),
        )

    def _current_pages(self, guild_id: int) -> Dict[str, int]:
        """한동안 아무도 넘기거나 달을 고르지 않았으면 이번 달 첫 페이지로 되돌린다."""
        paged_at = self._board_paged_at.get(guild_id)
        if paged_at is not None and time.monotonic() - paged_at >= BOARD_PAGE_RESET_SECONDS:
            self._board_pages.pop(guild_id, None)
            self._board_paged_at.pop(guild_id, None)
            self._board_month.pop(guild_id, None)
        return self._board_pages.setdefault(guild_id, {section: 0 for section in SECTIONS})

    def _selected_month(self, guild_id: int, now: datetime) -> datetime:
        self._current_pages(guild_id)  # 시간이 지났으면 고른 달도 함께 초기화
        selected = parse_month_key(self._board_month.get(guild_id, ""), KST)
        return selected or now

    def build_board_view(self, guild: discord.Guild) -> discord.ui.LayoutView:
        now = datetime.now(KST)
        date_key = today_key(now)
        guild_users = self.store.get_guild_stats(guild.id)

        voice_rows = [
            VoiceRow(
                name=member.display_name,
                channel_name=channel.name,
                joined_at=self.voice_sessions.get((guild.id, member.id)),
                self_mute=bool(member.voice and member.voice.self_mute),
                server_mute=bool(member.voice and member.voice.mute),
            )
            for channel, member in iter_voice_members(guild)
        ]
        voice_rows.sort(key=lambda row: (row.channel_name.lower(), row.name.lower()))
        self._board_date[guild.id] = date_key
        month = self._selected_month(guild.id, now)
        return build_board_view(
            now,
            voice_rows,
            self.rank_rows(guild, now),
            self.total_rows(guild, now, month),
            total_joins_today(guild_users, date_key),
            pages=self._current_pages(guild.id),
            total_month=month,
            months=available_months(guild_users, now),
        )

    async def _edit_from_button(self, interaction: discord.Interaction) -> None:
        """버튼을 누른 그 메시지만 수정한다 (새 메시지·알림 없음)."""
        guild = interaction.guild
        lock = self._board_locks.setdefault(guild.id, asyncio.Lock())
        async with lock:
            self._board_last_edit[guild.id] = time.monotonic()
            await interaction.response.edit_message(
                view=self.build_board_view(guild), allowed_mentions=NO_MENTIONS
            )

    def _button_guild_ok(self, interaction: discord.Interaction) -> bool:
        guild = interaction.guild
        return guild is not None and self._should_track(guild.id) and self.store.get_board(guild.id) is not None

    def can_enter_island(self, member: discord.Member) -> bool:
        roles = getattr(self.bot, "command_roles", None)
        return roles is None or roles.can_use("아일랜드", member)

    async def handle_board_island(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        board = self.store.get_board(guild.id) if guild and self._should_track(guild.id) else None
        if not board or not interaction.message or board.get("message_id") != str(interaction.message.id):
            await interaction.response.send_message("현재 사용 중인 활동 현황판에서 입장해 주세요.", ephemeral=True)
            return
        if not self.can_enter_island(interaction.user):
            await interaction.response.send_message("아일랜드는 지정된 역할만 이용할 수 있습니다.", ephemeral=True)
            return
        # 앱 인증 전에는 디스코드 활동을 모두가 열 수 없어 브라우저용 개인 링크를 본인에게만 보낸다.
        await self._send_island_link(interaction)

    async def handle_board_page(self, interaction: discord.Interaction, section: str, step: int) -> None:
        """순위 박스 ◀ ▶: 현황판 메시지 자체의 페이지를 넘긴다 (모두에게 같은 페이지)."""
        if not self._button_guild_ok(interaction):
            await interaction.response.defer()
            return
        guild = interaction.guild
        now = datetime.now(KST)
        if section == SECTION_TODAY:
            rows = self.rank_rows(guild, now)
        else:
            rows = self.total_rows(guild, now, self._selected_month(guild.id, now))
        pages = self._current_pages(guild.id)
        # 마지막 페이지에서 ▶를 연타해도 쌓이지 않게 범위 안으로 맞춰 저장
        pages[section] = clamp_page(pages.get(section, 0) + step, len(rows))
        self._board_paged_at[guild.id] = time.monotonic()
        await self._edit_from_button(interaction)

    async def handle_board_month(self, interaction: discord.Interaction, key: str) -> None:
        """📈 박스 월 선택: 현황판 메시지 자체를 고른 달의 통계로 바꾼다 (모두에게 공통)."""
        if not self._button_guild_ok(interaction):
            await interaction.response.defer()
            return
        guild = interaction.guild
        now = datetime.now(KST)
        if key not in available_months(self.store.get_guild_stats(guild.id), now):
            await interaction.response.defer()
            return
        pages = self._current_pages(guild.id)
        if key == month_key(now):
            self._board_month.pop(guild.id, None)
        else:
            self._board_month[guild.id] = key
        pages[SECTION_TOTAL] = 0  # 달을 바꾸면 1페이지부터
        self._board_paged_at[guild.id] = time.monotonic()
        await self._edit_from_button(interaction)

    def schedule_board_update(self, guild: discord.Guild) -> None:
        """짧은 시간에 몰린 변동은 모아서 한 번만 수정한다."""
        if self.store.get_board(guild.id) is None:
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
            except Exception as exc:  # 현황판 실패가 활동 집계를 막지 않게 한다
                print(f"활동 현황판 갱신 실패 (guild={guild.id}): {exc}")

    async def refresh_board(self, guild: discord.Guild) -> Optional[discord.Message]:
        lock = self._board_locks.setdefault(guild.id, asyncio.Lock())
        async with lock:
            board = self.store.get_board(guild.id)
            if board is None:
                return None
            channel = guild.get_channel(int(board["channel_id"]))
            if not isinstance(channel, discord.TextChannel):
                print(f"활동 현황 채널을 찾을 수 없습니다 (guild={guild.id}, channel={board['channel_id']})")
                return None
            view = self.build_board_view(guild)
            self._board_last_edit[guild.id] = time.monotonic()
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
                await message.pin(reason="활동 현황 고정")
            except discord.HTTPException:
                pass
            await self.store.set_board(guild.id, channel.id, message.id)
            return message

    async def handle_board_refresh(self, interaction: discord.Interaction) -> None:
        """🔄: 현황판을 바로 다시 그린다. 재사용 대기 중이거나 꺼져 있으면 아무 메시지 없이 넘어간다."""
        if not self._button_guild_ok(interaction):
            await interaction.response.defer()
            return
        waited = time.monotonic() - self._board_last_edit.get(interaction.guild.id, 0.0)
        if waited < BOARD_REFRESH_COOLDOWN:
            await interaction.response.defer()
            return
        await self._edit_from_button(interaction)

    @tasks.loop(seconds=60)
    async def board_ticker(self) -> None:
        """자정이 지나면 새 날짜로, 음성에 사람이 있으면 5분마다 진행 중인 시간을 반영한다."""
        date_key = today_key()
        for guild_id in self.store.board_guild_ids():
            guild = self.bot.get_guild(guild_id)
            if guild is None or not self._should_track(guild_id):
                continue
            idle = time.monotonic() - self._board_last_edit.get(guild_id, 0.0)
            date_changed = self._board_date.get(guild_id) not in (None, date_key)
            someone_in_voice = any(True for _ in iter_voice_members(guild))
            paged_at = self._board_paged_at.get(guild_id)
            page_expired = paged_at is not None and time.monotonic() - paged_at >= BOARD_PAGE_RESET_SECONDS
            if date_changed or page_expired or (someone_in_voice and idle >= BOARD_IDLE_REFRESH_SECONDS):
                self.schedule_board_update(guild)

    @board_ticker.before_loop
    async def _before_board_ticker(self) -> None:
        await self.bot.wait_until_ready()

    @app_commands.command(name="활동현황채널", description="활동·순위와 먼종별 아일랜드 입장 버튼을 보여 줄 채널을 지정합니다.")
    @app_commands.rename(channel="채널")
    @app_commands.describe(channel="현황 채널 (비우면 자동 갱신을 끕니다)")
    @app_commands.default_permissions(manage_guild=True)
    async def board_channel(
        self,
        interaction: discord.Interaction,
        channel: Optional[discord.TextChannel] = None,
    ) -> None:
        guild = interaction.guild
        if guild is None or not self._should_track(guild.id):
            await interaction.response.send_message("❌ 이 서버에서는 사용할 수 없습니다.", ephemeral=True)
            return
        if channel is None:
            await self.store.set_board(guild.id, None)
            await interaction.response.send_message(
                "✅ 활동 현황판 자동 갱신을 껐습니다. 기존 메시지는 그대로 남습니다.", ephemeral=True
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
        await self.store.set_board(guild.id, channel.id, None)
        try:
            message = await self.refresh_board(guild)
        except discord.HTTPException as exc:
            await interaction.followup.send(f"❌ 현황 메시지를 올리지 못했습니다.\n`{exc}`", ephemeral=True)
            return
        pin_note = ""
        if message is not None and not message.pinned:
            pin_note = "\n📌 고정 권한이 없어 메시지를 고정하지 못했습니다. 필요하면 직접 고정해 주세요."
        await interaction.followup.send(
            f"✅ {channel.mention}을 활동 현황 채널로 지정했습니다. 음성 입장·퇴장, 음소거, 채팅이 생기면 "
            "현황 메시지가 자동으로 바뀌고, 🔄 새로고침·◀ ▶ 버튼은 새 메시지 없이 현황판 자체를 바꿉니다."
            f"{pin_note}\n-# 멤버가 채팅하지 못하도록 채널 권한을 읽기 전용으로 두는 것을 추천합니다.",
            ephemeral=True,
        )

    @app_commands.command(name="출석조회", description="멤버의 출석 일수와 활동 통계를 조회합니다.")
    @app_commands.describe(member="조회할 멤버 (미입력 시 본인)")
    @app_commands.default_permissions(manage_guild=True)
    async def attendance(
        self,
        interaction: discord.Interaction,
        member: Optional[discord.Member] = None,
    ):
        if interaction.guild is None:
            await interaction.response.send_message(
                "❌ 서버에서만 사용할 수 있습니다.",
                ephemeral=True,
            )
            return

        target = member or interaction.user
        summary = self.store.summarize_user(interaction.guild.id, target.id)

        if summary["attendance_days"] == 0:
            await interaction.response.send_message(
                f"📋 **{target.display_name}** 님의 집계 데이터가 아직 없습니다.\n"
                "봇 실행 이후 음성 입장·메시지 활동부터 기록됩니다.",
                ephemeral=True,
            )
            return

        recent_days = sorted(summary["daily_stats"].keys(), reverse=True)[:7]
        recent_lines = []
        for date_key in recent_days:
            day_stats = summary["daily_stats"][date_key]
            recent_lines.append(
                f"`{date_key}` · 입장 {day_stats.get('voice_joins', 0)}회 · "
                f"음성 {format_duration(day_stats.get('voice_seconds', 0))} · "
                f"음성채팅 {day_stats.get('voice_messages', 0)} · "
                f"메시지 {day_stats.get('messages', 0)} · "
                f"마이크 끔 {format_duration(day_stats.get('user_voice_mute', 0))} · "
                f"서버 음소거 {format_duration(day_stats.get('oper_voice_mute', 0))}"
            )

        embed = discord.Embed(
            title=f"📋 {target.display_name} 활동 통계",
            color=discord.Color.green(),
        )
        embed.add_field(name="출석 일수", value=f"{summary['attendance_days']}일", inline=True)
        embed.add_field(name="음성 입장", value=f"{summary['voice_joins']}회", inline=True)
        embed.add_field(
            name="음성 시간",
            value=format_duration(summary["voice_seconds"]),
            inline=True,
        )
        embed.add_field(name="음성 채팅", value=f"{summary['voice_messages']}개", inline=True)
        embed.add_field(name="일반 메시지", value=f"{summary['messages']}개", inline=True)
        embed.add_field(
            name="마이크 끔",
            value=format_duration(summary["user_voice_mute"]),
            inline=True,
        )
        embed.add_field(
            name="서버 음소거",
            value=format_duration(summary["oper_voice_mute"]),
            inline=True,
        )
        embed.add_field(name="최근 7일", value="\n".join(recent_lines), inline=False)

        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="아일랜드", description="먼종별 아일랜드에서 음성 채널 섬과 내 선박을 확인합니다.")
    async def island(self, interaction: discord.Interaction):
        await self._send_island_link(interaction)

    async def _send_island_link(self, interaction: discord.Interaction) -> None:
        if interaction.guild is None:
            await interaction.response.send_message("❌ 서버에서만 사용할 수 있습니다.", ephemeral=True)
            return
        url = island_link(interaction.guild.id, interaction.user.id)
        if url is None:
            await interaction.response.send_message(
                "❌ 아일랜드 주소를 만들 수 없습니다. 운영자가 `ISLAND_SECRET`(또는 `API_KEY`)과 "
                "아일랜드 서비스 주소(`ISLAND_URL`)를 설정해야 합니다.",
                ephemeral=True,
            )
            return
        embed = discord.Embed(
            title="⛵ 먼종별 아일랜드",
            description=(
                "음성 채널에 들어가면 그 섬에 내 배가 정박해요.\n"
                "누적 음성 시간에 따라 나룻배부터 별빛 기함까지 20단계로 성장해요.\n\n"
                "-# 24시간 동안 유효한 개인 링크입니다. 비공개 채널과 접속자도 표시되니 공유하지 마세요."
            ),
            color=discord.Color.teal(),
        )
        view = discord.ui.View()
        view.add_item(discord.ui.Button(label="먼종별 아일랜드 열기", emoji="⚓", url=url))
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

    @app_commands.command(name="아일랜드제외", description="아일랜드에서 섬을 만들지 않을 음성 채널을 지정합니다.")
    @app_commands.rename(channel="채널")
    @app_commands.describe(channel="섬을 만들지 않을 음성 채널")
    @app_commands.default_permissions(manage_guild=True)
    async def island_exclude(
        self,
        interaction: discord.Interaction,
        channel: discord.VoiceChannel,
    ) -> None:
        guild = interaction.guild
        if guild is None or not self._should_track(guild.id):
            await interaction.response.send_message("❌ 이 서버에서는 사용할 수 없습니다.", ephemeral=True)
            return

        if str(channel.id) in self.store.hidden_island_channels(guild.id):
            await interaction.response.send_message(f"{channel.mention}: 이미 제외한 채널입니다.", ephemeral=True)
            return
        await self.store.set_island_hidden(guild.id, channel.id, True)
        await interaction.response.send_message(
            f"✅ {channel.mention} (`{channel.id}`): 섬을 만들지 않습니다. 열려 있는 지도에는 잠시 뒤 반영됩니다.",
            ephemeral=True,
        )

    @app_commands.command(name="활동통계", description="서버 전체 활동 통계를 CSV로 내보냅니다.")
    @app_commands.default_permissions(manage_guild=True)
    async def activity_export(self, interaction: discord.Interaction):
        if interaction.guild is None:
            await interaction.response.send_message(
                "❌ 서버에서만 사용할 수 있습니다.",
                ephemeral=True,
            )
            return

        await interaction.response.defer(ephemeral=True)

        guild_stats = self.store.get_guild_stats(interaction.guild.id)
        if not guild_stats:
            await interaction.followup.send(
                "📋 아직 집계된 활동 데이터가 없습니다.",
                ephemeral=True,
            )
            return

        members = {str(member.id): member for member in interaction.guild.members}
        rows = []

        for user_id, user_data in guild_stats.items():
            summary = self.store.summarize_user(interaction.guild.id, int(user_id))
            member = members.get(user_id)
            display_name = (
                member.display_name
                if member
                else self.store.get_user_name(interaction.guild.id, int(user_id)) or user_id
            )
            rows.append(
                (
                    display_name,
                    user_id,
                    summary["attendance_days"],
                    summary["voice_joins"],
                    summary["voice_seconds"],
                    summary["voice_messages"],
                    summary["messages"],
                    summary["user_voice_mute"],
                    summary["oper_voice_mute"],
                )
            )

        rows.sort(key=lambda row: row[0].lower())

        buffer = io.StringIO()
        buffer.write(
            "이름,유저ID,출석일수,음성입장,음성시간(초),음성채팅,일반메시지,"
            "마이크끔(초),서버음소거(초)\n"
        )
        for row in rows:
            buffer.write(",".join(str(value) for value in row) + "\n")

        filename = f"activity_{interaction.guild.name}.csv"
        file = discord.File(
            io.BytesIO(buffer.getvalue().encode("utf-8-sig")),
            filename=filename,
        )

        await interaction.followup.send(
            f"✅ 총 **{len(rows)}명**의 활동 통계입니다.",
            file=file,
            ephemeral=True,
        )


async def setup_activity_tracker(bot: commands.Bot, guild_id: Optional[str] = None) -> None:
    await bot.add_cog(ActivityTracker(bot, guild_id=guild_id))
