"""/수어퀴즈 · /복습퀴즈 화면 - 보기 고르기 · 시간 초과 · 오답노트 해결."""
from __future__ import annotations

import random
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from cogs.sign_language import SignLanguage, SignQuizView
from utils.quiz import build_choices, same_sign

ME, OTHER = 101, 202


def word(word_id: int, name: str, **extra) -> dict:
    return {
        "word_id": word_id, "word_name": name, "category": "기타", "meaning": f"{name} 설명",
        "video_url": f"https://example.com/{word_id}.mp4", "image_url": "", "image_urls": "",
        "detail_url": "", "aliases": "", **extra,
    }


# ── 같은 수어는 보기에 함께 나오지 않습니다 ─────────────────────
SAME_VIDEO = word(2, "탁자", video_url="https://example.com/1.mp4")
SAME_IMAGE = word(3, "밥상", image_url="https://example.com/desk.jpg")
ONE_SHARED_FRAME = word(4, "교탁", image_urls="https://example.com/a.jpg\nhttps://example.com/desk.jpg")
OTHER_NAME = word(5, "데스크", aliases="책상")
DESK = word(1, "책상", image_url="https://example.com/desk.jpg", aliases="공부상\n책상")


@pytest.mark.parametrize("twin", [SAME_VIDEO, SAME_IMAGE, ONE_SHARED_FRAME, OTHER_NAME, word(6, "공부상")])
def test_same_sign_under_another_name(twin: dict) -> None:
    assert same_sign(DESK, twin) and same_sign(twin, DESK)


def test_words_without_media_are_not_the_same_sign() -> None:
    assert not same_sign(word(1, "하나", video_url=""), word(2, "둘", video_url=""))
    assert not same_sign(DESK, word(9, "의자"))


def test_choices_leave_out_the_same_sign_and_fill_up_with_others() -> None:
    fillers = [SAME_IMAGE, OTHER_NAME, word(7, "의자"), word(8, "창문"), word(9, "문")]
    for seed in range(20):
        choices = build_choices(DESK, [DESK, SAME_VIDEO], fillers, random.Random(seed))
        assert sorted(c["word_name"] for c in choices) == ["문", "의자", "창문", "책상"]


# ── 화면 도우미 ────────────────────────────────────────────────
def click(user_id: int = ME, **extra) -> MagicMock:
    interaction = MagicMock(guild_id=11, message=None)
    interaction.user = SimpleNamespace(id=user_id, display_name="수강생", mention=f"<@{user_id}>")
    interaction.response.is_done = MagicMock(return_value=False)
    for name in ("defer", "edit_message", "send_message"):
        setattr(interaction.response, name, AsyncMock())
    interaction.edit_original_response = AsyncMock(return_value=MagicMock(edit=AsyncMock()))
    interaction.delete_original_response = AsyncMock()
    interaction.followup.send = AsyncMock(return_value=MagicMock(edit=AsyncMock()))
    for key, value in extra.items():
        setattr(interaction, key, value)
    return interaction


def make_cog(db) -> SignLanguage:
    cog = SignLanguage(MagicMock(), db)
    cog.photos = SimpleNamespace(attach=AsyncMock(return_value=None))  # 사진 서버에 접속하지 않습니다
    cog.rng = random.Random(1)
    return cog


async def add_word(db, name: str, **columns) -> int:
    row = {"word_name": name, "meaning": f"{name} 설명", "video_url": f"https://example.com/{name}.mp4",
           "category": "기타", **columns}
    marks = ", ".join("?" * len(row))
    await db.backend.execute(f"INSERT INTO sign_words ({', '.join(row)}) VALUES ({marks})", list(row.values()))
    found = await db.backend.fetch_one("SELECT MAX(word_id) AS id FROM sign_words")
    return int(found["id"])


async def ask(cog: SignLanguage, command: str = "sign_quiz", interaction: MagicMock | None = None) -> SignQuizView:
    """명령어를 실행하고 화면에 뜬 문제를 돌려줍니다."""
    interaction = interaction or click()
    await getattr(SignLanguage, command).callback(cog, interaction)
    return interaction.followup.send.await_args.kwargs["view"]


def labels(view: discord.ui.View) -> list[str]:
    return [str(item.label) for item in view.children if getattr(item, "label", None)]


async def answer(view: SignQuizView, correct: bool, interaction: MagicMock | None = None) -> MagicMock:
    right = int(view.answer["word_id"])
    button = next(b for b in view.children if hasattr(b, "word_id") and (b.word_id == right) is correct)
    interaction = interaction or click()
    await button.callback(interaction)
    return interaction


async def test_quiz_never_offers_two_names_of_the_same_sign(db) -> None:
    await db.backend.execute("DELETE FROM sign_words")
    twins = {await add_word(db, name, video_url="https://example.com/desk.mp4") for name in ("책상", "탁자", "교탁")}
    for name in ("의자", "문", "창문"):
        await add_word(db, name)
    cog = make_cog(db)
    for _ in range(30):
        view = await ask(cog)
        shown = {b.word_id for b in view.children if hasattr(b, "word_id")}
        assert len(shown) == 4 and len(shown & twins) == 1


# ── 시간 초과는 오답이 아닙니다 ─────────────────────────────────
async def test_question_waits_ten_minutes_and_does_not_rush(db) -> None:
    interaction = click()
    view = await ask(make_cog(db), interaction=interaction)
    assert view.timeout == 600
    text = interaction.followup.send.await_args.kwargs["embed"].description
    assert "초**" not in text and "천천히" in text


@pytest.mark.parametrize("command", ["sign_quiz", "review_quiz"])
async def test_running_out_of_time_shows_the_answer_without_recording(db, command: str) -> None:
    word_id = int((await db.get_random_words(1))[0]["word_id"])
    await db.record_quiz_wrong(ME, word_id)
    view = await ask(make_cog(db), command)
    await view.on_timeout()

    shown = view.message.edit.await_args.kwargs["embed"]
    assert view.answer["word_name"] in shown.title
    assert "오답으로 세지 않았어요" in shown.description
    (note,) = await db.get_user_wrong_words(ME)
    assert int(note["wrong_count"]) == 1  # 처음에 틀린 한 번 그대로
    assert len(await db.backend.fetch_all("SELECT 1 FROM quiz_logs")) == 1

    late = await answer(view, True)  # 늦게 도착한 클릭도 기록하지 않습니다
    late.edit_original_response.assert_not_awaited()
    assert len(await db.backend.fetch_all("SELECT 1 FROM quiz_logs")) == 1
