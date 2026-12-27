"""/문장수어 - 일상 문장 우선 출제 · 갈래 순서."""
from __future__ import annotations

import random
from collections import Counter
from unittest.mock import MagicMock

import pytest

from cogs import sentences as module
from cogs.sentences import CHOICE_ALL, Sentences
from utils.expressions import CATEGORY_META
from utils.sentence_seed import CATEGORIES, DAILY_CATEGORIES, SEED_SENTENCES


@pytest.fixture
async def cog(db) -> Sentences:
    cog = Sentences(MagicMock(), db)
    await cog.sync_seed()
    return cog


def test_there_are_plenty_of_easy_daily_sentences() -> None:
    daily = [s for s in SEED_SENTENCES if s.category in DAILY_CATEGORIES]
    assert len(daily) * 5 >= len(SEED_SENTENCES) * 2 and len(daily) >= 55
    assert sum(s.difficulty == 1 for s in daily) * 4 >= len(daily) * 3  # 넷 중 셋은 입문
    texts = [s.korean_text for s in SEED_SENTENCES]
    assert len(texts) == len(set(texts))


async def test_random_card_is_daily_two_times_out_of_three(cog, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(module, "random", random.Random(3))
    picked = Counter([(await cog.pick(1, CHOICE_ALL))["category"] for _ in range(1500)])
    daily = sum(picked[c] for c in DAILY_CATEGORIES)
    assert 0.62 < daily / 1500 < 0.71
    assert set(picked) == set(CATEGORIES)  # 속담 · 격언 · 명언도 계속 나옵니다
    assert abs(picked["일상회화"] - picked["VRChat"]) < 150


async def test_random_card_survives_when_one_side_is_empty(cog) -> None:
    cog._sentences = {i: s for i, s in cog._sentences.items() if s["category"] == "속담"}
    assert {(await cog.pick(1, CHOICE_ALL))["category"] for _ in range(20)} == {"속담"}
    cog._sentences = {}
    cog.reload = MagicMock(side_effect=RuntimeError)
    assert await cog.pick(1, CHOICE_ALL) is None


def test_daily_categories_come_first_in_the_menu() -> None:
    (option,) = Sentences.sentence_command.parameters
    values = [choice.value for choice in option.choices]
    assert values[0] == CHOICE_ALL and values[1:3] == list(DAILY_CATEGORIES)
    assert set(values[1:]) == set(CATEGORIES) == set(CATEGORY_META)
    assert Sentences.sentence_command.description.startswith("일상")
