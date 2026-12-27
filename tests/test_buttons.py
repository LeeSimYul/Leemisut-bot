"""카드 · 채점 화면의 공용 버튼 - 단어장 담기 · 다음 문제 · 오답 복습 · 내가 고른 수어 보기."""
from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest
from discord.ui.view import ViewStore

from cogs import sign_language as module
from cogs.sign_language import (
    NotesPaginatorView,
    ReviewQuizView,
    SearchCardView,
    SignLanguage,
    SignQuizView,
    word_card_view,
)
from quiz_helpers import ME, add_word, answer, ask, click, custom_ids, labels, last, make_cog, press
from utils.buttons import SignButton, lasting_view, save_button


async def first_word(db) -> dict:
    return (await db.search_words("", limit=1))[0]


async def saved(db, user_id: int = ME) -> list[int]:
    return [int(row["word_id"]) for row in await db.get_user_bookmarks(user_id)]


# ── 단어장 ─────────────────────────────────────────────────────
async def test_save_button_only_adds_and_drop_button_removes(db) -> None:
    word = await first_word(db)
    word_id, cog = int(word["word_id"]), make_cog(db)
    save = f"sign:save:{word_id}"
    assert custom_ids(word_card_view(word)) == [save]

    first = await press(cog, save)
    first.response.defer.assert_awaited_once_with(ephemeral=True, thinking=True)
    sent = last(first.followup.send)
    assert "담았어요" in sent["content"] and word["word_name"] in sent["content"] and sent["ephemeral"] is True
    again = last((await press(cog, save)).followup.send)
    assert "이미" in again["content"] and await saved(db) == [word_id]  # 두 번 눌러도 빠지지 않습니다

    (drop,) = custom_ids(again["view"])
    dropped = last((await press(cog, drop)).edit_original_response)
    assert "뺐어요" in dropped["content"] and custom_ids(dropped["view"]) == [save]
    assert await saved(db) == []
    assert "이미" in last((await press(cog, drop)).edit_original_response)["content"]


async def test_buttons_of_a_deleted_word_explain_themselves(db) -> None:
    cog = make_cog(db)
    for action in ("save", "drop", "show"):
        sent = last((await press(cog, f"sign:{action}:999999")).followup.send)
        assert "사전에 없어요" in sent["content"] and sent["ephemeral"] is True


async def test_unknown_or_broken_button_never_raises(db) -> None:
    cog = make_cog(db)
    await press(cog, "sign:later:1")  # 새 버전의 버튼을 옛 버전이 받아도 조용히 넘어갑니다
    cog.db = MagicMock(get_word_by_id=AsyncMock(side_effect=OSError("DB 끊김")))
    failed = click()
    failed.response.is_done = lambda: True
    await press(cog, "sign:save:1", failed)
    assert "다시 시도" in last(failed.followup.send)["content"]


async def test_word_book_knows_other_names(db) -> None:
    word_id = await add_word(db, "고맙다", aliases="감사\n감사하다")
    await add_word(db, "감사패")
    cog = make_cog(db)
    interaction = click()
    await SignLanguage.bookmark_save.callback(cog, interaction, "감사")
    sent = last(interaction.followup.send)
    assert "고맙다" in sent["content"] and "담았어요" in sent["content"]
    assert await saved(db) == [word_id]

    choices = await SignLanguage.bookmark_word_autocomplete(cog, click(), "감사")
    assert [c.value for c in choices][0] == f"#{word_id}" and "고맙다 (= 감사)" in choices[0].name
    assert any("감사패" in c.name for c in choices)


# ── 채점 화면 ──────────────────────────────────────────────────


@pytest.mark.parametrize("command", ["sign_quiz", "review_quiz"])
async def test_open_question_has_no_button_that_gives_the_answer_away(db, command: str) -> None:
    await db.record_quiz_wrong(ME, int((await first_word(db))["word_id"]))
    view = await ask(make_cog(db), command)
    assert custom_ids(view) == []


