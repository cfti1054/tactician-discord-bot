from __future__ import annotations

import math
import os
import random
import sys
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "src"))

from team.balance import (
    BalancePlayer,
    balance_multi,
    balance_two,
    best_position_assignment,
    build_options,
    count_partitions,
    parse_team_format,
    preference_of,
    random_split,
)
from team.rating import POSITIONS, expected_score

# rolsaeng balance.test.ts의 LOL 포지션 목록과 같은 순서
LOL = ["top", "jungle", "mid", "adc", "support"]


def p(user_id: str, skill: int, preferred=()) -> BalancePlayer:
    return BalancePlayer(user_id=user_id, skill=skill, preferred=tuple(preferred))


def ids(team) -> list:
    return [member.user_id for member in team.members]


class ParseTeamFormatTest(unittest.TestCase):
    def test_valid(self) -> None:
        self.assertEqual(parse_team_format("5:5"), [5, 5])
        self.assertEqual(parse_team_format(" 3 : 3 : 2 "), [3, 3, 2])

    def test_invalid(self) -> None:
        for text in ("", "5", "a:b", "0:5", "51:1", "3:-1", ":"):
            self.assertIsNone(parse_team_format(text), text)


class PositionAssignmentTest(unittest.TestCase):
    """rolsaeng bestPositionAssignment 케이스"""

    def test_preference(self) -> None:
        self.assertEqual(preference_of(["mid", "top"], "mid"), "first")
        self.assertEqual(preference_of(["mid", "top"], "top"), "second")
        self.assertEqual(preference_of(["mid", "top"], "adc"), "other")
        self.assertEqual(preference_of([], "adc"), "other")

    def test_min_cost_and_tie_break(self) -> None:
        result = best_position_assignment(
            [p("a", 0, ["mid", "top"]), p("b", 0, ["mid", "adc"]), p("c", 0, ["support"])], LOL
        )
        self.assertEqual(result, (["top", "mid", "support"], 1))

    def test_no_preference(self) -> None:
        self.assertEqual(best_position_assignment([p("a", 0), p("b", 0)], LOL), (["top", "jungle"], 6))

    def test_edges(self) -> None:
        self.assertEqual(best_position_assignment([], LOL), ([], 0))
        with self.assertRaises(ValueError):
            best_position_assignment([p("a", 0), p("b", 0)], ["top"])


