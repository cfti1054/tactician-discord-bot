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
    BOARD_PAGE_RESET_SECONDS,
    BOARD_REFRESH_COOLDOWN,
    PAGE_SIZE,
    BoardMonthSelect,
    RankRow,
    TotalRow,
    VoiceRow,
    available_months,
    build_board_view,
    build_rank_rows,
    build_rank_text,
    build_today_text,
    build_total_rows,
    build_total_text,
    format_duration,
    month_key,
)
from activity_tracker import KST, ActivityStore, ActivityTracker  # noqa: E402

NOW = datetime(2026, 12, 7, 21, 30, tzinfo=KST)
TODAY = "2026-12-07"
CONTAINER = discord.ComponentType.container.value
ACTION_ROW = discord.ComponentType.action_row.value
TEXT = discord.ComponentType.text_display.value


def day(**values) -> dict:
    base = {"voice_joins": 0, "voice_seconds": 0, "voice_messages": 0, "messages": 0}
    base.update(values)
    return base


def total_text_length(view: discord.ui.LayoutView) -> int:
    return sum(len(item.content) for item in view.walk_children() if isinstance(item, discord.ui.TextDisplay))


def buttons_in(component: dict) -> list:
    """Container 또는 ActionRow 안의 버튼 (custom_id, disabled)."""
    rows = [component] if component["type"] == ACTION_ROW else [
        c for c in component["components"] if c["type"] == ACTION_ROW
    ]
    return [
        (b["custom_id"], b.get("disabled", False))
        for row in rows
        for b in row["components"]
        if b["type"] == discord.ComponentType.button.value
    ]


def texts_in(component: dict) -> str:
    return "\n".join(c["content"] for c in component["components"] if c["type"] == TEXT)


def total_row(i: int, **values) -> TotalRow:
    base = dict(voice_joins=1, voice_seconds=1000 - i, voice_messages=0, messages=0, mute_seconds=0)
    base.update(values)
    return TotalRow(str(i), f"멤버{i + 1}", **base)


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
        self.assertEqual(format_duration(64 * 3600 + 22 * 60), "64시간 22분")
        self.assertEqual(format_duration(1234 * 3600), "1,234시간 0분")


class TotalRowsTest(unittest.TestCase):
    DEC = "2026-12-"
    users = {
        "1": {
            "_user_name": "a",
            "2026-11-30": day(voice_joins=99, voice_seconds=99999, voice_messages=99, messages=99, user_voice_mute=99),
            "2026-12-01": day(voice_joins=30, voice_seconds=100000, voice_messages=1000, messages=5, user_voice_mute=1200),
            TODAY: day(voice_joins=28, voice_seconds=131720, voice_messages=587, messages=6, user_voice_mute=1200),
        },
        "2": {TODAY: day(voice_joins=1, voice_seconds=999999)},  # 서버를 나간 사람
        "3": {TODAY: day(messages=3)},
        "4": {"2026-11-15": day(voice_seconds=500)},  # 지난달만 활동
    }

    def test_sums_this_month_for_members_in_guild_only(self):
        rows = build_total_rows(self.users, lambda uid: uid != "2", {}, {}, lambda uid: f"u{uid}", self.DEC)
        self.assertEqual([r.user_id for r in rows], ["1", "3"])  # 4는 12월 기록이 없어 빠짐
        first = rows[0]
        self.assertEqual(
            (first.voice_joins, first.voice_seconds, first.voice_messages, first.messages, first.mute_seconds),
            (58, 231720, 1587, 11, 2400),  # 11/30 기록은 빠짐
        )

    def test_next_month_starts_fresh(self):
        self.assertEqual(build_total_rows(self.users, lambda uid: True, {}, {}, str, "2027-01-"), [])

    def test_adds_live_voice_and_mute(self):
        rows = build_total_rows(self.users, lambda uid: True, {"1": 80, "9": 60}, {"1": 30}, str, self.DEC)
        by_id = {r.user_id: r for r in rows}
        self.assertEqual(by_id["1"].voice_seconds, 231800)
        self.assertEqual(by_id["1"].mute_seconds, 2430)
        self.assertEqual(by_id["9"].voice_seconds, 60)  # 저장 기록이 없어도 음성 중이면 포함

    def test_line_shows_five_stats_and_month(self):
        rows = build_total_rows(self.users, lambda uid: uid == "1", {}, {}, lambda uid: "홍길동", self.DEC)
        text = build_total_text(rows, NOW)
        self.assertIn("📈 전체 통계 순위 (12월)", text)
        self.assertIn("12/1 ~ 12/31", text)
        self.assertIn("🥇 **홍길동**", text)
        self.assertIn("입장 58회 · 음성 64시간 22분 · 음성채팅 1,587개 · 메시지 11개 · 음소거 40분", text)

    def test_month_range_label(self):
        self.assertIn("2/1 ~ 2/28", build_total_text([], datetime(2027, 2, 3, tzinfo=KST)))
        self.assertIn("2/1 ~ 2/29", build_total_text([], datetime(2028, 2, 3, tzinfo=KST)))
        self.assertIn("아직 1월에 기록된 활동이 없습니다", build_total_text([], datetime(2027, 1, 1, tzinfo=KST)))


