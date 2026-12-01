"""팀 나누기 계산. I/O 없는 순수 함수만 둔다.

- balance_two: 2팀 전수 탐색(rolsaeng-4cut balance.ts와 같은 비용·동점 규칙, 결정적)
- balance_multi: 3팀 이상(또는 인원이 많은 2팀). 경우의 수가 적으면 전수 탐색, 많으면 휴리스틱
- random_split: 무작위 섞기
- build_options: 위 셋을 형식(sizes)·모드에 맞게 고르고 팀 순서를 형식 순서에 맞춘다
"""

from __future__ import annotations

import functools
import itertools
import math
import random
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from team.rating import expected_score

POSITION_COST: Dict[str, int] = {"first": 0, "second": 1, "other": 3}
POSITION_COST_WEIGHT = 50
MAX_OPTIONS = 3
MAX_TEAM_SIZE = 50
MAX_TEAMS = 25
# 전수 탐색 상한(나누기 수). 넘으면 휴리스틱
EXHAUSTIVE_LIMIT = 100_000
EPS = 1e-9


@dataclass(frozen=True)
class BalancePlayer:
    user_id: str
    skill: int
    preferred: Tuple[str, ...] = ()


@dataclass
class TeamMember:
    user_id: str
    position: Optional[str] = None
    preference: Optional[str] = None


@dataclass
class TeamPlan:
    members: List[TeamMember]
    skill_sum: int
    skill_avg: float
    position_cost: int = 0


@dataclass
class BalanceOption:
    teams: List[TeamPlan]
    power_diff: float
    position_cost: int
    total_cost: float
    # 2팀일 때 0팀 기대 승률(실력값 평균 기준), 3팀 이상은 None
    win_probability: Optional[float] = None


@dataclass
class BalanceResult:
    options: List[BalanceOption]
    evaluated: int
    method: str
    used_positions: bool = False
    notes: List[str] = field(default_factory=list)


def _cmp_num(a: float, b: float) -> int:
    """|a − b| ≤ 1e-9면 같다고 본다(rolsaeng cmpNum)."""
    if abs(a - b) <= EPS:
        return 0
    return -1 if a < b else 1


def _cmp_seq(a: Sequence[int], b: Sequence[int]) -> int:
    """index 수열 사전순. 접두가 같으면 짧은 쪽이 먼저(rolsaeng cmpSeq)."""
    for x, y in zip(a, b):
        if x != y:
            return x - y
    return len(a) - len(b)


def parse_team_format(text: str) -> Optional[List[int]]:
    """`3:3`, `3:3:2` 같은 입력을 팀별 인원 목록으로. 2팀 이상, 팀당 1~50명."""
    parts = [part.strip() for part in text.strip().split(":") if part.strip()]
    if len(parts) < 2 or len(parts) > MAX_TEAMS:
        return None

    sizes: List[int] = []
    for part in parts:
        if not part.isdigit():
            return None
        size = int(part)
        if size < 1 or size > MAX_TEAM_SIZE:
            return None
        sizes.append(size)
    return sizes


def preference_of(preferred: Sequence[str], position: str) -> str:
    if len(preferred) > 0 and preferred[0] == position:
        return "first"
    if len(preferred) > 1 and preferred[1] == position:
        return "second"
    return "other"


def best_position_assignment(
    members: Sequence[BalancePlayer],
    positions: Sequence[str],
) -> Tuple[List[str], int]:
    """팀원에게 서로 다른 포지션을 하나씩. 비용 합 최소, 동점이면 포지션 index 수열 사전순."""
    k = len(members)
    p = len(positions)
    if k > p:
        raise ValueError(f"members({k})가 positions({p})보다 많음")
    if k == 0:
        return [], 0

    costs = [
        [POSITION_COST[preference_of(member.preferred, position)] for position in positions]
        for member in members
    ]
    used = [False] * p
    current = [0] * k
    best: Optional[List[int]] = None
    best_cost = math.inf

    def dfs(index: int, acc: int) -> None:
        nonlocal best, best_cost
        if acc >= best_cost:
            return
        if index == k:
            best_cost = acc
            best = current.copy()
            return
        for j in range(p):
            if used[j]:
                continue
            used[j] = True
            current[index] = j
            dfs(index + 1, acc + costs[index][j])
            used[j] = False

    dfs(0, 0)
    assert best is not None
    return [positions[j] for j in best], int(best_cost)


