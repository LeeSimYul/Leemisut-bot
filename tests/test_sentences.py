"""/문장수어 - 일상 문장 우선 출제 · 갈래 순서."""
from __future__ import annotations

import random
from collections import Counter
from unittest.mock import MagicMock

import pytest

from cogs import sentences as module
from cogs.sentences import CHOICE_ALL, Sentences
from utils.expressions import CATEGORY_META
from utils.sentence_seed import ALL_SENTENCES, CATEGORIES, DAILY_CATEGORIES, RETIRED, REVIEW_PENDING, SEED_SENTENCES


@pytest.fixture
async def cog(db) -> Sentences:
    cog = Sentences(MagicMock(), db)
    await cog.sync_seed()
    return cog


def test_there_are_plenty_of_easy_daily_sentences() -> None:
    daily = [s for s in ALL_SENTENCES if s.category in DAILY_CATEGORIES]
    assert len(daily) * 5 >= len(ALL_SENTENCES) * 2 and len(daily) >= 55
    assert sum(s.difficulty == 1 for s in daily) * 4 >= len(daily) * 3  # 넷 중 셋은 입문
    texts = [s.korean_text for s in ALL_SENTENCES]
    assert len(texts) == len(set(texts))


async def test_sentences_wait_until_they_are_reviewed(cog, db) -> None:
    """강사님 · 농인 구성원이 아직 보지 않은 예시 어순은 DB 에도 카드에도 나오지 않습니다."""
    assert REVIEW_PENDING <= {s.id for s in ALL_SENTENCES}  # 없는 번호를 적어 두지 않았는지
    ready = {s.id for s in ALL_SENTENCES} - REVIEW_PENDING
    assert {s.id for s in SEED_SENTENCES} == ready
    assert ready <= {int(row["id"]) for row in await db.get_sentences()}
    assert not REVIEW_PENDING & {int(row["id"]) for row in await db.get_sentences()}
    assert not REVIEW_PENDING & set(cog._sentences)


async def test_retired_sentences_do_not_come_out_but_old_cards_still_work(cog, monkeypatch) -> None:
    """이미 카드로 나간 문장은 DB 에 남겨 예전 카드의 버튼과 제출 기록을 지키고, 새 카드에만 내지 않습니다."""
    assert RETIRED and RETIRED <= {s.id for s in SEED_SENTENCES}
    number = min(RETIRED)
    category = (await cog.get_sentence(number))["category"]
    neighbour = next(s for i, s in cog._sentences.items() if s["category"] == category and i not in RETIRED)
    cog._sentences = {number: cog._sentences[number], int(neighbour["id"]): neighbour}
    for choice in (category, CHOICE_ALL):
        assert {int((await cog.pick(1, choice))["id"]) for _ in range(20)} == {int(neighbour["id"])}
    cog._sentences.pop(int(neighbour["id"]))
    assert await cog.pick(1, category) is None and await cog.pick(1, CHOICE_ALL) is None
    assert await cog.get_sentence(number) is not None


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
