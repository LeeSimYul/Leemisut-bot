"""우리 교실 표현 화면 - 싣기 · 모아 보기 · 내 표현 관리 · 관리자 내리기."""
from __future__ import annotations

from datetime import date
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from cogs import sentences as sentences_module
from cogs.expressions import MANAGE_LIMIT, PER_PAGE, Expressions, ManageView, TakeDownView
from cogs.sentences import Sentences
from quiz_helpers import ME, OTHER, click, labels, last
from utils.expressions import SHARED_MESSAGE, ShareButton, expression_line

TODAY = date(2026, 12, 27)
CLASS, ELSEWHERE = 11, 22
MEAL, THANKS, PROVERB = 90, 36, 1  # 일상회화 · 일상회화 · 속담


@pytest.fixture
async def bot(db) -> MagicMock:
    cogs: dict = {}
    bot = MagicMock(get_cog=cogs.get)
    cogs["문장"] = Sentences(bot, db)
    await cogs["문장"].sync_seed()
    cogs["우리표현"] = Expressions(bot, db)
    return bot


async def share(db, text: str, *, user: int = ME, sentence: int = MEAL, guild: int | None = CLASS) -> int:
    *_, item = await db.record_sentence_submission(user, sentence, text, TODAY, points=0, exp=0)
    if guild is not None:
        assert await db.share_submission(user, item, guild)
    return item


async def shared(db, sentence: int = MEAL, guild: int = CLASS) -> list[str]:
    return [row["submission_text"] for row in await db.get_shared_texts(guild, sentence)]


def tap(user_id: int = ME, *, manager: bool = False, **extra) -> MagicMock:
    # 채널 권한(permissions)은 일부러 반대로 둡니다. 모음은 서버 전체의 것이라 서버 권한만 봐야 합니다
    interaction = click(user_id, permissions=discord.Permissions(manage_messages=not manager), **extra)
    interaction.user.guild_permissions = (
        discord.Permissions(manage_messages=True) if manager else discord.Permissions(manage_channels=True)
    )
    interaction.response.send_modal = AsyncMock()
    return interaction


def button(view: discord.ui.View, text: str) -> discord.ui.Button:
    return next(b for b in view.children if text in (getattr(b, "label", None) or ""))


def menu(view: discord.ui.View) -> discord.ui.Select:
    return next(c for c in view.children if isinstance(c, discord.ui.Select))


async def choose(view: discord.ui.View, value: str, interaction: MagicMock) -> MagicMock:
    select = menu(view)
    assert value in [o.value for o in select.options]
    select._values = [value]  # 디스코드가 채워 주는 값
    select._refresh_state(interaction, {"values": [value]})
    await select.callback(interaction)
    return interaction


async def open_list(bot, user_id: int = ME, *, manager: bool = False, guild: int = CLASS):
    interaction = tap(user_id, manager=manager, guild_id=guild)
    await Expressions.expressions_command.callback(bot.get_cog("우리표현"), interaction)
    interaction.response.defer.assert_awaited_once_with(ephemeral=True)
    sent = last(interaction.followup.send)
    assert sent["ephemeral"] is True
    return sent["view"], sent["embed"]


async def submit(bot, text: str, *, post: bool = True, **extra) -> tuple[MagicMock, dict]:
    cog = bot.get_cog("문장")
    cog.post_submission = AsyncMock(return_value=MagicMock(jump_url="https://discord.com/x"))
    interaction = tap(**extra)
    interaction.user.display_avatar = MagicMock(url="https://example.com/a.png")
    await cog.handle_submission(interaction, await cog.get_sentence(MEAL), text, None, post=post)
    return interaction, last(interaction.followup.send)


