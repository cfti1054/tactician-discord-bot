from __future__ import annotations

import asyncio
import os
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import discord

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "src"))

from tft.client import NewsCard
from tft.cog import TftDigest, send_patch_summary
from tft.summarize import ChangeItem, PatchSummary, patch_change_keys


PATCH_ID = "patch-18.3"
PATCH_URL = "https://example.com/patch-18-3"


class FakeStore:
    def __init__(self, record=None) -> None:
        self.record = dict(record) if record else None
        self.snapshots = {}
        self.seen = []
        self.initialized = False

    def channel_patch_post(self, channel_id: int):
        return dict(self.record) if self.record else None

    def has_seen(self, article_id: str) -> bool:
        return article_id in self.seen

    async def mark_channel_patch_posted(
        self,
        channel_id: int,
        patch_id: str,
        content_hash: str,
        change_keys,
    ) -> None:
        self.record = {
            "patch_id": patch_id,
            "content_hash": content_hash,
            "change_keys": list(change_keys),
        }

    async def set_patch_snapshot(
        self,
        article_id: str,
        content_hash: str,
        change_keys,
    ) -> None:
        self.snapshots[article_id] = {
            "content_hash": content_hash,
            "change_keys": list(change_keys),
        }

    async def mark_seen(self, article_ids) -> None:
        for article_id in article_ids:
            if article_id not in self.seen:
                self.seen.append(article_id)

    async def mark_initialized(self, article_ids) -> None:
        self.initialized = True
        await self.mark_seen(article_ids)


class FakeChannel:
    def __init__(self, embeds=None) -> None:
        self.id = 123
        self._messages = [
            SimpleNamespace(
                author=SimpleNamespace(id=999),
                embeds=list(embeds or []),
            )
        ] if embeds else []

    def history(self, limit=100):
        async def iterate():
            for message in self._messages[:limit]:
                yield message

        return iterate()


def patch_embed(title_prefix: str) -> discord.Embed:
    return discord.Embed(title=f"{title_prefix} TFT 18.3", url=PATCH_URL)