def _team_plan(
    team: Sequence[BalancePlayer],
    use_positions: bool,
    positions: Sequence[str],
) -> TeamPlan:
    skill_sum = sum(player.skill for player in team)
    skill_avg = skill_sum / len(team)
    if use_positions:
        assigned, cost = best_position_assignment(team, positions)
        order = {position: index for index, position in enumerate(positions)}
        members = [
            TeamMember(
                user_id=player.user_id,
                position=assigned[index],
                preference=preference_of(player.preferred, assigned[index]),
            )
            for index, player in enumerate(team)
        ]
        members.sort(key=lambda member: order[member.position])
        return TeamPlan(members, skill_sum, skill_avg, cost)

    ordered = sorted(team, key=lambda player: (-player.skill, player.user_id))
    members = [TeamMember(user_id=player.user_id) for player in ordered]
    return TeamPlan(members, skill_sum, skill_avg, 0)


def _validate_players(players: Sequence[BalancePlayer]) -> None:
    ids = [player.user_id for player in players]
    if len(set(ids)) != len(ids):
        raise ValueError("players: user_id 중복")


def balance_two(
    players: Sequence[BalancePlayer],
    *,
    use_positions: bool = False,
    positions: Sequence[str] = (),
    max_options: int = MAX_OPTIONS,
) -> BalanceResult:
    """2팀 자동 밸런스(rolsaeng balanceTeams와 같은 규칙).

    크기 ⌊n/2⌋ 조합을 전수 탐색한다(짝수면 players[0]을 포함하는 조합만).
    teams[0] = players[0]이 있는 쪽. 총 비용 = 전력 차 + 50 × 포지션 비용.
    정렬: 총 비용 → 전력 차 → 포지션 비용 → teams[0] index 수열 사전순.
    """
    n = len(players)
    if n < 2:
        raise ValueError(f"players: 2명 이상 ({n})")
    _validate_players(players)
    if use_positions and math.ceil(n / 2) > len(positions):
        raise ValueError(f"한 팀 인원({math.ceil(n / 2)})이 포지션 수({len(positions)})보다 많음")

    small = n // 2
    even = n % 2 == 0
    cache: Dict[Tuple[int, ...], TeamPlan] = {}

    def plan_of(indexes: Tuple[int, ...]) -> TeamPlan:
        plan = cache.get(indexes)
        if plan is None:
            plan = _team_plan([players[i] for i in indexes], use_positions, positions)
            cache[indexes] = plan
        return plan

    candidates = []
    for combo in itertools.combinations(range(n), small):
        if even and combo[0] != 0:
            break  # 사전순이라 0을 포함하는 조합이 모두 앞에 온다
        chosen = set(combo)
        rest = tuple(i for i in range(n) if i not in chosen)
        first, second = (combo, rest) if 0 in chosen else (rest, combo)
        plan_a = plan_of(first)
        plan_b = plan_of(second)
        power_diff = abs(plan_a.skill_avg - plan_b.skill_avg) * n / 2
        position_cost = plan_a.position_cost + plan_b.position_cost
        total = power_diff + POSITION_COST_WEIGHT * position_cost
        candidates.append((total, power_diff, position_cost, first, plan_a, plan_b))

    def compare(a, b) -> int:
        return (
            _cmp_num(a[0], b[0])
            or _cmp_num(a[1], b[1])
            or _cmp_num(a[2], b[2])
            or _cmp_seq(a[3], b[3])
        )

    candidates.sort(key=functools.cmp_to_key(compare))
    options = [
        BalanceOption(
            teams=[plan_a, plan_b],
            power_diff=power_diff,
            position_cost=position_cost,
            total_cost=total,
            win_probability=expected_score(plan_a.skill_avg, plan_b.skill_avg),
        )
        for total, power_diff, position_cost, _, plan_a, plan_b in candidates[:max_options]
    ]
    return BalanceResult(
        options=options,
        evaluated=len(candidates),
        method="전수 탐색",
        used_positions=use_positions,
    )


def count_partitions(sizes: Sequence[int]) -> int:
    """같은 크기 팀끼리 순서를 구분하지 않는 나누기 수."""
    total = 0
    result = 1
    for size in sizes:
        total += size
        result *= math.comb(total, size)
    for multiplicity in _size_counts(sizes).values():
        result //= math.factorial(multiplicity)
    return result


