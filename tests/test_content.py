"""화면에 쓰는 순수 함수 · 문장 시드 무결성"""
from __future__ import annotations

from utils.rewards import EXP_PER_LEVEL, level_progress
from cogs.sentences import clean_submission, format_gloss
from utils.sentence_seed import SEED_SENTENCES, validate


def test_level_progress() -> None:
    assert level_progress(0) == (1, 0)
    assert level_progress(EXP_PER_LEVEL + 30) == (2, 30)
    assert level_progress(-5) == (1, 0)


def test_clean_submission_trims_lines() -> None:
    assert clean_submission("  나   말 \n\n\n 가다  ") == "나 말\n가다"


def test_format_gloss_numbers_clauses() -> None:
    text = format_gloss("나 말 가다 / 너 오다")
    assert text.count("\n") == 1 and "`나`" in text
    assert format_gloss("") == "-"


def test_seed_sentences_are_valid_and_unique() -> None:
    validate(SEED_SENTENCES)  # 번호 중복 · 분류 · 난이도 · 빈 칸
    ids = [s.id for s in SEED_SENTENCES]
    assert len(ids) == len(set(ids)) and all(i < 1000 for i in ids)  # 1000 이상은 DB 직접 입력용
