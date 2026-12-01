"""내전 티어·포인트·경기 기록 저장소 (data/scrim.json).

- 서버(guild)별로 나눠 저장한다.
- 저장은 임시 파일에 쓴 뒤 os.replace로 교체해, 쓰는 도중 종료돼도 파일이 깨지지 않게 한다.
- 파일이 깨져 있으면 옆에 .corrupt-<시각> 으로 옮겨 두고 빈 상태로 시작한다(봇이 뜨지 못하는 일 방지).
"""

from __future__ import annotations

import asyncio
import json
import os
from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional, Sequence
from zoneinfo import ZoneInfo

from team.rating import START_ELO, EloChange

KST = ZoneInfo("Asia/Seoul")
SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
DEFAULT_FILE = os.path.join(PROJECT_ROOT, "data", "scrim.json")

MATCH_PENDING = "pending"
MATCH_RECORDED = "recorded"
MATCH_CANCELLED = "cancelled"
MATCH_UNDONE = "undone"
MAX_MATCHES_KEPT = 2000


def now_iso() -> str:
    return datetime.now(KST).isoformat(timespec="seconds")


def is_ranked(match: Dict[str, Any]) -> bool:
    """내전 포인트에 반영하는 경기인지. 예전 기록(값 없음)은 포인트 경기로 본다."""
    return match.get("ranked", True) is not False