# ── 싣기 ───────────────────────────────────────────────────────
async def test_submission_is_shared_only_after_pressing_the_button(db, bot) -> None:
    _, sent = await submit(bot, "나 배고프다")
    assert await shared(db) == []
    share_button = button(sent["view"], "우리 교실 표현에 싣기")
    assert "이름 없이" in sent["content"]  # 누르기 전에 누구에게 어떻게 보이는지 알립니다
    assert "토론 스레드에는 이름이" in sent["content"]  # 스레드의 글과 견주면 누구 글인지 알 수 있습니다

    pressed = tap()
    await share_button.callback(pressed)
    assert await shared(db) == ["나 배고프다"]
    assert share_button.disabled and "실었어요" in share_button.label
    assert last(pressed.edit_original_response)["view"] is sent["view"]
    assert sent["view"].last_interaction is pressed  # 닫을 때 새 토큰을 써야 늦게 눌러도 잠깁니다
    told = last(pressed.followup.send)
    assert told["ephemeral"] is True and "/우리표현" in told["content"]

    await share_button.callback(tap())  # 두 번 눌러도 그대로입니다
    assert await shared(db) == ["나 배고프다"]


async def test_share_button_is_there_even_without_dictionary_words_but_not_in_dm(db, bot) -> None:
    _, sent = await submit(bot, "ㅁㄴㅇㄹ")
    assert labels(sent["view"]) == ["우리 교실 표현에 싣기"]
    bot.get_cog("문장")._last_submit.clear()
    _, sent = await submit(bot, "ㅁㄴㅇㄹ", guild_id=None)
    assert sent["view"] is discord.utils.MISSING and "우리 교실 표현" not in sent["content"]


async def test_sharing_a_deleted_submission_says_so(db, bot) -> None:
    _, sent = await submit(bot, "나 배고프다")
    await db.delete_user_data(ME)
    pressed = tap()
    await button(sent["view"], "싣기").callback(pressed)
    assert "찾지 못했어요" in last(pressed.followup.send)["content"]
    assert await shared(db) == []


# ── 참고 예시 화면 ─────────────────────────────────────────────
async def test_reference_screen_shows_up_to_three_member_expressions(db, bot) -> None:
    for n in range(4):
        await share(db, f"표현{n}", user=OTHER)
    await share(db, "다른 서버", guild=ELSEWHERE)
    interaction = tap()
    await bot.get_cog("문장").show_gloss(interaction, MEAL)
    interaction.response.defer.assert_awaited_once_with(ephemeral=True, thinking=True)
    sent = last(interaction.followup.send)
    field = next(f for f in sent["embed"].fields if "우리 교실 표현" in f.name)
    assert [n for n in range(4) if f"표현{n}" in field.value] == [1, 2, 3]
    assert "다른 서버" not in str(sent["embed"].to_dict()) and sent["ephemeral"] is True

    empty = tap()
    await bot.get_cog("문장").show_gloss(empty, THANKS)
    assert not [f for f in last(empty.followup.send)["embed"].fields if "우리 교실" in f.name]


