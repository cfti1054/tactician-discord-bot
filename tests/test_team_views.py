"""디스코드 연결 없이 팀 정하기 화면을 만들어 직렬화까지 확인한다(구성 요소 수 제한·속성 오류 검출)."""

from __future__ import annotations

import asyncio
import os
import sys
import tempfile
import unittest
from types import SimpleNamespace

import discord

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "src"))

from team.cog import (
    MatchWinButton,
    TeamFormation,
    TeamFormationView,
    TeamResultView,
    build_match_view,
)
from team.rating import RatedPlayer, team_elo_updates
from team.store import ScrimStore

GUILD_ID = 1


def fake_member(user_id: int, name: str):
    return SimpleNamespace(
        id=user_id,
        display_name=name,
        name=name,
        global_name=None,
        bot=False,
        mention=f"<@{user_id}>",
        display_avatar=SimpleNamespace(url="https://cdn.discordapp.com/embed/avatars/0.png"),
        guild_permissions=SimpleNamespace(manage_guild=False),
    )


class FakeGuild:
    def __init__(self, members):
        self.id = GUILD_ID
        self.chunked = True
        self._members = {member.id: member for member in members}

    @property
    def members(self):
        return list(self._members.values())

    def get_member(self, user_id):
        return self._members.get(int(user_id))


def count_components(view) -> int:
    return sum(1 for _ in view.walk_children())


class TeamViewsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.members = [fake_member(100 + i, f"멤버{i}") for i in range(10)]
        self.guild = FakeGuild(self.members)
        self.cog = TeamFormation(bot=SimpleNamespace(), guild_id=None)
        self.cog.store = ScrimStore(os.path.join(self.tmp.name, "scrim.json"))
        self.cog.store.load()
        tiers = ["GOLD", "SILVER", "DIAMOND", None, "PLATINUM", "BRONZE", "EMERALD", "IRON", None, "MASTER"]
        positions = ["top", "jungle", "mid", "bot", "support"]

        async def seed():
            for index, member in enumerate(self.members):
                if tiers[index]:
                    await self.cog.store.set_profile(
                        GUILD_ID, member.id, name=member.display_name, tier=tiers[index],
                        positions=[positions[index % 5], positions[(index + 1) % 5]],
                    )

        asyncio.run(seed())

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_formation_result_match_and_board(self) -> None:
        async def scenario():
            host = self.members[0]
            view = TeamFormationView(
                self.cog, self.guild, host,
                selected_ids=[m.id for m in self.members],
                team_sizes=[5, 5], format_label="5:5", use_positions=True,
            )
            self.assertLessEqual(count_components(view), 40)
            view.to_components()

            ordered = self.cog.ordered_ids(view.selected_ids, host.id)
            result = await self.cog.compute(self.guild, ordered, [5, 5], mode="balance", use_positions=True)
            self.assertTrue(result.used_positions)
            self.assertEqual(len(result.options), 3)

            result_view = TeamResultView(
                self.cog, self.guild, host,
                team_sizes=[5, 5], format_label="5:5", mode="balance", use_positions=True,
                selected_ids=ordered, member_cache=None, known_members={}, result=result,
            )
            result_view.to_components()
            text = result_view._result_text()
            self.assertIn("티어 미등록 2명", text)
            self.assertIn("블루팀", text)

            option = result.options[0]
            match = await self.cog.store.create_match(
                GUILD_ID, host_id=host.id, format_label="5:5", mode="balance",
                teams=[[{"user_id": m.user_id, "position": m.position} for m in t.members] for t in option.teams],
                channel_id=5, message_id=6,
            )
            pending_view = build_match_view(self.cog, self.guild, match)
            pending_view.to_components()
            custom_ids = [item.custom_id for item in pending_view.walk_children() if hasattr(item, "custom_id")]
            self.assertIn(f"scrim:win:{match['id']}:0", custom_ids)
            self.assertIn(f"scrim:cancel:{match['id']}", custom_ids)

            ranks_before = self.cog.current_ranks(self.guild)
            rated = [[RatedPlayer(r["user_id"], r["elo"], r["games"]) for r in rows]
                     for rows in self.cog.store.rated_inputs(GUILD_ID, match)]
            match = await self.cog.store.record_result(
                GUILD_ID, match["id"], winner=0, changes=team_elo_updates(rated, 0), recorded_by=host.id
            )
            recorded_view = build_match_view(self.cog, self.guild, match)
            recorded_view.to_components()
            self.assertIn("scrim:again:", str([getattr(i, "custom_id", "") for i in recorded_view.walk_children()]))

            await self.cog.store.set_ranking_board(GUILD_ID, 7, 8)
            await self.cog.store.update_board_state(GUILD_ID, previous_ranks=ranks_before, last_match_id=match["id"])
            board = self.cog.build_ranking_view(self.guild, for_board=True)
            board.to_components()
            board_text = "\n".join(item.content for item in board.walk_children() if isinstance(item, discord.ui.TextDisplay))
            self.assertIn("🥇", board_text)
            self.assertIn("🆕", board_text)
            self.assertIn("(+", board_text)
            self.assertEqual(board_text.count("승 "), 10)

            multi = await self.cog.compute(self.guild, ordered[:8], [2, 2, 2, 2], mode="balance", use_positions=False)
            multi_view = TeamResultView(
                self.cog, self.guild, host,
                team_sizes=[2, 2, 2, 2], format_label="2:2:2:2", mode="balance", use_positions=False,
                selected_ids=ordered[:8], member_cache=None, known_members={}, result=multi,
            )
            multi_view.to_components()
            self.assertIn("A팀", multi_view._result_text())

        asyncio.run(scenario())

    def test_dynamic_button_template(self) -> None:
        async def scenario():
            button = MatchWinButton(12, 1)
            self.assertEqual(button.item.custom_id, "scrim:win:12:1")
            self.assertIsNotNone(MatchWinButton.__discord_ui_compiled_template__.fullmatch("scrim:win:12:1"))

        asyncio.run(scenario())


if __name__ == "__main__":
    unittest.main()
