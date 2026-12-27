"""수업 연결 화면 - /수업등록 · 낮 12시 복습 글 · 이어 풀기 · /수업현황."""
from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from cogs import lessons as module
from cogs.lessons import KST, Lessons, LessonQuizView, StartButton
from quiz_helpers import custom_ids

ME, OTHER, THIRD = 101, 202, 303
GUILD, CHANNEL = 11, 21
NOON = datetime(2026, 12, 28, 12, 0, 30, tzinfo=KST)
TODAY = NOON.date()


@pytest.fixture(autouse=True)
def fixed_now(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(module, "now_kst", lambda: NOON)


@pytest.fixture
async def words(db):
    """더미 단어 4개 + 뜻이 둘인 '배' + 다른 이름(감사)이 있는 '고맙다'."""
    for name, category, url, aliases in (
        ("배", "식생활", "https://example.com/b1.mp4", ""), ("배", "신체", "https://example.com/b2.mp4", ""),
        ("고맙다", "감정", "https://example.com/g.mp4", "감사"), ("자료없음", "기타", "", ""),
    ):
        await db.backend.execute(
            "INSERT INTO sign_words (word_name, meaning, video_url, category, aliases) VALUES (?, ?, ?, ?, ?)",
            (name, f"{name} 설명 ({category})", url, category, aliases),
        )
    rows = await db.backend.fetch_all("SELECT * FROM sign_words ORDER BY word_id")
    return {f"{r['word_name']}/{r['category']}": int(r["word_id"]) for r in rows}


def http_error(kind: type[discord.HTTPException], status: int, code: int = 0) -> discord.HTTPException:
    return kind(SimpleNamespace(status=status, reason="x"), {"code": code, "message": "x"})


def make_channel(channel_id: int = CHANNEL) -> MagicMock:
    channel = MagicMock(spec=discord.TextChannel)
    channel.id, channel.mention, channel.guild = channel_id, f"<#{channel_id}>", SimpleNamespace(id=GUILD)
    channel.send = AsyncMock(side_effect=lambda **kw: SimpleNamespace(id=900 + channel_id, jump_url="https://discord.com/x"))
    return channel


def make_cog(db, *channels: MagicMock) -> Lessons:
    bot = MagicMock()
    known = {c.id: c for c in channels}
    bot.get_channel = lambda cid: known.get(cid)
    bot.fetch_channel = AsyncMock(side_effect=http_error(discord.NotFound, 404, 10003))
    bot.get_cog = lambda name: None  # 수어 Cog 없이도 (사진 없이) 동작해야 합니다
    return Lessons(bot, db)


def click(user_id: int = ME, **extra) -> MagicMock:
    interaction = MagicMock(guild_id=GUILD, message=None)
    interaction.user = SimpleNamespace(id=user_id)
    interaction.response.defer = AsyncMock()
    interaction.response.edit_message = AsyncMock()
    interaction.response.send_message = AsyncMock()
    interaction.edit_original_response = AsyncMock()
    interaction.followup.send = AsyncMock(return_value=MagicMock(edit=AsyncMock()))
    for key, value in extra.items():
        setattr(interaction, key, value)
    return interaction


# ── /수업등록 ──────────────────────────────────────────────────
async def register(cog: Lessons, channel, text: str, title: str = "", **extra):
    interaction = click(channel=channel, app_permissions=discord.Permissions.all(), **extra)
    await Lessons.register.callback(cog, interaction, text, title)
    interaction.response.defer.assert_awaited_once_with(ephemeral=True)
    sent = interaction.followup.send.await_args
    return sent.args[0] if sent.args else sent.kwargs


async def pick(view, word_id: int) -> None:
    select = next(i for i in view.children if isinstance(i, discord.ui.Select))
    select._values = [str(word_id)]
    await select.callback(click())


async def test_preview_then_publish_saves_the_lesson_and_posts_a_card(db, words) -> None:
    channel = make_channel()
    cog = make_cog(db, channel)
    sent = await register(cog, channel, "안녕하세요, 감사, 아바타, 자료없음", " 자기  소개 ")
    text = sent["embed"].title + sent["embed"].description
    for part in ("자기 소개", "안녕하세요", "고맙다", "아바타", "자료없음", "12/29 · 12/31 · 1/4"):
        assert part in text
    assert sent["ephemeral"] is True
    channel.send.assert_not_awaited()  # 올리기 전에는 아무것도 저장하거나 올리지 않습니다
    assert await db.get_lessons(GUILD, limit=5) == []

    await sent["view"].confirm.callback(click())
    await sent["view"].confirm.callback(click())  # 연달아 눌러도 한 번만
    channel.send.assert_awaited_once()
    (lesson,) = await db.get_lessons(GUILD, limit=5)
    assert (lesson["title"], lesson["lesson_date"], int(lesson["channel_id"])) == ("자기 소개", "2026-12-28", CHANNEL)
    assert lesson["word_ids"] == f"[{words['안녕하세요/인사']}, {words['고맙다/감정']}]"
    card = channel.send.await_args.kwargs
    assert "고맙다" in card["embed"].description and "아바타" not in card["embed"].description
    assert card["allowed_mentions"].to_dict() == discord.AllowedMentions.none().to_dict()


async def test_homonym_must_be_picked_before_publishing(db, words) -> None:
    channel = make_channel()
    view = (await register(make_cog(db, channel), channel, "배, 안녕하세요"))["view"]
    assert view.confirm.disabled and "뜻이 2개" in view.embed().description
    await view.confirm.callback(click())
    channel.send.assert_not_awaited()

    await pick(view, words["배/신체"])
    assert not view.confirm.disabled and "배 \\[신체]" in view.embed().description.replace("배 [", "배 \\[")
    await view.confirm.callback(click())
    (lesson,) = await db.get_lessons(GUILD, limit=5)
    assert lesson["word_ids"] == f"[{words['배/신체']}, {words['안녕하세요/인사']}]"  # 적은 순서 그대로


async def test_preview_names_the_meaning_even_when_only_one_can_be_shown(db, words) -> None:
    """뜻이 둘인데 하나는 자료가 없으면 남은 뜻이 저절로 골라집니다. 어느 뜻인지 보여야 합니다."""
    await db.backend.execute("UPDATE sign_words SET video_url = '' WHERE word_id = ?", (words["배/신체"],))
    channel = make_channel()
    text = (await register(make_cog(db, channel), channel, "배, 자료없음"))["embed"].description
    assert "배 [식생활]" in text
    assert "사진 · 영상이 없어" in text


async def test_failed_click_in_the_preview_can_be_repeated(db, words) -> None:
    channel = make_channel()
    view = (await register(make_cog(db, channel), channel, "배, 안녕하세요"))["view"]
    late = click()
    late.response.edit_message.side_effect = http_error(discord.NotFound, 404, 10062)
    shown = list(view.children)
    shown[0]._values = [str(words["배/신체"])]
    await shown[0].callback(late)
    assert view.children == shown and all(item.view is view for item in shown)
    assert view.pending == 0 and view.confirm.disabled

    await pick(view, words["배/식생활"])
    await view.confirm.callback(late)
    channel.send.assert_not_awaited()
    assert not view.is_finished()
    await view.confirm.callback(click())
    channel.send.assert_awaited_once()


async def test_preview_timeout_edits_through_the_latest_click(db, words) -> None:
    """처음 메시지의 토큰은 15분이면 끝나지만, 고를 때마다 기다리는 시간은 늘어납니다."""
    channel = make_channel()
    view = (await register(make_cog(db, channel), channel, "배"))["view"]
    select = view.children[0]
    select._values = [str(words["배/신체"])]
    latest = click()
    await select.callback(latest)
    await view.on_timeout()
    assert latest.edit_original_response.await_args.kwargs["view"] is None


async def test_card_failure_leaves_no_lesson_behind(db, words) -> None:
    channel = make_channel()
    channel.send.side_effect = http_error(discord.Forbidden, 403, 50013)
    view = (await register(make_cog(db, channel), channel, "안녕하세요"))["view"]
    interaction = click()
    await view.confirm.callback(interaction)
    assert await db.get_lessons(GUILD, limit=5) == []
    assert "올릴 수 없어요" in interaction.edit_original_response.await_args.kwargs["embed"].title


async def test_register_refuses_what_it_cannot_do(db, words) -> None:
    channel = make_channel()
    cog = make_cog(db, channel)
    assert "찾은 단어가 없어요" in await register(cog, channel, "없는말, 또없는말")
    assert "텍스트 채널" in await register(cog, MagicMock(spec=discord.Thread), "안녕하세요")
    interaction = click(channel=channel, app_permissions=discord.Permissions(view_channel=True))
    await Lessons.register.callback(cog, interaction, "안녕하세요", "")
    assert "메시지 보내기" in interaction.followup.send.await_args.args[0]

    for n in range(11):
        await db.backend.execute(
            "INSERT INTO sign_words (word_name, meaning, video_url) VALUES (?, '', ?)", (f"말{n}", f"https://example.com/m{n}.mp4")
        )
    assert "11개" in await register(cog, channel, ",".join(f"말{n}" for n in range(11)))


async def test_cancel_and_timeout_publish_nothing(db, words) -> None:
    channel = make_channel()
    cog = make_cog(db, channel)
    view = (await register(cog, channel, "안녕하세요"))["view"]
    await view.cancel.callback(click())
    await view.confirm.callback(click())
    late = (await register(cog, channel, "안녕하세요"))["view"]
    await late.on_timeout()
    await late.confirm.callback(click())
    channel.send.assert_not_awaited()
    assert await db.get_lessons(GUILD, limit=5) == []


def test_teacher_commands_are_hidden_from_students_by_default() -> None:
    for command in (Lessons.register, Lessons.status):
        assert command.default_permissions == discord.Permissions(manage_guild=True)
        assert command.guild_only


# ── 낮 12시 복습 글 ────────────────────────────────────────────
async def add(db, days_ago: int, ids, title: str = "", channel_id: int = CHANNEL) -> int:
    return await db.add_lesson(GUILD, channel_id, title, ids, TODAY - timedelta(days=days_ago))


async def test_lessons_due_today_are_posted_together_once(db, words) -> None:
    a, b, c = list(words.values())[:3]
    await add(db, 3, [a, b], "자기소개")
    await add(db, 1, [b, c])
    await add(db, 2, [a], "오늘아님")
    channel = make_channel()
    cog = make_cog(db, channel)

    await cog.post_due_reviews(NOON - timedelta(hours=1))
    channel.send.assert_not_awaited()  # 12시 전에는 올리지 않습니다
    await cog.post_due_reviews(NOON)
    await cog.post_due_reviews(NOON + timedelta(minutes=30))
    channel.send.assert_awaited_once()

    embed = channel.send.await_args.kwargs["embed"]
    for part in ("**자기소개** (3일 전)", "**12/27 수업** (1일 전)", "단어 **3개**"):
        assert part in embed.description
    assert "오늘아님" not in embed.description
    review = await db.get_lesson_review_on(CHANNEL, TODAY)
    assert int(review["message_id"]) == 900 + CHANNEL
    (button,) = channel.send.await_args.kwargs["view"].children
    assert button.item.custom_id == f"lesson:start:{review['id']}"


async def test_temporary_failure_is_retried_but_missing_permission_is_not(db, words) -> None:
    a = words["안녕하세요/인사"]
    flaky, locked, fine = make_channel(1), make_channel(2), make_channel(3)
    flaky.send.side_effect = [http_error(discord.DiscordServerError, 503), SimpleNamespace(id=5)]
    locked.send.side_effect = http_error(discord.Forbidden, 403, 50001)
    for channel in (flaky, locked, fine):
        await add(db, 1, [a], channel_id=channel.id)
    await add(db, 1, [a], channel_id=4)  # 지워진 채널
    cog = make_cog(db, flaky, locked, fine)

    await cog.post_due_reviews(NOON)
    fine.send.assert_awaited_once()  # 다른 채널의 문제로 빠지지 않습니다
    await cog.post_due_reviews(NOON + timedelta(minutes=30))
    assert (flaky.send.await_count, locked.send.await_count, fine.send.await_count) == (2, 1, 1)
    assert (await db.get_lesson_review_on(1, TODAY))["message_id"] == 5
    assert (await db.get_lesson_review_on(2, TODAY))["message_id"] is None
    assert (await db.get_lesson_review_on(4, TODAY))["message_id"] is None


async def test_restart_while_posting_does_not_lose_the_day(db, words) -> None:
    """자리만 잡고 봇이 꺼졌다면 켜질 때 다시 올립니다. 이미 올린 글은 다시 올리지 않습니다."""
    stuck, fine = make_channel(1), make_channel(2)
    stuck.send.side_effect = [asyncio.CancelledError(), SimpleNamespace(id=7)]
    for channel in (fine, stuck):
        await add(db, 1, [words["안녕하세요/인사"]], channel_id=channel.id)
    with pytest.raises(asyncio.CancelledError):
        await make_cog(db, stuck, fine).post_due_reviews(NOON)
    again = make_cog(db, stuck, fine)
    await again.post_due_reviews(NOON + timedelta(minutes=5), boot=True)
    assert (await db.get_lesson_review_on(1, TODAY))["message_id"] == 7
    await again.post_due_reviews(NOON + timedelta(minutes=9), boot=True)
    assert (stuck.send.await_count, fine.send.await_count) == (2, 1)


async def test_slow_photos_do_not_delay_other_channels(db, words) -> None:
    order: list[str] = []
    one, two = make_channel(1), make_channel(2)
    for channel in (one, two):
        await add(db, 1, [words["안녕하세요/인사"]], channel_id=channel.id)
        channel.send.side_effect = lambda **kw: order.append("글") or SimpleNamespace(id=1)
    cog = make_cog(db, one, two)
    photos = MagicMock(prefetch=AsyncMock(side_effect=lambda urls: order.append("사진")))
    cog.bot.get_cog = lambda name: SimpleNamespace(photos=photos)
    await cog.post_due_reviews(NOON)
    assert order == ["글", "글", "사진"]


async def test_opening_a_post_repairs_a_missing_message_id(db, words) -> None:
    """글은 올라갔는데 그 직후 DB 가 끊긴 경우. 실제로 눌린 글이므로 '올리지 못함' 이 아닙니다."""
    review = await make_review(db, [words["안녕하세요/인사"]])
    await open_quiz(make_cog(db), review, post=MagicMock(id=77, embeds=[]))
    assert (await db.get_lesson_review(review))["message_id"] == 77


async def test_database_outage_does_not_stop_the_loop(db, monkeypatch) -> None:
    monkeypatch.setattr(db, "get_lessons_on", AsyncMock(side_effect=OSError("끊김")))
    await make_cog(db).post_due_reviews(NOON, boot=True)  # 예외가 밖으로 나가면 tasks.loop 이 멈춥니다
    monkeypatch.setattr(db, "release_unposted_reviews", AsyncMock(side_effect=OSError("끊김")))
    await make_cog(db).post_due_reviews(NOON, boot=True)


async def test_card_stays_within_limits_with_many_lessons(db, words) -> None:
    a = words["안녕하세요/인사"]
    for _ in range(150):
        await add(db, 1, [a], "가" * 30)
    channel = make_channel()
    await make_cog(db, channel).post_due_reviews(NOON)
    text = channel.send.await_args.kwargs["embed"].description
    assert "외 142개 수업" in text and len(text) < 1000


# ── 복습 풀기 ──────────────────────────────────────────────────
async def open_quiz(cog: Lessons, review_id: int, user_id: int = ME, post=None):
    interaction = click(user_id, message=post)
    await cog.start_review(interaction, review_id)
    interaction.response.defer.assert_awaited_once_with(ephemeral=True, thinking=True)
    sent = interaction.followup.send.await_args
    return sent.args[0] if sent.args else sent.kwargs["view"]


def choice(view: LessonQuizView, right: bool):
    answer = int(view.questions[view.index]["word_id"])
    return next(i for i in view.children if isinstance(i, module.LessonChoice) and (i.word_id == answer) is right)


async def solve(view: LessonQuizView, right: bool = True) -> MagicMock:
    interaction = click()
    await choice(view, right).callback(interaction)
    return interaction


async def make_review(db, ids) -> int:
    return await db.claim_lesson_review(CHANNEL, TODAY, list(ids))


async def test_solving_everything_rewards_and_updates_the_post(db, words) -> None:
    ids = list(words.values())[:3]
    review = await make_review(db, ids)
    post = MagicMock(id=1, embeds=[module.build_review_card([], 3, TODAY)], edit=AsyncMock())
    view = await open_quiz(make_cog(db), review, post=post)
    assert "1/3" in view.embed.title
    assert not any(str(w) in (view.embed.description or "") for w in words)

    first = await solve(view, right=False)
    first.response.edit_message.assert_awaited_once()  # 기록보다 응답이 먼저
    assert "아쉬워요" in view.embed.title and "오답노트에 담았어요" in view.embed.description
    for _ in range(2):
        await view.advance(click())
        last = await solve(view)
    shown = last.edit_original_response.await_args.kwargs["embed"]
    assert shown.fields[-1].name == "🏁 복습 끝!"
    assert "3문제 중 **2개**" in shown.fields[-1].value and "+10" in shown.fields[-1].value
    assert not any(getattr(i, "label", "") == "다음 문제" for i in view.children)
    assert (await db.get_user(ME))["points"] == 10
    assert "1명이" in post.edit.await_args.kwargs["embed"].footer.text
    assert post.embeds[0].footer.text != post.edit.await_args.kwargs["embed"].footer.text

    assert "모두 풀었어요" in await open_quiz(make_cog(db), review)


async def test_result_buttons_lead_on_without_changing_the_result(db, words) -> None:
    """채점 화면: 단어장 담기 · 내가 고른 수어 보기 → 끝나면 [오답노트 복습하기] 는 새 메시지로."""
    await db.backend.execute("UPDATE sign_words SET video_url = 'https://example.com/' || word_id || '.mp4'")
    ids = list(words.values())[:2]
    view = await open_quiz(make_cog(db), await make_review(db, ids))
    assert custom_ids(view) == []  # 푸는 동안에는 정답 번호가 드러나는 버튼이 없습니다
    right = int(view.questions[0]["word_id"])
    picked = choice(view, False).word_id
    await solve(view, right=False)
    assert custom_ids(view) == [f"sign:save:{right}", f"sign:show:{picked}"]
    assert not any(isinstance(item, discord.ui.DynamicItem) for item in view.children)  # tests/test_buttons.py 참고

    await view.advance(click())
    assert custom_ids(view) == []
    await solve(view)
    assert custom_ids(view) == [f"sign:save:{view.questions[1]['word_id']}", "sign:start:0"]


async def test_unsaved_wrong_answer_does_not_offer_a_review(db, words, monkeypatch) -> None:
    """저장하지 못한 오답은 오답노트에 없으므로, 눌러도 '틀린 단어가 없어요' 가 나올 버튼을 붙이지 않습니다."""
    ids = list(words.values())[:1]
    view = await open_quiz(make_cog(db), await make_review(db, ids))
    monkeypatch.setattr(db, "record_lesson_answer", AsyncMock(side_effect=OSError("DB 끊김")))
    await solve(view, right=False)
    assert "sign:start:0" not in custom_ids(view)


async def test_perfect_lesson_has_nothing_to_review_again(db, words) -> None:
    ids = list(words.values())[:1]
    view = await open_quiz(make_cog(db), await make_review(db, ids))
    await solve(view)
    assert custom_ids(view) == [f"sign:save:{ids[0]}"]


async def test_leaving_and_coming_back_resumes(db, words) -> None:
    ids = list(words.values())[:4]
    review = await make_review(db, ids)
    cog = make_cog(db)
    view = await open_quiz(cog, review)
    done = int(view.questions[0]["word_id"])
    await solve(view)
    view.edit = AsyncMock()
    await view.on_timeout()
    assert "저장했어요" in view.edit.await_args.kwargs["embed"].title

    again = await open_quiz(cog, review)
    assert len(again.questions) == 3 and done not in [int(w["word_id"]) for w in again.questions]


async def test_my_wrong_words_are_asked_first(db, words) -> None:
    ids = list(words.values())[:4]
    review = await make_review(db, ids)
    await db.record_quiz_wrong(ME, ids[2])
    for _ in range(5):
        assert int((await open_quiz(make_cog(db), review)).questions[0]["word_id"]) == ids[2]


async def test_double_clicks_count_once(db, words) -> None:
    review = await make_review(db, list(words.values())[:3])
    view = await open_quiz(make_cog(db), review)
    right, wrong = choice(view, True), choice(view, False)
    await right.callback(click())
    second = click()
    await wrong.callback(second)
    second.response.edit_message.assert_not_awaited()  # 채점 화면이 두 번째 답으로 바뀌지 않습니다
    assert "정답이에요" in view.embed.title
    assert view.correct == 1 and await db.get_user_wrong_words(ME) == []
    await view.advance(click())
    await view.advance(click())  # 다음 문제를 두 번 눌러도 한 문제만
    assert view.index == 1
    await right.callback(click())  # 늦게 도착한 앞 문제의 클릭
    assert len(await db.get_answered_word_ids(review, ME)) == 1


async def test_two_windows_do_not_double_the_record(db, words) -> None:
    review = await make_review(db, [words["안녕하세요/인사"]])
    cog = make_cog(db)
    one, two = await open_quiz(cog, review), await open_quiz(cog, review)
    await solve(one)
    await solve(two, right=False)
    assert "처음 답 그대로" in two.embed.description
    assert await db.get_user_wrong_words(ME) == []
    assert (await db.get_user(ME))["points"] == 10


async def test_finishing_with_two_windows_shows_the_reward(db, words) -> None:
    """마지막 답이 이 창의 마지막 문제가 아니어도, 끝낸 순간에 보상을 알려 줍니다."""
    review = await make_review(db, list(words.values())[:3])
    cog = make_cog(db)
    one, two = await open_quiz(cog, review), await open_quiz(cog, review)
    first = int(two.questions[0]["word_id"])
    one.questions.sort(key=lambda w: int(w["word_id"]) == first)  # 두 번째 창의 첫 문제를 맨 뒤로
    await one.render(0)
    await solve(one)
    await one.advance(click())
    await solve(one)
    await solve(two)
    assert two.embed.fields[-1].name == "🏁 복습 끝!" and "+10" in two.embed.fields[-1].value
    assert "1문제 중 **1개**" in two.embed.fields[-1].value
    assert not any(getattr(i, "label", "") == "다음 문제" for i in two.children)


async def test_failed_result_screen_still_updates_the_count(db, words) -> None:
    review = await make_review(db, [words["안녕하세요/인사"]])
    post = MagicMock(id=1, embeds=[module.build_review_card([], 1, TODAY)], edit=AsyncMock())
    view = await open_quiz(make_cog(db), review, post=post)
    interaction = click()
    interaction.edit_original_response.side_effect = http_error(discord.DiscordServerError, 503)
    await choice(view, True).callback(interaction)
    assert "1명이" in post.edit.await_args.kwargs["embed"].footer.text


async def test_expired_click_records_nothing_and_can_be_retried(db, words) -> None:
    review = await make_review(db, list(words.values())[:2])
    view = await open_quiz(make_cog(db), review)
    late = click()
    late.response.edit_message.side_effect = http_error(discord.NotFound, 404, 10062)
    await choice(view, True).callback(late)
    assert await db.get_answered_word_ids(review, ME) == set()
    assert not any(i.disabled for i in view.children if isinstance(i, module.LessonChoice))
    await solve(view)
    assert len(await db.get_answered_word_ids(review, ME)) == 1


async def test_failed_next_can_be_pressed_again(db, words) -> None:
    review = await make_review(db, list(words.values())[:3])
    view = await open_quiz(make_cog(db), review)
    await solve(view)
    shown = list(view.children)  # 학생의 화면에 남아 있는 버튼들
    broken = click()
    broken.edit_original_response.side_effect = http_error(discord.DiscordServerError, 503)
    await view._on_next(broken)
    assert view.index == 0
    # discord.py 는 화면(View)에서 떼어 낸 버튼의 클릭을 버립니다. 그대로 붙어 있어야 다시 눌립니다.
    assert view.children == shown and all(item.view is view for item in shown)
    await view._on_next(click())
    assert view.index == 1


async def test_save_failure_is_told_and_does_not_break_the_quiz(db, words, monkeypatch) -> None:
    review = await make_review(db, [words["안녕하세요/인사"]])
    view = await open_quiz(make_cog(db), review)
    monkeypatch.setattr(db, "record_lesson_answer", AsyncMock(side_effect=OSError("끊김")))
    await solve(view)
    assert "저장하지 못했어요" in view.embed.description
    assert "저장하지 못한 답이 1개" in view.embed.fields[-1].value
    assert await db.get_user(ME) is None


async def test_deleted_words_or_unknown_review_are_explained(db, words) -> None:
    cog = make_cog(db)
    assert "열 수 없어요" in await open_quiz(cog, 999)
    review = await make_review(db, [98765])
    assert "열 수 없어요" in await open_quiz(cog, review)


async def test_new_photo_replaces_the_previous_one(db, words) -> None:
    """앞 문제의 사진이 다음 문제에 남으면 엉뚱한 동작을 보고 답하게 됩니다."""
    review = await make_review(db, list(words.values())[:2])
    cog = make_cog(db)
    photo = MagicMock(to_file=lambda: "새 사진")
    cog.attach_photo = AsyncMock(side_effect=[photo, photo, None])
    view = await open_quiz(cog, review)
    await solve(view)
    interaction = click()
    await view.advance(interaction)
    assert interaction.edit_original_response.await_args.kwargs["attachments"] == ["새 사진"]
    view.index, view.phase = 0, "scored"
    interaction = click()
    await view.advance(interaction)
    assert interaction.edit_original_response.await_args.kwargs["attachments"] == []


async def test_start_button_survives_a_restart() -> None:
    match = StartButton.__discord_ui_compiled_template__.fullmatch("lesson:start:42")
    assert (await StartButton.from_custom_id(MagicMock(), MagicMock(), match)).review_id == 42


# ── /수업현황 ──────────────────────────────────────────────────
async def open_status(cog: Lessons):
    interaction = click()
    await Lessons.status.callback(cog, interaction)
    sent = interaction.followup.send.await_args
    return sent.args[0] if sent.args else sent.kwargs


async def test_status_hides_words_solved_by_fewer_than_three(db, words, monkeypatch) -> None:
    monkeypatch.setattr(module, "now_kst", lambda: NOON + timedelta(minutes=10))
    a, b = words["안녕하세요/인사"], words["배/식생활"]
    await add(db, 1, [a, b], "자기소개")
    review = await make_review(db, [a, b])
    await db.set_lesson_review_message(review, 1)
    for user, ok in ((ME, True), (OTHER, False), (THIRD, False)):
        await db.record_lesson_answer(user, review, a, ok, TODAY, goal=9, points=0, exp=0)
    for user in (ME, OTHER):
        await db.record_lesson_answer(user, review, b, False, TODAY, goal=9, points=0, exp=0)
    (field,) = (await open_status(make_cog(db)))["embed"].fields
    assert "자기소개" in field.name
    assert "안녕하세요 33%" in field.value and "배" not in field.value
    assert "다음 복습 12/30" in field.value and "⚠️" not in field.value


async def test_status_warns_when_a_review_was_not_posted(db, words, monkeypatch) -> None:
    monkeypatch.setattr(module, "now_kst", lambda: NOON + timedelta(minutes=10))
    await add(db, 1, [words["안녕하세요/인사"]])
    text = (await open_status(make_cog(db)))["embed"].fields[0].value
    assert "12/28 복습 글이 올라가지 않았어요" in text
    await make_review(db, [words["안녕하세요/인사"]])  # 자리만 잡고 올리지 못한 경우
    assert "올라가지 않았어요" in (await open_status(make_cog(db)))["embed"].fields[0].value


async def test_status_can_cancel_a_lesson(db, words) -> None:
    keep = await add(db, 0, [words["안녕하세요/인사"]], "남길 수업")
    drop = await add(db, 0, [words["안녕하세요/인사"]], "지울 수업")
    view = (await open_status(make_cog(db)))["view"]
    assert view.confirm not in view.children
    view.select._values = [str(drop)]
    await view.select.callback(click())
    assert "지울 수업" in view.confirm.label
    assert len(await db.get_lessons(GUILD, limit=5)) == 2  # 고르기만 해서는 지우지 않습니다
    await view.confirm.callback(click())
    assert [int(r["id"]) for r in await db.get_lessons(GUILD, limit=5)] == [keep]


async def test_failed_select_does_not_cancel_the_other_lesson(db, words) -> None:
    """화면에는 'A 취소' 가 보이는데 B 가 지워지면 안 됩니다."""
    a, b = [await add(db, 0, [words["안녕하세요/인사"]], name) for name in ("에이", "비이")]
    view = (await open_status(make_cog(db)))["view"]
    view.select._values = [str(a)]
    await view.select.callback(click())
    late = click()
    late.response.edit_message.side_effect = http_error(discord.NotFound, 404, 10062)
    view.select._values = [str(b)]
    await view.select.callback(late)
    assert "에이" in view.confirm.label
    await view.confirm.callback(click())
    assert [int(r["id"]) for r in await db.get_lessons(GUILD, limit=5)] == [b]


async def test_status_can_reach_every_active_lesson(db, words) -> None:
    for n in range(8):
        await add(db, 0, [words["안녕하세요/인사"]], f"수업{n}")
    sent = await open_status(make_cog(db))
    assert len(sent["embed"].fields) == 5 and "3개 더" in sent["embed"].description
    assert len(sent["view"].select.options) == 8


async def test_status_waits_a_moment_before_calling_it_missing(db, words, monkeypatch) -> None:
    await add(db, 1, [words["안녕하세요/인사"]])
    monkeypatch.setattr(module, "now_kst", lambda: NOON.replace(second=5))
    text = (await open_status(make_cog(db)))["embed"].fields[0].value
    assert "⚠️" not in text and "다음 복습 12/28" in text


async def test_status_without_lessons_or_after_the_last_review(db, words) -> None:
    cog = make_cog(db)
    assert "아직 등록한 수업이 없어요" in await open_status(cog)
    await add(db, 30, [words["안녕하세요/인사"]])
    sent = await open_status(cog)
    assert "복습 끝" in sent["embed"].fields[0].value and "view" not in sent


def test_nothing_mentions_a_weekday() -> None:
    """수업 요일은 미정입니다. 카드에 요일이 들어가면 일정이 바뀔 때마다 틀린 안내가 됩니다."""
    lesson = {"title": "", "lesson_date": "2026-12-27"}
    text = module.build_review_card([lesson], 3, date(2026, 12, 28)).description
    assert "요일" not in text and "12/27 수업" in text
