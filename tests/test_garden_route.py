"""별도 정원 서비스(garden/server.py): 페이지·모델 파일을 내주고, 정원 API 요청은 봇으로 넘기는지 확인한다."""

from __future__ import annotations

import importlib.util
import json
import os
import unittest

import httpx
from fastapi.testclient import TestClient

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location("garden_server", os.path.join(ROOT, "garden", "server.py"))
garden_server = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(garden_server)

SPECIES = ("citrus", "apple", "cherry", "ginkgo")
BOT = "http://bot.railway.internal:8000"


class GardenStaticTest(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(garden_server.create_app(bot_url=BOT))

    def test_page_served_at_root(self) -> None:
        res = self.client.get("/")
        self.assertEqual(res.status_code, 200)
        self.assertIn("text/html", res.headers["content-type"])
        self.assertIn("models/", res.text)

    def test_old_garden_path_redirects(self) -> None:
        for path in ("/garden", "/garden/"):
            res = self.client.get(path, follow_redirects=False)
            self.assertIn(res.status_code, (301, 302, 307, 308), path)
            self.assertEqual(res.headers["location"], "/")

    def test_every_stage_model_exists(self) -> None:
        for sp in SPECIES:
            for st in range(1, 7):
                res = self.client.get(f"/models/{sp}/stage{st}.glb")
                self.assertEqual(res.status_code, 200, f"{sp} stage{st}")
                self.assertEqual(res.content[:4], b"glTF", f"{sp} stage{st}")

    def test_draco_decoder_served(self) -> None:
        for name in ("draco_wasm_wrapper.js", "draco_decoder.wasm", "draco_decoder.js"):
            self.assertEqual(self.client.get(f"/draco/{name}").status_code, 200, name)

    def test_health(self) -> None:
        self.assertEqual(self.client.get("/health").json(), {"status": "ok", "bot_api": True})


class GardenProxyTest(unittest.TestCase):
    def setUp(self) -> None:
        self.seen = []

        def handler(req: httpx.Request) -> httpx.Response:
            self.seen.append(req)
            return httpx.Response(200, json={"ok": True, "path": req.url.path}, headers={"set-cookie": "x=1"})

        self.client = TestClient(garden_server.create_app(bot_url=BOT, transport=httpx.MockTransport(handler)))

    def test_get_forwards_token_only(self) -> None:
        res = self.client.get("/api/v1/garden/me", headers={"X-Garden-Token": "1.2.abc", "Cookie": "secret=1"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["path"], "/api/v1/garden/me")
        req = self.seen[0]
        self.assertEqual(str(req.url), BOT + "/api/v1/garden/me")
        self.assertEqual(req.headers["x-garden-token"], "1.2.abc")
        self.assertNotIn("cookie", req.headers)
        self.assertNotIn("set-cookie", res.headers)
        self.assertEqual(res.headers["cache-control"], "no-store")

    def test_put_forwards_body(self) -> None:
        body = {"layout": [{"k": "rock", "x": 2, "z": 3, "r": 0}]}
        res = self.client.put("/api/v1/garden/me/state", headers={"X-Garden-Token": "t"}, json=body)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(self.seen[0].method, "PUT")
        self.assertEqual(json.loads(self.seen[0].content), body)

    def test_large_body_rejected(self) -> None:
        res = self.client.put("/api/v1/garden/me/state", content=b"x" * (garden_server.MAX_BODY + 1))
        self.assertEqual(res.status_code, 413)
        self.assertEqual(self.seen, [])

    def test_other_methods_and_paths_not_forwarded(self) -> None:
        self.assertEqual(self.client.delete("/api/v1/garden/me").status_code, 405)
        self.assertNotEqual(self.client.get("/api/v1/guilds/1/members/summary").status_code, 200)
        self.assertEqual(self.seen, [])

    def test_bot_down_and_missing_url(self) -> None:
        def down(req: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("refused", request=req)

        client = TestClient(garden_server.create_app(bot_url=BOT, transport=httpx.MockTransport(down)))
        self.assertEqual(client.get("/api/v1/garden/me").status_code, 502)
        self.assertEqual(TestClient(garden_server.create_app(bot_url="")).get("/api/v1/garden/me").status_code, 503)


if __name__ == "__main__":
    unittest.main()
