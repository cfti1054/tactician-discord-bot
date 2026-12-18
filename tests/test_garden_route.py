"""나무 정원 페이지와 Blender 모델 파일이 API 서버에서 열리는지 확인한다."""

from __future__ import annotations

import os
import sys
import unittest
from unittest.mock import MagicMock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "src"))

from fastapi.testclient import TestClient  # noqa: E402

from api.app import create_app  # noqa: E402

SPECIES = ("citrus", "apple", "cherry", "ginkgo")


class GardenRouteTest(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(create_app(MagicMock()))

    def test_garden_redirects_to_slash(self) -> None:
        res = self.client.get("/garden", follow_redirects=False)
        self.assertIn(res.status_code, (301, 302, 307, 308))
        self.assertEqual(res.headers["location"], "/garden/")

    def test_page_served(self) -> None:
        res = self.client.get("/garden/")
        self.assertEqual(res.status_code, 200)
        self.assertIn("text/html", res.headers["content-type"])
        self.assertIn("models/", res.text)

    def test_every_stage_model_exists(self) -> None:
        for sp in SPECIES:
            for st in range(1, 7):
                res = self.client.get(f"/garden/models/{sp}/stage{st}.glb")
                self.assertEqual(res.status_code, 200, f"{sp} stage{st}")
                self.assertEqual(res.content[:4], b"glTF", f"{sp} stage{st}")

    def test_draco_decoder_served(self) -> None:
        for name in ("draco_wasm_wrapper.js", "draco_decoder.wasm", "draco_decoder.js"):
            self.assertEqual(self.client.get(f"/garden/draco/{name}").status_code, 200, name)


if __name__ == "__main__":
    unittest.main()
