"""
utils/quiz.py
조교 이미숫 - 퀴즈 보기 고르기 (/수어퀴즈 · /복습퀴즈 · 수업 복습 공용)

사전에는 이름만 다르고 수어가 같은 단어가 있습니다. (예: 책상 = 탁자, 고맙다 = 감사)
그런 단어가 보기에 함께 나오면 맞게 골라도 오답이 되므로, 보기를 고를 때 뺍니다.
"""
from __future__ import annotations

import random
from collections.abc import Sequence
from typing import Any

from utils.word_card import row_get, word_images

CHOICES = 4  # 보기 수


def _names(word: Any) -> set[str]:
    return {word["word_name"], *(name.strip() for name in row_get(word, "aliases").splitlines() if name.strip())}


def same_sign(a: Any, b: Any) -> bool:
    """이름 · 다른 이름이 겹치거나, 영상 또는 그림을 함께 쓰는 단어인지."""
    if _names(a) & _names(b):
        return True
    video = row_get(a, "video_url")
    if video and video == row_get(b, "video_url"):
        return True
    return bool(set(word_images(a)) & set(word_images(b)))


def build_choices(answer: Any, preferred: Sequence[Any], fillers: Sequence[Any], rng: random.Random) -> list[Any]:
    """보기 = 정답 + preferred(같은 수업의 단어 등) → 모자라면 fillers. (같은 수어는 한 번만 · 순서는 섞음)"""
    others = list(preferred)
    rng.shuffle(others)
    choices = [answer]
    for word in (*others, *fillers):
        if len(choices) == CHOICES:
            break
        if not any(same_sign(word, chosen) for chosen in choices):
            choices.append(word)
    rng.shuffle(choices)
    return choices
