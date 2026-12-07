"""activity.json의 _in_guild·_role_ids 저장과 출석 API 응답(in_guild·role_ids)을 확인한다."""

from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
import unittest
from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "src"))

from activity_tracker import (  # noqa: E402
    IN_GUILD_KEY,
    ROLE_IDS_KEY,
    ActivityStore,
    ActivityTracker,
    today_key,
)
from api.routes import attendance as A  # noqa: E402
from api.schemas import MemberPeriodDetail, MemberSummaryReport  # noqa: E402

GUILD_ID = 1
EVERYONE = SimpleNamespace(id=GUILD_ID, is_default=lambda: True)


def role(role_id: int):
    return SimpleNamespace(id=role_id, is_default=lambda: False)


def member(user_id: int, *roles, guild=None):
    return SimpleNamespace(
        id=user_id,
        bot=False,
        display_name=f"m{user_id}",
        roles=[EVERYONE, *roles],
        guild=guild,
    )


def make(tmpdir: str):
    members = {}
    guild = SimpleNamespace(
        id=GUILD_ID,
        name="G",
        chunked=True,
        get_member=lambda uid: members.get(uid),
    )
    bot = MagicMock()
    bot.guilds = [guild]
    bot.get_guild = lambda gid: guild if gid == GUILD_ID else None
    tracker = ActivityTracker(bot)
    tracker.store = ActivityStore(os.path.join(tmpdir, "activity.json"))
    return tracker, guild, members


def saved_user(tracker: ActivityTracker, user_id: int) -> dict:
    with open(tracker.store.filepath, encoding="utf-8") as handle:
        return json.load(handle)[str(GUILD_ID)][str(user_id)]


class MembershipStoreTest(unittest.TestCase):
    def test_events_update_activity_json(self):
        async def run():
            with tempfile.TemporaryDirectory() as tmpdir:
                tracker, guild, members = make(tmpdir)
                a = member(10, role(987654321098765432), guild=guild)
                members[10] = a
                await tracker.store.record(GUILD_ID, "G", 10, "m10", "messages")

                # 활동하면 소속 정보가 채워짐
                await tracker._save_membership(a, True)
                self.assertEqual(saved_user(tracker, 10)[IN_GUILD_KEY], True)
                self.assertEqual(saved_user(tracker, 10)[ROLE_IDS_KEY], ["987654321098765432"])

                # 역할이 바뀌면 갱신
                b = member(10, role(5), role(6), guild=guild)
                await tracker.on_member_update(a, b)
                self.assertEqual(saved_user(tracker, 10)[ROLE_IDS_KEY], ["5", "6"])

                # 나가면 false·[]
                await tracker.on_member_remove(b)
                self.assertEqual(saved_user(tracker, 10)[IN_GUILD_KEY], False)
                self.assertEqual(saved_user(tracker, 10)[ROLE_IDS_KEY], [])

                # 다시 들어오면 true
                await tracker.on_member_join(member(10, guild=guild))
                self.assertEqual(saved_user(tracker, 10)[IN_GUILD_KEY], True)
                self.assertEqual(saved_user(tracker, 10)[ROLE_IDS_KEY], [])

                # 활동 기록이 없는 사람은 항목을 만들지 않음
                await tracker.on_member_join(member(99, role(1), guild=guild))
                self.assertNotIn("99", tracker.store.data[str(GUILD_ID)])

        asyncio.run(run())

    def test_backfill_on_ready(self):
        async def run():
            with tempfile.TemporaryDirectory() as tmpdir:
                tracker, guild, members = make(tmpdir)
                members[10] = member(10, role(7), guild=guild)
                await tracker.store.record(GUILD_ID, "G", 10, "m10", "messages")
                await tracker.store.record(GUILD_ID, "G", 11, "나간사람", "messages")
                await tracker._backfill_names()
                self.assertEqual(tracker.store.get_membership(GUILD_ID, 10), (True, ["7"]))
                self.assertEqual(tracker.store.get_membership(GUILD_ID, 11), (False, []))

                # 멤버 목록을 다 못 받은 서버에서는 '나감'으로 바꾸지 않음
                guild.chunked = False
                tracker.store.set_membership(GUILD_ID, 11, True, ["7"])
                await tracker._backfill_names()
                self.assertEqual(tracker.store.get_membership(GUILD_ID, 11), (True, ["7"]))

        asyncio.run(run())

    def test_metadata_keys_are_not_read_as_days(self):
        async def run():
            with tempfile.TemporaryDirectory() as tmpdir:
                tracker, _, _ = make(tmpdir)
                await tracker.store.record(GUILD_ID, "G", 10, "m10", "messages", amount=3)
                tracker.store.set_membership(GUILD_ID, 10, True, ["7"])
                summary = tracker.store.summarize_user(GUILD_ID, 10)
                self.assertEqual(summary["attendance_days"], 1)
                self.assertEqual(summary["messages"], 3)
                self.assertEqual(list(summary["daily_stats"]), [today_key()])

        asyncio.run(run())


class MembershipApiTest(unittest.TestCase):
    def test_api_uses_live_cache_then_saved_values(self):
        async def run():
            with tempfile.TemporaryDirectory() as tmpdir:
                tracker, guild, members = make(tmpdir)
                members[10] = member(10, role(7), guild=guild)
                await tracker.store.record(GUILD_ID, "G", 10, "m10", "messages")
                await tracker.store.record(GUILD_ID, "G", 11, "나간사람", "messages")
                await tracker._backfill_names()
                store = tracker.store
                today = date.fromisoformat(today_key())
                args = dict(guild_id=str(GUILD_ID), from_date=today, to_date=today, min_voice_seconds=0, store=store)

                # 봇 캐시가 있으면 최신 캐시 값
                live = MemberSummaryReport.model_validate(
                    A.members_summary(bot=tracker.bot, **args).model_dump(by_alias=True)
                )
                self.assertEqual(
                    {m.user_id: (m.in_guild, m.role_ids) for m in live.members},
                    {"10": (True, ["7"]), "11": (False, [])},
                )

                # 봇이 서버 정보를 못 불러왔으면 activity.json 저장값
                not_ready = SimpleNamespace(get_guild=lambda gid: None)
                saved = A.members_summary(bot=not_ready, **args)
                self.assertEqual(
                    {m.user_id: (m.in_guild, m.role_ids) for m in saved.members},
                    {"10": (True, ["7"]), "11": (False, [])},
                )
                detail = MemberPeriodDetail.model_validate(
                    A.member_detail(user_id="10", bot=not_ready, **args)
                )
                self.assertEqual((detail.in_guild, detail.role_ids), (True, ["7"]))

                # 저장된 적도 없으면 null
                await store.record(GUILD_ID, "G", 12, "새사람", "messages")
                fresh = A.members_summary(bot=not_ready, **args)
                self.assertIn(("12", None, []), [(m.user_id, m.in_guild, m.role_ids) for m in fresh.members])

        asyncio.run(run())


if __name__ == "__main__":
    unittest.main()