async def test_reference_screen_survives_a_database_error(db, bot, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(db, "get_shared_texts", AsyncMock(side_effect=RuntimeError))
    interaction = tap()
    await bot.get_cog("문장").show_gloss(interaction, MEAL)
    assert "참고용 예시" in last(interaction.followup.send)["embed"].title
    _, sent = await submit(bot, "나 배고프다")
    assert button(sent["view"], "싣기")


async def test_my_own_line_is_not_repeated_next_to_my_submission(db, bot) -> None:
    await share(db, "나 배고프다", user=OTHER)
    await share(db, "밥 같이 어때", user=OTHER)
    _, sent = await submit(bot, "나 배고프다")
    field = next(f for f in sent["embed"].fields if "우리 교실 표현" in f.name)
    assert "밥 같이 어때" in field.value and "나 배고프다" not in field.value


def test_member_text_cannot_add_links_or_formatting() -> None:
    line = expression_line("[눌러](https://example.com) `x` **굵게**\n@everyone")
    assert line == "· `[눌러](https://example.com) 'x' **굵게** / @everyone`"  # 코드 칸 안에서는 글자 그대로


# ── /우리표현 ──────────────────────────────────────────────────
async def test_empty_collection_explains_how_to_start(db, bot) -> None:
    view, embed = await open_list(bot)
    assert "/문장수어" in embed.description and labels(view) == ["내 표현 관리"]


async def test_collection_has_no_names_and_stays_in_its_server(db, bot) -> None:
    await share(db, "나 배고프다")
    await share(db, "밥 같이 어때", user=OTHER)
    await share(db, "비공개", guild=None)
    await share(db, "먼 곳", guild=ELSEWHERE)
    view, embed = await open_list(bot)
    text = str(embed.to_dict())
    assert "배고파요. 같이 밥 먹을래요?" in text and "나 배고프다" in text and "밥 같이 어때" in text
    assert "비공개" not in text and "먼 곳" not in text
    assert str(ME) not in text and str(OTHER) not in text and "수강생" not in text
    assert "여러 표현 중 하나" in embed.footer.text
    assert labels(view) == ["나도 해 보기", "내 표현 관리"]


async def test_pages_and_category_menu(db, bot) -> None:
    await share(db, "속담 표현", sentence=PROVERB)
    for n in range(PER_PAGE + 2):  # 표현이 많은 문장은 여러 쪽으로 나뉘어 하나도 빠지지 않습니다
        await share(db, f"식사{n:02}")
    view, embed = await open_list(bot)
    assert "1 / 3" in view.page_indicator.label and embed.description.count("식사") == PER_PAGE
    turned = tap()
    await view._move(turned, +1)
    assert last(turned.edit_original_response)["embed"].description.count("식사") == 2

    picked = await choose(view, "속담", tap())
    shown = last(picked.edit_original_response)
    assert "속담 표현" in shown["embed"].description and "1 / 1" in view.page_indicator.label
    assert view.next_button.disabled and view.prev_button.disabled
    back = await choose(view, "전체", tap())
    assert "식사" in last(back.edit_original_response)["embed"].description and not view.next_button.disabled


async def test_trying_it_yourself_is_private_until_shared(db, bot) -> None:
    await share(db, "밥 같이 어때", user=OTHER)
    view, _ = await open_list(bot)
    pressed = tap(message=MagicMock())
    await button(view, "나도 해 보기").callback(pressed)
    modal = pressed.response.send_modal.await_args.args[0]
    assert modal.sentence["id"] == MEAL and modal.post is False

    cog = bot.get_cog("문장")
    interaction, sent = await submit(bot, "나 배고프다", post=False)
    cog.post_submission.assert_not_awaited()
    assert "⚠️" not in sent["content"] and "싣기 전에는 나만 볼 수 있어요" in sent["content"]
    assert "토론 스레드" not in sent["content"]
    assert "참여 완료" in sent["content"]  # 보상은 똑같이 받습니다
    await button(sent["view"], "싣기").callback(tap())
    assert await shared(db) == ["나 배고프다", "밥 같이 어때"]


async def test_modal_passes_on_that_it_is_private(db, bot) -> None:
    cog = bot.get_cog("문장")
    cog.handle_submission = AsyncMock()
    modal = sentences_module.SubmissionModal(cog, await cog.get_sentence(MEAL), None, post=False)
    await modal.on_submit(tap())
    assert cog.handle_submission.await_args.kwargs == {"post": False}


# ── 내 표현 관리 ───────────────────────────────────────────────
async def open_manage(view) -> tuple[ManageView, dict]:
    pressed = tap()
    await button(view, "내 표현 관리").callback(pressed)
    sent = last(pressed.followup.send)
    assert sent["ephemeral"] is True
    return sent.get("view"), sent


async def test_manage_shares_and_withdraws_my_own_submissions_only(db, bot) -> None:
    mine = await share(db, "나 배고프다", guild=None)
    theirs = await share(db, "밥 같이 어때", user=OTHER)
    view, _ = await open_list(bot)
    before = list(view.children)
    manage, _ = await open_manage(view)
    assert [o.value for o in menu(manage).options] == [str(mine)] and str(theirs) not in str(menu(manage).options)

    picked = await choose(manage, str(mine), tap())
    assert "나 배고프다" in last(picked.response.edit_message)["embed"].description
    done = tap()
    await button(manage, "싣기").callback(done)
    assert await shared(db) == ["밥 같이 어때", "나 배고프다"]  # 새로 적은 글부터
    behind = last(view._last_interaction.edit_original_response)["embed"].description
    assert "나 배고프다" in behind  # 뒤에 열려 있는 목록도 바로 바뀝니다
    assert view.children == before  # 버튼을 새로 만들면 바뀌는 순간에 누른 버튼이 무시됩니다

    await choose(manage, str(mine), tap())
    await button(manage, "내리기").callback(tap())
    assert await shared(db) == ["밥 같이 어때"]
    assert "나 배고프다" not in last(view._last_interaction.edit_original_response)["embed"].description


async def test_manage_reaches_every_submission(db, bot) -> None:
    items = [await share(db, f"글{n:02}") for n in range(MANAGE_LIMIT + 2)]
    view, _ = await open_list(bot)
    manage, _ = await open_manage(view)
    assert MANAGE_LIMIT == 25 and len(menu(manage).options) == 25  # 디스코드 메뉴 하나의 최대 항목 수
    assert button(manage, "이전").disabled and not button(manage, "다음").disabled
    turned = tap()
    await button(manage, "다음").callback(turned)
    assert [o.value for o in menu(manage).options] == [str(items[1]), str(items[0])]
    assert manage.last_interaction is turned and button(manage, "다음").disabled
    await choose(manage, str(items[0]), tap())
    await button(manage, "내리기").callback(tap())
    assert "글00" not in await shared(db)
    assert str(items[0]) in str(menu(manage).options)  # 내린 글은 싣지 않은 글로 남습니다


async def test_manage_goes_back_when_the_last_page_disappears(db, bot) -> None:
    items = [await share(db, f"글{n:02}") for n in range(MANAGE_LIMIT + 1)]
    view, _ = await open_list(bot)
    manage, _ = await open_manage(view)
    await button(manage, "다음").callback(tap())
    assert len(manage.rows) == 1
    await db.backend.execute("DELETE FROM sentence_submissions WHERE id = ?", (items[-1],))
    await manage.load()
    assert manage.page == 0 and len(manage.rows) == MANAGE_LIMIT


async def test_messages_stay_true_when_nothing_was_withdrawn(db, bot) -> None:
    mine = await share(db, "나 배고프다")
    view, _ = await open_list(bot)
    manage, _ = await open_manage(view)
    await choose(manage, str(mine), tap())
    await db.delete_user_data(ME)  # 다른 화면에서 내 기록을 모두 지운 뒤
    pressed = tap()
    await button(manage, "내리기").callback(pressed)
    told = last(pressed.followup.send)["content"]
    assert "이미 내려가" in told and "남아 있어요" not in told


async def test_success_is_not_reported_as_an_error_when_the_refresh_fails(db, bot, monkeypatch) -> None:
    mine = await share(db, "나 배고프다", guild=None)
    view, _ = await open_list(bot)
    manage, _ = await open_manage(view)
    await choose(manage, str(mine), tap())
    monkeypatch.setattr(db, "get_my_submissions", AsyncMock(side_effect=RuntimeError))
    pressed = tap()
    await button(manage, "싣기").callback(pressed)
    assert [c.args[0] for c in pressed.followup.send.await_args_list] == [SHARED_MESSAGE]
    pressed.response.send_message.assert_not_awaited()  # 오류 안내
    assert await shared(db) == ["나 배고프다"]


async def test_list_stays_on_the_same_sentence_after_a_change(db, bot) -> None:
    await share(db, "밥 같이 어때", user=OTHER)
    await share(db, "속담 표현", user=OTHER, sentence=PROVERB)
    mine = await share(db, "나 배고프다")  # 이 글을 내리면 문장 순서가 바뀝니다
    view, embed = await open_list(bot)
    assert "나 배고프다" in embed.description
    manage, _ = await open_manage(view)
    await choose(manage, str(mine), tap())
    await button(manage, "내리기").callback(tap())
    shown = last(view._last_interaction.edit_original_response)["embed"].description
    assert "밥 같이 어때" in shown and "2 / 2" in view.page_indicator.label

    for item in await db.get_my_submissions(OTHER):
        await db.unshare_submission(OTHER, item["id"])
    await view.reload()  # 보던 쪽이 통째로 없어져도 멈추지 않습니다
    assert view.page == 0 and "아직" in last(view._last_interaction.edit_original_response)["embed"].description


async def test_longest_texts_fit_discord_limits(db, bot) -> None:
    longest = "\n".join(["`가나다" * 12] * 6)[:300]
    for n in range(PER_PAGE):
        await share(db, f"{n}{longest}"[:300])
    view, embed = await open_list(bot, manager=True)
    assert len(embed.description) <= 4096
    manage, sent = await open_manage(view)
    pressed = tap(manager=True)
    await button(view, "표현 내리기").callback(pressed)
    for select in (menu(manage), menu(last(pressed.followup.send)["view"])):
        assert all(len(o.label) <= 100 and len(o.description or "") <= 100 for o in select.options)
    gloss = tap()
    await bot.get_cog("문장").show_gloss(gloss, MEAL)
    assert all(len(f.value) <= 1024 for f in last(gloss.followup.send)["embed"].fields)


async def test_manage_without_submissions(db, bot) -> None:
    view, _ = await open_list(bot)
    manage, sent = await open_manage(view)
    assert manage is None and "/문장수어" in sent["embed"].description


async def test_withdrawing_the_last_one_leaves_an_empty_list(db, bot) -> None:
    mine = await share(db, "나 배고프다")
    view, _ = await open_list(bot)
    manage, _ = await open_manage(view)
    await choose(manage, str(mine), tap())
    await button(manage, "내리기").callback(tap())
    shown = last(view._last_interaction.edit_original_response)
    assert "아직" in shown["embed"].description and labels(view) == ["내 표현 관리"]


# ── 관리자 내리기 ──────────────────────────────────────────────
async def test_only_managers_can_take_an_expression_down(db, bot, caplog: pytest.LogCaptureFixture) -> None:
    item = await share(db, "나쁜 말")
    await share(db, "좋은 말", user=OTHER)
    view, _ = await open_list(bot)
    assert "표현 내리기 (관리자)" not in labels(view)

    view, _ = await open_list(bot, OTHER, manager=True)
    refused = tap(OTHER, manager=False)  # 목록을 연 뒤 권한이 없어졌다면
    await button(view, "표현 내리기").callback(refused)
    assert "메시지 관리" in last(refused.followup.send)["content"] and last(refused.followup.send)["ephemeral"] is True
    pressed = tap(OTHER, manager=True)
    await button(view, "표현 내리기").callback(pressed)
    chooser = last(pressed.followup.send)["view"]
    assert isinstance(chooser, TakeDownView) and last(pressed.followup.send)["ephemeral"] is True
    denied = await choose(chooser, str(item), tap(OTHER, manager=False))  # 그사이 권한이 없어졌다면
    assert "메시지 관리" in last(denied.followup.send)["content"] and last(denied.followup.send)["ephemeral"] is True
    assert len(await shared(db)) == 2

    with caplog.at_level("INFO"):
        done = await choose(chooser, str(item), tap(OTHER, manager=True))
    assert await shared(db) == ["좋은 말"]
    assert last(done.edit_original_response)["view"] is None
    assert "나쁜 말" not in last(view._last_interaction.edit_original_response)["embed"].description
    assert f"제출 #{item}" in caplog.text and "나쁜 말" not in caplog.text


async def test_take_down_menu_is_never_empty(db, bot) -> None:
    await share(db, "나쁜 말")
    view, _ = await open_list(bot, manager=True)
    view.texts = []  # 쪽을 읽다가 실패한 뒤
    pressed = tap(manager=True)
    await button(view, "표현 내리기").callback(pressed)
    sent = last(pressed.followup.send)
    assert "view" not in sent and sent["ephemeral"] is True


def test_collection_command_is_for_servers_only() -> None:
    assert Expressions.expressions_command.guild_only


async def test_closed_screens_lock_their_controls(db, bot) -> None:
    await share(db, "나 배고프다")
    view, _ = await open_list(bot)
    manage, _ = await open_manage(view)
    await manage.on_timeout()
    assert menu(manage).disabled
    _, sent = await submit(bot, "나 배고프다")
    await sent["view"].on_timeout()
    assert all(b.disabled for b in sent["view"].children if isinstance(b, ShareButton))
    await view.on_timeout()
    view.stop()
    edits = view._last_interaction.edit_original_response.await_count
    await view.reload()  # 닫힌 목록을 다시 살려 놓지 않습니다
    assert view._last_interaction.edit_original_response.await_count == edits