class BoardViewTest(unittest.TestCase):
    def test_four_boxes_with_island_entry_arrows_and_refresh(self):
        voice = [VoiceRow("홍길동", "롤 내전방", NOW - timedelta(minutes=12), True, False)]
        ranks = [RankRow("1", "홍길동", 7800, 34, 5)]
        totals = [total_row(0)]
        payload = build_board_view(NOW, voice, ranks, totals, 3).to_components()
        boxes = [c for c in payload if c["type"] == CONTAINER]
        self.assertEqual(len(boxes), 4)
        self.assertEqual(
            [b.get("accent_color") for b in boxes],
            [discord.Colour.green().value, discord.Colour.gold().value,
             discord.Colour.blurple().value, discord.Colour.teal().value],
        )
        self.assertIn("📊 오늘의 활동 (12월 7일 (월), KST)", texts_in(boxes[0]))
        self.assertIn("🔇 마이크 끔", texts_in(boxes[0]))
        self.assertIn("🥇 **홍길동** — 음성 2시간 10분 · 메시지 34 · 음성채팅 5", texts_in(boxes[1]))
        self.assertIn("📈 전체 통계 순위", texts_in(boxes[2]))
        self.assertIn("먼종별 아일랜드", texts_in(boxes[3]))
        self.assertEqual(buttons_in(boxes[3]), [("activity:board:island", False)])
        button = boxes[3]["components"][1]["components"][0]
        self.assertEqual(button["label"], "아일랜드 입장하기")
        self.assertEqual(button["emoji"]["name"], "🏝️")
        self.assertNotIn("url", button)
        # 순위 박스마다 ◀ ▶ (1페이지뿐이면 둘 다 잠김)
        self.assertEqual(
            buttons_in(boxes[1]), [("activity:board:today:prev", True), ("activity:board:today:next", True)]
        )
        self.assertEqual(
            buttons_in(boxes[2]), [("activity:board:total:prev", True), ("activity:board:total:next", True)]
        )
        refresh_rows = [c for c in payload if c["type"] == ACTION_ROW]
        self.assertEqual(buttons_in(refresh_rows[0]), [("activity:board:refresh", False)])

    def test_server_mute_wins_over_self_mute(self):
        text = build_today_text(NOW, [VoiceRow("a", "c", None, True, True)], [], 0)
        self.assertIn("🔈 서버 음소거", text)
        self.assertNotIn("🔇", text)

    def test_empty_state(self):
        self.assertIn("아무도 없습니다", build_today_text(NOW, [], [], 0))
        self.assertIn("아직 오늘 활동한 멤버가 없습니다", build_rank_text([]))
        self.assertIn("아직 12월에 기록된 활동이 없습니다", build_total_text([], NOW))

    def test_large_server_stays_within_message_limit(self):
        long = "가" * 32
        voice = [VoiceRow(f"{long}{i}", long, NOW, i % 2 == 0, False) for i in range(200)]
        ranks = [RankRow(str(i), f"{long}{i}", 999999, 99999, 99999) for i in range(200)]
        totals = [
            TotalRow(str(i), f"{long}{i}", 99999, 99999999, 9999999, 9999999, 9999999) for i in range(200)
        ]
        months = [f"20{y:02d}-{m:02d}" for y in range(24, 27) for m in range(12, 0, -1)][:25]
        for pages in ({}, {"today": 19, "total": 19}):
            view = build_board_view(NOW, voice, ranks, totals, 99999, pages=pages, months=months)
            self.assertLessEqual(total_text_length(view), 4000)
            view.to_components()