class ScrimStore:
    def __init__(self, filepath: Optional[str] = None) -> None:
        self.filepath = filepath or os.getenv("SCRIM_FILE") or DEFAULT_FILE
        self.data: Dict[str, Any] = {"guilds": {}}
        self._lock = asyncio.Lock()

    # ------------------------------------------------------------------ 파일
    def load(self) -> None:
        if not os.path.exists(self.filepath):
            self.data = {"guilds": {}}
            return
        try:
            with open(self.filepath, "r", encoding="utf-8") as handle:
                loaded = json.load(handle)
        except (OSError, ValueError) as exc:
            backup = f"{self.filepath}.corrupt-{datetime.now(KST):%Y%m%d%H%M%S}"
            try:
                os.replace(self.filepath, backup)
            except OSError:
                backup = "(이동 실패)"
            print(f"내전 저장 파일을 읽지 못해 새로 시작합니다: {exc} → 기존 파일 {backup}")
            loaded = {}
        if not isinstance(loaded, dict) or not isinstance(loaded.get("guilds"), dict):
            loaded = {"guilds": {}}
        self.data = loaded

    def _write(self) -> None:
        directory = os.path.dirname(self.filepath)
        if directory:
            os.makedirs(directory, exist_ok=True)
        temp_path = f"{self.filepath}.tmp"
        with open(temp_path, "w", encoding="utf-8") as handle:
            json.dump(self.data, handle, indent=2, ensure_ascii=False)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, self.filepath)

    async def save(self) -> None:
        async with self._lock:
            self._write()

    # ------------------------------------------------------------------ 서버·선수
    def guild(self, guild_id: int) -> Dict[str, Any]:
        guilds = self.data.setdefault("guilds", {})
        guild = guilds.setdefault(str(guild_id), {})
        guild.setdefault("season", 1)
        guild.setdefault("next_match_id", 1)
        guild.setdefault("players", {})
        guild.setdefault("matches", [])
        guild.setdefault("ranking_board", None)
        return guild

    def player(self, guild_id: int, user_id: int | str) -> Dict[str, Any]:
        """선수 정보(없으면 기본값, 저장하지 않음)."""
        stored = self.guild(guild_id)["players"].get(str(user_id))
        base = {
            "name": None,
            "tier": None,
            "positions": [],
            "elo": START_ELO,
            "wins": 0,
            "losses": 0,
        }
        if isinstance(stored, dict):
            base.update(stored)
        return base

    def _ensure_player(self, guild_id: int, user_id: int | str) -> Dict[str, Any]:
        players = self.guild(guild_id)["players"]
        key = str(user_id)
        if key not in players or not isinstance(players[key], dict):
            players[key] = self.player(guild_id, user_id)
        return players[key]

    @staticmethod
    def games_of(player: Dict[str, Any]) -> int:
        return int(player.get("wins", 0)) + int(player.get("losses", 0))

    async def set_profile(
        self,
        guild_id: int,
        user_id: int,
        *,
        name: str,
        tier: str,
        positions: Sequence[str],
    ) -> Dict[str, Any]:
        player = self._ensure_player(guild_id, user_id)
        player["name"] = name
        player["tier"] = tier
        player["positions"] = list(positions)
        player["updated_at"] = now_iso()
        await self.save()
        return dict(player)

    async def remember_names(self, guild_id: int, names: Dict[int, str]) -> None:
        changed = False
        players = self.guild(guild_id)["players"]
        for user_id, name in names.items():
            stored = players.get(str(user_id))
            if isinstance(stored, dict) and stored.get("name") != name:
                stored["name"] = name
                changed = True
        if changed:
            await self.save()

    # ------------------------------------------------------------------ 경기
    def matches(self, guild_id: int) -> List[Dict[str, Any]]:
        return self.guild(guild_id)["matches"]

    def get_match(self, guild_id: int, match_id: int) -> Optional[Dict[str, Any]]:
        for match in reversed(self.matches(guild_id)):
            if match.get("id") == match_id:
                return match
        return None

    async def create_match(
        self,
        guild_id: int,
        *,
        host_id: int,
        format_label: str,
        mode: str,
        teams: Sequence[Sequence[Dict[str, Any]]],
        channel_id: Optional[int],
        message_id: Optional[int],
        ranked: bool = True,
    ) -> Dict[str, Any]:
        guild = self.guild(guild_id)
        match_id = int(guild["next_match_id"])
        guild["next_match_id"] = match_id + 1
        match = {
            "id": match_id,
            "status": MATCH_PENDING,
            "season": guild["season"],
            "host_id": str(host_id),
            "format": format_label,
            "mode": mode,
            "ranked": bool(ranked),
            "teams": [[dict(slot) for slot in team] for team in teams],
            "channel_id": str(channel_id) if channel_id else None,
            "message_id": str(message_id) if message_id else None,
            "created_at": now_iso(),
            "winner": None,
            "elo_changes": {},
        }
        guild["matches"].append(match)
        if len(guild["matches"]) > MAX_MATCHES_KEPT:
            del guild["matches"][: len(guild["matches"]) - MAX_MATCHES_KEPT]
        await self.save()
        return match

    async def set_match_message(self, guild_id: int, match_id: int, channel_id: int, message_id: int) -> None:
        match = self.get_match(guild_id, match_id)
        if match is None:
            return
        match["channel_id"] = str(channel_id)
        match["message_id"] = str(message_id)
        await self.save()

    def rated_inputs(self, guild_id: int, match: Dict[str, Any]) -> List[List[Dict[str, Any]]]:
        """경기 팀별로 현재 포인트·판수를 붙인다(elo_update 입력용)."""
        result = []
        for team in match["teams"]:
            rows = []
            for slot in team:
                player = self.player(guild_id, slot["user_id"])
                rows.append(
                    {
                        "user_id": str(slot["user_id"]),
                        "elo": int(player["elo"]),
                        "games": self.games_of(player),
                    }
                )
            result.append(rows)
        return result

    async def record_result(
        self,
        guild_id: int,
        match_id: int,
        *,
        winner: int,
        changes: Iterable[EloChange],
        recorded_by: int,
    ) -> Dict[str, Any]:
        match = self.get_match(guild_id, match_id)
        if match is None:
            raise KeyError(match_id)
        if match["status"] != MATCH_PENDING:
            raise ValueError(match["status"])
        winners = {str(slot["user_id"]) for slot in match["teams"][winner]}
        record: Dict[str, Dict[str, int]] = {}
        # 친선전은 승리 팀만 남기고 포인트·승패는 건드리지 않는다
        for change in changes if is_ranked(match) else ():
            player = self._ensure_player(guild_id, change.user_id)
            player["elo"] = change.after
            if change.user_id in winners:
                player["wins"] = int(player.get("wins", 0)) + 1
            else:
                player["losses"] = int(player.get("losses", 0)) + 1
            record[change.user_id] = {"before": change.before, "delta": change.delta, "k": change.k}
        match["status"] = MATCH_RECORDED
        match["winner"] = winner
        match["elo_changes"] = record
        match["recorded_at"] = now_iso()
        match["recorded_by"] = str(recorded_by)
        await self.save()
        return match

    async def cancel_match(self, guild_id: int, match_id: int) -> Dict[str, Any]:
        match = self.get_match(guild_id, match_id)
        if match is None:
            raise KeyError(match_id)
        if match["status"] != MATCH_PENDING:
            raise ValueError(match["status"])
        match["status"] = MATCH_CANCELLED
        match["cancelled_at"] = now_iso()
        await self.save()
        return match

    def last_recorded_match(self, guild_id: int) -> Optional[Dict[str, Any]]:
        season = self.guild(guild_id)["season"]
        for match in reversed(self.matches(guild_id)):
            if match.get("status") == MATCH_RECORDED and match.get("season") == season and is_ranked(match):
                return match
        return None

    async def undo_last_result(self, guild_id: int) -> Optional[Dict[str, Any]]:
        """이번 시즌의 마지막 기록을 되돌린다(최근 것부터 하나씩)."""
        match = self.last_recorded_match(guild_id)
        if match is None:
            return None
        winners = {str(slot["user_id"]) for slot in match["teams"][match["winner"]]}
        for user_id, change in match.get("elo_changes", {}).items():
            player = self._ensure_player(guild_id, user_id)
            player["elo"] = int(player["elo"]) - int(change["delta"])
            field = "wins" if user_id in winners else "losses"
            player[field] = max(0, int(player.get(field, 0)) - 1)
        match["status"] = MATCH_UNDONE
        match["undone_at"] = now_iso()
        await self.save()
        return match

    async def reset_season(self, guild_id: int) -> int:
        """포인트·승패를 초기화하고 시즌 번호를 올린다. 티어·포지션·경기 기록은 남긴다."""
        guild = self.guild(guild_id)
        for player in guild["players"].values():
            if isinstance(player, dict):
                player["elo"] = START_ELO
                player["wins"] = 0
                player["losses"] = 0
        for match in guild["matches"]:
            if match.get("status") == MATCH_PENDING:
                match["status"] = MATCH_CANCELLED
                match["cancelled_at"] = now_iso()
        guild["season"] = int(guild["season"]) + 1
        board = guild.get("ranking_board")
        if isinstance(board, dict):
            board["previous_ranks"] = None
            board["last_match_id"] = None
        await self.save()
        return guild["season"]

    def recent_matches(self, guild_id: int, user_id: int, limit: int = 5) -> List[Dict[str, Any]]:
        key = str(user_id)
        found = []
        for match in reversed(self.matches(guild_id)):
            if match.get("status") != MATCH_RECORDED:
                continue
            if key in match.get("elo_changes", {}):
                found.append(match)
                if len(found) >= limit:
                    break
        return found

    # ------------------------------------------------------------------ 랭킹
    def ranking(self, guild_id: int, member_filter=None) -> List[Dict[str, Any]]:
        """1판 이상 한 선수를 포인트 → 승 → 이름 순으로. member_filter(user_id:int)가 False면 제외."""
        rows = []
        for user_id, player in self.guild(guild_id)["players"].items():
            if not isinstance(player, dict) or self.games_of(player) == 0:
                continue
            if member_filter is not None and not member_filter(int(user_id)):
                continue
            rows.append({"user_id": user_id, **self.player(guild_id, user_id)})
        rows.sort(key=lambda row: (-int(row["elo"]), -int(row["wins"]), str(row.get("name") or row["user_id"])))
        return rows

    def ranking_board(self, guild_id: int) -> Optional[Dict[str, Any]]:
        board = self.guild(guild_id).get("ranking_board")
        return board if isinstance(board, dict) else None

    async def set_ranking_board(
        self,
        guild_id: int,
        channel_id: Optional[int],
        message_id: Optional[int] = None,
    ) -> None:
        guild = self.guild(guild_id)
        if channel_id is None:
            guild["ranking_board"] = None
        else:
            previous = guild.get("ranking_board") or {}
            guild["ranking_board"] = {
                "channel_id": str(channel_id),
                "message_id": str(message_id) if message_id else None,
                "previous_ranks": previous.get("previous_ranks"),
                "last_match_id": previous.get("last_match_id"),
                "updated_at": now_iso(),
            }
        await self.save()

    async def update_board_state(self, guild_id: int, **fields: Any) -> None:
        board = self.ranking_board(guild_id)
        if board is None:
            return
        board.update(fields)
        board["updated_at"] = now_iso()
        await self.save()
