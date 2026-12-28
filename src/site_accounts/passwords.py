"""사이트 로그인용 PW 생성과 해시. PW 원문은 저장하거나 로그에 남기지 않는다."""

from __future__ import annotations

import secrets

from argon2 import PasswordHasher
from argon2.low_level import Type

# 헷갈리는 글자(0 O o, 1 l I i)를 뺀 54자
ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghjkmnpqrstuvwxyz"
GROUPS, GROUP_LENGTH = 3, 4

# 값을 고정해 라이브러리 기본값이 바뀌어도 같은 방식으로 만든다 (사이트는 해시 안의 값을 읽어 확인)
_hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=4, type=Type.ID)


def generate_password() -> str:
    """예: Kp7m-Xw4t-Rn9c (하이픈도 PW에 포함)."""
    return "-".join(
        "".join(secrets.choice(ALPHABET) for _ in range(GROUP_LENGTH)) for _ in range(GROUPS)
    )


def hash_password(password: str) -> str:
    return _hasher.hash(password)