class MonthSelectTest(unittest.TestCase):
    users = {
        "1": {"_user_name": "a", "2025-12-30": day(messages=1), "2026-11-02": day(voice_seconds=3600), TODAY: day()},
        "2": {"2026-10-01": day(messages=1)},
    }

    def test_available_months_newest_first_and_always_has_current(self):
        self.assertEqual(
            available_months(self.users, NOW), ["2026-12", "2026-11", "2026-10", "2025-12"]
        )
        self.assertEqual(available_months({}, NOW), ["2026-12"])
        many = {"1": {f"20{y:02d}-{m:02d}-01": day() for y in range(10, 14) for m in range(1, 13)}}
        self.assertEqual(len(available_months(many, NOW)), 25)  # 드롭다운 최대 25개

    def test_past_month_title_and_select_default(self):
        nov = datetime(2026, 11, 1, tzinfo=KST)
        text = build_total_text([], nov, 0, NOW)
        self.assertIn("📈 전체 통계 순위 (11월)", text)
        self.assertIn("11/1 ~ 11/30", text)
        self.assertIn("지난 달 기록", text)
        self.assertIn("11월에 기록된 활동이 없습니다", text)
        self.assertIn("(2025년 12월)", build_total_text([], datetime(2025, 12, 1, tzinfo=KST), 0, NOW))

        payload = build_board_view(
            NOW, [], [], [], 0, total_month=nov, months=available_months(self.users, NOW)
        ).to_components()
        total_box = [c for c in payload if c["type"] == CONTAINER][2]
        select = [
            comp for row in total_box["components"] if row["type"] == ACTION_ROW for comp in row["components"]
            if comp["type"] == discord.ComponentType.select.value
        ][0]
        self.assertEqual(select["custom_id"], "activity:board:month")
        self.assertEqual(
            [(o["value"], o["label"], o.get("default", False)) for o in select["options"]],
            [
                ("2026-12", "2026년 12월 (이번 달)", False),
                ("2026-11", "2026년 11월", True),
                ("2026-10", "2026년 10월", False),
                ("2025-12", "2025년 12월", False),
            ],
        )


class PagingTest(unittest.TestCase):
    ranks = [RankRow(str(i), f"멤버{i + 1}", 1000 - i, 0, 0) for i in range(25)]
    totals = [total_row(i) for i in range(25)]

    def test_pages_continue_rank_numbers(self):
        page2 = build_rank_text(self.ranks, 1)
        self.assertIn("`11` **멤버11**", page2)
        self.assertIn("`20` **멤버20**", page2)
        self.assertNotIn("멤버21", page2)
        self.assertIn("2 / 3 페이지 · 전체 25명", page2)
        self.assertIn("3 / 3 페이지", build_rank_text(self.ranks, 99))  # 범위를 넘으면 마지막 페이지
        self.assertIn("`21` **멤버21**", build_total_text(self.totals, NOW, 2))

    def test_arrow_states_follow_page(self):
        payload = build_board_view(NOW, [], self.ranks, self.totals, 0, pages={"today": 2, "total": 1}).to_components()
        today_box, total_box = [c for c in payload if c["type"] == CONTAINER][1:3]
        self.assertEqual([d for _, d in buttons_in(today_box)], [False, True])  # 마지막 페이지 ▶ 잠금
        self.assertEqual([d for _, d in buttons_in(total_box)], [False, False])
        self.assertEqual(PAGE_SIZE, 10)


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
    members = {}
    guild = SimpleNamespace(
        id=1,
        name="G",
        voice_channels=[],
        stage_channels=[],
        get_channel=lambda cid: channel if cid == 555 else None,
        get_member=lambda uid: members.get(uid),
        members_by_id=members,
    )
    return tracker, guild, channel, partial