async def test_wrong_answer_offers_compare_save_next_and_review(db) -> None:
    await db.backend.execute("UPDATE sign_words SET video_url = 'https://example.com/' || word_id || '.mp4'")
    cog = make_cog(db)
    view = await ask(cog)
    right = int(view.answer["word_id"])
    result = last((await answer(view, False)).edit_original_response)
    picked = next(b.word_id for b in view.children if getattr(b, "style", None) == discord.ButtonStyle.danger)
    assert custom_ids(result["view"]) == [f"sign:save:{right}", f"sign:show:{picked}", "sign:quiz:0", "sign:review:0"]
    assert any("오답 복습 (1개)" in label for label in labels(result["view"]))

    shown = last((await press(cog, f"sign:show:{picked}")).followup.send)
    name = view.choices[picked]["word_name"]
    assert name in shown["embed"].title and "손 모양" in shown["embed"].footer.text and shown["ephemeral"] is True


async def test_compare_is_hidden_when_the_picked_word_has_nothing_to_show(db) -> None:
    await db.backend.execute("DELETE FROM sign_words")
    await add_word(db, "책상")
    await add_word(db, "의자", video_url="")
    cog = make_cog(db)
    result = last((await answer(await ask(cog), False)).edit_original_response)
    assert not any(i.startswith("sign:show") for i in custom_ids(result["view"]))


async def test_timeout_screen_still_leads_on(db) -> None:
    view = await ask(make_cog(db))
    await view.on_timeout()
    shown = view.message.edit.await_args.kwargs["view"]
    assert custom_ids(shown) == [f"sign:save:{view.answer['word_id']}", "sign:quiz:0"]


async def test_next_question_replaces_the_result_and_its_photo(db) -> None:
    cog = make_cog(db)
    interaction = await press(cog, "sign:quiz:0")
    interaction.response.defer.assert_awaited_once_with()
    interaction.followup.send.assert_not_awaited()  # 메시지가 쌓이지 않습니다
    shown = last(interaction.edit_original_response)
    assert isinstance(shown["view"], SignQuizView) and shown["attachments"] == []
    assert shown["view"].message is interaction.edit_original_response.return_value  # 시간이 지나면 이 메시지를 고칩니다

    photo = MagicMock()
    cog.photos.attach = AsyncMock(return_value=photo)
    shown = last((await press(cog, "sign:quiz:0")).edit_original_response)
    assert shown["attachments"] == [photo.to_file.return_value]


async def test_double_press_opens_one_question(db) -> None:
    cog = make_cog(db)
    ready = asyncio.Event()
    make = cog._make_quiz

    async def slow(interaction):
        await ready.wait()
        return await make(interaction)

    cog._make_quiz = slow
    first, second = click(), click()
    running = asyncio.create_task(press(cog, "sign:quiz:0", first))
    await asyncio.sleep(0)
    await asyncio.wait_for(press(cog, "sign:quiz:0", second), 5)  # 막지 못하면 여기서 기다리다 실패합니다
    ready.set()
    await running
    first.edit_original_response.assert_awaited_once()
    second.edit_original_response.assert_not_awaited()
    second.response.defer.assert_awaited_once_with()
    await press(cog, "sign:quiz:0", second)  # 끝난 뒤에는 다시 눌립니다
    second.edit_original_response.assert_awaited_once()


async def test_review_continues_until_the_notes_are_empty(db) -> None:
    ids = [int(row["word_id"]) for row in await db.search_words("", limit=2)]
    for word_id in ids:
        await db.record_quiz_wrong(ME, word_id)
    cog = make_cog(db)
    first = await ask(cog, "review_quiz")
    result = last((await answer(first, True)).edit_original_response)
    assert custom_ids(result["view"])[1:] == ["sign:review:0", "sign:quiz:0"]
    assert any("남은 오답 1개" in label for label in labels(result["view"]))

    second = last((await press(cog, "sign:review:0")).edit_original_response)["view"]
    assert isinstance(second, ReviewQuizView) and second.answer["word_id"] != first.answer["word_id"]
    result = last((await answer(second, True)).edit_original_response)
    assert custom_ids(result["view"])[1:] == ["sign:quiz:0"]
    assert "모두 비웠어요" in result["embed"].description

    empty = await press(cog, "sign:review:0")  # 다른 창에 남아 있던 버튼
    empty.edit_original_response.assert_not_awaited()
    assert last(empty.followup.send)["ephemeral"] is True


