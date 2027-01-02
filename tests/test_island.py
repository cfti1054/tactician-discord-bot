"""먼종별 아일랜드 개인 링크, 음성 집계, 채널 권한, 프록시 통합 테스트."""

from __future__ import annotations

import asyncio
import os
import re
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, MagicMock, patch

import discord
import httpx
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

import island_link
from island_commands import sync_global_commands
from activity_board import BoardIslandButton
from activity_tracker import ActivityStore, ActivityTracker, KST
from api.app import create_app
from command_toggles import MANAGEABLE_COMMANDS
from island.server import create_app as web_app

GUILD = 111222333444555666
USER = 777888999000111222
WORLD = "/api/v1/island/world"
RANKINGS = "/api/v1/island/rankings"
ACTIVITY = "/api/v1/island/activity"
SHIP_COLOR = "/api/v1/island/ship-color"


def member(uid):
    return Obj(id=uid, display_name=f"멤버{uid}", bot=False, roles=[],
               voice=Obj(self_mute=False, mute=False, self_stream=False))


def channel(cid, *users, visible=True):
    return Obj(id=cid, name=f"채널{cid}", members=list(users),
               permissions_for=lambda viewer: Obj(view_channel=visible))


class IslandAssetTest(unittest.TestCase):
    def test_map_entry_only_offers_live_view_and_inline_catalogue(self):
        with TestClient(web_app("")) as client:
            for path in ("/", "/?frame_id=f", "/index.html"):
                with self.subTest(path=path):
                    html = client.get(path).text
                    for control in ("체험판", "data-hours", "mi-create", "mi-join", "mi-mute", "mi-stream"):
                        self.assertNotIn(control, html)
                    self.assertIn('id="mi-guide"', html)
                    self.assertIn('aria-controls="mi-rankings"', html)
                    self.assertIn('id="mi-rank-list"', html)
                    self.assertIn('id="mi-view"', html)
                    self.assertNotIn('id="mi-day"', html)
                    self.assertRegex(html, r'href="entry\.css\?v=[a-f0-9]+"')
                    self.assertRegex(html, r'src="harbor-dusk\.webp\?v=[a-f0-9]+"')
                    self.assertRegex(html, r'src="daylight\.js\?v=[a-f0-9]+"')
                    self.assertRegex(html, r'src="navigation\.js\?v=[a-f0-9]+"')
                    self.assertRegex(html, r'src="world\.js\?v=[a-f0-9]+"')
                    self.assertNotIn('target="_blank"', html)
                    self.assertRegex(html, r'src="ships\.js\?v=[a-f0-9]+"')

    def test_entry_pages_cannot_be_reused_after_deploy(self):
        with TestClient(web_app("")) as client:
            for path in ("/?frame_id=f", "/index.html", "/ships.html"):
                with self.subTest(path=path):
                    page = client.get(path)
                    self.assertEqual(page.status_code, 200)
                    self.assertIn("no-store", page.headers.get("cache-control", ""))

    def test_cached_map_and_sdk_are_replaced_on_deploy(self):
        with tempfile.TemporaryDirectory() as tmp:
            assets = Path(tmp) / "static"
            shutil.copytree(ROOT / "island" / "static", assets)

            def deploy(content):
                for name in ("island.js", "discord-activity.js", "harbor.js"):
                    (assets / name).write_text(content, encoding="utf-8")
                with patch("island.server.STATIC_DIR", str(assets)), TestClient(web_app("")) as client:
                    page = client.get("/?frame_id=new-session")
                    urls = dict(re.findall(r'src="((?:island|discord-activity|harbor)\.js)([^"]*)"', page.text))
                    self.assertEqual(set(urls), {"island.js", "discord-activity.js", "harbor.js"})
                    self.assertIn(f'data-harbor-src="harbor.js{urls["harbor.js"]}"', client.get("/ships.html").text)
                    for name, suffix in urls.items():
                        self.assertEqual(client.get("/" + name + suffix).text, content)
                    return urls

            old = deploy("first")
            self.assertEqual(old, deploy("first"))
            new = deploy("second")
            for asset in old:
                self.assertNotEqual(old[asset], new[asset])

    def test_entry_illustration_url_tracks_image_content(self):
        with tempfile.TemporaryDirectory() as tmp:
            assets = Path(tmp)
            (assets / "index.html").write_text('<img src="harbor-dusk.webp">', encoding="utf-8")
            (assets / "ships.html").write_text("", encoding="utf-8")

            def deploy(content):
                (assets / "harbor-dusk.webp").write_bytes(content)
                with patch("island.server.STATIC_DIR", tmp), TestClient(web_app("")) as client:
                    html = client.get("/?frame_id=f").text
                    urls = re.findall(r'src="(harbor-dusk\.webp\?v=[a-f0-9]+)"', html)
                    self.assertEqual(len(urls), 1)
                    self.assertEqual(client.get("/" + urls[0]).content, content)
                    return urls[0]

            first = deploy(b"\x89\x00\x01")
            self.assertEqual(first, deploy(b"\x89\x00\x01"))
            self.assertNotEqual(first, deploy(b"\x89\x00\x02"))


class IslandTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {
            "ISLAND_URL": "https://example.org/", "ISLAND_SECRET": "test", "GUILD_ID": str(GUILD)
        }))
        self.headers = {"X-Island-Token": island_link.make_token(GUILD, USER)}
        self.me, self.other = member(USER), member(23)
        self.other.voice.self_mute = self.other.voice.self_stream = True
        self.guild = Obj(id=GUILD, name="서버", unavailable=False, default_role=Obj(id=GUILD),
                         get_member=lambda uid: self.me if uid == USER else None,
                         voice_channels=[channel(1, self.other, Obj(bot=True)), channel(2),
                                         channel(3, member(55), visible=False)])
        self.me.guild = self.guild
        self.bot = MagicMock()
        self.bot.application_id = 123
        self.bot.command_roles.can_use.return_value = True
        self.bot.is_ready.return_value = True
        self.bot.get_guild.return_value = self.guild
        self.tracker = ActivityTracker(self.bot)
        self.tracker.store = ActivityStore(str(Path(self.enterContext(tempfile.TemporaryDirectory())) / "test.json"))
        self.bot.get_cog.return_value = self.tracker
        self.api = create_app(self.bot)
        self.client = self.enterContext(TestClient(self.api))

    def test_personal_link_and_expiry(self):
        url = island_link.island_link(GUILD, USER)
        self.assertTrue(url.startswith("https://example.org/#me="))
        token = url.split("#me=")[1]
        self.assertEqual(island_link.read_token(token), (GUILD, USER))
        for forged in [token.replace(str(USER), "23"), "💡", "1." * 100, ""]:
            self.assertIsNone(island_link.read_token(forged))
        with patch("island_link.time.time", return_value=int(token.split(".")[2])):
            self.assertIsNone(island_link.read_token(token))
        with patch.dict(os.environ, ISLAND_SECRET="changed"):
            self.assertIsNone(island_link.read_token(token))
        with patch.dict(os.environ, ISLAND_SECRET="", API_KEY=""):
            self.assertIsNone(island_link.island_link(GUILD, USER))

    def test_command_is_private(self):
        interaction = Obj(guild=self.guild, user=self.me, response=AsyncMock())
        asyncio.run(self.tracker.island.callback(self.tracker, interaction))
        kwargs = interaction.response.send_message.await_args.kwargs
        self.assertTrue(kwargs["ephemeral"])
        self.assertIn("#me=", kwargs["view"].children[0].url)

    def test_global_sync_keeps_discord_activity_entry_point(self):
        error = discord.HTTPException(MagicMock(status=400), {"code": 50240, "message": "entry point"})
        self.bot.tree.sync = AsyncMock(side_effect=error)
        command = MagicMock()
        command.to_dict.return_value = {"type": 1, "name": "아일랜드"}
        self.bot.tree.get_commands.return_value = [command]
        entry = {"id": "123", "type": 4, "name": "Launch", "handler": 2, "description": "Launch"}
        self.bot.http.get_global_commands = AsyncMock(return_value=[{**entry, "version": "9"}])
        self.bot.http.bulk_upsert_global_commands = AsyncMock(return_value=[{}, {}])
        self.assertEqual(asyncio.run(sync_global_commands(self.bot)), 2)
        self.bot.http.bulk_upsert_global_commands.assert_awaited_once_with(
            123, payload=[command.to_dict.return_value, entry])

    def test_persistent_board_button_always_sends_private_browser_link(self):
        async def run():
            await self.tracker.store.set_board(GUILD, 5, 77)
            response = AsyncMock()
            response.is_done = MagicMock(return_value=False)
            interaction = Obj(guild=self.guild, user=self.me, client=self.bot, response=response, message=Obj(id=77))
            button = await BoardIslandButton.from_custom_id(interaction, BoardIslandButton().item, None)
            with patch.dict(os.environ, DISCORD_CLIENT_SECRET="test"):
                await button.callback(interaction)
            response.edit_message.assert_not_awaited()
            response.launch_activity.assert_not_awaited()
            kwargs = response.send_message.await_args.kwargs
            self.assertTrue(kwargs["ephemeral"])
            token = kwargs["view"].children[0].url.split("#me=")[1]
            self.assertEqual(island_link.read_token(token), (GUILD, USER))
            interaction.message.id = 78
            await button.callback(interaction)
            self.assertNotIn("view", response.send_message.await_args.kwargs)
        asyncio.run(run())

    def test_board_and_api_respect_island_roles(self):
        self.bot.command_roles.can_use.return_value = False
        asyncio.run(self.tracker.store.set_board(GUILD, 5, 77))
        response = AsyncMock()
        interaction = Obj(guild=self.guild, user=self.me, response=response, message=Obj(id=77))
        with patch.dict(os.environ, DISCORD_CLIENT_SECRET="test"):
            asyncio.run(self.tracker.handle_board_island(interaction))
        response.launch_activity.assert_not_awaited()
        self.assertTrue(response.send_message.await_args.kwargs["ephemeral"])
        self.assertNotIn("view", response.send_message.await_args.kwargs)
        self.assertEqual(self.client.get(WORLD, headers=self.headers).status_code, 403)
        self.bot.command_roles.can_use.assert_called_with("아일랜드", self.me)

    def test_activity_signs_only_verified_members_through_proxy(self):
        app = web_app("http://bot", httpx.ASGITransport(app=self.api))
        body = {"guild_id": str(GUILD), "code": "temporary", "user_id": "123"}
        with TestClient(app) as client, patch.dict(os.environ, DISCORD_CLIENT_SECRET="test"), \
                patch("api.routes.island._discord_identity", new_callable=AsyncMock) as verify:
            verify.return_value = (USER, "oauth")
            result = client.post(ACTIVITY, json=body)
            verify.assert_awaited_once_with(123, "test", "temporary")
            self.assertEqual(result.status_code, 200)
            self.assertIn("no-store", result.headers["cache-control"])
            self.assertEqual(result.json()["access_token"], "oauth")
            token = result.json()["token"]
            self.assertEqual(island_link.read_token(token), (GUILD, USER))
            self.assertEqual(client.get(WORLD, headers={"X-Island-Token": token}).status_code, 200)
            verify.return_value = (999, "oauth")
            self.assertEqual(client.post(ACTIVITY, json=body).status_code, 403)
            self.assertEqual(client.post(ACTIVITY, content="x"*2050).status_code, 413)

    def test_auth_membership_and_readiness(self):
        self.assertEqual(self.client.get(WORLD).status_code, 401)
        with patch.dict(os.environ, GUILD_ID="99"):
            self.assertEqual(self.client.get(WORLD, headers=self.headers).status_code, 403)
        self.bot.is_ready.return_value = False
        self.assertEqual(self.client.get(WORLD, headers=self.headers).status_code, 503)
        self.bot.is_ready.return_value = True
        self.guild.get_member = lambda uid: None
        self.assertEqual(self.client.get(WORLD, headers=self.headers).status_code, 403)

    def test_world_through_web_service(self):
        store = self.tracker.store
        asyncio.run(store.add_voice_seconds(GUILD, USER, {"2026-12-01": 36000}))
        asyncio.run(store.add_voice_seconds(GUILD, 23, {"2026-12-02": 900}))
        now = datetime.now(KST)
        self.tracker.voice_sessions = {(GUILD, 23): now - timedelta(seconds=1800),
                                       (GUILD, 55): now - timedelta(hours=3)}
        app = web_app("http://bot", httpx.ASGITransport(app=self.api))
        with TestClient(app) as client, patch("api.routes.island.datetime") as clock:
            clock.now.return_value = now
            self.assertIn("먼종별 아일랜드", client.get("/").text)
            self.assertEqual(client.get("/island.js").status_code, 200)
            self.assertEqual(client.get("/health").json()["bot_api"], True)
            self.assertEqual(client.get(WORLD).status_code, 401)
            self.assertIn(client.put(WORLD).status_code, (404, 405))
            res = client.get(WORLD, headers=self.headers)
            self.assertEqual(res.status_code, 200)
            self.assertIn("no-store", res.headers["cache-control"])
            world = res.json()
            self.assertEqual(world["server_time_ms"], int(now.timestamp() * 1000))
            self.assertEqual(world["self_id"], str(USER))
            self.assertEqual(world["seconds"], 49500)
            self.assertEqual([c["id"] for c in world["channels"]], ["1", "2", "3"])
            self.assertEqual(world["channels"][0], {"id": "1", "name": "채널1"})
            me, other, private = world["members"]
            self.assertEqual(me["seconds"], 36000)
            self.assertIsNone(me["channel_id"])
            self.assertEqual(other["seconds"], 2700)
            self.assertTrue(other["muted"] and other["stream"])
            self.assertEqual((private["id"], private["channel_id"]), ("55", "3"))

    def test_rankings_use_current_members_and_live_voice_time(self):
        store = self.tracker.store
        now = datetime.now(KST)
        offline, newcomer, departed = member(31), member(32), member(33)
        self.guild.members = [newcomer, self.me, Obj(bot=True), offline, self.other]
        asyncio.run(store.set_ship_color(GUILD, offline.id, "#2fb7aa"))
        asyncio.run(store.set_ship_color(GUILD, USER, "#ef80b3"))
        for user, hours in [(self.me, 6), (self.other, 9), (offline, 8), (departed, 1500)]:
            asyncio.run(store.add_voice_seconds(GUILD, user.id, {"2026-12-01": hours * 3600}))
        self.tracker.voice_sessions[(GUILD, self.other.id)] = now - timedelta(hours=1, minutes=45)
        with TestClient(web_app("http://bot", httpx.ASGITransport(app=self.api))) as client, \
                patch("api.routes.island.datetime") as clock:
            clock.now.return_value = now
            self.assertEqual(client.get(RANKINGS).status_code, 401)
            res = client.get(RANKINGS, headers=self.headers)
            self.assertEqual(res.status_code, 200)
            self.assertIn("no-store", res.headers["cache-control"])
            self.assertEqual(res.json()["members"], [
                {"name": self.other.display_name, "hours": 10.75, "self": False, "color": None},
                {"name": offline.display_name, "hours": 8, "self": False, "color": "#2fb7aa"},
                {"name": self.me.display_name, "hours": 6, "self": True, "color": "#ef80b3"},
                {"name": newcomer.display_name, "hours": 0, "self": False, "color": None},
            ])
            self.guild.members.remove(self.other)
            members = client.get(RANKINGS, headers=self.headers).json()["members"]
            self.assertEqual([m["hours"] for m in members], [8, 6, 0])
            self.bot.command_roles.can_use.return_value = False
            self.assertEqual(client.get(RANKINGS, headers=self.headers).status_code, 403)

    def test_paint_is_persistent_visible_to_others_and_bound_to_the_token(self):
        self.guild.get_member = {USER: self.me, 23: self.other}.get
        self.guild.voice_channels = [channel(1, self.me, self.other)]
        other = {"X-Island-Token": island_link.make_token(GUILD, 23)}
        store = self.tracker.store
        with TestClient(web_app("http://bot", httpx.ASGITransport(app=self.api))) as client:
            def paint(value):
                return client.post(SHIP_COLOR, headers=self.headers, json={"color": value, "user_id": "23"})

            self.assertEqual(client.post(SHIP_COLOR, json={"color": None}).status_code, 401)
            self.assertEqual(paint("#123456").status_code, 422)
            self.assertEqual(paint("#2fb7aa").json(), {"color": "#2fb7aa"})
            store.load()
            self.assertEqual(store.get_guild_stats(GUILD), {})
            self.assertIsNone(store.ship_color(GUILD+1, USER))
            world = client.get(WORLD, headers=other).json()
            self.assertEqual({m["id"]: m["color"] for m in world["members"]},
                             {str(USER): "#2fb7aa", "23": None})
            self.assertEqual(paint(None).status_code, 200)
            store.load()
            self.assertIsNone(store.ship_color(GUILD, USER))
            self.bot.command_roles.can_use.return_value = False
            self.assertEqual(paint("#ff7444").status_code, 403)

    def test_private_rooms_have_islands_for_every_viewer(self):
        room = channel(10, self.other, visible=False)
        self.guild.voice_channels = [room, channel(11)]
        world = self.client.get(WORLD, headers=self.headers).json()
        self.assertEqual([c["id"] for c in world["channels"]], ["10", "11"])
        self.assertEqual([(m["id"], m["channel_id"]) for m in world["members"]],
                         [(str(USER), None), (str(self.other.id), "10")])

    def test_exclude_command_saves_id_and_hides_channel(self):
        room = channel(10, self.me, self.other)
        room.mention = "<#10>"
        self.guild.voice_channels = [room, channel(11)]
        self.me.voice.self_stream = True

        def run(*args):
            interaction = Obj(guild=self.guild, user=self.me, response=AsyncMock())
            asyncio.run(self.tracker.island_exclude.callback(self.tracker, interaction, *args))
            call = interaction.response.send_message.await_args
            self.assertTrue(call.kwargs["ephemeral"])
            return call.args[0]

        def world():
            return self.client.get(WORLD, headers=self.headers).json()

        self.assertIn("만들지 않습니다", run(room))
        self.assertIn("이미", run(room))
        self.assertEqual(self.tracker.store.hidden_island_channels(GUILD), {"10"})
        self.tracker.store.load()
        hidden = world()
        self.assertEqual([c["id"] for c in hidden["channels"]], ["11"])
        self.assertEqual([(m["id"], m["channel_id"], m["stream"]) for m in hidden["members"]],
                         [(str(USER), None, False)])
        self.assertTrue(self.tracker.island_exclude.default_permissions.manage_guild)

    def test_island_visibility_is_saved_by_guild_and_channel_id(self):
        trigger, room = channel(10), channel(11)
        trigger.name = room.name = "방 생성하기"
        self.guild.voice_channels = [trigger, room]

        def visible_ids():
            world = self.client.get(WORLD, headers=self.headers).json()
            return [c["id"] for c in world["channels"]]

        self.assertEqual(visible_ids(), ["10", "11"])
        store = self.tracker.store
        asyncio.run(store.set_island_hidden(GUILD, trigger.id, True))
        store.load()
        self.assertEqual(store.hidden_island_channels(GUILD), {"10"})
        self.assertEqual(store.hidden_island_channels(GUILD + 1), set())
        self.assertEqual(visible_ids(), ["11"])
        trigger.name = "새로운 통화 시작"
        self.assertEqual(visible_ids(), ["11"])
        replacement = channel(12)
        replacement.name = trigger.name
        self.guild.voice_channels = [replacement, room]
        self.assertEqual(visible_ids(), ["12", "11"])

    def test_island_registers_entry_and_exclude_commands(self):
        commands = [cmd.name for cmd in self.tracker.get_app_commands()]
        settings = [name for name, _ in MANAGEABLE_COMMANDS]
        for names in (commands, settings):
            self.assertEqual([name for name in names if name.startswith("아일랜드")], ["아일랜드", "아일랜드제외"])

    def _voice_channel(self, cid, category=123):
        voice = MagicMock(spec=discord.VoiceChannel)
        voice.id, voice.guild, voice.category_id = cid, self.guild, category
        voice.name, voice.members = f"대화방 {cid}", []
        voice.permissions_for = lambda _: Obj(view_channel=True)
        return voice

    async def _join_and_move(self, source, room, *, created=True, actor=None):
        tracker, actor = self.tracker, actor or self.me
        tracker.schedule_board_update = MagicMock()
        tracker._sync_mute = AsyncMock()
        self.guild.voice_channels = [source] if created else [source, room]
        source.members.append(actor)
        await tracker.on_voice_state_update(actor, Obj(channel=None), Obj(channel=source))
        if created:
            self.guild.voice_channels.append(room)
            await tracker.on_guild_channel_create(room)
        source.members.remove(actor)
        room.members = [actor]
        await tracker.on_voice_state_update(actor, Obj(channel=source), Obj(channel=room))

    def test_new_room_transfer_automatically_hides_only_the_source(self):
        source, room = self._voice_channel(10), self._voice_channel(11)
        asyncio.run(self._join_and_move(source, room))
        source.name = room.name
        self.tracker.store.load()
        self.assertEqual(self.tracker.store.hidden_island_channels(GUILD), {"10"})
        world = self.client.get(WORLD, headers=self.headers).json()
        self.assertEqual(world["channels"], [{"id": "11", "name": room.name}])
        self.assertEqual(world["members"][0]["channel_id"], "11")
        asyncio.run(self.tracker.on_guild_channel_delete(source))
        self.tracker.store.load()
        self.assertEqual(self.tracker.store.hidden_island_channels(GUILD), set())

    def test_unrelated_transfers_do_not_hide_channels(self):
        bot = Obj(id=43, guild=self.guild, bot=True)
        cases = ((20, 123, {"created": False}), (30, 123, {"actor": bot}), (40, 456, {}))
        for cid, category, options in cases:
            with self.subTest(category=category, **options):
                source, room = self._voice_channel(cid), self._voice_channel(cid+1, category)
                asyncio.run(self._join_and_move(source, room, **options))
                self.assertEqual(self.tracker.store.hidden_island_channels(GUILD), set())

    def test_creator_detection_requires_a_new_room_and_prompt_move(self):
        source, room = self._voice_channel(10), self._voice_channel(11)
        with patch("activity_tracker.time") as clock:
            clock.monotonic.side_effect = [100, 101, 102]
            asyncio.run(self.tracker.on_guild_channel_create(room))
            asyncio.run(self._join_and_move(source, room, created=False))
            self.assertEqual(self.tracker.store.hidden_island_channels(GUILD), set())
            clock.monotonic.side_effect = [200, 204, 206]
            asyncio.run(self._join_and_move(source, self._voice_channel(12)))
            self.assertEqual(self.tracker.store.hidden_island_channels(GUILD), set())

    def test_transfer_from_an_occupied_room_does_not_hide_it(self):
        source = self._voice_channel(10)
        source.members.append(self.other)
        asyncio.run(self._join_and_move(source, self._voice_channel(12)))
        world = self.client.get(WORLD, headers=self.headers).json()
        self.assertEqual([c["id"] for c in world["channels"]], ["10", "12"])

    def test_passing_through_creator_keeps_live_time_without_docking(self):
        trigger, room = channel(10, self.me), channel(1)
        trigger.name = "방 생성하기"
        self.guild.voice_channels = [trigger, room]
        asyncio.run(self.tracker.store.set_island_hidden(GUILD, trigger.id, True))
        now = datetime.now(KST)
        self.tracker.voice_sessions[(GUILD, USER)] = now - timedelta(seconds=7200)
        with patch("api.routes.island.datetime") as clock:
            clock.now.return_value = now
            for expected in (None, "1"):
                world = self.client.get(WORLD, headers=self.headers).json()
                self.assertEqual(world["seconds"], 7200)
                self.assertEqual(world["members"][0]["seconds"], 7200)
                self.assertEqual(world["members"][0]["channel_id"], expected)
                if expected is None:
                    room.members.append(trigger.members.pop())

    def test_temporary_voice_channels_follow_discord_across_polls(self):
        """eTeBot 생성 채널은 숨기고 실제 방은 비어 있어도 삭제될 때까지 유지한다."""
        app = web_app("http://bot", httpx.ASGITransport(app=self.api))
        client = self.enterContext(TestClient(app))
        trigger = channel(123456789012345677, self.me, self.other)
        trigger.name = "🔈 방_생성하기"
        self.guild.voice_channels = [trigger]
        asyncio.run(self.tracker.store.set_island_hidden(GUILD, trigger.id, True))

        def check(room=None, occupied=False):
            response = client.get(WORLD, headers=self.headers)
            self.assertEqual(response.status_code, 200)
            world = response.json()
            channels = [{"id": str(room.id), "name": room.name}] if room else []
            self.assertEqual(world["channels"], channels)
            ships = [(str(USER), None)]
            if occupied:
                ships.append((str(self.other.id), str(room.id)))
            self.assertCountEqual([(m["id"], m["channel_id"]) for m in world["members"]], ships)

        check()
        trigger.members.clear()
        room = channel(123456789012345678)
        room.name = "채널1"
        self.guild.voice_channels.append(room)
        check(room)
        room.members.extend([Obj(bot=True, display_name="eTeBot"), self.other])
        check(room, occupied=True)
        room.members.clear()
        check(room)
        self.guild.voice_channels.remove(room)
        check()

        reopened = channel(room.id + 1, self.other)
        reopened.name = room.name
        self.guild.voice_channels.append(reopened)
        check(reopened, occupied=True)
        asyncio.run(self.tracker.store.set_island_hidden(GUILD, reopened.id, True))
        check()

    def test_voice_move_across_midnight_and_reload(self):
        tracker = self.tracker
        tracker.schedule_board_update = MagicMock()
        tracker._sync_mute = AsyncMock()
        start = datetime(2026, 12, 20, 23, 59, tzinfo=KST)
        tracker.voice_sessions[(GUILD, USER)] = start
        self.assertEqual(tracker.store.voice_totals(GUILD), {})
        first, second, left = [Obj(channel=c) for c in [channel(1), channel(2), None]]
        with patch("activity_tracker.datetime", wraps=datetime) as clock:
            clock.now.return_value = start + timedelta(seconds=100)
            asyncio.run(tracker.on_voice_state_update(self.me, first, second))
            clock.now.return_value = start + timedelta(seconds=180)
            asyncio.run(tracker.on_voice_state_update(self.me, second, left))
        self.assertEqual(tracker.store.voice_totals(GUILD)[USER], 180)
        self.assertNotIn((GUILD, USER), tracker.voice_sessions)
        tracker.store.load()
        self.assertEqual(set(tracker.store.data[str(GUILD)]), {"_guild_name", str(USER)})
        self.assertEqual(tracker.store.voice_totals(GUILD), {USER: 180})
        self.assertEqual(tracker.store.get_user_stats(GUILD, USER)["2026-12-20"]["voice_seconds"], 60)
        self.assertEqual(list(tracker.store.get_guild_stats(GUILD)), [str(USER)])

    def test_proxy_forwards_only_the_world_request(self):
        def respond(request):
            self.assertEqual(str(request.url), "http://bot" + WORLD)
            self.assertNotIn("authorization", request.headers)
            self.assertNotIn("cookie", request.headers)
            self.assertEqual(request.headers["x-island-token"], self.headers["X-Island-Token"])
            return httpx.Response(403, json={"detail": "denied"})

        with TestClient(web_app("http://bot/", httpx.MockTransport(respond))) as client:
            res = client.get(WORLD + "?arg=1", headers={**self.headers, "Authorization": "other", "Cookie": "a=b"})
            self.assertEqual(res.status_code, 403)
            self.assertEqual(client.get("/api/v1/anything").status_code, 404)
        with TestClient(web_app("")) as client:
            self.assertEqual(client.get(WORLD, headers=self.headers).status_code, 503)
