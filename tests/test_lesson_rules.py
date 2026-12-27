"""수업 연결 - 단어 알아듣기 · 복습 날짜 · 출제 순서 · 보기 고르기."""
from __future__ import annotations

import random
from datetime import date

import pytest

from utils.lesson import (
    SESSION_SIZE,
    build_choices,
    lesson_label,
    load_word_ids,
    match_terms,
    merge_word_ids,
    next_review_date,
    pick_questions,
    review_dates,
)
from utils.word_index import WordIndex


def word(word_id: int, name: str, aliases: str = "") -> dict[str, object]:
    return {"word_id": word_id, "word_name": name, "aliases": aliases}


INDEX = WordIndex([
    word(1, "안녕하세요"), word(2, "이름"), word(3, "배"), word(4, "배"), word(5, "고맙다", "감사"),
    word(6, "손 잡다"), word(7, "부탁하다"),
])


def found(text: str) -> dict[str, list[int]]:
    return {t.term: [m.word_id for m in t.matches] for t in match_terms(INDEX, text)[0]}


# ── 단어 알아듣기 ──────────────────────────────────────────────
def test_words_are_split_by_commas_and_matched() -> None:
    terms, missing = match_terms(INDEX, "안녕하세요, 이름 ,감사，부탁, 아바타")
    assert [(t.term, [m.word_id for m in t.matches]) for t in terms] == [
        ("안녕하세요", [1]), ("이름", [2]), ("감사", [5]), ("부탁", [7]),
    ]
    assert missing == ["아바타"]


def test_names_with_spaces_stay_whole_but_plain_lists_are_split() -> None:
    assert found("손 잡다, 이름") == {"손 잡다": [6], "이름": [2]}
    assert found("안녕하세요 이름 배") == {"안녕하세요": [1], "이름": [2], "배": [3, 4]}


def test_same_word_twice_is_kept_once() -> None:
    assert found("이름, 이름") == {"이름": [2]}
    terms, _ = match_terms(INDEX, "감사, 고맙다")  # 다른 말이지만 같은 단어
    assert [t.term for t in terms] == ["감사"]


@pytest.mark.parametrize("text", ["", " , ,", "!!!"])
def test_nothing_to_match(text: str) -> None:
    assert match_terms(INDEX, text) == ([], [])


def test_punctuation_around_a_word_is_ignored() -> None:
    assert found("[안녕하세요!] / 이름.") == {"안녕하세요": [1], "이름": [2]}


# ── 날짜 ───────────────────────────────────────────────────────
def test_reviews_come_one_three_and_seven_days_later() -> None:
    assert review_dates(date(2026, 12, 29)) == [date(2026, 12, 30), date(2027, 1, 1), date(2027, 1, 5)]


def test_next_review_date() -> None:
    day = date(2026, 12, 1)
    assert next_review_date(day, date(2026, 12, 1)) == date(2026, 12, 2)
    assert next_review_date(day, date(2026, 12, 2)) == date(2026, 12, 2)
    assert next_review_date(day, date(2026, 12, 3)) == date(2026, 12, 4)
    assert next_review_date(day, date(2026, 12, 9)) is None


def test_label_uses_the_title_or_the_date_never_a_weekday() -> None:
    assert lesson_label("자기소개", date(2026, 12, 1)) == "자기소개"
    assert lesson_label("", date(2026, 12, 1)) == "12/1 수업"


# ── 단어 목록 ──────────────────────────────────────────────────
def test_word_ids_survive_broken_values() -> None:
    assert load_word_ids("[3, 1, 3]") == [3, 1]
    assert load_word_ids("not json") == []
    assert load_word_ids(None) == []


def test_lessons_on_the_same_day_are_merged_without_repeats() -> None:
    assert merge_word_ids([{"word_ids": "[1, 2]"}, {"word_ids": "[2, 3]"}]) == [1, 2, 3]


# ── 출제 ───────────────────────────────────────────────────────
def words(n: int) -> list[dict[str, object]]:
    return [word(i, f"단어{i}") for i in range(1, n + 1)]


def ids(rows) -> list[int]:
    return [int(r["word_id"]) for r in rows]


def test_my_wrong_words_come_first() -> None:
    goal, questions = pick_questions(words(6), answered=set(), weak=[5, 2], rng=random.Random(1))
    assert goal == 6
    assert ids(questions)[:2] == [5, 2]
    assert sorted(ids(questions)) == [1, 2, 3, 4, 5, 6]


def test_resuming_asks_only_what_is_left_up_to_the_goal() -> None:
    goal, questions = pick_questions(words(14), answered={1, 2, 3}, weak=[], rng=random.Random(1))
    assert goal == SESSION_SIZE == 10
    assert len(questions) == 7
    assert not {1, 2, 3} & set(ids(questions))


def test_after_the_goal_the_rest_can_still_be_practised() -> None:
    goal, questions = pick_questions(words(14), answered=set(range(1, 11)), weak=[], rng=random.Random(1))
    assert goal == 10
    assert sorted(ids(questions)) == [11, 12, 13, 14]
    assert pick_questions(words(3), answered={1, 2, 3}, weak=[], rng=random.Random(1))[1] == []


def test_words_deleted_from_the_dictionary_do_not_block_the_finish() -> None:
    """3개 중 답한 2개가 사전에서 지워져도, DB 에는 답이 2개 있으므로 남은 1개로 끝나야 합니다."""
    goal, questions = pick_questions(words(3)[2:], answered={1, 2}, weak=[], rng=random.Random(1))
    assert (goal, ids(questions)) == (3, [3])


# ── 보기 ───────────────────────────────────────────────────────
def test_choices_use_lesson_words_before_dictionary_words() -> None:
    pool, fillers = words(5), [word(90, "사전1"), word(91, "사전2"), word(92, "사전3")]
    for seed in range(20):
        choices = build_choices(pool[0], pool, fillers, random.Random(seed))
        assert len(choices) == 4 and 1 in ids(choices)
        assert max(ids(choices)) <= 5


def test_choices_never_repeat_a_name() -> None:
    pool = [word(3, "배"), word(4, "배"), word(1, "안녕하세요")]
    fillers = [word(80, "안녕하세요"), word(81, "배"), word(82, "사과"), word(83, "나무")]
    for seed in range(20):
        choices = build_choices(pool[0], pool, fillers, random.Random(seed))
        names = [c["word_name"] for c in choices]
        assert len(names) == len(set(names)) == 4
        assert 3 in ids(choices) and 4 not in ids(choices)
