"""
utils/buttons.py
조교 이미숫 - 카드 · 채점 화면에 붙는 공용 버튼 (단어장 담기 · 다음 문제 · 오답 복습 …)

버튼 이름표(custom_id)에 할 일과 단어 번호가 들어 있어, 화면이 닫히거나 봇을 다시 켠 뒤에도 눌립니다.
누르면 SignButton 이 받아 '수어' Cog 의 on_button() 으로 넘깁니다. (cogs/sign_language.py)

⚠️ 뷰에는 SignButton 을 넣지 말고 아래 함수들이 돌려주는 보통 버튼을 넣어 주세요.
   discord.py 2.7 은 SignButton 이 든 뷰가 멈추거나 그 버튼이 빠지면 버튼 종류의 등록까지 지워서,
   이미 올라간 다른 메시지의 버튼도 모두 눌리지 않게 됩니다. (tests/test_buttons.py 에서 확인합니다)
"""
from __future__ import annotations

import contextlib
import re
from collections.abc import Iterable
from typing import Any

import discord

from utils.interactions import run_safely

SIGN_COG_NAME = "수어"
PREFIX = "sign"

CLOSED_TEXT = "⌛ 시간이 지나 닫혔어요"

SAVE = "save"      # 단어장에 담기
DROP = "drop"      # 단어장에서 빼기
SHOW = "show"      # 내가 고른 단어의 수어 보기
QUIZ = "quiz"      # 누른 화면을 새 퀴즈 문제로 바꾸기
REVIEW = "review"  # 누른 화면을 오답 복습 문제로 바꾸기
START = "start"    # 오답 복습 문제를 새 메시지로 열기


class SignButton(discord.ui.DynamicItem[discord.ui.Button], template=rf"{PREFIX}:(?P<action>[a-z]+):(?P<id>\d+)"):
    """눌린 버튼을 이름표만 보고 알아보는 접수 창구. (뷰에 직접 넣지 않습니다)"""

    def __init__(self, item: discord.ui.Button, action: str, word_id: int) -> None:
        super().__init__(item)
        self.action = action
        self.word_id = word_id

    @classmethod
    async def from_custom_id(
        cls, interaction: discord.Interaction, item: discord.ui.Button, match: re.Match[str]
    ) -> SignButton:
        return cls(item, match["action"], int(match["id"]))

    async def callback(self, interaction: discord.Interaction) -> None:
        cog: Any = interaction.client.get_cog(SIGN_COG_NAME)  # type: ignore[attr-defined]
        if cog is not None:
            await run_safely(interaction, f"버튼({self.action})", cog.on_button(interaction, self.action, self.word_id))


class LastingButton(discord.ui.Button[Any]):
    """뷰에 넣는 공용 버튼. 누르면 SignButton 이 처리하므로 뷰 쪽에서는 못 본 척합니다."""

    async def interaction_check(self, interaction: discord.Interaction, /) -> bool:
        # 여기서 True 면 누를 때마다 화면이 닫히는 시각이 밀려, 닫을 때 쓰는 토큰(15분)이 먼저 만료됩니다.
        return False


def _button(
    action: str, label: str, *, word_id: int = 0, emoji: str | None = None, primary: bool = False, row: int | None = None
) -> discord.ui.Button:
    style = discord.ButtonStyle.primary if primary else discord.ButtonStyle.secondary
    return LastingButton(
        label=label[:80], emoji=emoji, style=style, custom_id=f"{PREFIX}:{action}:{word_id}", row=row
    )


def save_button(word_id: int, *, label: str = "단어장에 담기", row: int | None = None) -> discord.ui.Button:
    return _button(SAVE, label, word_id=word_id, emoji="📌", row=row)


def drop_button(word_id: int) -> discord.ui.Button:
    return _button(DROP, "단어장에서 빼기", word_id=word_id)


def compare_button(word_id: int, name: str, *, row: int | None = None) -> discord.ui.Button:
    return _button(SHOW, f"내가 고른 '{name}' 수어도 보기", word_id=word_id, emoji="👀", row=row)


def quiz_button(label: str = "다음 문제", *, primary: bool = True, row: int | None = None) -> discord.ui.Button:
    return _button(QUIZ, label, emoji="▶️", primary=primary, row=row)


def review_button(
    label: str, *, new_message: bool = False, primary: bool = False, row: int | None = None
) -> discord.ui.Button:
    return _button(START if new_message else REVIEW, label, emoji="🔁", primary=primary, row=row)


def is_lasting(item: discord.ui.Item[Any]) -> bool:
    """화면이 닫힌 뒤에도 눌리는 버튼인지. (시간이 지나 메뉴를 잠글 때 이 버튼은 남깁니다)"""
    return isinstance(item, discord.ui.Button) and (item.custom_id or "").startswith(f"{PREFIX}:")


def close_controls(view: discord.ui.View) -> None:
    """시간이 지난 화면의 메뉴 · 버튼을 잠그고 까닭을 적습니다. 링크와 공용 버튼은 계속 눌리게 둡니다."""
    for item in view.children:
        if isinstance(item, discord.ui.Select):
            item.disabled = True
            item.placeholder = f"{CLOSED_TEXT}. 다시 열어 주세요."
        elif isinstance(item, discord.ui.Button) and not item.url and not is_lasting(item):
            item.disabled = True


class TimedView(discord.ui.View):
    """
    나에게만 보이는 화면. 시간이 지나면 메뉴 · 버튼을 잠급니다.
    누를 때마다 last_interaction 을 새로 적어 두세요. (처음 토큰은 15분이면 만료되어 화면을 고칠 수 없습니다)
    """

    message: discord.WebhookMessage | None = None
    last_interaction: discord.Interaction | None = None

    async def on_timeout(self) -> None:
        close_controls(self)
        with contextlib.suppress(discord.HTTPException):
            if self.last_interaction is not None:
                await self.last_interaction.edit_original_response(view=self)
            elif self.message is not None:
                await self.message.edit(view=self)


def lasting_view(items: Iterable[discord.ui.Item[Any]]) -> discord.ui.View:
    """링크 버튼과 공용 버튼만 담은 뷰. 멈춘 뷰라서 메시지를 보내도 봇 메모리에 쌓이지 않습니다."""
    view = discord.ui.View(timeout=None)
    for item in items:
        view.add_item(item)
    view.stop()
    return view
