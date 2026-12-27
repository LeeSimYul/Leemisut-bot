"""수업 연결 - 수업 · 복습 글 · 풀이 기록이 DB 에 정확히 한 번씩 남는지."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
TODAY = datetime.now(KST).date()
GUILD, OTHER_GUILD, CHANNEL = 11, 12, 21
ME, OTHER = 101, 202
REWARD = {"points": 10, "exp": 10}


async def word_ids(db, n: int = 4) -> list[int]:
    rows = await db.backend.fetch_all("SELECT word_id FROM sign_words ORDER BY word_id LIMIT ?", (n,))
    return [int(r["word_id"]) for r in rows]


async def points(db, user_id: int) -> int:
    user = await db.get_user(user_id)
    return int(user["points"]) if user else 0


# ── 수업 ───────────────────────────────────────────────────────
async def test_lessons_are_found_by_date_and_by_guild(db) -> None:
    old = await db.add_lesson(GUILD, CHANNEL, "자기소개", [1, 2], TODAY - timedelta(days=3))
    new = await db.add_lesson(GUILD, CHANNEL, "", [3], TODAY - timedelta(days=1))
    other = await db.add_lesson(OTHER_GUILD, 99, "", [4], TODAY - timedelta(days=1))

    due = await db.get_lessons_on([TODAY - timedelta(days=d) for d in (1, 3, 7)])
    assert {int(r["id"]) for r in due} == {old, new, other}
    assert [int(r["id"]) for r in due if r["channel_id"] == CHANNEL] == [old, new]  # 오래된 수업부터
    assert await db.get_lessons_on([TODAY - timedelta(days=7)]) == []

    assert [int(r["id"]) for r in await db.get_lessons(GUILD, limit=10)] == [new, old]
    assert [int(r["id"]) for r in await db.get_lessons(GUILD, limit=1)] == [new]


async def test_lesson_can_only_be_cancelled_from_its_own_server(db) -> None:
    lesson = await db.add_lesson(GUILD, CHANNEL, "", [1], TODAY)
    assert not await db.delete_lesson(lesson, OTHER_GUILD)
    assert await db.delete_lesson(lesson, GUILD)
    assert not await db.delete_lesson(lesson, GUILD)
    assert await db.get_lessons(GUILD, limit=10) == []


# ── 복습 글 ────────────────────────────────────────────────────
async def test_only_one_review_per_channel_and_day(db) -> None:
    claims = await asyncio.gather(*(db.claim_lesson_review(CHANNEL, TODAY, [1, 2]) for _ in range(5)))
    assert len([c for c in claims if c is not None]) == 1
    assert await db.claim_lesson_review(CHANNEL + 1, TODAY, [1]) is not None
    assert await db.claim_lesson_review(CHANNEL, TODAY + timedelta(days=1), [1]) is not None


async def test_released_review_can_be_claimed_again_but_posted_one_cannot(db) -> None:
    first = await db.claim_lesson_review(CHANNEL, TODAY, [1])
    await db.release_lesson_review(first)
    second = await db.claim_lesson_review(CHANNEL, TODAY, [1])
    assert second is not None and second != first

    await db.set_lesson_review_message(second, 555)
    await db.release_lesson_review(second)  # 이미 올라간 글의 자리는 비우지 않습니다
    assert await db.claim_lesson_review(CHANNEL, TODAY, [1]) is None
    assert int((await db.get_lesson_review(second))["message_id"]) == 555


# ── 풀이 기록 · 보상 ───────────────────────────────────────────
async def test_finishing_a_review_rewards_once(db) -> None:
    a, b, c = await word_ids(db, 3)
    review = await db.claim_lesson_review(CHANNEL, TODAY, [a, b, c])

    first = await db.record_lesson_answer(ME, review, a, True, TODAY, goal=3, **REWARD)
    wrong = await db.record_lesson_answer(ME, review, b, False, TODAY, goal=3, **REWARD)
    assert (first.recorded, first.finished, first.granted) == (True, False, False)
    assert (wrong.recorded, wrong.finished) == (True, False)
    assert await points(db, ME) == 0
    assert await db.get_answered_word_ids(review, ME) == {a, b}
    assert await db.count_lesson_finishers(review) == 0

    last = await db.record_lesson_answer(ME, review, c, True, TODAY, goal=3, **REWARD)
    assert (last.recorded, last.finished, last.granted) == (True, True, True)
    assert await points(db, ME) == 10
    assert await db.count_lesson_finishers(review) == 1
    assert [int(n["word_id"]) for n in await db.get_user_wrong_words(ME)] == [b]


async def test_second_answer_to_the_same_word_is_ignored(db) -> None:
    a, b = await word_ids(db, 2)
    review = await db.claim_lesson_review(CHANNEL, TODAY, [a, b])
    await db.record_lesson_answer(ME, review, a, True, TODAY, goal=2, **REWARD)
    again = await db.record_lesson_answer(ME, review, a, False, TODAY, goal=2, **REWARD)
    assert not again.recorded and not again.finished
    assert await db.get_user_wrong_words(ME) == []  # 두 번째 답으로 오답노트가 늘지 않습니다


async def test_reward_is_once_a_day_even_with_two_reviews(db) -> None:
    (a,) = await word_ids(db, 1)
    one = await db.claim_lesson_review(CHANNEL, TODAY, [a])
    two = await db.claim_lesson_review(CHANNEL + 1, TODAY, [a])
    assert (await db.record_lesson_answer(ME, one, a, True, TODAY, goal=1, **REWARD)).granted
    second = await db.record_lesson_answer(ME, two, a, True, TODAY, goal=1, **REWARD)
    assert second.finished and not second.granted
    assert await points(db, ME) == 10
    assert (await db.record_lesson_answer(OTHER, two, a, True, TODAY, goal=1, **REWARD)).granted


async def test_reward_comes_back_the_next_day(db) -> None:
    (a,) = await word_ids(db, 1)
    old = await db.claim_lesson_review(CHANNEL, TODAY - timedelta(days=1), [a])
    new = await db.claim_lesson_review(CHANNEL, TODAY, [a])
    await db.record_lesson_answer(ME, old, a, True, TODAY, goal=1, **REWARD)
    yesterday = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat(timespec="microseconds")
    await db.backend.execute("UPDATE lesson_answers SET answered_at = ? WHERE review_id = ?", (yesterday, old))
    assert (await db.record_lesson_answer(ME, new, a, True, TODAY, goal=1, **REWARD)).granted
    assert await points(db, ME) == 20


async def test_answering_past_the_goal_does_not_reward_again(db) -> None:
    a, b = await word_ids(db, 2)
    review = await db.claim_lesson_review(CHANNEL, TODAY, [a, b])
    assert (await db.record_lesson_answer(ME, review, a, True, TODAY, goal=1, **REWARD)).granted
    extra = await db.record_lesson_answer(ME, review, b, True, TODAY, goal=1, **REWARD)
    assert extra.recorded and not extra.finished and not extra.granted
    assert await db.count_lesson_finishers(review) == 1


async def test_simultaneous_last_answers_reward_once(db) -> None:
    a, b = await word_ids(db, 2)
    review = await db.claim_lesson_review(CHANNEL, TODAY, [a, b])
    await db.record_lesson_answer(ME, review, a, True, TODAY, goal=2, **REWARD)
    results = await asyncio.gather(
        *(db.record_lesson_answer(ME, review, b, True, TODAY, goal=2, **REWARD) for _ in range(5))
    )
    assert sum(r.granted for r in results) == 1
    assert await points(db, ME) == 10


# ── 정답률 ─────────────────────────────────────────────────────
async def test_word_stats_cover_only_this_lessons_reviews(db) -> None:
    a, b = await word_ids(db, 2)
    dates = [TODAY, TODAY + timedelta(days=2)]
    one = await db.claim_lesson_review(CHANNEL, dates[0], [a, b])
    two = await db.claim_lesson_review(CHANNEL, dates[1], [a])
    elsewhere = await db.claim_lesson_review(CHANNEL + 1, dates[0], [a])
    late = await db.claim_lesson_review(CHANNEL, TODAY + timedelta(days=30), [a])
    for user, ok in ((ME, True), (OTHER, False)):
        for review in (one, two, elsewhere, late):
            await db.record_lesson_answer(user, review, a, ok, TODAY, goal=9, **REWARD)

    stats = {int(r["word_id"]): r for r in await db.get_lesson_word_stats(CHANNEL, dates, [a, b])}
    assert set(stats) == {a}
    assert (int(stats[a]["people"]), int(stats[a]["total"]), int(stats[a]["correct"])) == (2, 4, 2)


# ── 내 기록 삭제 ───────────────────────────────────────────────
async def test_my_answers_are_deleted_with_my_records(db) -> None:
    (a,) = await word_ids(db, 1)
    review = await db.claim_lesson_review(CHANNEL, TODAY, [a])
    for user in (ME, OTHER):
        await db.record_lesson_answer(user, review, a, True, TODAY, goal=1, **REWARD)
    assert (await db.get_user_data_counts(ME))["lesson_answers"] == 1
    await db.delete_user_data(ME)
    assert await db.get_answered_word_ids(review, ME) == set()
    assert await db.get_answered_word_ids(review, OTHER) == {a}


# ── 오답노트 ───────────────────────────────────────────────────
async def test_correct_lesson_answer_clears_my_note(db) -> None:
    a, b = await word_ids(db, 2)
    for user in (ME, OTHER):
        await db.record_quiz_wrong(user, a)
    review = await db.claim_lesson_review(CHANNEL, TODAY, [a, b])
    first = await db.record_lesson_answer(ME, review, a, True, TODAY, goal=2, **REWARD)
    last = await db.record_lesson_answer(ME, review, b, True, TODAY, goal=2, **REWARD)
    assert (first.resolved, last.resolved) == (True, False)
    assert await db.get_user_wrong_words(ME, limit=None) == []
    assert len(await db.get_user_wrong_words(OTHER, limit=None)) == 1