class BalanceTwoTest(unittest.TestCase):
    """rolsaeng balanceTeams 케이스와 같은 기대값"""

    def test_ten_players(self) -> None:
        rng = random.Random(7)
        players = [p(f"u{i}", rng.randint(800, 1800)) for i in range(10)]
        result = balance_two(players)
        self.assertEqual(result.evaluated, 126)
        self.assertEqual(len(result.options), 3)
        keys = {tuple(sorted(ids(o.teams[0]))) for o in result.options}
        self.assertEqual(len(keys), 3)
        for previous, current in zip(result.options, result.options[1:]):
            self.assertGreaterEqual(current.total_cost, previous.total_cost)
        for option in result.options:
            self.assertIn("u0", ids(option.teams[0]))
            self.assertEqual([len(t.members) for t in option.teams], [5, 5])
            self.assertAlmostEqual(
                option.power_diff, abs(option.teams[0].skill_sum - option.teams[1].skill_sum), places=9
            )
            self.assertEqual(option.win_probability, expected_score(option.teams[0].skill_avg, option.teams[1].skill_avg))

    def test_partition_counts(self) -> None:
        for n in range(2, 13):
            players = [p(f"u{i}", 1000 + i) for i in range(n)]
            expected = math.comb(n, n // 2) // 2 if n % 2 == 0 else math.comb(n, n // 2)
            self.assertEqual(balance_two(players).evaluated, expected, n)

    def test_two_players(self) -> None:
        result = balance_two([p("a", 1200), p("b", 1000)])
        self.assertEqual(result.evaluated, 1)
        self.assertEqual(ids(result.options[0].teams[0]), ["a"])
        self.assertEqual(result.options[0].power_diff, 200)

    def test_four_players_positions(self) -> None:
        players = [p("a", 1000, ["mid"]), p("b", 1000, ["mid", "top"]), p("c", 1000, ["adc"]), p("d", 1000, ["adc", "support"])]
        result = balance_two(players, use_positions=True, positions=LOL)
        self.assertEqual(result.evaluated, 3)
        best = result.options[0]
        self.assertEqual(best.position_cost, 0)
        self.assertEqual(ids(best.teams[0]), ["a", "c"])
        self.assertEqual(
            [(m.user_id, m.position, m.preference) for m in best.teams[0].members],
            [("a", "mid", "first"), ("c", "adc", "first")],
        )
        self.assertEqual([m.position for m in best.teams[1].members], ["mid", "adc"])

    def test_position_weight(self) -> None:
        players = [p("a", 1020, ["top"]), p("b", 1000, ["mid"]), p("c", 1000, ["mid", "top"]), p("d", 980, ["jungle"])]
        result = balance_two(players, use_positions=True, positions=["top", "mid", "jungle"])
        self.assertEqual(
            [
                (",".join(sorted(ids(o.teams[0]))), o.power_diff, o.position_cost, o.total_cost)
                for o in result.options
            ],
            [("a,b", 40, 0, 40), ("a,c", 40, 0, 40), ("a,d", 0, 1, 50)],
        )

    def test_odd_players(self) -> None:
        players = [p(f"u{i}", 1000 + (i * 53) % 200) for i in range(9)]
        result = balance_two(players)
        self.assertEqual(result.evaluated, 126)
        for option in result.options:
            self.assertIn("u0", ids(option.teams[0]))
            self.assertEqual(sorted(len(t.members) for t in option.teams), [4, 5])
            self.assertAlmostEqual(
                option.power_diff, abs(option.teams[0].skill_avg - option.teams[1].skill_avg) * 9 / 2, places=9
            )

    def test_tie_break_even(self) -> None:
        players = [p(f"u{i}", 1000) for i in range(6)]
        result = balance_two(players)
        self.assertEqual(
            [sorted(ids(o.teams[0])) for o in result.options],
            [["u0", "u1", "u2"], ["u0", "u1", "u3"], ["u0", "u1", "u4"]],
        )
        self.assertEqual(ids(result.options[0].teams[0]), ["u0", "u1", "u2"])

    def test_tie_break_odd(self) -> None:
        players = [p(f"u{i}", 1000) for i in range(5)]
        result = balance_two(players)
        self.assertEqual(
            [ids(o.teams[0]) for o in result.options],
            [["u0", "u1"], ["u0", "u1", "u2"], ["u0", "u1", "u3"]],
        )

    def test_members_sorted_by_skill(self) -> None:
        result = balance_two([p("a", 900), p("b", 1100), p("c", 1200), p("d", 800)])
        best = result.options[0]
        # a+b = c+d = 2000 → 전력 차 0, 팀 안은 실력 내림차순
        self.assertEqual(ids(best.teams[0]), ["b", "a"])
        self.assertEqual(ids(best.teams[1]), ["c", "d"])
        for team in best.teams:
            skills = {"a": 900, "b": 1100, "c": 1200, "d": 800}
            self.assertEqual(ids(team), sorted(ids(team), key=lambda uid: -skills[uid]))
            self.assertTrue(all(m.position is None for m in team.members))

    def test_deterministic(self) -> None:
        players = [p(f"u{i}", 1000 + (i * 37) % 300, [LOL[i % 5]]) for i in range(10)]
        a = balance_two(players, use_positions=True, positions=LOL)
        b = balance_two(players, use_positions=True, positions=LOL)
        self.assertEqual(
            [(ids(o.teams[0]), o.total_cost) for o in a.options],
            [(ids(o.teams[0]), o.total_cost) for o in b.options],
        )

    def test_sixteen_players_fast(self) -> None:
        players = [p(f"u{i}", 800 + i * 50) for i in range(16)]
        started = time.perf_counter()
        result = balance_two(players)
        self.assertEqual(result.evaluated, 6435)
        self.assertLess(time.perf_counter() - started, 3.0)

    def test_duplicate_ids(self) -> None:
        with self.assertRaises(ValueError):
            balance_two([p("a", 1), p("a", 2)])


class BalanceMultiTest(unittest.TestCase):
    def test_count_partitions(self) -> None:
        self.assertEqual(count_partitions([2, 2, 2, 2]), 105)
        self.assertEqual(count_partitions([3, 3, 3]), 280)
        self.assertEqual(count_partitions([3, 3, 2]), 280)
        self.assertEqual(count_partitions([5, 5]), 126)

    def test_exhaustive_unique_and_optimal(self) -> None:
        players = [p(f"u{i}", s) for i, s in enumerate([1800, 1600, 1400, 1200, 1000, 900, 800, 600])]
        result = balance_multi(players, [2, 2, 2, 2])
        self.assertEqual(result.method, "전수 탐색")
        self.assertEqual(result.evaluated, 105)
        best = result.options[0]
        # 1800+600, 1600+800, 1400+900(=2300)... 평균 차가 가장 작은 안
        averages = [t.skill_avg for t in best.teams]
        self.assertLessEqual(max(averages) - min(averages), 100)
        keys = {tuple(sorted(tuple(sorted(ids(t))) for t in o.teams)) for o in result.options}
        self.assertEqual(len(keys), len(result.options))

    def test_sizes_order_kept(self) -> None:
        players = [p(f"u{i}", 1000 + i * 10) for i in range(8)]
        result = balance_multi(players, [2, 3, 3])
        for option in result.options:
            self.assertEqual([len(t.members) for t in option.teams], [2, 3, 3])

    def test_heuristic_large(self) -> None:
        players = [p(f"u{i}", 600 + (i * 97) % 1400) for i in range(20)]
        result = balance_multi(players, [5, 5, 5, 5], exhaustive_limit=1000)
        self.assertEqual(result.method, "스네이크 드래프트 + 교환 개선")
        best = result.options[0]
        self.assertEqual([len(t.members) for t in best.teams], [5, 5, 5, 5])
        all_ids = sorted(uid for t in best.teams for uid in ids(t))
        self.assertEqual(all_ids, sorted(pl.user_id for pl in players))
        averages = [t.skill_avg for t in best.teams]
        self.assertLess(max(averages) - min(averages), 40)


class BuildOptionsTest(unittest.TestCase):
    def test_random_keeps_everyone(self) -> None:
        players = [p(f"u{i}", 1000) for i in range(6)]
        result = random_split(players, [3, 3], random.Random(1))
        self.assertEqual(len(result.options), 1)
        self.assertEqual(sorted(uid for t in result.options[0].teams for uid in ids(t)), sorted(pl.user_id for pl in players))

    def test_uneven_two_teams_follow_format(self) -> None:
        players = [p(f"u{i}", 1000 + i * 100) for i in range(7)]
        result = build_options(players, [4, 3], mode="balance")
        for option in result.options:
            self.assertEqual([len(t.members) for t in option.teams], [4, 3])
            self.assertAlmostEqual(
                option.win_probability,
                expected_score(option.teams[0].skill_avg, option.teams[1].skill_avg),
                places=9,
            )

    def test_positions_only_when_possible(self) -> None:
        players = [p(f"u{i}", 1000, [POSITIONS[i % 5]]) for i in range(10)]
        with_positions = build_options(players, [5, 5], mode="balance", use_positions=True, positions=POSITIONS)
        self.assertTrue(with_positions.used_positions)
        self.assertTrue(all(m.position for t in with_positions.options[0].teams for m in t.members))

        many = [p(f"u{i}", 1000) for i in range(12)]
        result = build_options(many, [6, 6], mode="balance", use_positions=True, positions=POSITIONS)
        self.assertFalse(result.used_positions)
        self.assertTrue(result.notes)

    def test_large_two_teams_use_heuristic(self) -> None:
        players = [p(f"u{i}", 800 + (i * 61) % 1200) for i in range(40)]
        result = build_options(players, [20, 20], mode="balance")
        self.assertEqual([len(t.members) for t in result.options[0].teams], [20, 20])

    def test_count_mismatch(self) -> None:
        with self.assertRaises(ValueError):
            build_options([p("a", 1)], [1, 1], mode="balance")


if __name__ == "__main__":
    unittest.main()