def _size_counts(sizes: Sequence[int]) -> Dict[int, int]:
    counts: Dict[int, int] = {}
    for size in sizes:
        counts[size] = counts.get(size, 0) + 1
    return counts


def _spread_cost(groups: Sequence[Sequence[int]], players: Sequence[BalancePlayer]) -> float:
    averages = [sum(players[i].skill for i in group) / len(group) for group in groups]
    return (max(averages) - min(averages)) * len(players) / len(groups)


def _canonical(groups: Sequence[Sequence[int]]) -> Tuple[Tuple[int, ...], ...]:
    return tuple(sorted((tuple(sorted(group)) for group in groups), key=lambda g: (len(g), g)))


def balance_multi(
    players: Sequence[BalancePlayer],
    sizes: Sequence[int],
    *,
    max_options: int = MAX_OPTIONS,
    exhaustive_limit: int = EXHAUSTIVE_LIMIT,
    rng: Optional[random.Random] = None,
) -> BalanceResult:
    """팀 수 제한 없는 밸런스. 비용 = (가장 강한 팀 평균 − 가장 약한 팀 평균) × n ÷ 팀 수.

    반환하는 teams 순서는 sizes 순서와 같다.
    """
    n = len(players)
    if sum(sizes) != n:
        raise ValueError(f"인원({n})과 구성 합계({sum(sizes)})가 다름")
    if len(sizes) < 2:
        raise ValueError("sizes: 2팀 이상")
    _validate_players(players)

    # 큰 팀부터 채우고, 같은 크기 팀끼리는 첫 원소가 커지는 순서만 허용해 중복을 없앤다
    order = sorted(range(len(sizes)), key=lambda i: -sizes[i])
    ordered_sizes = [sizes[i] for i in order]

    found: Dict[Tuple[Tuple[int, ...], ...], Tuple[float, List[List[int]]]] = {}
    evaluated = 0

    if count_partitions(sizes) <= exhaustive_limit:
        method = "전수 탐색"
        groups: List[List[int]] = []

        def recurse(remaining: List[int], depth: int) -> None:
            nonlocal evaluated
            if depth == len(ordered_sizes):
                evaluated += 1
                key = _canonical(groups)
                if key not in found:
                    found[key] = (_spread_cost(groups, players), [g.copy() for g in groups])
                return
            size = ordered_sizes[depth]
            same_as_previous = depth > 0 and ordered_sizes[depth - 1] == size
            for combo in itertools.combinations(remaining, size):
                if same_as_previous and combo[0] < groups[-1][0]:
                    continue
                chosen = set(combo)
                groups.append(list(combo))
                recurse([x for x in remaining if x not in chosen], depth + 1)
                groups.pop()

        recurse(list(range(n)), 0)
    else:
        method = "스네이크 드래프트 + 교환 개선"
        rng = rng or random.Random(n * 7919 + len(sizes))
        by_skill = sorted(range(n), key=lambda i: (-players[i].skill, players[i].user_id))
        for restart in range(30):
            sequence = by_skill.copy()
            if restart > 0:
                for i in range(len(sequence) - 1, 0, -1):
                    if rng.random() < 0.3:
                        j = rng.randint(0, i)
                        sequence[i], sequence[j] = sequence[j], sequence[i]
            groups = [[] for _ in ordered_sizes]
            for index in sequence:
                candidates = [
                    (sum(players[i].skill for i in group) / ordered_sizes[g], g)
                    for g, group in enumerate(groups)
                    if len(group) < ordered_sizes[g]
                ]
                _, target = min(candidates)
                groups[target].append(index)

            cost = _spread_cost(groups, players)
            improved = True
            while improved:
                improved = False
                for x in range(len(groups)):
                    for y in range(x + 1, len(groups)):
                        for i in range(len(groups[x])):
                            for j in range(len(groups[y])):
                                groups[x][i], groups[y][j] = groups[y][j], groups[x][i]
                                evaluated += 1
                                new_cost = _spread_cost(groups, players)
                                if new_cost + EPS < cost:
                                    cost = new_cost
                                    improved = True
                                else:
                                    groups[x][i], groups[y][j] = groups[y][j], groups[x][i]
            key = _canonical(groups)
            if key not in found:
                found[key] = (cost, [g.copy() for g in groups])

    ranked = sorted(
        found.items(),
        key=functools.cmp_to_key(
            lambda a, b: _cmp_num(a[1][0], b[1][0]) or (a[0] > b[0]) - (a[0] < b[0])
        ),
    )
    options: List[BalanceOption] = []
    for _, (cost, groups) in ranked[:max_options]:
        # ordered_sizes 순서 → 원래 sizes 순서로 되돌린다
        by_original: List[List[int]] = [[] for _ in sizes]
        for slot, original_index in enumerate(order):
            by_original[original_index] = groups[slot]
        plans = [_team_plan([players[i] for i in group], False, ()) for group in by_original]
        options.append(
            BalanceOption(
                teams=plans,
                power_diff=cost,
                position_cost=0,
                total_cost=cost,
                win_probability=(
                    expected_score(plans[0].skill_avg, plans[1].skill_avg) if len(plans) == 2 else None
                ),
            )
        )
    return BalanceResult(options=options, evaluated=evaluated, method=method)


