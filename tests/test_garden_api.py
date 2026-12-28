"""나무 정원 개인 링크 키와 /api/v1/garden API를 디스코드 연결 없이 확인한다."""

from __future__ import annotations

import asyncio
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "src"))

from fastapi.testclient import TestClient  # noqa: E402

import garden_link  # noqa: E402
from activity_tracker import KST, ActivityStore, ActivityTracker, today_key  # noqa: E402
from api.app import create_app  # noqa: E402

GUILD, USER, OTHER = 111222333444555666, 777888999000111222, 123


class TokenTest(unittest.TestCase):
    def test_round_trip(self) -> None:
        token = garden_link.make_token(GUILD, USER, secret="s3")
        self.assertEqual(garden_link.read_token(token, secret="s3"), (GUILD, USER))

    def test_tampered_or_wrong_secret(self) -> None:
        token = garden_link.make_token(GUILD, USER, secret="s3")
        forged = token.replace(str(USER), str(OTHER))
        self.assertIsNone(garden_link.read_token(forged, secret="s3"))
        self.assertIsNone(garden_link.read_token(token, secret="other"))
        self.assertIsNone(garden_link.read_token("garbage", secret="s3"))
        self.assertIsNone(garden_link.make_token(GUILD, USER, secret=""))

    def test_link_keeps_key_after_hash(self) -> None:
        with patch.dict(os.environ, {"GARDEN_SECRET": "s3", "GARDEN_URL": "https://x.example/garden/"}):
            url = garden_link.garden_link(GUILD, USER)
        self.assertTrue(url.startswith("https://x.example/garden/#me="))
        with patch.dict(os.environ, {"GARDEN_SECRET": "s3"}):
            self.assertEqual(garden_link.read_token(url.split("#me=")[1]), (GUILD, USER))

    def test_link_needs_garden_url(self) -> None:
        # 봇 서비스의 공개 도메인은 정원 주소가 아니므로 쓰지 않는다
        env = {"GARDEN_SECRET": "s3", "GARDEN_URL": "", "RAILWAY_PUBLIC_DOMAIN": "bot.example"}
        with patch.dict(os.environ, env):
            self.assertIsNone(garden_link.garden_link(GUILD, USER))


