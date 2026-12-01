from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "src"))

from team.rating import (
    RatedPlayer,
    apply_loss_ratio,
    balance_elo_weight,
    compute_skill,
    round_half_away,
    team_elo_updates,
    tier_seed,
)


def vet(user_id: str, elo: int) -> RatedPlayer:
    return RatedPlayer(user_id, elo, 20)


class SkillTest(unittest.TestCase):
    """rolsaeng balanceEloWeight·computeSkill 케이스"""

    def test_weight(self) -> None:
        self.assertEqual(balance_elo_weight(0), 0)
        self.assertEqual(balance_elo_weight(1), 0.02)
        self.assertEqual(balance_elo_weight(5), 0.1)
        self.assertEqual(balance_elo_weight(10), 0.2)
        self.assertEqual(balance_elo_weight(11), 0.2)
        with self.assertRaises(ValueError):
            balance_elo_weight(-1)

    def test_skill(self) -> None:
        self.assertEqual(compute_skill(None, 0, "GOLD"), 1200)
        self.assertEqual(compute_skill(None, 3, "DIAMOND"), round_half_away(0.06 * 1000 + 0.94 * 1800))
        self.assertEqual(compute_skill(1300, 10, "SILVER"), 1060)
        self.assertEqual(compute_skill(None, 0, None), 1000)
        self.assertEqual(compute_skill(None, 0, "UNRANKED"), 1000)

    def test_tier_seed(self) -> None:
        self.assertEqual(tier_seed("IRON"), 600)
        self.assertEqual(tier_seed("CHALLENGER"), 2000)
        self.assertEqual(tier_seed(None), 1000)

    def test_rounding(self) -> None:
        self.assertEqual(round_half_away(2.5), 3)
        self.assertEqual(round_half_away(-2.5), -3)
        self.assertEqual(round_half_away(-0.2), 0)


class EloTest(unittest.TestCase):
    """rolsaeng computeTeamEloUpdates 케이스(loss_ratio 1)와 봇 기본값(0.5)"""

    def test_even(self) -> None:
        changes = team_elo_updates([[vet("b1", 1000)], [vet("o1", 1000)]], 0, loss_ratio=1)
        self.assertEqual([(c.user_id, c.delta, c.after) for c in changes], [("b1", 16, 1016), ("o1", -16, 984)])

    def test_uneven_average(self) -> None:
        blue = [vet("b1", 1500), vet("b2", 1300)]
        orange = [vet("o1", 1300), vet("o2", 1300)]
        win = team_elo_updates([blue, orange], 0, loss_ratio=1)
        self.assertEqual([c.delta for c in win], [12, 12, -12, -12])
        lose = team_elo_updates([blue, orange], 1, loss_ratio=1)
        self.assertEqual([c.delta for c in lose], [-20, -20, 20, 20])
        self.assertEqual(lose[0].after, 1480)

    def test_k_factor_by_games(self) -> None:
        changes = team_elo_updates(
            [
                [RatedPlayer("new", 1000, 9), RatedPlayer("old", 1000, 10)],
                [vet("o1", 1000), vet("o2", 1000)],
            ],
            0,
            loss_ratio=1,
        )
        self.assertEqual([(c.user_id, c.k, c.delta) for c in changes], [("new", 40, 20), ("old", 32, 16), ("o1", 32, -16), ("o2", 32, -16)])

    def test_order_and_odd(self) -> None:
        changes = team_elo_updates(
            [[vet("b2", 1000), vet("b1", 1000)], [vet("o3", 1000), vet("o1", 1000), vet("o2", 1000)]],
            1,
            loss_ratio=1,
        )
        self.assertEqual([c.user_id for c in changes], ["b2", "b1", "o3", "o1", "o2"])
        self.assertEqual([c.delta for c in changes], [-16, -16, 16, 16, 16])

    def test_default_loss_ratio_half(self) -> None:
        changes = team_elo_updates([[vet("b1", 1000)], [vet("o1", 1000)]], 0)
        self.assertEqual([c.delta for c in changes], [16, -8])
        self.assertEqual(apply_loss_ratio(-16, 0.5), -8)
        self.assertEqual(apply_loss_ratio(10, 0.5), 10)

    def test_invalid(self) -> None:
        with self.assertRaises(ValueError):
            team_elo_updates([[], [vet("o", 1000)]], 0)
        with self.assertRaises(ValueError):
            team_elo_updates([[vet("b", 1000)], [vet("o", 1000)]], 2)


if __name__ == "__main__":
    unittest.main()
