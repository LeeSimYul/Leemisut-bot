"""퀴즈 · 단어 카드 화면 테스트가 함께 쓰는 도우미. (디스코드 · 사진 서버에 접속하지 않습니다)"""
from __future__ import annotations

import random
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord

from cogs.sign_language import SignLanguage, SignQuizView
from utils.buttons import SignButton

ME, OTHER = 101, 202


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


def custom_ids(view: discord.ui.View) -> list[str]:
    """화면이 닫혀도 눌리는 공용 버튼들의 이름표. (utils/buttons.py)"""
    ids = (getattr(item, "custom_id", None) or "" for item in view.children)
    return [i for i in ids if i.startswith("sign:")]


async def press(cog: SignLanguage, custom_id: str, interaction: MagicMock | None = None) -> MagicMock:
    """메시지에 달린 공용 버튼을 누릅니다. 디스코드가 돌려주는 이름표(custom_id)만으로 처리되는지 봅니다."""
    interaction = interaction or click()
    interaction.client.get_cog = lambda name: cog if name == "수어" else None
    match = SignButton.__discord_ui_compiled_template__.fullmatch(custom_id)
    assert match is not None, custom_id
    item = discord.ui.Button(label="x", custom_id=custom_id)
    await (await SignButton.from_custom_id(interaction, item, match)).callback(interaction)
    return interaction


def last(mock: AsyncMock) -> dict:
    """마지막으로 보낸(고친) 내용. 글은 content 로 맞춥니다."""
    call = mock.await_args
    return {**({"content": call.args[0]} if call.args else {}), **call.kwargs}
