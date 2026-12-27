"""
cogs/expressions.py
조교 이미숫 - /우리표현 (우리 교실 표현)

/문장수어 에 제출한 수어문 가운데 글쓴이가 직접 실은 글을 문장별로 모아 봅니다. 화면은 모두 나에게만 보입니다.

■ 화면
  - 한 쪽에 한 문장. 표현이 많으면(PER_PAGE) 같은 문장이 여러 쪽으로 나뉩니다.
  - [갈래 고르기]       갈래별로 보기
  - [✍️ 나도 해 보기]   이 문장의 작성 창. 채널에 올리지 않고, 제출 뒤 싣기 버튼이 나옵니다. (cogs/sentences.py)
  - [내 표현 관리]      내가 제출한 글을 골라 싣거나 내립니다. (예전에 제출한 글도 됩니다)
  - [표현 내리기]       이 서버의 '메시지 관리' 권한이 있는 사람에게만 보입니다. 누를 때마다 권한을 다시 봅니다.

■ 약속
  - 저절로 실리지 않습니다. 글쓴이가 [우리 교실 표현에 싣기] 를 누른 글만 실립니다.
  - 이름 없이, 실은 서버에서만 보입니다. 누가 적었는지는 관리자에게도 보여 주지 않습니다.
    (문제가 되는 글이 되풀이되면 로그의 제출 번호로 운영자가 DB 에서 찾을 수 있습니다)
  - /내기록삭제 를 하면 실은 글도 함께 지워집니다.
"""
from __future__ import annotations

import contextlib
import logging
from collections.abc import Awaitable, Callable
from typing import Any

import discord
from discord import app_commands
from discord.ext import commands

from database import Database, Row
from utils.buttons import TimedView
from utils.expressions import ShareButton, category_meta, expression_line, one_line, safe_text, truncate
from utils.interactions import ERROR_MESSAGE, run_safely, send_error
from utils.paginator import PAGINATOR_TIMEOUT, SignPaginatorView
from utils.sentence_seed import CATEGORIES

log = logging.getLogger(__name__)

COG_NAME = "우리표현"
SENTENCE_COG_NAME = "문장"  # 작성 창을 여는 cogs/sentences.py 의 Cog 이름
COOLDOWN_SECONDS = 3.0
COOLDOWN_MESSAGE = f"조교가 조금 바빠요! {COOLDOWN_SECONDS:g}초 후에 다시 시도해 주세요 ⏱️"
ALL = "전체"
PER_PAGE = 10       # 한 쪽에 보여 줄 표현 수
MANAGE_LIMIT = 25   # 디스코드 선택 메뉴 한 개에 넣을 수 있는 최대 항목 수

TITLE = "📖 우리 교실 표현"
FOOTER = "💡 정답이 아니라 여러 표현 중 하나예요 · 이름 없이 이 서버에서만 보여요"
EMPTY_TEXT = (
    "아직 실린 표현이 없어요.\n\n"
    "`/문장수어` 에서 수어문을 제출하고 **[우리 교실 표현에 싣기]** 를 눌러 첫 표현을 실어 보세요!\n"
    "예전에 제출한 글은 아래 **[내 표현 관리]** 에서 실을 수 있어요."
)
NO_PERMISSION_MESSAGE = "표현을 내리려면 이 서버의 **메시지 관리** 권한이 필요해요."


def build_page_embed(sentence: Row, texts: list[Row]) -> discord.Embed:
    emoji, label, color = category_meta(sentence["category"])
    lines = [expression_line(row["submission_text"]) for row in texts] or ["지금은 실린 표현이 없어요."]
    embed = discord.Embed(
        title=TITLE,
        description=f"> ### {sentence['korean_text']}\n{emoji} **{label}**\n\n" + "\n".join(lines),
        color=color,
    )
    embed.set_footer(text=FOOTER)
    return embed


def can_take_down(interaction: discord.Interaction) -> bool:
    """
    서버 권한으로 봅니다. 모음은 서버 전체의 것이라, 한 채널에서만 '메시지 관리'를 받은 사람은 내릴 수 없습니다.
    (interaction.permissions 는 명령을 쓴 채널의 권한입니다)
    """
    return interaction.user.guild_permissions.manage_messages  # type: ignore[union-attr]  # guild_only


def _button(
    label: str, emoji: str | None, action: Callable[[discord.Interaction], Awaitable[Any]],
    *, style: discord.ButtonStyle = discord.ButtonStyle.secondary, row: int = 2,
) -> discord.ui.Button:
    button: discord.ui.Button = discord.ui.Button(label=label, emoji=emoji, style=style, row=row)

    async def callback(interaction: discord.Interaction) -> None:
        await run_safely(interaction, label, action(interaction))

    button.callback = callback  # type: ignore[method-assign]
    return button


