"""디스코드 연결 없이 활동 현황판 화면 계산·직렬화·갱신 흐름을 확인한다."""

from __future__ import annotations

import asyncio
import os
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "src"))

from activity_board import (  # noqa: E402
    BOARD_MAX_RANK_ROWS,
    BOARD_REFRESH_COOLDOWN,
    BoardRefreshButton,
    RankPagerView,
    RankRow,
    VoiceRow,
    build_board_view,
    build_rank_rows,
    build_rank_text,
    build_today_text,
    format_duration,
)
from activity_tracker import KST, ActivityStore, ActivityTracker  # noqa: E402

NOW = datetime(2026, 12, 7, 21, 30, tzinfo=KST)
TODAY = "2026-12-07"


def day(**values) -> dict:
    base = {"voice_joins": 0, "voice_seconds": 0, "voice_messages": 0, "messages": 0}
    base.update(values)
    return base


def total_text_length(view: discord.ui.LayoutView) -> int:
    return sum(len(item.content) for item in view.walk_children() if isinstance(item, discord.ui.TextDisplay))


class RankRowsTest(unittest.TestCase):
    def test_sorts_by_voice_then_chat_and_adds_live_seconds(self):
        users = {
            "1": {TODAY: day(voice_seconds=600, messages=1)},
            "2": {TODAY: day(voice_seconds=600, messages=5)},
            "3": {TODAY: day(voice_seconds=100)},
            "4": {"2026-12-06": day(voice_seconds=9999)},  # 어제만 활동 → 제외
        }
        rows = build_rank_rows(users, TODAY, {"3": 1000, "5": 30}, lambda uid: f"u{uid}")
        self.assertEqual([r.user_id for r in rows], ["3", "2", "1", "5"])
        self.assertEqual(rows[0].voice_seconds, 1100)  # 저장 100 + 진행 중 1000
        self.assertEqual(rows[-1].voice_seconds, 30)  # 저장 기록이 없어도 지금 음성에 있으면 포함

    def test_joined_only_member_is_listed(self):
        rows = build_rank_rows({"1": {TODAY: day(voice_joins=1)}}, TODAY, {}, str)
        self.assertEqual(len(rows), 1)

    def test_format_duration(self):
        self.assertEqual(format_duration(0), "0분")
        self.assertEqual(format_duration(30), "1분 미만")
        self.assertEqual(format_duration(7800), "2시간 10분")


class BoardViewTest(unittest.TestCase):
    def test_two_boxes_and_refresh_button(self):
        voice = [VoiceRow("홍길동", "롤 내전방", NOW - timedelta(minutes=12), True, False)]
        ranks = [RankRow("1", "홍길동", 7800, 34, 5)]
        view = build_board_view(NOW, voice, ranks, 3)
        containers = [c for c in view.children if isinstance(c, discord.ui.Container)]
        self.assertEqual(len(containers), 2)
        top, bottom = (c.children[0].content for c in containers)
        self.assertIn("📊 오늘의 활동 (12월 7일 (월), KST)", top)
        self.assertIn("🔇 마이크 끔", top)
        self.assertIn("🏆 오늘 활동 순위", bottom)
        self.assertIn("🥇 **홍길동** — 음성 2시간 10분 · 메시지 34 · 음성채팅 5", bottom)
        payload = view.to_components()  # 직렬화 오류가 없어야 한다
        rows = [c for c in payload if c["type"] == discord.ComponentType.action_row.value]
        self.assertEqual(
            [b["custom_id"] for b in rows[0]["components"]],
            ["activity:board:prev", "activity:board:next", "activity:board:refresh"],
        )
        self.assertEqual(
            [c.get("accent_color") for c in payload if c["type"] == discord.ComponentType.container.value],
            [discord.Colour.green().value, discord.Colour.gold().value],
        )

    def test_server_mute_wins_over_self_mute(self):
        text = build_today_text(NOW, [VoiceRow("a", "c", None, True, True)], [], 0)
        self.assertIn("🔈 서버 음소거", text)
        self.assertNotIn("🔇", text)

    def test_empty_state(self):
        self.assertIn("아무도 없습니다", build_today_text(NOW, [], [], 0))
        self.assertIn("아직 오늘 활동한 멤버가 없습니다", build_rank_text([]))

    def test_large_server_stays_within_message_limit(self):
        long = "가" * 32
        voice = [VoiceRow(f"{long}{i}", long, NOW, i % 2 == 0, False) for i in range(200)]
        ranks = [RankRow(str(i), f"{long}{i}", 9999, 999, 99) for i in range(200)]
        view = build_board_view(NOW, voice, ranks, 999)
        self.assertLessEqual(total_text_length(view), 4000)
        self.assertIn("1 / 10 페이지 · 전체 200명", build_rank_text(ranks))
        view.to_components()


