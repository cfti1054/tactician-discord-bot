from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "src"))

from team.rating import RatedPlayer, team_elo_updates
from team.store import MATCH_CANCELLED, MATCH_PENDING, MATCH_RECORDED, MATCH_UNDONE, ScrimStore

GUILD = 111
OTHER_GUILD = 222


def run(coro):
    return asyncio.run(coro)


class ScrimStoreTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "scrim.json")
        self.store = ScrimStore(self.path)
        self.store.load()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    async def _play(self, store: ScrimStore, winner: int, teams=None):
        teams = teams or [[{"user_id": "1", "position": None}, {"user_id": "2", "position": None}],
                          [{"user_id": "3", "position": None}, {"user_id": "4", "position": None}]]
        match = await store.create_match(
            GUILD, host_id=1, format_label="2:2", mode="balance", teams=teams, channel_id=10, message_id=20
        )
        rated = [[RatedPlayer(r["user_id"], r["elo"], r["games"]) for r in rows] for rows in store.rated_inputs(GUILD, match)]
        changes = team_elo_updates(rated, winner)
        return await store.record_result(GUILD, match["id"], winner=winner, changes=changes, recorded_by=1)

    def test_defaults_without_saving(self) -> None:
        player = self.store.player(GUILD, 5)
        self.assertEqual((player["elo"], player["wins"], player["tier"]), (1000, 0, None))
        self.assertFalse(os.path.exists(self.path))

    def test_profile_per_guild_and_reload(self) -> None:
        run(self.store.set_profile(GUILD, 5, name="하늘별", tier="GOLD", positions=["mid", "top"]))
        self.assertIsNone(self.store.player(OTHER_GUILD, 5)["tier"])
        reloaded = ScrimStore(self.path)
        reloaded.load()
        self.assertEqual(reloaded.player(GUILD, 5)["tier"], "GOLD")
        self.assertEqual(reloaded.player(GUILD, 5)["positions"], ["mid", "top"])

    def test_record_ranking_undo(self) -> None:
        match = run(self._play(self.store, 0))
        self.assertEqual(match["status"], MATCH_RECORDED)
        self.assertEqual(self.store.player(GUILD, 1)["elo"], 1020)  # K 40 (신규), 기대 0.5
        self.assertEqual(self.store.player(GUILD, 3)["elo"], 990)  # 패배 −20 × 0.5
        self.assertEqual(self.store.player(GUILD, 1)["wins"], 1)
        self.assertEqual(self.store.player(GUILD, 3)["losses"], 1)

        ranking = self.store.ranking(GUILD)
        self.assertEqual([row["user_id"] for row in ranking[:2]], ["1", "2"])
        self.assertEqual(len(self.store.ranking(GUILD, lambda uid: uid != 2)), 3)

        with self.assertRaises(ValueError):
            run(self.store.record_result(GUILD, match["id"], winner=1, changes=[], recorded_by=1))

        undone = run(self.store.undo_last_result(GUILD))
        self.assertEqual(undone["status"], MATCH_UNDONE)
        for uid in ("1", "2", "3", "4"):
            player = self.store.player(GUILD, uid)
            self.assertEqual((player["elo"], player["wins"], player["losses"]), (1000, 0, 0))
        self.assertEqual(self.store.ranking(GUILD), [])
        self.assertIsNone(run(self.store.undo_last_result(GUILD)))

    def test_undo_is_lifo(self) -> None:
        run(self._play(self.store, 0))
        second = run(self._play(self.store, 1))
        undone = run(self.store.undo_last_result(GUILD))
        self.assertEqual(undone["id"], second["id"])
        self.assertEqual(self.store.player(GUILD, 1)["wins"], 1)
        self.assertEqual(self.store.player(GUILD, 1)["losses"], 0)

    def test_cancel_and_reset(self) -> None:
        pending = run(self.store.create_match(
            GUILD, host_id=1, format_label="1:1", mode="random",
            teams=[[{"user_id": "1"}], [{"user_id": "2"}]], channel_id=None, message_id=None,
        ))
        self.assertEqual(pending["status"], MATCH_PENDING)
        run(self._play(self.store, 0))
        season = run(self.store.reset_season(GUILD))
        self.assertEqual(season, 2)
        self.assertEqual(self.store.get_match(GUILD, pending["id"])["status"], MATCH_CANCELLED)
        self.assertEqual(self.store.player(GUILD, 1)["elo"], 1000)
        # 지난 시즌 기록은 되돌리지 않는다
        self.assertIsNone(run(self.store.undo_last_result(GUILD)))

    def test_ranking_board_state(self) -> None:
        run(self.store.set_ranking_board(GUILD, 99, 100))
        run(self.store.update_board_state(GUILD, previous_ranks={"1": 2}, last_match_id=3))
        board = self.store.ranking_board(GUILD)
        self.assertEqual((board["channel_id"], board["message_id"], board["previous_ranks"]), ("99", "100", {"1": 2}))
        run(self.store.set_ranking_board(GUILD, 99, 101))
        self.assertEqual(self.store.ranking_board(GUILD)["previous_ranks"], {"1": 2})
        run(self.store.set_ranking_board(GUILD, None))
        self.assertIsNone(self.store.ranking_board(GUILD))

    def test_corrupt_file_is_moved_aside(self) -> None:
        with open(self.path, "w", encoding="utf-8") as handle:
            handle.write("{ broken")
        store = ScrimStore(self.path)
        store.load()
        self.assertEqual(store.data, {"guilds": {}})
        self.assertTrue(any(name.startswith("scrim.json.corrupt-") for name in os.listdir(self.tmp.name)))

    def test_atomic_write_leaves_no_temp(self) -> None:
        run(self.store.set_profile(GUILD, 5, name="a", tier="IRON", positions=[]))
        self.assertEqual(os.listdir(self.tmp.name), ["scrim.json"])
        with open(self.path, encoding="utf-8") as handle:
            self.assertIn(str(GUILD), json.load(handle)["guilds"])


if __name__ == "__main__":
    unittest.main()