class GardenApiTest(unittest.TestCase):
    def setUp(self) -> None:
        # Python 3.9: 다른 테스트가 이벤트 루프를 닫아도 ActivityStore의 asyncio.Lock()이 만들어지게
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        self.tmp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {"GARDEN_SECRET": "s3", "GUILD_ID": str(GUILD)})
        self.env.start()
        self.tracker = ActivityTracker(MagicMock())
        self.tracker.store = ActivityStore(os.path.join(self.tmp.name, "activity.json"))
        self.now = datetime.now(KST)
        yesterday = today_key(self.now - timedelta(days=1))
        self.tracker.store.data = {
            str(GUILD): {
                "_guild_name": "테스트 서버",
                str(USER): {"_user_name": "나무지기", yesterday: {"voice_seconds": 3600, "messages": 5}},
                str(OTHER): {"_user_name": "다른 사람", yesterday: {"voice_seconds": 99}},
            }
        }
        bot = MagicMock()
        bot.get_cog.return_value = self.tracker
        self.client = TestClient(create_app(bot))
        self.headers = {"X-Garden-Token": garden_link.make_token(GUILD, USER)}

    def tearDown(self) -> None:
        self.env.stop()
        self.tmp.cleanup()
        asyncio.set_event_loop(None)
        self.loop.close()

    def test_requires_valid_key(self) -> None:
        self.assertEqual(self.client.get("/api/v1/garden/me").status_code, 401)
        bad = {"X-Garden-Token": f"{GUILD}.{USER}.nope"}
        self.assertEqual(self.client.get("/api/v1/garden/me", headers=bad).status_code, 401)

    def test_other_guild_rejected(self) -> None:
        headers = {"X-Garden-Token": garden_link.make_token(999, USER)}
        self.assertEqual(self.client.get("/api/v1/garden/me", headers=headers).status_code, 403)

    def test_returns_only_own_days_with_live_voice(self) -> None:
        # 20분째 음성 채널에 있는 중
        self.tracker.voice_sessions[(GUILD, USER)] = datetime.now(KST) - timedelta(minutes=20)
        res = self.client.get("/api/v1/garden/me", headers=self.headers)
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["user_name"], "나무지기")
        self.assertEqual(body["guild_name"], "테스트 서버")
        self.assertEqual(body["days"][0]["voice_seconds"], 3600)
        today = body["days"][-1]
        self.assertEqual(today["date"], body["today"])
        self.assertGreaterEqual(today["voice_seconds"], 20 * 60 - 5)
        self.assertEqual(today["voice_joins"], 1)
        self.assertEqual(body["collected"], {"date": body["today"], "voice": 0, "chat": 0, "attend": 0})

    def test_save_state_round_trip(self) -> None:
        today = today_key(datetime.now(KST))
        body = {"choices": [None, "citrus", "banana"], "collected": {"date": today, "voice": 30, "chat": 8, "attend": 40}}
        res = self.client.put("/api/v1/garden/me/state", headers=self.headers, json=body)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["choices"], [None, "citrus", None])
        got = self.client.get("/api/v1/garden/me", headers=self.headers).json()
        self.assertEqual(got["choices"], [None, "citrus", None])
        self.assertEqual(got["collected"]["voice"], 30)
        # 다른 멤버 기록은 그대로
        self.assertNotIn("_garden", self.tracker.store.data[str(GUILD)][str(OTHER)])

    def test_layout_saved_and_unknown_items_dropped(self) -> None:
        self.assertIsNone(self.client.get("/api/v1/garden/me", headers=self.headers).json()["layout"])
        layout = [
            {"k": "bench", "x": 2, "z": 5, "r": 3},
            {"k": "tree:apple", "x": -5, "z": -5, "r": 0},
            {"k": "tree:banana", "x": 4, "z": 4, "r": 0},
            {"k": "rocket", "x": 0, "z": 6, "r": 0},
        ]
        res = self.client.put("/api/v1/garden/me/state", headers=self.headers, json={"layout": layout})
        self.assertEqual(res.status_code, 200)
        got = self.client.get("/api/v1/garden/me", headers=self.headers).json()["layout"]
        self.assertEqual([p["k"] for p in got], ["bench", "tree:apple"])
        self.assertEqual(got[0], {"k": "bench", "x": 2, "z": 5, "r": 3})

    def test_layout_out_of_bounds_rejected(self) -> None:
        bad = {"layout": [{"k": "rock", "x": 30, "z": 0, "r": 0}]}
        self.assertEqual(self.client.put("/api/v1/garden/me/state", headers=self.headers, json=bad).status_code, 422)
        many = {"layout": [{"k": "rock", "x": 0, "z": 0, "r": 0}] * 301}
        self.assertEqual(self.client.put("/api/v1/garden/me/state", headers=self.headers, json=many).status_code, 422)

    def test_old_collected_resets_next_day(self) -> None:
        self.tracker.store.data[str(GUILD)][str(USER)]["_garden"] = {
            "choices": [], "collected": {"date": "2000-01-01", "voice": 99, "chat": 0, "attend": 0}}
        got = self.client.get("/api/v1/garden/me", headers=self.headers).json()
        self.assertEqual(got["collected"]["voice"], 0)

    def test_garden_key_is_not_a_day(self) -> None:
        self.tracker.store.data[str(GUILD)][str(USER)]["_garden"] = {"choices": ["apple"]}
        summary = self.tracker.store.summarize_user(GUILD, USER)
        self.assertNotIn("_garden", summary["daily_stats"])


if __name__ == "__main__":
    unittest.main()