class TftPollingTests(unittest.IsolatedAsyncioTestCase):
    def make_digest(self, store: FakeStore, summary: PatchSummary, content_hash: str):
        digest = object.__new__(TftDigest)
        digest.bot = SimpleNamespace(user=SimpleNamespace(id=999))
        digest.store = store
        digest._patch_sync_lock = asyncio.Lock()
        digest._latest_patch_card = AsyncMock(
            return_value=NewsCard(
                id=PATCH_ID,
                title="TFT 18.3",
                description="",
                url=PATCH_URL,
                published_at="",
                category="game-updates",
                category_title="",
                is_patch=True,
            )
        )
        digest._build_patch_state = AsyncMock(
            return_value=(summary, content_hash, patch_change_keys(summary))
        )
        return digest

    def make_summary(self) -> PatchSummary:
        return PatchSummary(
            title="TFT 18.3 패치",
            intro="",
            url=PATCH_URL,
            published_at="",
            image_url=None,
            buffs=[
                ChangeItem(
                    section="유닛",
                    text="공격력: 50 → 55",
                    kind="buff",
                )
            ],
        )

    async def test_hotfix_embed_does_not_count_as_full_patch(self):
        summary = self.make_summary()
        store = FakeStore(
            {
                "patch_id": PATCH_ID,
                "content_hash": "old-hash",
                "change_keys": [],
            }
        )
        digest = self.make_digest(store, summary, "new-hash")
        channel = FakeChannel([patch_embed("🔥")])

        with (
            patch("tft.cog.send_patch_summary", new_callable=AsyncMock) as send_full,
            patch("tft.cog.send_hotfix_summary", new_callable=AsyncMock) as send_hotfix,
        ):
            status = await digest._sync_channel_patch_alerts(channel)

        self.assertEqual(status, "posted_full")
        send_full.assert_awaited_once()
        send_hotfix.assert_not_awaited()
        self.assertEqual(store.record["content_hash"], "new-hash")
        self.assertIn(PATCH_ID, store.seen)

    async def test_hotfix_posts_only_after_full_patch_exists(self):
        summary = self.make_summary()
        store = FakeStore(
            {
                "patch_id": PATCH_ID,
                "content_hash": "old-hash",
                "change_keys": [],
            }
        )
        digest = self.make_digest(store, summary, "new-hash")
        channel = FakeChannel([patch_embed("📌")])

        with (
            patch("tft.cog.send_patch_summary", new_callable=AsyncMock) as send_full,
            patch("tft.cog.send_hotfix_summary", new_callable=AsyncMock) as send_hotfix,
        ):
            status = await digest._sync_channel_patch_alerts(channel)

        self.assertEqual(status, "posted_hotfix")
        send_full.assert_not_awaited()
        send_hotfix.assert_awaited_once()
        self.assertEqual(store.record["content_hash"], "new-hash")

    async def test_full_patch_failure_does_not_advance_state(self):
        summary = self.make_summary()
        original_record = {
            "patch_id": "patch-18.2",
            "content_hash": "18.2-hash",
            "change_keys": ["old"],
        }
        store = FakeStore(original_record)
        digest = self.make_digest(store, summary, "new-hash")
        channel = FakeChannel()

        with (
            patch(
                "tft.cog.send_patch_summary",
                new_callable=AsyncMock,
                side_effect=RuntimeError("Discord send failed"),
            ),
            patch("tft.cog.send_hotfix_summary", new_callable=AsyncMock) as send_hotfix,
        ):
            with self.assertRaisesRegex(RuntimeError, "Discord send failed"):
                await digest._sync_patch_poll(channel, initial=True)

        send_hotfix.assert_not_awaited()
        self.assertEqual(store.record, original_record)
        self.assertEqual(store.snapshots, {})
        self.assertEqual(store.seen, [])
        self.assertFalse(store.initialized)

    async def test_unchanged_full_patch_does_not_duplicate(self):
        summary = self.make_summary()
        keys = patch_change_keys(summary)
        store = FakeStore(
            {
                "patch_id": PATCH_ID,
                "content_hash": "same-hash",
                "change_keys": keys,
            }
        )
        digest = self.make_digest(store, summary, "same-hash")
        channel = FakeChannel([patch_embed("📌")])

        with (
            patch("tft.cog.send_patch_summary", new_callable=AsyncMock) as send_full,
            patch("tft.cog.send_hotfix_summary", new_callable=AsyncMock) as send_hotfix,
        ):
            status = await digest._sync_channel_patch_alerts(channel)

        self.assertEqual(status, "up_to_date")
        send_full.assert_not_awaited()
        send_hotfix.assert_not_awaited()

    async def test_older_patch_backlog_does_not_replace_latest_channel_record(self):
        summary = self.make_summary()
        latest_record = {
            "patch_id": PATCH_ID,
            "content_hash": "latest-hash",
            "change_keys": patch_change_keys(summary),
        }
        store = FakeStore(latest_record)
        digest = self.make_digest(store, summary, "older-hash")
        older_card = NewsCard(
            id="patch-18.2",
            title="TFT 18.2",
            description="",
            url="https://example.com/patch-18-2",
            published_at="",
            category="game-updates",
            category_title="",
            is_patch=True,
        )
        digest.client = SimpleNamespace(
            fetch_patch_cards=AsyncMock(return_value=[older_card])
        )
        digest._build_patch_state = AsyncMock(
            return_value=(summary, "older-hash", patch_change_keys(summary))
        )

        with patch("tft.cog.send_patch_summary", new_callable=AsyncMock) as send_full:
            posted = await digest._post_unseen_patch_backlog(
                FakeChannel(),
                latest_patch_id=PATCH_ID,
                limit=2,
            )

        self.assertEqual(posted, 1)
        send_full.assert_awaited_once()
        self.assertEqual(store.record, latest_record)
        self.assertIn("patch-18.2", store.seen)


def http_error(status: int, code: int) -> discord.HTTPException:
    response = SimpleNamespace(status=status, reason="error")
    return discord.HTTPException(response, {"code": code, "message": "error"})


class SizeLimitedTarget:
    def __init__(self, max_fields: int, error=None) -> None:
        self.max_fields = max_fields
        self.error = error or http_error(413, 40005)
        self.sent = []

    async def send(self, content=None, embeds=None):
        if sum(len(embed.fields) for embed in embeds) > self.max_fields:
            raise self.error
        self.sent.append((content, embeds))


class TftSendSplitTests(unittest.IsolatedAsyncioTestCase):
    def make_large_summary(self) -> PatchSummary:
        return PatchSummary(
            title="TFT 18.4 패치",
            intro="",
            url=PATCH_URL,
            published_at="",
            image_url=None,
            buffs=[
                ChangeItem(section=f"유닛 {index}", text=f"공격력: {index} → {index + 1}", kind="buff")
                for index in range(8)
            ],
        )

    async def test_payload_too_large_splits_and_delivers_all_fields(self):
        target = SizeLimitedTarget(max_fields=3)

        await send_patch_summary(target, self.make_large_summary(), prefix="시작")

        delivered = [
            field.name
            for _, embeds in target.sent
            for embed in embeds
            for field in embed.fields
            if field.name.startswith("▸")
        ]
        self.assertEqual(delivered, [f"▸ 유닛 {index}" for index in range(8)])
        self.assertEqual(target.sent[0][0], "시작")
        self.assertTrue(all(content is None for content, _ in target.sent[1:]))

    async def test_other_http_errors_are_not_split(self):
        target = SizeLimitedTarget(max_fields=0, error=http_error(403, 50013))

        with self.assertRaises(discord.HTTPException):
            await send_patch_summary(target, self.make_large_summary())

        self.assertEqual(target.sent, [])


if __name__ == "__main__":
    unittest.main()
