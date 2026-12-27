"""화면에 쓰는 순수 함수 · 문장 시드 무결성"""
from __future__ import annotations

from utils.rewards import EXP_PER_LEVEL, level_progress
from cogs.sentences import NEGATION_PROMPT, QUESTION_PROMPT_WH, clean_submission, discussion_intro, format_gloss
from utils.sentence_seed import ALL_SENTENCES, validate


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


def test_format_gloss_keeps_a_phrase_in_one_box() -> None:
    """'할 수 있다' 처럼 띄어 쓰는 표현은 밑줄로 이어 적고, 화면에는 띄어쓰기로 보입니다."""
    assert format_gloss("내일 시간 할_수_있다(파)?") == "`내일` `시간` `할 수 있다(파)?`"
    card = {"ksl_gloss": "만나다 몇_시?", "korean_text": "몇 시에 만날까요?", "category": "일상회화"}
    assert QUESTION_PROMPT_WH in discussion_intro(card)
    assert not any("_" in format_gloss(s.ksl_gloss) for s in ALL_SENTENCES)


def test_format_gloss_shows_both_when_there_are_two_ways() -> None:
    assert format_gloss("다시 천천히 | 다시 천천히 부탁") == "`다시` `천천히`\n**또는** `다시` `천천히` `부탁`"
    assert format_gloss("가다 / 오다 | 보다") == "**①** `가다`\n**②** `오다`\n**또는** `보다`"
    assert not any("|" in format_gloss(s.ksl_gloss) for s in ALL_SENTENCES)


def test_seed_sentences_are_valid_and_unique() -> None:
    validate(ALL_SENTENCES)  # 번호 중복 · 분류 · 난이도 · 빈 칸
    ids = [s.id for s in ALL_SENTENCES]
    assert len(ids) == len(set(ids)) and all(i < 1000 for i in ids)  # 1000 이상은 DB 직접 입력용


def test_negative_sentences_ask_about_negation() -> None:
    cards = {s.id: {"ksl_gloss": s.ksl_gloss, "korean_text": s.korean_text, "category": s.category} for s in ALL_SENTENCES}
    assert all(NEGATION_PROMPT in discussion_intro(cards[i]) for i in (37, 91, 95))