def button_interaction(guild):
    response = MagicMock(edit_message=AsyncMock(), send_message=AsyncMock(), defer=AsyncMock())
    return SimpleNamespace(guild=guild, response=response)


def assert_no_new_message(test: unittest.TestCase, interaction) -> None:
    interaction.response.send_message.assert_not_awaited()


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

    def test_refresh_button_never_sends_new_message(self):
        async def run():
            with tempfile.TemporaryDirectory() as tmpdir:
                tracker, guild, _, _ = make_tracker(tmpdir)
                await tracker.store.set_board(1, 555, 777)
                interaction = button_interaction(guild)

                await tracker.handle_board_refresh(interaction)
                interaction.response.edit_message.assert_awaited_once()

                await tracker.handle_board_refresh(interaction)  # 재사용 대기 중 → 조용히 무시
                self.assertEqual(interaction.response.edit_message.await_count, 1)
                interaction.response.defer.assert_awaited_once()

                tracker._board_last_edit[1] = time.monotonic() - BOARD_REFRESH_COOLDOWN - 1
                await tracker.handle_board_refresh(interaction)
                self.assertEqual(interaction.response.edit_message.await_count, 2)

                await tracker.store.set_board(1, None)  # 꺼진 현황판의 버튼도 조용히
                await tracker.handle_board_refresh(interaction)
                assert_no_new_message(self, interaction)

        asyncio.run(run())

    def test_page_buttons_edit_board_in_place(self):
        async def run():
            with tempfile.TemporaryDirectory() as tmpdir:
                tracker, guild, _, _ = make_tracker(tmpdir)
                await tracker.store.set_board(1, 555, 777)
                for i in range(25):
                    guild.members_by_id[100 + i] = SimpleNamespace(display_name=f"m{i}")
                    await tracker.store.record(1, "G", 100 + i, f"m{i}", "messages", amount=25 - i)
                interaction = button_interaction(guild)

                await tracker.handle_board_page(interaction, "total", 1)
                view = interaction.response.edit_message.await_args.kwargs["view"]
                payload = view.to_components()
                total_box = [c for c in payload if c["type"] == CONTAINER][2]
                self.assertIn("`11` **m10**", texts_in(total_box))
                self.assertEqual(tracker._board_pages[1], {"today": 0, "total": 1})

                for _ in range(5):  # 마지막 페이지에서 ▶ 연타해도 범위를 넘지 않음
                    await tracker.handle_board_page(interaction, "total", 1)
                self.assertEqual(tracker._board_pages[1]["total"], 2)
                await tracker.handle_board_page(interaction, "total", -1)
                self.assertEqual(tracker._board_pages[1]["total"], 1)
                assert_no_new_message(self, interaction)

                # 한동안 아무도 안 넘기면 첫 페이지로
                tracker._board_paged_at[1] = time.monotonic() - BOARD_PAGE_RESET_SECONDS - 1
                self.assertEqual(tracker._current_pages(1), {"today": 0, "total": 0})

        asyncio.run(run())

    def test_month_select_switches_board_and_resets(self):
        async def run():
            with tempfile.TemporaryDirectory() as tmpdir:
                tracker, guild, _, _ = make_tracker(tmpdir)
                await tracker.store.set_board(1, 555, 777)
                guild.members_by_id[10] = SimpleNamespace(display_name="홍길동")
                now = datetime.now(KST)
                last_month = (now.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
                tracker.store.data["1"]["10"] = {
                    "_user_name": "홍길동",
                    f"{last_month}-15": day(voice_joins=3, voice_seconds=7200, messages=4),
                }
                tracker.voice_sessions[(1, 10)] = now - timedelta(days=40)  # 지난 달엔 진행 중 시간 안 더함
                tracker._board_pages[1] = {"today": 0, "total": 3}

                # 디스코드가 보내는 것처럼 드롭다운 값을 채워 콜백 실행
                item = await BoardMonthSelect.from_custom_id(
                    None, BoardMonthSelect.build([last_month], last_month, now).item, None
                )
                item._refresh_state(None, {"values": [last_month]})
                interaction = button_interaction(guild)
                interaction.client = SimpleNamespace(get_cog=lambda name: tracker)
                await item.callback(interaction)

                self.assertEqual(tracker._board_month[1], last_month)
                self.assertEqual(tracker._board_pages[1]["total"], 0)  # 달을 바꾸면 1페이지
                view = interaction.response.edit_message.await_args.kwargs["view"]
                total_box = [c for c in view.to_components() if c["type"] == CONTAINER][2]
                self.assertIn("입장 3회 · 음성 2시간 0분", texts_in(total_box))
                assert_no_new_message(self, interaction)

                # 기록에 없는 달은 무시
                await tracker.handle_board_month(interaction, "1999-01")
                self.assertEqual(tracker._board_month[1], last_month)

                # 3분 지나면 이번 달로 복귀
                tracker._board_paged_at[1] = time.monotonic() - BOARD_PAGE_RESET_SECONDS - 1
                self.assertEqual(month_key(tracker._selected_month(1, now)), month_key(now))
                self.assertNotIn(1, tracker._board_month)

                # 이번 달을 고르면 저장값을 지움
                tracker._board_month[1] = last_month
                await tracker.handle_board_month(interaction, month_key(now))
                self.assertNotIn(1, tracker._board_month)

        asyncio.run(run())

    def test_total_excludes_members_who_left(self):
        async def run():
            with tempfile.TemporaryDirectory() as tmpdir:
                tracker, guild, _, _ = make_tracker(tmpdir)
                guild.members_by_id[10] = SimpleNamespace(display_name="남은사람")
                await tracker.store.record(1, "G", 10, "남은사람", "messages")
                await tracker.store.record(1, "G", 11, "나간사람", "messages", amount=50)
                self.assertEqual([r.name for r in tracker.total_rows(guild, datetime.now(KST))], ["남은사람"])
                # 오늘 순위는 오늘 활동한 사람 그대로 (서버 소속으로 거르지 않음)
                self.assertEqual(len(tracker.rank_rows(guild, datetime.now(KST))), 2)

        asyncio.run(run())

    def test_board_key_is_not_treated_as_user(self):
        async def run():
            with tempfile.TemporaryDirectory() as tmpdir:
                tracker, _, _, _ = make_tracker(tmpdir)
                await tracker.store.set_board(1, 555, 777)
                await tracker.store.record(1, "G", 42, "a", "messages")
                self.assertEqual(list(tracker.store.get_guild_stats(1)), ["42"])

        asyncio.run(run())

    def test_live_seconds(self):
        tracker = ActivityTracker(MagicMock())
        tracker.voice_sessions[(1, 42)] = NOW - timedelta(days=1)
        tracker.voice_sessions[(2, 43)] = NOW - timedelta(minutes=5)  # 다른 서버
        tracker.mute_sessions[(1, 42, "user_voice_mute")] = NOW - timedelta(minutes=3)
        tracker.mute_sessions[(1, 42, "oper_voice_mute")] = NOW - timedelta(minutes=9)  # 서버 음소거는 제외
        self.assertEqual(tracker._live_voice_seconds(1, NOW), {"42": 21 * 3600 + 30 * 60})
        self.assertEqual(tracker._live_voice_seconds(1, NOW, since=NOW - timedelta(days=30)), {"42": 86400})
        self.assertEqual(tracker._live_mute_seconds(1, NOW, since=NOW - timedelta(days=30)), {"42": 180})

    def test_live_seconds_cut_at_month_start(self):
        # 11/30 23:00에 들어와 12/1 01:00 현재 아직 음성 중 → 12월 통계에는 1시간만
        tracker = ActivityTracker(MagicMock())
        now = datetime(2026, 12, 1, 1, 0, tzinfo=KST)
        tracker.voice_sessions[(1, 42)] = datetime(2026, 11, 30, 23, 0, tzinfo=KST)
        tracker.mute_sessions[(1, 42, "user_voice_mute")] = datetime(2026, 11, 30, 23, 30, tzinfo=KST)
        guild = SimpleNamespace(id=1, get_member=lambda uid: SimpleNamespace(display_name="a"))
        tracker.store = ActivityStore(os.path.join(tempfile.mkdtemp(), "a.json"))
        row = tracker.total_rows(guild, now)[0]
        self.assertEqual((row.voice_seconds, row.mute_seconds), (3600, 3600))


if __name__ == "__main__":
    unittest.main()