def random_split(
    players: Sequence[BalancePlayer],
    sizes: Sequence[int],
    rng: Optional[random.Random] = None,
) -> BalanceResult:
    """실력·포지션을 보지 않고 섞는다. teams 순서는 sizes 순서."""
    if sum(sizes) != len(players):
        raise ValueError(f"인원({len(players)})과 구성 합계({sum(sizes)})가 다름")
    rng = rng or random.SystemRandom()
    shuffled = list(players)
    rng.shuffle(shuffled)
    plans: List[TeamPlan] = []
    index = 0
    for size in sizes:
        team = shuffled[index : index + size]
        index += size
        skill_sum = sum(player.skill for player in team)
        plans.append(
            TeamPlan(
                members=[TeamMember(user_id=player.user_id) for player in team],
                skill_sum=skill_sum,
                skill_avg=skill_sum / size,
            )
        )
    averages = [plan.skill_avg for plan in plans]
    spread = (max(averages) - min(averages)) * len(players) / len(sizes)
    option = BalanceOption(
        teams=plans,
        power_diff=spread,
        position_cost=0,
        total_cost=spread,
        win_probability=expected_score(averages[0], averages[1]) if len(plans) == 2 else None,
    )
    return BalanceResult(options=[option], evaluated=1, method="무작위 섞기")


def can_use_positions(sizes: Sequence[int], positions: Sequence[str]) -> bool:
    return len(sizes) == 2 and max(sizes) <= len(positions)


def build_options(
    players: Sequence[BalancePlayer],
    sizes: Sequence[int],
    *,
    mode: str,
    use_positions: bool = False,
    positions: Sequence[str] = (),
    rng: Optional[random.Random] = None,
) -> BalanceResult:
    """형식과 모드에 맞는 계산을 고른다. 반환하는 teams 순서는 sizes 순서와 같다.

    - mode "random": random_split
    - mode "balance", 2팀이고 인원 차가 1 이하이며 경우의 수가 적음: balance_two(포지션 반영 가능)
    - 그 밖: balance_multi
    """
    if sum(sizes) != len(players):
        raise ValueError(f"인원({len(players)})과 구성 합계({sum(sizes)})가 다름")
    if mode == "random":
        return random_split(players, sizes, rng)
    if mode != "balance":
        raise ValueError(f"mode: random 또는 balance ({mode})")

    positions_ok = use_positions and can_use_positions(sizes, positions)
    n = len(players)
    if (
        len(sizes) == 2
        and abs(sizes[0] - sizes[1]) <= 1
        and math.comb(n, n // 2) <= EXHAUSTIVE_LIMIT  # 18명(0.5초)까지, 20명부터 휴리스틱
    ):
        result = balance_two(players, use_positions=positions_ok, positions=positions)
        for option in result.options:
            if len(option.teams[0].members) != sizes[0]:
                option.teams.reverse()
                if option.win_probability is not None:
                    option.win_probability = 1 - option.win_probability
        if use_positions and not positions_ok:
            result.notes.append("포지션 반영은 2팀이고 한 팀이 5명 이하일 때만 쓸 수 있어 끄고 계산했습니다.")
        return result

    result = balance_multi(players, sizes, rng=rng)
    if use_positions:
        result.notes.append("이 구성에서는 포지션을 반영하지 않습니다.")
    return result