class ExpressionsView(SignPaginatorView):
    """/우리표현 목록. 싣거나 내리면 reload() 로 지금 보던 화면을 맞춥니다."""

    def __init__(self, cog: Expressions, interaction: discord.Interaction, sentences: list[Row]) -> None:
        super().__init__(interaction.user, 1, self._render_page)
        assert interaction.guild_id is not None  # guild_only
        self.cog = cog
        self.db = cog.db
        self.guild_id = interaction.guild_id
        self.can_take_down = can_take_down(interaction)
        self.category = ALL
        self.texts: list[Row] = []  # 지금 쪽의 표현
        self.category_select: discord.ui.Select = discord.ui.Select(placeholder="갈래 고르기", row=1)
        self.category_select.callback = self._on_category  # type: ignore[method-assign]
        # 버튼은 한 번만 만들어 계속 씁니다. (새로 만들면 화면이 바뀌는 순간에 누른 버튼이 무시됩니다)
        self.try_button = _button("나도 해 보기", "✍️", self._try_it, style=discord.ButtonStyle.success)
        self.manage_button = _button("내 표현 관리", "🗂️", self._open_manage)
        self.take_down_button = _button("표현 내리기 (관리자)", "🧹", self._open_take_down)
        self._set_sentences(sentences)
        self._sync_buttons()

    # ── 목록 ───────────────────────────────────────────────────
    def _set_sentences(self, sentences: list[Row]) -> None:
        self.sentences = sentences
        if self.category not in {row["category"] for row in sentences}:
            self.category = ALL
        self.slots = [  # 쪽마다 (문장, 몇 번째 표현부터)
            (row, start)
            for row in sentences if self.category in (ALL, row["category"])
            for start in range(0, int(row["cnt"]), PER_PAGE)
        ]
        self.total_pages = max(1, len(self.slots))
        self.page = min(self.page, self.total_pages - 1)

    async def _get_page(self, page: int) -> discord.Embed:
        return await self.render_page(page)  # 그사이 싣거나 내린 글이 바로 보이게, 기억해 두지 않습니다

    async def _render_page(self, page: int) -> discord.Embed:
        self.texts = []
        if not self.slots:
            return discord.Embed(title=TITLE, description=EMPTY_TEXT, color=discord.Color.blurple())
        sentence, start = self.slots[page]
        texts = await self.db.get_shared_texts(self.guild_id, int(sentence["id"]))
        self.texts = texts[start: start + PER_PAGE]
        return build_page_embed(sentence, self.texts)

    def on_page_change(self) -> None:
        """지금 쪽에 쓸 수 있는 버튼 · 메뉴만 답니다."""
        self.clear_items()
        if self.total_pages > 1:
            for button in (self.prev_button, self.page_indicator, self.next_button):
                self.add_item(button)
        counts = {c: sum(row["category"] == c for row in self.sentences) for c in CATEGORIES}
        choices = [(c, n) for c, n in counts.items() if n]
        if len(choices) > 1:
            self.category_select.options = [
                discord.SelectOption(
                    label=category_meta(c)[1] if c != ALL else "전체", emoji=category_meta(c)[0] if c != ALL else "📖",
                    value=c, description=f"문장 {n}개", default=c == self.category,
                )
                for c, n in [(ALL, len(self.sentences)), *choices]
            ]
            self.add_item(self.category_select)
        if self.slots:
            self.add_item(self.try_button)
        self.add_item(self.manage_button)
        if self.can_take_down and self.texts:
            self.add_item(self.take_down_button)

    async def reload(self) -> None:
        """싣거나 내린 뒤, 보던 문장 그대로 목록을 다시 읽어 맞춥니다. (이미 닫힌 목록은 그대로 둡니다)"""
        async with self._lock:
            if self.is_finished() or self._last_interaction is None:
                return
            shown = self.slots[self.page] if self.slots else None
            self._set_sentences(await self.db.get_shared_sentences(self.guild_id))
            if shown is not None:  # 싣거나 내리면 문장 순서가 바뀌므로, 보던 문장을 다시 찾아갑니다
                pages = [i for i, (row, _) in enumerate(self.slots) if row["id"] == shown[0]["id"]]
                if pages:
                    self.page = pages[min(shown[1] // PER_PAGE, len(pages) - 1)]
            with contextlib.suppress(discord.HTTPException):  # 목록을 이미 닫은 경우 등
                await self._redraw(self._last_interaction)

    # ── 버튼 · 메뉴 ────────────────────────────────────────────
    async def _on_category(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer()
        async with self._lock:
            self.category = self.category_select.values[0]
            self.page = 0
            self._set_sentences(self.sentences)
            await self._redraw(interaction)

    async def _try_it(self, interaction: discord.Interaction) -> None:
        sentences: Any = self.cog.bot.get_cog(SENTENCE_COG_NAME)
        if sentences is None or not self.slots:  # 문장 Cog 가 꺼졌거나, 그사이 마지막 글이 내려간 경우
            await send_error(interaction)
            return
        await sentences.open_submission_modal(interaction, int(self.slots[self.page][0]["id"]), post=False)

    async def _open_manage(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer()
        self._last_interaction = interaction
        view = ManageView(self, interaction.user.id)
        await view.load()
        if not view.rows:
            view.stop()
            await interaction.followup.send(embed=view.embed(), ephemeral=True)
            return
        view.message = await interaction.followup.send(embed=view.embed(), view=view, ephemeral=True, wait=True)

    async def _open_take_down(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer()
        self._last_interaction = interaction
        if not can_take_down(interaction):
            await interaction.followup.send(NO_PERMISSION_MESSAGE, ephemeral=True)
            return
        async with self._lock:  # 쪽을 읽는 중이면 다 읽은 뒤에
            texts = list(self.texts)
            sentence_id = int(self.slots[self.page][0]["id"]) if texts else 0
        if not texts:  # 디스코드는 빈 메뉴를 받지 않습니다
            await interaction.followup.send("지금 보는 쪽에는 내릴 표현이 없어요. 목록을 다시 열어 주세요.", ephemeral=True)
            return
        view = TakeDownView(self, sentence_id, texts)
        view.message = await interaction.followup.send(
            "🧹 모음에서 내릴 표현을 골라 주세요. 고르면 바로 내려가요.\n"
            "글쓴이의 제출 기록은 지워지지 않고, 누가 적었는지는 보여 드리지 않아요.",
            view=view, ephemeral=True, wait=True,
        )


# ── 내 표현 관리 ────────────────────────────────────────────────
def build_manage_embed(rows: list[Row], picked: Row | None, guild_id: int) -> discord.Embed:
    embed = discord.Embed(title="🗂️ 내 표현 관리", color=discord.Color.blurple())
    if not rows:
        embed.description = "아직 제출한 수어문이 없어요. `/문장수어` 로 첫 수어문을 적어 보세요!"
        return embed
    if picked is None:
        embed.description = (
            "내가 제출한 수어문을 골라 우리 교실 표현에 싣거나 내릴 수 있어요.\n"
            "실은 글은 이름 없이, 실은 서버의 멤버에게만 보여요."
        )
        embed.set_footer(text="실은 글이 먼저, 그다음 최근에 적은 글이 보여요")
        return embed
    shared = picked["shared_guild_id"]
    if shared is None:
        status = "🔒 모음에 싣지 않은 글이에요."
    elif int(shared) == guild_id:
        status = "📖 우리 교실 표현에 실려 있어요."
    else:
        status = "📖 다른 서버의 모음에 실려 있어요. 내린 뒤에 이 서버에 실을 수 있어요."
    embed.description = f"> {picked['korean_text']}\n\n**{safe_text(picked['submission_text'])}**\n\n{status}"
    return embed


class ManageView(TimedView):
    """내가 제출한 글 메뉴 + 고른 글을 싣거나 내리는 버튼."""

    def __init__(self, parent: ExpressionsView, user_id: int) -> None:
        super().__init__(timeout=PAGINATOR_TIMEOUT)
        self.parent = parent
        self.user_id = user_id
        self.rows: list[Row] = []
        self.picked: Row | None = None
        self.page = 0
        self.has_next = False
        self.prev_button = _button("◀ 이전", None, lambda i: self._turn(i, -1), row=1)
        self.next_button = _button("▶ 다음", None, lambda i: self._turn(i, +1), row=1)
        self.select: discord.ui.Select = discord.ui.Select(placeholder="내 수어문 고르기")
        self.select.callback = self._on_select  # type: ignore[method-assign]

    async def load(self) -> None:
        """지금 쪽의 글을 읽습니다. 그사이 글이 줄어 빈 쪽이 됐으면 앞쪽으로 갑니다."""
        while True:
            rows = await self.parent.db.get_my_submissions(
                self.user_id, MANAGE_LIMIT + 1, self.page * MANAGE_LIMIT  # 하나 더 읽어 다음 쪽이 있는지 봅니다
            )
            if rows or self.page == 0:
                break
            self.page -= 1
        self.rows, self.has_next = rows[:MANAGE_LIMIT], len(rows) > MANAGE_LIMIT
        self.picked = None
        self._layout()

    def embed(self) -> discord.Embed:
        return build_manage_embed(self.rows, self.picked, self.parent.guild_id)

    def _layout(self) -> None:
        self.clear_items()
        self.select.options = [
            discord.SelectOption(
                label=truncate(one_line(row["submission_text"]), 100),
                value=str(row["id"]),
                description=truncate(row["korean_text"], 100),
                emoji="🔒" if row["shared_guild_id"] is None else "📖",
                default=self.picked is not None and row["id"] == self.picked["id"],
            )
            for row in self.rows
        ]
        if self.rows:
            self.add_item(self.select)
        if self.page or self.has_next:
            self.prev_button.disabled, self.next_button.disabled = not self.page, not self.has_next
            self.add_item(self.prev_button)
            self.add_item(self.next_button)
        if self.picked is not None:
            self.add_item(ShareButton(
                self.parent.db, int(self.picked["id"]), share=self.picked["shared_guild_id"] is None,
                on_done=self._refresh, row=2,
            ))

    async def _on_select(self, interaction: discord.Interaction) -> None:
        self.picked = next((row for row in self.rows if str(row["id"]) == self.select.values[0]), None)
        self._layout()
        self.last_interaction = interaction
        await interaction.response.edit_message(embed=self.embed(), view=self)

    async def _show(self, interaction: discord.Interaction) -> None:
        await self.load()
        self.last_interaction = interaction
        await interaction.edit_original_response(embed=self.embed(), view=self)

    async def _turn(self, interaction: discord.Interaction, step: int) -> None:
        await interaction.response.defer()
        self.page = max(0, self.page + step)
        await self._show(interaction)

    async def _refresh(self, interaction: discord.Interaction) -> None:
        """싣거나 내린 뒤: 메뉴를 다시 읽고, 뒤에 열려 있는 목록도 맞춥니다."""
        await self._show(interaction)
        await self.parent.reload()


# ── 관리자 내리기 ───────────────────────────────────────────────
class TakeDownView(TimedView):
    """지금 쪽의 표현 가운데 하나를 골라 모음에서 내립니다."""

    def __init__(self, parent: ExpressionsView, sentence_id: int, texts: list[Row]) -> None:
        super().__init__(timeout=PAGINATOR_TIMEOUT)
        self.parent = parent
        self.sentence_id = sentence_id
        self.texts = {str(row["id"]): row["submission_text"] for row in texts}
        self.select: discord.ui.Select = discord.ui.Select(
            placeholder="내릴 표현 고르기",
            options=[
                discord.SelectOption(label=truncate(one_line(row["submission_text"]), 100), value=str(row["id"]))
                for row in texts
            ],
        )
        self.select.callback = self._on_select  # type: ignore[method-assign]
        self.add_item(self.select)

    async def _on_select(self, interaction: discord.Interaction) -> None:
        await run_safely(interaction, "우리 교실 표현 내리기", self._take_down(interaction))

    async def _take_down(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer()
        self.last_interaction = interaction
        if not can_take_down(interaction):
            await interaction.followup.send(NO_PERMISSION_MESSAGE, ephemeral=True)
            return
        submission_id = self.select.values[0]
        removed = await self.parent.db.take_down_shared(
            self.parent.guild_id, self.sentence_id, self.texts[submission_id]
        )
        if removed:
            # 글 내용은 로그에 남기지 않습니다. 필요하면 제출 번호로 DB 에서 찾습니다.
            log.warning(
                "🧹 우리 교실 표현 내리기: 제출 #%s (같은 글 %d건) · 서버 %d · 관리자 %d",
                submission_id, removed, self.parent.guild_id, interaction.user.id,
            )
        self.stop()
        await interaction.edit_original_response(
            content="🧹 모음에서 내렸어요." if removed else "이미 내려간 글이에요.", view=None
        )
        await self.parent.reload()


# ── Cog ─────────────────────────────────────────────────────────
class Expressions(commands.Cog, name=COG_NAME):
    def __init__(self, bot: commands.Bot, db: Database) -> None:
        self.bot = bot
        self.db = db

    @app_commands.command(
        name="우리표현", description="우리 교실 멤버들이 직접 실은 수어 표현을 문장별로 모아 봐요. (나에게만 보여요)"
    )
    @app_commands.guild_only()
    @app_commands.checks.cooldown(1, COOLDOWN_SECONDS)
    async def expressions_command(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)  # ← 3초 타임아웃 방지
        assert interaction.guild_id is not None  # guild_only
        view = ExpressionsView(self, interaction, await self.db.get_shared_sentences(interaction.guild_id))
        await view.start(interaction, ephemeral=True)

    async def cog_app_command_error(
        self, interaction: discord.Interaction, error: app_commands.AppCommandError
    ) -> None:
        original = getattr(error, "original", error)
        if isinstance(error, app_commands.CommandOnCooldown):
            msg = COOLDOWN_MESSAGE
        elif isinstance(original, discord.NotFound) and original.code == 10062:
            log.warning("만료된 상호작용 (10062): %s", interaction.command)
            return
        else:
            log.exception("우리 교실 표현 명령어 처리 중 오류", exc_info=error)
            msg = ERROR_MESSAGE
        await send_error(interaction, msg)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Expressions(bot, bot.db))  # type: ignore[attr-defined]
