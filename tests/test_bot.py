"""봇 조립 · 안전장치 - 디스코드에 접속하지 않고 확인합니다."""
from __future__ import annotations

import importlib
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

COGS = sorted(p.stem for p in (Path(__file__).resolve().parent.parent / "cogs").glob("*.py") if not p.stem.startswith("_"))


@pytest.mark.parametrize("name", COGS)
def test_every_cog_imports(name: str) -> None:
    module = importlib.import_module(f"cogs.{name}")
    assert hasattr(module, "setup")


def test_main_uses_no_privileged_intents(monkeypatch: pytest.MonkeyPatch) -> None:
    import main

    bot = main.ImisutBot()
    assert bot.intents.message_content is False
    assert bot.intents.members is False
    assert bot.help_command is None


async def test_mentions_and_foreign_commands_stay_quiet(caplog: pytest.LogCaptureFixture) -> None:
    """같은 봇 계정을 쓰는 다른 서비스(MEE6)의 /help 와 멘션은 우리 일이 아닙니다. 오류로 남기지 않습니다."""
    import main
    from discord import app_commands

    bot = main.ImisutBot()
    bot.process_commands = AsyncMock()  # type: ignore[method-assign]
    await bot.on_message(MagicMock(content="<@1> 안녕"))
    bot.process_commands.assert_not_awaited()

    interaction = MagicMock(command=None)
    with caplog.at_level("INFO"):
        await bot.tree.on_error(interaction, app_commands.CommandNotFound("help", []))
    assert [record.levelname for record in caplog.records] == ["INFO"] and "help" in caplog.text
    interaction.response.send_message.assert_not_called()

    # 진짜 오류 · 우리 Cog 가 로드되지 않아 없는 명령어는 그대로 오류로 남깁니다
    for failed, error in (([], app_commands.AppCommandError("x")), (["cogs.x"], app_commands.CommandNotFound("수어퀴즈", []))):
        caplog.clear()
        bot.failed_cogs = failed
        await bot.tree.on_error(interaction, error)
        assert "ERROR" in [record.levelname for record in caplog.records]


async def test_sync_is_skipped_when_a_cog_failed(monkeypatch: pytest.MonkeyPatch) -> None:
    import main

    monkeypatch.setattr(main, "_commands_synced", False)
    bot = main.ImisutBot()
    bot.failed_cogs.append("cogs.broken")
    bot.tree.sync = AsyncMock()  # type: ignore[method-assign]
    await bot.sync_commands()
    bot.tree.sync.assert_not_called()


async def test_sync_runs_once_per_process(monkeypatch: pytest.MonkeyPatch) -> None:
    import main

    monkeypatch.setattr(main, "_commands_synced", False)
    monkeypatch.setattr(main, "DEV_GUILD_ID", None, raising=False)
    bot = main.ImisutBot()
    bot.tree.sync = AsyncMock(return_value=[])  # type: ignore[method-assign]
    await bot.sync_commands()
    await bot.sync_commands()  # 재접속으로 다시 불려도
    assert bot.tree.sync.await_count == 1


def test_admin_commands_are_hidden_from_members() -> None:
    from cogs.admin import Admin

    commands = [c for c in Admin.__cog_app_commands__]
    assert {c.name for c in commands} >= {"수어동기화", "수어전체동기화", "수어삭제", "수어목록", "상태"}
    for command in commands:
        assert command.default_permissions is not None and command.default_permissions.administrator
        assert command.guild_only


async def test_quiz_answers_before_writing_to_db() -> None:
    """버튼 응답(3초 제한)이 DB 기록보다 먼저 일어나야 합니다."""
    from cogs import sign_language as sl

    order: list[str] = []
    view = SimpleNamespace(
        answered=False,
        answer={"word_id": 1},
        embed=discord.Embed(title="퀴즈"),
        message=None,
        stop=lambda: None,
        _reveal=lambda chosen=None: None,
        _finish_embed=lambda open_notes, chosen: None,
        _count_open_notes=AsyncMock(return_value=0),
        _correct_message=lambda outcome: ("정답", "설명"),
        _wrong_message=lambda chosen, outcome: ("오답", "설명"),
        children=[],
    )

    async def record(is_correct: bool):
        order.append("record")
        return sl.QuizOutcome(granted=True, used_today=1, user=None)

    async def acknowledge(interaction):
        order.append("ack")
        return True

    view._record = record
    view._acknowledge = acknowledge
    interaction = MagicMock()

    async def edit_original_response(**kwargs):
        order.append("edit")

    interaction.edit_original_response = edit_original_response
    chosen = SimpleNamespace(word_id=1)
    await sl.SignQuizView.handle_answer(view, interaction, chosen)  # type: ignore[arg-type]
    assert order == ["ack", "record", "edit"]
