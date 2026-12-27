"""
utils/interactions.py
조교 이미숫 - 버튼 · 메뉴를 처리하다 오류가 났을 때의 공용 처리

슬래시 명령어는 Cog 의 cog_app_command_error 가 받지만, 버튼 · 메뉴의 오류는 거기로 가지 않습니다.
run_safely 로 감싸면 로그를 남기고 누른 사람에게만 알립니다.
"""
from __future__ import annotations

import contextlib
import logging
from collections.abc import Awaitable
from typing import Any

import discord

log = logging.getLogger(__name__)

ERROR_MESSAGE = "앗, 조교가 잠깐 헷갈렸어요 😵 잠시 후 다시 시도해 주세요!"
UNKNOWN_INTERACTION = 10062  # 3초가 지나 만료됐거나 다른 프로세스가 먼저 응답한 상호작용


async def send_error(interaction: discord.Interaction, message: str = ERROR_MESSAGE) -> None:
    try:
        if interaction.response.is_done():
            await interaction.followup.send(message, ephemeral=True)
        else:
            await interaction.response.send_message(message, ephemeral=True)
    except discord.HTTPException:
        log.warning("오류 안내 메시지를 보내지 못했습니다.")


async def send_private(interaction: discord.Interaction, message: str, **kwargs: Any) -> None:
    """
    공개로 미룬(defer) 명령에서 나에게만 보이는 안내로 끝낼 때 씁니다. 아직 아무것도 보내지 않았을 때만 부르세요.

    공개로 미루면 첫 followup 은 ephemeral=True 여도 '생각 중…' 자리를 채우며 모두에게 보입니다.
    그래서 그 자리를 먼저 지웁니다. (지우지 못해도 안내는 보냅니다)
    """
    with contextlib.suppress(discord.HTTPException):
        await interaction.delete_original_response()
    await interaction.followup.send(message, ephemeral=True, **kwargs)


async def run_safely(interaction: discord.Interaction, action: str, coro: Awaitable[Any]) -> None:
    """버튼 · 메뉴 처리 중 오류가 나면 로그를 남기고 누른 사람에게만 알립니다."""
    try:
        await coro
    except discord.NotFound as error:
        if error.code == UNKNOWN_INTERACTION:  # 알릴 곳이 없습니다
            log.warning("만료된 상호작용 (10062): %s", action)
            return
        log.exception("%s 처리 중 오류", action)
        await send_error(interaction)
    except Exception:
        log.exception("%s 처리 중 오류", action)
        await send_error(interaction)
