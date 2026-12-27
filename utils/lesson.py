"""
utils/lesson.py
조교 이미숫 - 수업 연결의 규칙 (단어 알아듣기 · 복습 날짜 · 출제 순서)

디스코드나 DB 를 모르는 순수 계산만 둡니다. 화면은 cogs/lessons.py 에 있습니다.

■ 수업 요일은 어디에도 적지 않습니다. 선생님이 등록한 날(KST)부터 REVIEW_DAYS 만큼 셉니다.
"""
from __future__ import annotations

import json
import random
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from utils.word_index import WordIndex, WordMatch

REVIEW_DAYS = (1, 3, 7)  # 등록한 날부터 며칠 뒤에 복습할지
MAX_LESSON_WORDS = 10    # 수업 하나에 담을 수 있는 단어 수
SESSION_SIZE = 10        # [복습 시작] 한 번에 내는 최대 문제 수
CHOICES = 4              # 보기 수

_SEPARATORS = re.compile(r"[,，、;/·\n]+")
_EDGE = " .!?~'\"[](){}"  # 낱말 앞뒤에 붙은 기호


@dataclass(frozen=True)
class LessonTerm:
    term: str                 # 선생님이 적은 말
    matches: list[WordMatch]  # 사전에서 찾은 단어 (둘 이상이면 뜻을 골라야 함)


# ── 단어 알아듣기 ───────────────────────────────────────────────
def match_terms(index: WordIndex, text: str) -> tuple[list[LessonTerm], list[str]]:
    """
    선생님이 적은 단어 목록을 사전 단어로 바꿉니다. 반환: (찾은 말, 사전에 없는 말)
      - 쉼표 등으로 먼저 나눕니다. '손 잡다' 처럼 띄어쓰기가 있는 단어명을 지키기 위해서입니다.
      - 그대로는 없고 띄어쓰기가 있으면 한 번 더 나눕니다. ('안녕하세요 이름 배' 처럼 적은 경우)
    """
    found: list[LessonTerm] = []
    missing: list[str] = []
    seen: set[tuple[int, ...]] = set()

    def add(term: str) -> bool:
        matches = index.lookup(term)
        if matches:
            key = tuple(m.word_id for m in matches)
            if key not in seen:
                seen.add(key)
                found.append(LessonTerm(term, matches))
        return bool(matches)

    for chunk in _SEPARATORS.split(text or ""):
        chunk = " ".join(chunk.split()).strip(_EDGE)
        if not chunk or add(chunk):
            continue
        for term in (part.strip(_EDGE) for part in chunk.split()):
            if term and not add(term) and term not in missing:
                missing.append(term)
    return found, missing


# ── 날짜 · 이름 ─────────────────────────────────────────────────
def review_dates(lesson_date: date) -> list[date]:
    return [lesson_date + timedelta(days=days) for days in REVIEW_DAYS]


def next_review_date(lesson_date: date, from_day: date) -> date | None:
    """from_day 를 포함해 가장 가까운 복습 날짜. 모두 지났으면 None."""
    return next((day for day in review_dates(lesson_date) if day >= from_day), None)


def lesson_label(title: str, lesson_date: date) -> str:
    return title or f"{short_date(lesson_date)} 수업"


def short_date(day: date) -> str:
    return f"{day.month}/{day.day}"


# ── 단어 목록 ───────────────────────────────────────────────────
def load_word_ids(raw: str | None) -> list[int]:
    """DB 에 JSON 으로 담긴 단어 번호 목록. (깨진 값이면 빈 목록)"""
    try:
        values = json.loads(raw or "[]")
        return list(dict.fromkeys(int(value) for value in values))
    except (TypeError, ValueError):
        return []


def merge_word_ids(lessons: Iterable[Any]) -> list[int]:
    """여러 수업의 단어를 한 목록으로 합칩니다. (겹치는 단어는 한 번만)"""
    return list(dict.fromkeys(i for lesson in lessons for i in load_word_ids(lesson["word_ids"])))


# ── 출제 ────────────────────────────────────────────────────────
def pick_questions(
    words: Sequence[Any], *, answered: set[int], weak: Sequence[int], rng: random.Random
) -> tuple[int, list[Any]]:
    """
    이번에 낼 문제를 고릅니다. 반환: (몇 문제를 풀면 '끝까지 푼 것'인지, 이번에 낼 단어)
      - 이미 답한 단어(answered)는 빼고, 내 오답노트에 있는 단어(weak)를 먼저 냅니다.
      - 멈췄다가 다시 시작하면 목표까지 남은 만큼만 냅니다.
      - 목표를 채운 뒤에도 남은 단어가 있으면 더 연습할 수 있습니다. (보상은 없음)
    """
    # 답한 뒤 사전에서 지워진 단어도 셉니다. (DB 는 답의 개수로 끝을 판단하므로)
    goal = min(SESSION_SIZE, len({int(word["word_id"]) for word in words} | answered))
    left = [word for word in words if int(word["word_id"]) not in answered]
    rng.shuffle(left)
    order = {word_id: rank for rank, word_id in enumerate(weak)}
    left.sort(key=lambda word: order.get(int(word["word_id"]), len(order)))
    remaining = goal - len(answered)
    return goal, left[: remaining if remaining > 0 else SESSION_SIZE]


def build_choices(
    answer: Any, lesson_words: Sequence[Any], fillers: Sequence[Any], rng: random.Random
) -> list[Any]:
    """보기 = 정답 + 같은 수업의 단어 → 모자라면 사전 단어. (같은 이름은 한 번만 · 순서는 섞음)"""
    others = list(lesson_words)
    rng.shuffle(others)
    choices, names = [answer], {answer["word_name"]}
    for word in (*others, *fillers):
        if len(choices) == CHOICES:
            break
        if word["word_name"] not in names:
            names.add(word["word_name"])
            choices.append(word)
    rng.shuffle(choices)
    return choices