def buttons_of(view: discord.ui.LayoutView) -> list:
    rows = [c for c in view.to_components() if c["type"] == discord.ComponentType.action_row.value]
    return rows[0]["components"]


class PagingTest(unittest.TestCase):
    ranks = [RankRow(str(i), f"멤버{i + 1}", 1000 - i, 0, 0) for i in range(45)]

    def test_pages_continue_rank_numbers(self):
        page2 = build_rank_text(self.ranks, 1)
        self.assertIn("`21` **멤버21**", page2)
        self.assertIn("`40` **멤버40**", page2)
        self.assertNotIn("멤버41", page2)
        self.assertIn("2 / 3 페이지", page2)
        self.assertIn("3 / 3 페이지", build_rank_text(self.ranks, 99))  # 범위를 넘으면 마지막 페이지

    def test_board_arrows(self):
        many = buttons_of(build_board_view(NOW, [], self.ranks, 0))
        self.assertEqual(
            [(b["custom_id"], b.get("disabled", False)) for b in many],
            [("activity:board:prev", True), ("activity:board:next", False), ("activity:board:refresh", False)],
        )
        few = buttons_of(build_board_view(NOW, [], self.ranks[:20], 0))
        self.assertTrue(few[1].get("disabled"))  # 20명 이하면 ▶ 잠금

    def test_private_pager_moves_and_recomputes(self):
        async def run():
            rows = list(self.ranks)
            view = RankPagerView(lambda: rows, page=1)
            prev_btn, next_btn = buttons_of(view)
            self.assertFalse(prev_btn.get("disabled", False))
            self.assertFalse(next_btn.get("disabled", False))

            rows.append(RankRow("new", "새멤버", 1, 0, 0))  # 넘기는 사이 순위가 바뀌어도 최신으로
            interaction = SimpleNamespace(response=MagicMock(edit_message=AsyncMock()))
            await view._go(1)(interaction)
            new_view = interaction.response.edit_message.await_args.kwargs["view"]
            self.assertEqual(new_view.page, 2)
            self.assertIn("전체 46명", new_view.children[0].children[0].content)
            self.assertTrue(buttons_of(new_view)[1].get("disabled"))  # 마지막 페이지 ▶ 잠금

        asyncio.run(run())

    def test_board_next_opens_private_page_two(self):
        async def run():
            with tempfile.TemporaryDirectory() as tmpdir:
                tracker, guild, _, _ = make_tracker(tmpdir)
                for i in range(25):
                    await tracker.store.record(1, "G", 100 + i, f"m{i}", "messages", amount=25 - i)
                response = MagicMock(send_message=AsyncMock())
                await tracker.handle_rank_pager(SimpleNamespace(guild=guild, response=response))
                kwargs = response.send_message.await_args.kwargs
                self.assertTrue(kwargs["ephemeral"])
                self.assertEqual(kwargs["view"].page, 1)
                self.assertIn("`21` **m20**", kwargs["view"].children[0].children[0].content)

        asyncio.run(run())


