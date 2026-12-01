"""디스코드 연결 없이 팀 정하기 화면을 만들어 직렬화·동작까지 확인한다(구성 요소 수 제한·속성 오류·새 메시지 여부)."""

from __future__ import annotations

import asyncio
import os
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "src"))

from team.cog import (
    FORMAT_AUTO,
    FORMAT_CUSTOM,
    MEMBERS_PER_PAGE,
    MODE_KEY_BALANCE_POSITIONS,
    MatchWinButton,
    SetupState,
    TeamFormation,
    TeamFormationView,
    TeamResultView,
    build_match_view,
    resolve_format,
    state_from_format,
    voice_member_ids,
)
from team.rating import RatedPlayer, team_elo_updates
from team.store import ScrimStore

GUILD_ID = 1


def fake_member(user_id: int, name: str, bot: bool = False):
    return SimpleNamespace(
        id=user_id,
        display_name=name,
        name=f"user{user_id}",
        global_name=None,
        bot=bot,
        mention=f"<@{user_id}>",
        voice=None,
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


def interaction(user, data=None, message=None):
    response = SimpleNamespace(
        send_message=AsyncMock(),
        edit_message=AsyncMock(),
        send_modal=AsyncMock(),
        defer=AsyncMock(),
        is_done=MagicMock(return_value=False),
    )
    return SimpleNamespace(
        user=user,
        data=data or {},
        message=message or SimpleNamespace(id=55, channel=MagicMock(), flags=SimpleNamespace(ephemeral=False)),
        response=response,
        edit_original_response=AsyncMock(),
        followup=SimpleNamespace(send=AsyncMock()),
    )


class TeamViewsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        # 25명 제한이 없는지 보려고 60명 서버를 만든다
        self.members = [fake_member(100 + i, f"멤버{i:02d}") for i in range(60)]
        self.guild = FakeGuild(self.members)
        self.cog = TeamFormation(bot=SimpleNamespace(), guild_id=None)
        self.cog.store = ScrimStore(os.path.join(self.tmp.name, "scrim.json"))
        self.cog.store.load()
        tiers = ["GOLD", "SILVER", "DIAMOND", None, "PLATINUM", "BRONZE", "EMERALD", "IRON", None, "MASTER"]
        positions = ["top", "jungle", "mid", "bot", "support"]

        async def seed():
            for index, member in enumerate(self.members[:10]):
                if tiers[index]:
                    await self.cog.store.set_profile(
                        GUILD_ID, member.id, name=member.display_name, tier=tiers[index],
                        positions=[positions[index % 5], positions[(index + 1) % 5]],
                    )

        asyncio.run(seed())

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _formation(self, state=None) -> TeamFormationView:
        return TeamFormationView(self.cog, self.guild, self.members[0], self.members, state)

    def test_all_members_paged_and_selection_kept(self) -> None:
        async def scenario():
            host = self.members[0]
            view = self._formation()
            self.assertEqual(view.total_pages, 3)  # 60명 → 25·25·10
            self.assertLessEqual(count_components(view), 40)
            view.to_components()

            # 1페이지에서 3명, 3페이지에서 2명 → 모두 유지(전체 인원 제한 없음)
            page1 = [str(m.id) for m in self.members[:3]]
            await view._make_member_callback([m.id for m in self.members[:25]])(interaction(host, {"values": page1}))
            await view._next_callback(interaction(host))
            await view._next_callback(interaction(host))
            self.assertEqual(view.page, 2)
            self.assertEqual(len(view.page_members()), 10)
            page3 = [str(m.id) for m in self.members[50:52]]
            last = interaction(host, {"values": page3})
            await view._make_member_callback([m.id for m in self.members[50:]])(last)
            self.assertEqual(view.setup.member_ids, [m.id for m in self.members[:3]] + [m.id for m in self.members[50:52]])
            last.response.send_message.assert_not_called()  # 새 메시지 없음
            last.response.edit_message.assert_called_once()  # 같은 메시지 수정

            # 1페이지에서 한 명 해제
            await view._previous_callback(interaction(host))
            await view._previous_callback(interaction(host))
            await view._make_member_callback([m.id for m in self.members[:25]])(
                interaction(host, {"values": page1[:2]})
            )
            self.assertNotIn(self.members[2].id, view.setup.member_ids)
            self.assertEqual(len(view.setup.member_ids), 4)

            # 검색: 해당 멤버만, 페이지 1개
            view.set_query("멤버5")
            self.assertEqual({m.display_name for m in view.filtered}, {f"멤버{i}" for i in range(50, 60)})
            view.rebuild_items()
            view.to_components()

            # 고른 멤버가 25명을 넘어도 된다
            view.set_query("")
            view.setup.member_ids = [m.id for m in self.members[:40]]
            view.setup.format_key = FORMAT_AUTO
            self.assertEqual(resolve_format(view.setup, 40)[0], [20, 20])
            view.rebuild_items()
            view.to_components()

        asyncio.run(scenario())

    def test_split_edits_same_message_and_back(self) -> None:
        async def scenario():
            host = self.members[0]
            state = SetupState(member_ids=[m.id for m in self.members[:10]], format_key="5:5",
                               mode_key=MODE_KEY_BALANCE_POSITIONS)
            view = self._formation(state)

            # 인원 불일치 → 오류만 비공개로
            short = self._formation(SetupState(member_ids=[m.id for m in self.members[:7]], format_key="5:5"))
            bad = interaction(host)
            await short._split_callback(bad)
            args, kwargs = bad.response.send_message.call_args
            self.assertIn("10명", args[0])
            self.assertTrue(kwargs["ephemeral"])

            # 팀 나누기 → 같은 메시지가 결과로 바뀜
            split = interaction(host)
            await view._split_callback(split)
            split.response.send_message.assert_not_called()
            split.followup.send.assert_not_called()
            result_view = split.edit_original_response.call_args.kwargs["view"]
            self.assertIsInstance(result_view, TeamResultView)
            self.assertTrue(result_view.result.used_positions)
            self.assertEqual(result_view.selected_ids[0], host.id)
            result_view.to_components()

            # 설정 바꾸기 → 같은 메시지가 고른 값 그대로 팀 정하기 화면으로
            back = interaction(host)
            await result_view._edit_setup_callback(back)
            back.response.send_message.assert_not_called()
            formation = back.response.edit_message.call_args.kwargs["view"]
            self.assertIsInstance(formation, TeamFormationView)
            self.assertEqual(sorted(formation.setup.member_ids), sorted(m.id for m in self.members[:10]))
            self.assertEqual(formation.setup.mode_key, MODE_KEY_BALANCE_POSITIONS)

            # 구성 드롭다운에서 '직접 입력' → 입력 창만 뜸(새 메시지 없음)
            custom = interaction(host, {"values": [FORMAT_CUSTOM]})
            await formation._format_callback(custom)
            custom.response.send_modal.assert_called_once()
            custom.response.send_message.assert_not_called()

        asyncio.run(scenario())

    def test_result_match_and_board(self) -> None:
        async def scenario():
            host = self.members[0]
            ids = [m.id for m in self.members[:10]]
            ordered = self.cog.ordered_ids(ids, host.id)
            result = await self.cog.compute(self.guild, ordered, [5, 5], mode="balance", use_positions=True)
            result_view = TeamResultView(
                self.cog, self.guild, host,
                setup=SetupState(member_ids=ids, format_key="5:5", mode_key=MODE_KEY_BALANCE_POSITIONS),
                team_sizes=[5, 5], format_label="5:5", selected_ids=ordered, result=result,
            )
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

            ranks_before = self.cog.current_ranks(self.guild)
            rated = [[RatedPlayer(r["user_id"], r["elo"], r["games"]) for r in rows]
                     for rows in self.cog.store.rated_inputs(GUILD_ID, match)]
            match = await self.cog.store.record_result(
                GUILD_ID, match["id"], winner=0, changes=team_elo_updates(rated, 0), recorded_by=host.id
            )
            build_match_view(self.cog, self.guild, match).to_components()

            await self.cog.store.set_ranking_board(GUILD_ID, 7, 8)
            await self.cog.store.update_board_state(GUILD_ID, previous_ranks=ranks_before, last_match_id=match["id"])
            board = self.cog.build_ranking_view(self.guild, for_board=True)
            board.to_components()
            board_text = "\n".join(i.content for i in board.walk_children() if isinstance(i, discord.ui.TextDisplay))
            self.assertIn("🥇", board_text)
            self.assertIn("🆕", board_text)
            self.assertEqual(board_text.count("승 "), 10)

            multi = await self.cog.compute(self.guild, ordered[:8], [2, 2, 2, 2], mode="balance", use_positions=False)
            multi_view = TeamResultView(
                self.cog, self.guild, host,
                setup=SetupState(member_ids=ordered[:8], format_key="2:2:2:2"),
                team_sizes=[2, 2, 2, 2], format_label="2:2:2:2", selected_ids=ordered[:8], result=multi,
            )
            multi_view.to_components()
            self.assertIn("A팀", multi_view._result_text())

        asyncio.run(scenario())

    def test_resolve_format_and_voice(self) -> None:
        self.assertEqual(resolve_format(SetupState(format_key=FORMAT_AUTO), 10), ([5, 5], "5:5"))
        self.assertEqual(resolve_format(SetupState(format_key=FORMAT_AUTO), 9), ([5, 4], "5:4"))
        self.assertEqual(resolve_format(SetupState(format_key="2:2:2:2"), 8), ([2, 2, 2, 2], "2:2:2:2"))
        self.assertEqual(resolve_format(SetupState(format_key=FORMAT_CUSTOM, custom_text="3:3:2"), 8), ([3, 3, 2], "3:3:2"))
        self.assertIsNone(resolve_format(SetupState(format_key=FORMAT_CUSTOM), 8)[0])
        self.assertIsNone(resolve_format(SetupState(format_key=FORMAT_AUTO), 1)[0])
        self.assertEqual(state_from_format("4:4"), ("4:4", ""))
        self.assertEqual(state_from_format("5:4"), (FORMAT_CUSTOM, "5:4"))

        host = self.members[0]
        bot_member = fake_member(999, "봇", bot=True)
        host.voice = SimpleNamespace(channel=SimpleNamespace(members=[self.members[3], bot_member, host]))
        self.assertEqual(voice_member_ids(host), [host.id, self.members[3].id])
        host.voice = None
        self.assertEqual(voice_member_ids(host), [])
        self.assertEqual(MEMBERS_PER_PAGE, 25)

    def test_dynamic_button_template(self) -> None:
        async def scenario():
            button = MatchWinButton(12, 1)
            self.assertEqual(button.item.custom_id, "scrim:win:12:1")
            self.assertIsNotNone(MatchWinButton.__discord_ui_compiled_template__.fullmatch("scrim:win:12:1"))

        asyncio.run(scenario())


if __name__ == "__main__":
    unittest.main()
