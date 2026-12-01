"""내전 실력값·포인트(ELO) 계산. I/O 없는 순수 함수만 둔다.

규칙은 rolsaeng-4cut의 packages/core(rating.ts, balance.ts)와 같은 숫자를 쓴다.
코드를 가져오거나 API를 호출하지 않고 계산 규칙만 옮겼다.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence

START_ELO = 1000
ELO_SCALE = 400
K_BASE = 32
K_NEW = 40
NEW_PLAYER_GAMES = 10
LOSS_RATIO = 0.5

# 실력값 = round(w × ELO + (1 − w) × 티어값), w = ELO_WEIGHT_MAX × min(판수, FULL_WEIGHT_GAMES) ÷ FULL_WEIGHT_GAMES
ELO_WEIGHT_MAX = 0.2
FULL_WEIGHT_GAMES = 10

TIERS: List[str] = [
    "IRON",
    "BRONZE",
    "SILVER",
    "GOLD",
    "PLATINUM",
    "EMERALD",
    "DIAMOND",
    "MASTER",
    "GRANDMASTER",
    "CHALLENGER",
    "UNRANKED",
]

TIER_SEEDS: Dict[str, int] = {
    "IRON": 600,
    "BRONZE": 800,
    "SILVER": 1000,
    "GOLD": 1200,
    "PLATINUM": 1400,
    "EMERALD": 1600,
    "DIAMOND": 1800,
    "MASTER": 2000,
    "GRANDMASTER": 2000,
    "CHALLENGER": 2000,
}
DEFAULT_TIER_SEED = 1000

TIER_LABELS: Dict[str, str] = {
    "IRON": "아이언",
    "BRONZE": "브론즈",
    "SILVER": "실버",
    "GOLD": "골드",
    "PLATINUM": "플래티넘",
    "EMERALD": "에메랄드",
    "DIAMOND": "다이아몬드",
    "MASTER": "마스터",
    "GRANDMASTER": "그랜드마스터",
    "CHALLENGER": "챌린저",
    "UNRANKED": "언랭",
}

TIER_SHORT: Dict[str, str] = {
    "IRON": "I",
    "BRONZE": "B",
    "SILVER": "S",
    "GOLD": "G",
    "PLATINUM": "P",
    "EMERALD": "E",
    "DIAMOND": "D",
    "MASTER": "M",
    "GRANDMASTER": "GM",
    "CHALLENGER": "C",
    "UNRANKED": "U",
}

POSITIONS: List[str] = ["top", "jungle", "mid", "bot", "support"]
POSITION_LABELS: Dict[str, str] = {
    "top": "탑",
    "jungle": "정글",
    "mid": "미드",
    "bot": "원딜",
    "support": "서폿",
}


def round_half_away(value: float) -> int:
    """0에서 먼 쪽 반올림(2.5 → 3, −2.5 → −3). 부동소수 오차 대비 1e-9를 더한다."""
    result = math.floor(abs(value) + 0.5 + 1e-9)
    return int(result) if value >= 0 else -int(result)


def tier_seed(tier: Optional[str]) -> int:
    if not tier:
        return DEFAULT_TIER_SEED
    return TIER_SEEDS.get(tier, DEFAULT_TIER_SEED)


def balance_elo_weight(games: int) -> float:
    if not isinstance(games, int) or games < 0:
        raise ValueError(f"games: 0 이상의 정수 ({games})")
    return ELO_WEIGHT_MAX * min(games, FULL_WEIGHT_GAMES) / FULL_WEIGHT_GAMES


def compute_skill(elo: Optional[int], games: int, tier: Optional[str]) -> int:
    """팀 나누기용 실력값. 티어가 중심이고 판수가 쌓이면 내전 포인트가 최대 20% 섞인다."""
    weight = balance_elo_weight(games)
    base_elo = START_ELO if elo is None else elo
    return round_half_away(weight * base_elo + (1 - weight) * tier_seed(tier))


def expected_score(rating_a: float, rating_b: float) -> float:
    """A의 기대 승률 = 1 / (1 + 10^((B − A) / 400))"""
    return 1 / (1 + math.pow(10, (rating_b - rating_a) / ELO_SCALE))


def k_factor(games: int, *, k_base: int = K_BASE, k_new: int = K_NEW, new_games: int = NEW_PLAYER_GAMES) -> int:
    return k_new if games < new_games else k_base


def apply_loss_ratio(delta: float, loss_ratio: float = LOSS_RATIO) -> float:
    if not 0 <= loss_ratio <= 1:
        raise ValueError(f"loss_ratio: 0 이상 1 이하 ({loss_ratio})")
    if delta >= 0:
        return delta
    scaled = delta * loss_ratio
    return 0.0 if scaled == 0 else scaled


@dataclass(frozen=True)
class RatedPlayer:
    user_id: str
    elo: int
    games: int


@dataclass(frozen=True)
class EloChange:
    user_id: str
    before: int
    after: int
    delta: int
    k: int
    won: bool


def team_elo_updates(
    teams: Sequence[Sequence[RatedPlayer]],
    winner: int,
    *,
    k_base: int = K_BASE,
    k_new: int = K_NEW,
    new_games: int = NEW_PLAYER_GAMES,
    loss_ratio: float = LOSS_RATIO,
) -> List[EloChange]:
    """2팀 경기 결과로 개인별 포인트 변동을 계산한다.

    팀 평균 ELO로 기대 승률을 구하고, 변동 = round(K × (결과 − 기대)).
    K는 이번 경기 전 판수 기준(10판 미만 40, 이후 32), 패배 감점은 loss_ratio배.
    출력 순서 = 0팀 입력 순서 → 1팀 입력 순서.
    """
    if len(teams) != 2:
        raise ValueError("teams: 2팀만 계산할 수 있음")
    if not teams[0] or not teams[1]:
        raise ValueError("teams: 두 팀 모두 1명 이상이어야 함")
    if winner not in (0, 1):
        raise ValueError(f"winner: 0 또는 1 ({winner})")

    averages = [sum(p.elo for p in team) / len(team) for team in teams]
    expected_first = expected_score(averages[0], averages[1])
    expectations = [expected_first, 1 - expected_first]

    changes: List[EloChange] = []
    for team_index, team in enumerate(teams):
        won = team_index == winner
        score = 1 if won else 0
        for player in team:
            k = k_factor(player.games, k_base=k_base, k_new=k_new, new_games=new_games)
            delta = round_half_away(
                apply_loss_ratio(k * (score - expectations[team_index]), loss_ratio)
            )
            changes.append(
                EloChange(
                    user_id=player.user_id,
                    before=player.elo,
                    after=player.elo + delta,
                    delta=delta,
                    k=k,
                    won=won,
                )
            )
    return changes