def make_tracker(tmpdir: str):
    bot = MagicMock()
    tracker = ActivityTracker(bot)
    tracker.store = ActivityStore(os.path.join(tmpdir, "activity.json"))
    channel = MagicMock(spec=discord.TextChannel)
    channel.id = 555
    sent = MagicMock(id=777, pinned=False)
    sent.pin = AsyncMock()
    channel.send = AsyncMock(return_value=sent)
    partial = MagicMock()
    partial.edit = AsyncMock(return_value=sent)
    channel.get_partial_message = MagicMock(return_value=partial)
    guild = SimpleNamespace(
        id=1,
        name="G",
        voice_channels=[],
        stage_channels=[],
        get_channel=lambda cid: channel if cid == 555 else None,
        get_member=lambda uid: None,
    )
    return tracker, guild, channel, partial


class BoardFlowTest(unittest.TestCase):
    def test_post_then_edit_then_repost_when_deleted(self):
        async def run():
            with tempfile.TemporaryDirectory() as tmpdir:
                tracker, guild, channel, partial = make_tracker(tmpdir)
                await tracker.store.set_board(1, 555)
                await tracker.refresh_board(guild)
                channel.send.assert_awaited_once()
                self.assertEqual(tracker.store.get_board(1)["message_id"], "777")

                await tracker.refresh_board(guild)
                partial.edit.assert_awaited_once()
                self.assertEqual(channel.send.await_count, 1)

                partial.edit.side_effect = discord.NotFound(MagicMock(status=404), "gone")
                await tracker.refresh_board(guild)
                self.assertEqual(channel.send.await_count, 2)

                await tracker.store.set_board(1, None)
                self.assertIsNone(await tracker.refresh_board(guild))
                self.assertEqual(tracker.store.board_guild_ids(), [])

        asyncio.run(run())

    def test_refresh_button_cooldown(self):
        async def run():
            with tempfile.TemporaryDirectory() as tmpdir:
                tracker, guild, _, _ = make_tracker(tmpdir)
                await tracker.store.set_board(1, 555, 777)
                response = MagicMock(edit_message=AsyncMock(), send_message=AsyncMock())
                interaction = SimpleNamespace(guild=guild, response=response)

                await tracker.handle_board_refresh(interaction)
                response.edit_message.assert_awaited_once()

                await tracker.handle_board_refresh(interaction)  # 바로 다시 누르면 대기 안내
                self.assertEqual(response.edit_message.await_count, 1)
                self.assertIn("초 뒤", response.send_message.await_args.args[0])

                tracker._board_last_edit[1] = time.monotonic() - BOARD_REFRESH_COOLDOWN - 1
                await tracker.handle_board_refresh(interaction)
                self.assertEqual(response.edit_message.await_count, 2)

        asyncio.run(run())

    def test_board_key_is_not_treated_as_user(self):
        async def run():
            with tempfile.TemporaryDirectory() as tmpdir:
                tracker, _, _, _ = make_tracker(tmpdir)
                await tracker.store.set_board(1, 555, 777)
                await tracker.store.record(1, "G", 42, "a", "messages")
                self.assertEqual(list(tracker.store.get_guild_stats(1)), ["42"])

        asyncio.run(run())

    def test_live_voice_seconds_start_at_midnight(self):
        tracker = ActivityTracker(MagicMock())
        tracker.voice_sessions[(1, 42)] = NOW - timedelta(days=1)
        tracker.voice_sessions[(2, 43)] = NOW - timedelta(minutes=5)  # 다른 서버
        live = tracker._live_voice_seconds(1, NOW)
        self.assertEqual(live, {"42": 21 * 3600 + 30 * 60})

    def test_refresh_button_is_dynamic(self):
        self.assertEqual(BoardRefreshButton().item.custom_id, "activity:board:refresh")


if __name__ == "__main__":
    unittest.main()
