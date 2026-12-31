import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from island.server import WEATHER, create_app


class SeoulWeatherTest(unittest.TestCase):
    def test_shared_report_expiry_and_failure_backoff(self):
        calls = []

        def respond(request):
            calls.append(request)
            self.assertEqual(request.url.host, "api.open-meteo.com")
            self.assertEqual(request.url.params["latitude"], "37.5665")
            self.assertNotIn("x-island-token", request.headers)
            if len(calls) > 1:
                raise httpx.ReadTimeout("offline")
            return httpx.Response(200, json={"current": {
                "time": 9000, "weather_code": 73, "snow_depth": .03, "snowfall": .25, "rain": None,
            }})

        with TestClient(create_app("", httpx.MockTransport(respond))) as client, patch("island.server.time") as clock:
            clock.time.return_value = 9150
            clock.monotonic.return_value = 1
            report = client.get(WEATHER, headers={"X-Island-Token": "private"}).json()
            self.assertEqual((report["code"], report["snow_depth"], report["rain"]), (73, .03, 0))
            self.assertEqual(client.get(WEATHER).json(), report)
            self.assertEqual(len(calls), 1)
            clock.monotonic.return_value = 302
            self.assertEqual(client.get(WEATHER).json(), report)
            self.assertEqual(client.get(WEATHER).json(), report)
            self.assertEqual(len(calls), 2)
            clock.time.return_value = 13000
            clock.monotonic.return_value = 4000
            self.assertEqual(client.get(WEATHER).status_code, 503)
            self.assertEqual(client.get("/health").status_code, 200)

    def test_malformed_or_old_data_is_unavailable(self):
        for data in ({}, {"current": {"time": 0, "weather_code": 81}}, {"current": None}):
            with self.subTest(data=data):
                transport = httpx.MockTransport(lambda _: httpx.Response(200, json=data))
                with TestClient(create_app("", transport)) as client:
                    self.assertEqual(client.get(WEATHER).status_code, 503)
