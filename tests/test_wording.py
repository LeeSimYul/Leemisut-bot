"""화면 문구 - 쉬운 말 · 같은 표기 · 닫힌 메뉴 안내 · 답장 미리보기."""
from __future__ import annotations

from datetime import date
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from cogs import general, sentences
from cogs.sign_language import NotesPaginatorView, SearchCardView, SignLanguage
from quiz_helpers import ME, add_word, answer, ask, click, custom_ids, last, make_cog
from utils.media import Photo
from utils.paginator import PAGINATOR_TIMEOUT, SignPaginatorView
from utils.rewards import MAX_DAILY_QUIZ_REWARDS, reward_text

ROOT = Path(__file__).parent.parent


def shown_strings() -> list[tuple[str, str]]:
    """cogs 의 문자열 가운데 화면에 나올 만한 것. (주석 · docstring · 로그는 뺍니다)"""
    import ast

    found = []
    for path in sorted((ROOT / "cogs").glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        skip: set[int] = set()
        for node in ast.walk(tree):
            is_doc = isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)
            is_log = (
                isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name) and node.func.value.id == "log"
            )
            if is_doc or is_log:
                skip |= {id(child) for child in ast.walk(node)}
        found += [
            (path.name, node.value) for node in ast.walk(tree)
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in skip
        ]
    return found


@pytest.mark.parametrize("word", ["수형", "글로스", "비수지", "상한선", "마스터", "을(를)", "은(는)", " exp", " pt", "EXP"])
def test_screens_use_plain_korean(word: str) -> None:
    assert [(name, text) for name, text in shown_strings() if word in text and name != "admin.py"] == []


def test_footers_and_word_titles_do_not_use_the_asl_hand_sign() -> None:
    """🤟 는 미국 수어(ASL)의 '사랑해'입니다. 한국수어 단어 · 어순 옆에는 붙이지 않습니다."""
    assert [text for _, text in shown_strings() if text.rstrip().endswith("🤟")] == []
    assert "🤟" not in sentences.build_gloss_embed(SENTENCE).to_dict()["fields"][0]["name"]


SENTENCE = {"id": 1, "category": "VRChat", "korean_text": "반가워요", "ksl_gloss": "반갑다", "translation_tip": "",
            "difficulty": 1, "source": ""}


def test_rewards_are_written_the_same_way() -> None:
    assert reward_text(10, 15) == "포인트 +10 · 경험치 +15"
    assert reward_text(10, 15) in sentences.build_sentence_embed(SENTENCE, []).footer.text
    profile = general.build_profile_embed("수강생", None, None, 0, 0, date(2026, 12, 27))
    assert any(reward_text(10, 15) in (field.value or "") for field in profile.fields)


def test_help_says_how_to_talk_to_the_bot() -> None:
    assert "답장" in general.HELP_TEXT and len(general.HELP_TEXT) <= 1024


# ── 답장 미리보기 ──────────────────────────────────────────────
async def test_public_cards_carry_a_short_korean_line(db) -> None:
    """임베드만 있는 메시지는 답장 미리보기에 무엇인지 나오지 않습니다."""
    await db.backend.execute("DELETE FROM sign_words")
    await add_word(db, "고맙다", category="감정")
    cog = make_cog(db)
    daily, found = click(), click()
    await SignLanguage.daily_sign.callback(cog, daily)
    await SignLanguage.search_sign.callback(cog, found, "고맙다", "")
    for sent, label in ((last(daily.followup.send), "오늘의 수어"), (last(found.followup.send), "수어 검색")):
        assert label in sent["content"] and "고맙다 [감정]" in sent["content"] and "\n" not in sent["content"]
        assert "수강생" not in sent["content"] and sent["embed"].title == "고맙다 [감정]"


def test_photo_has_a_neutral_description() -> None:
    assert Photo(b"x", "sign.jpg").to_file().description == "수어 동작 그림"  # 퀴즈의 답이 드러나지 않게


# ── 오답노트가 비었을 때 ───────────────────────────────────────
@pytest.mark.parametrize("command", ["wrong_notes", "review_quiz"])
async def test_empty_notes_tell_beginners_and_finishers_apart(db, command: str) -> None:
    cog = make_cog(db)

    async def run() -> dict:
        interaction = click()
        await getattr(SignLanguage, command).callback(cog, interaction)
        return last(interaction.followup.send)

    first = await run()
    assert "아직 틀린 단어가 없어요" in first["embed"].description and "완벽" not in first["embed"].description
    assert custom_ids(first["view"]) == ["sign:quiz:0"]

    word_id = int((await db.get_random_words(1))[0]["word_id"])
    await db.record_quiz_wrong(ME, word_id)
    await db.record_quiz_reward(ME, word_id, date(2026, 12, 27), points=0, exp=0, max_daily_rewards=1)
    assert "모두 해결했어요" in (await run())["embed"].description


async def test_reward_limit_is_said_simply(db) -> None:
    cog = make_cog(db)
    for _ in range(MAX_DAILY_QUIZ_REWARDS):
        await answer(await ask(cog), True)
    text = last((await answer(await ask(cog), True)).edit_original_response)["embed"].description
    limit = MAX_DAILY_QUIZ_REWARDS
    assert f"오늘 퀴즈 보상은 다 받았어요. ({limit}/{limit}회)" in text


# ── 시간이 지나 닫힌 화면 ──────────────────────────────────────
async def test_closed_screens_say_why(db) -> None:
    assert PAGINATOR_TIMEOUT >= 300
    cog = make_cog(db)
    word_id = await add_word(db, "고맙다")
    word = await db.get_word_by_id(word_id)

    pages = SignPaginatorView(click().user, 3, AsyncMock(return_value=discord.Embed(title="목록")))
    await pages.start(click())
    await pages.on_timeout()
    assert "시간이 지나" in pages.page_indicator.label and pages.next_button.disabled

    card = SearchCardView(cog, word, [word], "다른 단어")
    card.message = MagicMock(edit=AsyncMock())
    await card.on_timeout()
    assert "시간이 지나" in card.pick_select.placeholder and card.pick_select.disabled
    lasting = [item for item in card.children if item is not card.pick_select]
    assert lasting and not any(item.disabled for item in lasting)  # 링크 · 단어장 버튼은 계속 눌립니다

    notes = NotesPaginatorView(click().user, [], AsyncMock(), cog.photos)
    notes.message = MagicMock(edit=AsyncMock())
    await notes.on_timeout()
    assert "시간이 지나" in notes.detail_select.placeholder


async def test_my_words_menu_closes_through_the_latest_click(db) -> None:
    word_id = await add_word(db, "학교")
    match = MagicMock(word_id=word_id, label="학교")
    cog = MagicMock(show_my_word=AsyncMock())
    view = sentences.SubmissionView(cog, [match], {word_id: await db.get_word_by_id(word_id)})
    view.message = MagicMock(edit=AsyncMock())
    view.select._values = [str(word_id)]
    pressed = click()
    await view._on_select(pressed)
    await view.on_timeout()
    view.message.edit.assert_not_awaited()  # 처음 토큰은 15분이면 만료됩니다
    assert pressed.edit_original_response.await_args.kwargs["view"] is view
    assert view.select.disabled and "시간이 지나" in view.select.placeholder


def test_private_commands_say_so() -> None:
    private = [SignLanguage.sign_quiz, SignLanguage.review_quiz, SignLanguage.wrong_notes,
               SignLanguage.bookmark_save, SignLanguage.bookmark_list]
    for command in private:
        assert "나만 보여요" in command.description, command.name
        assert len(command.description) <= 100