async def test_notes_list_starts_a_review_in_a_new_message(db) -> None:
    await db.record_quiz_wrong(ME, int((await first_word(db))["word_id"]))
    cog = make_cog(db)
    interaction = click()
    await SignLanguage.wrong_notes.callback(cog, interaction)
    view = last(interaction.followup.send)["view"]
    assert isinstance(view, NotesPaginatorView) and custom_ids(view) == ["sign:start:0"]

    pressed = await press(cog, "sign:start:0")
    pressed.response.defer.assert_awaited_once_with(ephemeral=True, thinking=True)
    assert isinstance(last(pressed.followup.send)["view"], ReviewQuizView)

    await view.on_timeout()  # 메뉴는 잠겨도 [복습 시작] 은 계속 눌립니다
    state = {getattr(i, "custom_id", ""): i.disabled for i in view.children}
    assert state.pop("sign:start:0") is False and all(state.values())


async def test_late_double_click_leaves_the_open_question_alone(db) -> None:
    """늦게 온 연타가 풀고 있는 문제를 바꾸면, 바뀐 문제의 10분이 끝날 때 새 문제를 정답 화면으로 덮어씁니다."""
    cog = make_cog(db)
    shared = MagicMock(id=77, edit=AsyncMock())

    async def replace() -> MagicMock:
        interaction = click(message=shared)
        interaction.edit_original_response = AsyncMock(return_value=shared)
        return await press(cog, "sign:quiz:0", interaction)

    view = last((await replace()).edit_original_response)["view"]
    again = await replace()
    again.response.defer.assert_awaited_once_with()
    again.edit_original_response.assert_not_awaited()
    assert not view.is_finished()
    await answer(view, True)  # 답한 뒤에는 다음 문제로 넘어갑니다
    (await replace()).edit_original_response.assert_awaited_once()


async def test_shared_button_does_not_extend_the_screen_it_sits_on(db) -> None:
    """누를 때마다 화면이 닫히는 시각이 밀리면, 닫을 때 쓰는 토큰(15분)이 먼저 만료됩니다."""
    word = await first_word(db)
    card = SearchCardView(make_cog(db), word, [word], "다른 단어")
    item = next(item for item in card.children if (getattr(item, "custom_id", None) or "").startswith("sign:"))
    assert await item.interaction_check(click()) is False


async def test_shared_buttons_are_registered_with_the_bot(db) -> None:
    bot = MagicMock()
    cog = SignLanguage(bot, db)
    cog.prefetch_daily_photos = MagicMock()
    await cog.cog_load()
    bot.add_dynamic_items.assert_called_once_with(SignButton)
    await cog.cog_unload()
    bot.remove_dynamic_items.assert_called_once_with(SignButton)


@pytest.mark.parametrize("command", ["sign_quiz", "review_quiz", "wrong_notes", "bookmark_list"])
async def test_learning_screens_are_private(db, command: str) -> None:
    word_id = int((await first_word(db))["word_id"])
    await db.record_quiz_wrong(ME, word_id)
    await db.add_bookmark(ME, word_id)
    interaction = click()
    await getattr(SignLanguage, command).callback(make_cog(db), interaction)
    interaction.response.defer.assert_awaited_once_with(ephemeral=True)
    assert last(interaction.followup.send)["ephemeral"] is True


async def test_sent_cards_do_not_pile_up_in_memory() -> None:
    """시간 제한이 없는 뷰는 멈춰 둬야 합니다. 아니면 카드를 보낼 때마다 봇 메모리에 계속 남습니다."""
    assert lasting_view([save_button(1)]).is_finished()


# ── 버튼 등록이 지워지지 않아야 합니다 ──────────────────────────
async def test_closing_any_screen_keeps_every_other_button_alive(db) -> None:
    """discord.py 2.7: 뷰 안에 DynamicItem 이 있으면, 그 뷰가 멈출 때 버튼 종류의 등록이 봇 전체에서 지워집니다."""
    cog = make_cog(db)
    word = await first_word(db)
    others = await db.search_words("", limit=3)
    card = SearchCardView(cog, word, others, "다른 단어")
    notes = NotesPaginatorView(click().user, [], AsyncMock(), cog.photos)
    question = await ask(cog)
    await answer(question, False)
    store = ViewStore(MagicMock())
    store.add_dynamic_items(SignButton)
    for number, view in enumerate((card, notes, question, word_card_view(word))):
        assert not any(isinstance(item, discord.ui.DynamicItem) for item in view.children)
        store.add_view(view, number)
        view.stop()
    assert list(store._dynamic_items.values()) == [SignButton]


def test_module_constants_fit_the_token() -> None:
    assert module.QUIZ_TIMEOUT < 15 * 60
