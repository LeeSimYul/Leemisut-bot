"""
utils/expressions.py
조교 이미숫 - 문장 수어(cogs/sentences.py)와 우리 교실 표현(cogs/expressions.py)이 함께 쓰는 부품

■ 우리 교실 표현: /문장수어 에 제출한 수어문 가운데 글쓴이가 직접 고른 글만 모은 것입니다.
  이름 없이, 실은 서버에서만 보입니다. (DB: sentence_submissions.shared_guild_id)
"""
from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from typing import Any

import discord

from database import Database
from utils.buttons import TimedView
from utils.interactions import run_safely

log = logging.getLogger(__name__)

SHARE_LABEL = "우리 교실 표현에 싣기"
WITHDRAW_LABEL = "모음에서 내리기"
SHARE_NOTICE = (
    f"📖 **[{SHARE_LABEL}]** 를 누르면 이 수어문이 **이름 없이** `/우리표현` 에 실려 이 서버 멤버가 볼 수 있어요."
)
THREAD_NAME_NOTICE = " (토론 스레드에는 이름이 그대로 보여요)"
SHARED_MESSAGE = (
    "📖 우리 교실 표현에 실었어요! `/우리표현` 에서 볼 수 있고, "
    "그곳의 **[내 표현 관리]** 에서 언제든 내릴 수 있어요."
)
WITHDRAWN_MESSAGE = "🔒 모음에서 내렸어요. 제출 기록은 그대로 남아 있어요."
ALREADY_WITHDRAWN_MESSAGE = "이미 내려가 있는 글이에요."
GONE_MESSAGE = "이 수어문을 찾지 못했어요. 이미 지운 글일 수 있어요."

# 갈래별 이모지 · 보여 줄 이름 · 색 (DB 값은 utils/sentence_seed.py 의 CATEGORIES)
CATEGORY_META: dict[str, tuple[str, str, discord.Color]] = {
    "속담": ("🧓", "한국 속담", discord.Color.from_rgb(224, 168, 91)),
    "격언": ("📜", "격언 · 사자성어", discord.Color.from_rgb(201, 140, 120)),
    "명언": ("💡", "명언 · 문학", discord.Color.from_rgb(122, 198, 160)),
    "일상회화": ("☕", "일상 회화", discord.Color.from_rgb(126, 179, 255)),
    "VRChat": ("🥽", "VRChat 실전 수어", discord.Color.from_rgb(167, 139, 216)),
}


def category_meta(category: str) -> tuple[str, str, discord.Color]:
    return CATEGORY_META.get(category, ("🗣️", category, discord.Color.blurple()))


def truncate(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def safe_text(text: str) -> str:
    """유저 글을 임베드에 그대로 보이도록 마크다운 · 멘션을 무력화합니다."""
    return discord.utils.escape_mentions(discord.utils.escape_markdown(text))


def one_line(text: str) -> str:
    return " / ".join(text.splitlines())


def expression_line(text: str) -> str:
    """모음에 보여 줄 한 줄. 이름 없이 실리는 글이라, 링크 · 꾸밈이 먹지 않는 코드 칸에 넣습니다."""
    return f"· `{one_line(text).replace('`', chr(39))}`"


class ShareButton(discord.ui.Button[Any]):
    """
    [📖 우리 교실 표현에 싣기] · [🔒 모음에서 내리기]. 글쓴이에게만 보이는 화면에 답니다.
    한 버튼은 한 가지 일만 합니다. (싣기 ↔ 내리기로 바뀌면 빠르게 두 번 눌렀을 때 도로 내려갑니다)

    on_done 을 주면 끝난 뒤 화면을 그쪽에서 고치고, 없으면 이 버튼만 잠급니다.
    """

    def __init__(
        self,
        db: Database,
        submission_id: int,
        *,
        share: bool = True,
        on_done: Callable[[discord.Interaction], Awaitable[None]] | None = None,
        row: int | None = None,
    ) -> None:
        super().__init__(
            label=SHARE_LABEL if share else WITHDRAW_LABEL,
            emoji="📖" if share else "🔒",
            style=discord.ButtonStyle.primary if share else discord.ButtonStyle.secondary,
            row=row,
        )
        self.db = db
        self.submission_id = submission_id
        self.share = share
        self.on_done = on_done

    async def callback(self, interaction: discord.Interaction) -> None:
        await run_safely(interaction, "우리 교실 표현 싣기 · 내리기", self._run(interaction))

    async def _run(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer()
        user_id, guild_id = interaction.user.id, interaction.guild_id
        if not self.share:
            withdrawn = await self.db.unshare_submission(user_id, self.submission_id)
            message = WITHDRAWN_MESSAGE if withdrawn else ALREADY_WITHDRAWN_MESSAGE
        elif guild_id is not None and await self.db.share_submission(user_id, self.submission_id, guild_id):
            message = SHARED_MESSAGE
            self.label = "우리 교실 표현에 실었어요"
        else:
            message = GONE_MESSAGE

        await interaction.followup.send(message, ephemeral=True)
        try:
            if self.on_done is not None:
                await self.on_done(interaction)
            else:
                self.disabled = True
                if isinstance(self.view, TimedView):
                    self.view.last_interaction = interaction
                await interaction.edit_original_response(view=self.view)
        except Exception:
            # 싣기 · 내리기는 이미 끝났습니다. 오류로 알리면 다시 누르게 되므로 로그만 남깁니다.
            log.exception("싣거나 내린 뒤 화면을 고치지 못했습니다.")
