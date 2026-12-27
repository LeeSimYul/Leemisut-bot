"""
cogs/lessons.py
조교 이미숫 - 수업 연결 (/수업등록 · /수업현황 · 채널 복습 글)

선생님이 수업에서 다룬 단어를 등록하면 1 · 3 · 7일 뒤 낮 12시(KST), 같은 채널에 복습 글을 올립니다.
규칙(날짜 · 출제 순서)은 utils/lesson.py, 보상 수치는 utils/rewards.py 에 있습니다.

■ 수업 요일은 정하지 않습니다. 등록한 날부터 세므로 일정이 바뀌어도 고칠 것이 없습니다.
■ 하루에 한 채널 한 글
   여러 수업이 겹치면 한 글로 묶습니다. 올리기 전에 DB 에 자리를 먼저 잡아(claim) 두 번 올라가지 않습니다.
   12시에 못 올렸으면 그날 안에 30분마다, 그리고 봇이 켜질 때 다시 시도하고, 날이 지나면 건너뜁니다.
■ [복습 시작] 은 DynamicItem 이라 봇을 다시 켠 뒤에도 예전 글에서 계속 눌립니다.
   문제와 채점은 누른 사람에게만 보입니다. 답은 하나씩 바로 저장돼, 멈췄다가 다시 눌러도 이어집니다.
■ 누가 쓸 수 있나요?
   /수업등록 · /수업현황 은 기본으로 '서버 관리' 권한이 있는 사람에게만 보입니다.
   서버 설정 → 연동(통합) → 봇 → 명령어에서 [선생님] 역할에 열어 주세요. 디스코드가 직접 막아 줍니다.
■ 등록한 사람은 저장하지 않습니다. 정답률은 단어별로 3명 이상 풀었을 때만, 이름 없이 보여 줍니다.
"""
from __future__ import annotations

import contextlib
import logging
import random
import re
from collections.abc import Sequence
from datetime import date, datetime, timedelta, timezone
from datetime import time as dtime
from itertools import groupby
from typing import Any

import discord
from discord import app_commands
from discord.ext import commands, tasks

from database import Database, LessonAnswer, Row
from utils.buttons import compare_button, review_button, save_button
from utils.interactions import ERROR_MESSAGE, UNKNOWN_INTERACTION, run_safely, send_error
from utils.lesson import (
    MAX_LESSON_WORDS,
    REVIEW_DAYS,
    SESSION_SIZE,
    lesson_label,
    load_word_ids,
    match_terms,
    merge_word_ids,
    next_review_date,
    pick_questions,
    review_dates,
    short_date,
)
from utils.media import Photo, link_buttons, replacing_photo, secure_url, send_with_media_fallback
from utils.quiz import build_choices
from utils.rewards import LESSON_EXP, LESSON_POINTS, reward_text
from utils.word_card import (
    add_full_text_field,
    has_quiz_media,
    row_get,
    set_media,
    summarize,
    word_images,
)
from utils.word_index import WordIndex

log = logging.getLogger(__name__)

# ── 설정값 ──────────────────────────────────────────────────────
KST = timezone(timedelta(hours=9))
COG_NAME = "수업"
SIGN_COG_NAME = "수어"  # 사진 캐시와 단어 카드를 빌려 쓰는 cogs/sign_language.py 의 Cog 이름

REVIEW_HOUR = 12  # 복습 글을 올리는 시각 (KST)
# 12시에 올리고, 그때 못 올렸으면 자정까지 30분마다 다시 시도합니다. (이미 올렸으면 아무 일도 하지 않음)
# 30초를 더하는 이유: 타이머가 살짝 일찍 깨어 아직 11시 59분으로 보이는 일을 막기 위해서입니다.
REVIEW_TIMES = [dtime(hour=h, minute=m, second=30, tzinfo=KST) for h in range(REVIEW_HOUR, 24) for m in (0, 30)]

COOLDOWN_SECONDS = 3.0
COOLDOWN_MESSAGE = f"조교가 조금 바빠요! {COOLDOWN_SECONDS:g}초 후에 다시 시도해 주세요 ⏱️"
DRAFT_TIMEOUT = 600.0   # 초 - 수업 미리보기 (상호작용 토큰 15분 안)
QUIZ_TIMEOUT = 600.0    # 초 - 복습 문제를 두고 자리를 비워도 기다려 주는 시간 (마지막 조작 기준)
STATUS_TIMEOUT = 300.0  # 초 - /수업현황 의 취소 메뉴
STATUS_LESSONS = 5      # /수업현황 에 자세히 보여 줄 최근 수업 수
MENU_LESSONS = 25       # 취소 메뉴에 담을 최대 수업 수 (디스코드 메뉴 한도)
POST_GRACE = timedelta(minutes=5)  # 12시 직후에는 아직 올리는 중일 수 있어 '못 올림' 으로 보지 않습니다
MIN_PEOPLE = 3          # 이 인원 이상 푼 단어만 정답률을 보여 줍니다 (누구의 답인지 짐작하지 못하게)
CARD_LESSONS = 8        # 복습 글 하나에 이름을 적을 최대 수업 수 (넘으면 외 N개)
FILLER_WORDS = 12       # 보기가 모자랄 때 쓸 사전 단어 수

COLOR_LESSON = discord.Color.from_rgb(122, 198, 160)
COLOR_QUIZ = discord.Color.blurple()
COLOR_CORRECT = discord.Color.green()
COLOR_WRONG = discord.Color.red()
COLOR_NEUTRAL = discord.Color.light_grey()

REVIEW_DAYS_TEXT = " · ".join(str(day) for day in REVIEW_DAYS)
NEEDED_PERMISSIONS = {
    "view_channel": "채널 보기", "send_messages": "메시지 보내기", "embed_links": "링크 첨부",
}
RESUME_HINT = "채널의 **[복습 시작]** 을 다시 누르면 남은 문제부터 이어져요."


def now_kst() -> datetime:
    return datetime.now(KST)


def word_label(word: Row) -> str:
    return f"{word['word_name']} [{word['category']}]"


def plain(text: str) -> str:
    """선생님이 적은 글자가 굵게 · 링크 등으로 바뀌지 않게 합니다. (저장은 적은 그대로)"""
    return discord.utils.escape_markdown(text)


def restore_items(view: discord.ui.View, items: Sequence[discord.ui.Item[Any]]) -> None:
    """
    화면을 바꾸지 못했을 때 버튼을 되돌립니다.
    View 에서 떼어 낸 버튼은 화면에 보여도 discord.py 가 클릭을 버리므로, 그대로 다시 붙여야 눌립니다.
    """
    view.clear_items()
    for item in items:
        view.add_item(item)


def finishers_text(count: int) -> str:
    return f"🙌 지금까지 {count}명이 끝까지 풀었어요" if count else "🌱 첫 번째로 도전해 보세요!"


# ── 채널에 올리는 카드 ──────────────────────────────────────────
def build_lesson_card(label: str, words: Sequence[Row]) -> discord.Embed:
    lines = [f"`{n}.` **{w['word_name']}** [{w['category']}]" for n, w in enumerate(words, 1)]
    embed = discord.Embed(title=f"📚 {plain(label)}", description="\n".join(lines), color=COLOR_LESSON)
    embed.set_footer(text=f"{REVIEW_DAYS_TEXT}일 뒤 낮 {REVIEW_HOUR}시에 이 채널에서 함께 복습해요")
    return embed


def build_review_card(lessons: Sequence[Row], word_count: int, today: date) -> discord.Embed:
    parts = []
    for lesson in lessons:
        day = date.fromisoformat(lesson["lesson_date"])
        parts.append(f"**{plain(lesson_label(lesson['title'], day))}** ({(today - day).days}일 전)")
    if len(parts) > CARD_LESSONS:
        parts[CARD_LESSONS:] = [f"외 {len(parts) - CARD_LESSONS}개 수업"]
    size = f" · 한 번에 {SESSION_SIZE}문제씩" if word_count > SESSION_SIZE else ""
    embed = discord.Embed(
        title="🔁 오늘의 수업 복습",
        description=(
            f"{' · '.join(parts)}\n단어 **{word_count}개**{size}\n\n"
            "문제는 **나에게만** 보이고, 멈췄다가 다시 눌러도 이어져요.\n"
            f"끝까지 풀면 {reward_text(LESSON_POINTS, LESSON_EXP)} (하루 한 번)"
        ),
        color=COLOR_LESSON,
    )
    embed.set_footer(text=finishers_text(0))
    return embed


def lessons_cog(interaction: discord.Interaction) -> Lessons | None:
    cog = interaction.client.get_cog(COG_NAME)  # type: ignore[attr-defined]
    return cog if isinstance(cog, Lessons) else None


class StartButton(discord.ui.DynamicItem[discord.ui.Button], template=r"lesson:start:(?P<id>\d+)"):
    """[복습 시작] → 나에게만 보이는 문제"""

    def __init__(self, review_id: int) -> None:
        super().__init__(
            discord.ui.Button(
                label="복습 시작", emoji="🔁", style=discord.ButtonStyle.success,
                custom_id=f"lesson:start:{review_id}",
            )
        )
        self.review_id = review_id

    @classmethod
    async def from_custom_id(
        cls, interaction: discord.Interaction, item: discord.ui.Button, match: re.Match[str]
    ) -> StartButton:
        return cls(int(match["id"]))

    async def callback(self, interaction: discord.Interaction) -> None:
        cog = lessons_cog(interaction)
        if cog is not None:
            await run_safely(interaction, "수업 복습 시작", cog.start_review(interaction, self.review_id))


class LessonWordSelect(discord.ui.DynamicItem[discord.ui.Select], template=r"lesson:word:(?P<id>\d+)"):
    """수업 카드의 [📚 수어 그림 보기] 메뉴 → 고른 단어 카드를 나에게만"""

    def __init__(self, lesson_id: int, options: list[discord.SelectOption]) -> None:
        super().__init__(
            discord.ui.Select(
                custom_id=f"lesson:word:{lesson_id}",
                placeholder="📚 단어를 골라 수어 그림 보기 (나에게만 보여요)",
                options=options,
            )
        )
        self.lesson_id = lesson_id

    @classmethod
    async def from_custom_id(
        cls, interaction: discord.Interaction, item: discord.ui.Select, match: re.Match[str]
    ) -> LessonWordSelect:
        return cls(int(match["id"]), list(item.options))

    async def callback(self, interaction: discord.Interaction) -> None:
        cog = lessons_cog(interaction)
        if cog is not None and self.item.values:
            await run_safely(interaction, "수업 단어 보기", cog.show_word(interaction, int(self.item.values[0])))


DYNAMIC_ITEMS = (StartButton, LessonWordSelect)


def word_option(word: Row) -> discord.SelectOption:
    return discord.SelectOption(
        label=word_label(word)[:100],
        value=str(word["word_id"]),
        description=summarize(word["meaning"], 90)[:100] or None,
    )


# ── 수업 미리보기 (선생님) ──────────────────────────────────────
class LessonDraftView(discord.ui.View):
    """올리기 전 확인 화면. 뜻이 여럿인 단어를 하나씩 고르고, 다 고르면 [올리기] 가 열립니다."""

    def __init__(
        self,
        cog: Lessons,
        channel: discord.TextChannel,
        title: str,
        terms: list[tuple[str, list[Row]]],
        excluded: list[str],
    ) -> None:
        super().__init__(timeout=DRAFT_TIMEOUT)
        self.cog = cog
        self.channel = channel
        self.lesson_title = title
        self.terms = terms
        self.excluded = excluded  # 사전에 없거나 보여 줄 자료가 없는 말
        self.chosen: dict[int, Row] = {i: rows[0] for i, (_, rows) in enumerate(terms) if len(rows) == 1}
        self.edit: Any = None  # 이 메시지를 고치는 가장 최근 방법 (처음 토큰은 15분이면 끝남)
        self.finished = False
        self._rebuild()

    @property
    def pending(self) -> int | None:
        """아직 뜻을 고르지 않은 첫 단어의 자리."""
        return next((i for i in range(len(self.terms)) if i not in self.chosen), None)

    def words(self) -> list[Row]:
        """적은 순서대로. (다른 말로 적었어도 같은 단어면 한 번만)"""
        unique = {int(self.chosen[i]["word_id"]): self.chosen[i] for i in sorted(self.chosen)}
        return list(unique.values())

    def _rebuild(self) -> None:
        self.clear_items()
        if self.pending is not None:
            term, rows = self.terms[self.pending]
            select: discord.ui.Select[LessonDraftView] = discord.ui.Select(
                placeholder=f"❓ '{term}' 의 뜻을 골라 주세요"[:150],
                options=[word_option(row) for row in rows[:25]],
            )

            async def picked(interaction: discord.Interaction) -> None:
                await run_safely(interaction, "수업 단어 고르기", self._pick(interaction, int(select.values[0])))

            select.callback = picked  # type: ignore[method-assign]
            self.add_item(select)
        self.confirm.disabled = self.pending is not None
        self.add_item(self.confirm)
        self.add_item(self.cancel)

    def embed(self) -> discord.Embed:
        lines = []
        if self.chosen:
            lines.append("✅ " + " · ".join(f"**{word_label(word)}**" for word in self.words()))
        if self.pending is not None:
            left = len(self.terms) - len(self.chosen)
            term, rows = self.terms[self.pending]
            more = f" (고를 단어 {left}개)" if left > 1 else ""
            lines.append(f"❓ **{plain(term)}** — 뜻이 {len(rows)}개 있어요. 아래에서 골라 주세요.{more}")
        if self.excluded:
            lines.append(f"⚠️ 사전에 없거나 보여 줄 사진 · 영상이 없어 빼고 올려요: {', '.join(plain(t) for t in self.excluded)}")
        today = now_kst().date()
        days = " · ".join(short_date(day) for day in review_dates(today))
        lines.append(f"📅 복습: {days} 낮 {REVIEW_HOUR}시, {self.channel.mention}")
        return discord.Embed(
            title=f"📚 {plain(lesson_label(self.lesson_title, today))} — 이렇게 올릴까요?",
            description="\n\n".join(lines), color=COLOR_LESSON,
        )

    async def _pick(self, interaction: discord.Interaction, word_id: int) -> None:
        before, shown = dict(self.chosen), list(self.children)
        if self.pending is not None:
            row = next((r for r in self.terms[self.pending][1] if int(r["word_id"]) == word_id), None)
            if row is not None:
                self.chosen[self.pending] = row
        self._rebuild()
        try:
            await interaction.response.edit_message(embed=self.embed(), view=self)
        except discord.HTTPException:
            self.chosen = before
            self.confirm.disabled = self.pending is not None
            restore_items(self, shown)
            raise
        self.edit = interaction.edit_original_response

    async def _close(self, interaction: discord.Interaction, **edit: Any) -> bool:
        """버튼을 거둡니다. 먼저 누른 한 번만 True. (응답이 실패하면 다시 누를 수 있게 둡니다)"""
        if self.finished:
            return False
        self.finished = True
        try:
            await interaction.response.edit_message(view=None, **edit)
        except discord.HTTPException:
            self.finished = False
            raise
        self.stop()
        return True

    @discord.ui.button(label="올리기", emoji="📢", style=discord.ButtonStyle.success)
    async def confirm(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await run_safely(interaction, "수업 등록", self._publish(interaction))

    async def _publish(self, interaction: discord.Interaction) -> None:
        if self.pending is not None or not await self._close(interaction):
            return
        try:
            message = await self.cog.publish_lesson(self.channel, self.lesson_title, self.words())
        except discord.Forbidden:
            await interaction.edit_original_response(embed=discord.Embed(
                title="이 채널에 글을 올릴 수 없어요 😢",
                description=f"{self.channel.mention} 에서 봇의 권한을 확인한 뒤 다시 등록해 주세요. 등록된 것은 없어요.",
                color=COLOR_WRONG,
            ))
            return
        await interaction.edit_original_response(embed=discord.Embed(
            title="✅ 수업을 등록했어요",
            description=(
                f"[채널에 올린 글 보기]({message.jump_url})\n"
                "잘못 올렸다면 `/수업현황` 에서 취소할 수 있어요."
            ),
            color=COLOR_LESSON,
        ))

    @discord.ui.button(label="취소", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        done = discord.Embed(title="취소했어요", description="아무것도 올리지 않았어요. 🙆", color=COLOR_NEUTRAL)
        await run_safely(interaction, "수업 등록 취소", self._close(interaction, embed=done))

    async def on_timeout(self) -> None:
        if self.finished or self.edit is None:
            return
        self.finished = True
        with contextlib.suppress(discord.HTTPException):
            await self.edit(
                embed=discord.Embed(
                    title="⌛ 시간이 지나 취소했어요", description="아무것도 올리지 않았어요.", color=COLOR_NEUTRAL,
                ),
                view=None,
            )


# ── 복습 문제 (학생) ────────────────────────────────────────────
class LessonChoice(discord.ui.Button["LessonQuizView"]):
    def __init__(self, quiz: LessonQuizView, word: Row, question: int) -> None:
        super().__init__(label=str(word["word_name"])[:80], style=discord.ButtonStyle.secondary, row=0)
        self.quiz = quiz  # 다음 문제로 넘어가면 self.view 는 None 이 되므로 따로 들고 있습니다
        self.word_id = int(word["word_id"])
        self.question = question  # 몇 번째 문제의 보기인지 (늦게 도착한 이전 문제의 클릭을 거름)

    async def callback(self, interaction: discord.Interaction) -> None:
        await run_safely(interaction, "수업 복습 채점", self.quiz.answer(interaction, self))


class LessonQuizView(discord.ui.View):
    """
    한 메시지 안에서 문제 → 채점 → 다음 문제로 이어집니다. 본인에게만 보입니다.
    답은 고를 때마다 저장되므로, 창을 닫아도 [복습 시작] 으로 이어 풀 수 있습니다.
    """

    def __init__(
        self,
        cog: Lessons,
        *,
        user_id: int,
        review_id: int,
        goal: int,
        questions: list[Row],
        lesson_words: list[Row],
        fillers: list[Row],
        more: int,
        post: discord.Message | None,
    ) -> None:
        super().__init__(timeout=QUIZ_TIMEOUT)
        self.cog = cog
        self.user_id = user_id
        self.review_id = review_id
        self.goal = goal
        self.questions = questions
        self.lesson_words = lesson_words
        self.fillers = fillers
        self.more = more  # 이번에 내지 않은 단어 수
        self.post = post  # 채널의 복습 글 (푼 사람 수를 고칠 때 씀)
        self.index = 0
        self.correct = 0
        self.unsaved = 0
        self.noted = 0  # 이번에 틀려서 오답노트에 담은 수
        self.choices: dict[int, Row] = {}  # 지금 문제의 보기
        self.phase = "ask"     # ask(고르는 중) → scored(채점함) → loading(다음 문제 준비) → ask
        self.embed = discord.Embed()
        self.edit: Any = None  # 이 메시지를 고치는 가장 최근 방법 (시간이 지났을 때 씀)

    # ── 문제 그리기 ─────────────────────────────────────────────
    async def render(self, index: int) -> tuple[discord.Embed, str | None, Photo | None]:
        """index 번째 문제로 화면을 바꿉니다. 정답이 드러나는 정보(단어명 · 분류 · 사전 주소)는 넣지 않습니다."""
        word = self.questions[index]
        embed = discord.Embed(
            title=f"🔁 수업 복습 {index + 1}/{len(self.questions)}",
            description="이 수어 동작은 어떤 뜻일까요?\n천천히 보고 아래에서 골라 주세요!",
            color=COLOR_QUIZ,
        )
        content = set_media(embed, word)
        photo = await self.cog.attach_photo(embed, word)
        self.clear_items()
        choices = build_choices(word, self.lesson_words, self.fillers, self.cog.rng)
        for choice in choices:
            self.add_item(LessonChoice(self, choice, index))
        self.choices = {int(choice["word_id"]): choice for choice in choices}
        for button in link_buttons(video_url=word["video_url"], row=1):
            self.add_item(button)
        self.index = index
        self.embed = embed
        self.phase = "ask"
        return embed, content, photo

    def _paint(self, chosen: LessonChoice | None) -> None:
        """정답(초록)과 내가 고른 오답(빨강)을 표시하고 잠급니다. chosen 이 없으면 처음 상태로 되돌립니다."""
        answer_id = int(self.questions[self.index]["word_id"])
        for item in self.children:
            if isinstance(item, LessonChoice):
                item.disabled = chosen is not None
                item.style = discord.ButtonStyle.secondary
                if chosen is not None and item.word_id == answer_id:
                    item.style = discord.ButtonStyle.success
                elif item is chosen:
                    item.style = discord.ButtonStyle.danger

    # ── 채점 ────────────────────────────────────────────────────
    async def answer(self, interaction: discord.Interaction, chosen: LessonChoice) -> None:
        if self.phase != "ask" or chosen.question != self.index:
            with contextlib.suppress(discord.HTTPException, discord.InteractionResponded):
                await interaction.response.defer()
            return
        self.phase = "scored"
        self._paint(chosen)
        try:
            # 3초 안에 먼저 응답합니다. (DB 가 느려도 상호작용이 만료되지 않게)
            await interaction.response.edit_message(view=self)
        except discord.HTTPException:
            self._paint(None)  # 아직 아무것도 기록하지 않았으니 다시 고를 수 있게 둡니다
            self.phase = "ask"
            raise
        self.edit = interaction.edit_original_response

        word = self.questions[self.index]
        is_correct = chosen.word_id == int(word["word_id"])
        result = await self.cog.record_answer(self, word, is_correct)
        self.correct += is_correct
        self.unsaved += result is None
        self.noted += result is not None and result.recorded and not is_correct

        if is_correct:
            self.embed.title = f"🎉 정답이에요! — {word_label(word)}"
            self.embed.description = "눈썰미가 대단하시네요 👏"
        else:
            self.embed.title = f"😅 아쉬워요! — 정답은 {word_label(word)}"
            self.embed.description = f"고르신 답은 **{chosen.label}** 였어요. 손 모양을 한 번 더 따라 해 봐요! 💪"
        self.embed.color = COLOR_CORRECT if is_correct else COLOR_WRONG
        if result is None:
            self.embed.description += "\n⚠️ 이 답은 저장하지 못했어요."
        elif not result.recorded:
            self.embed.description += "\n이미 답한 단어라 기록은 처음 답 그대로예요."
        elif not is_correct:
            self.embed.description += "\n📒 오답노트에 담았어요. `/복습퀴즈` 로 다시 도전할 수 있어요."
        elif result.resolved:
            self.embed.description += "\n📒 전에 틀렸던 단어예요. 이번에 맞혀서 오답노트에서 뺐어요."

        self.embed.clear_fields()
        self.embed.url = secure_url(row_get(word, "detail_url")) or None
        add_full_text_field(self.embed, "✋ 수어 설명", word["meaning"])
        for button in link_buttons(detail_url=row_get(word, "detail_url"), row=1):
            self.add_item(button)
        self.add_item(save_button(int(word["word_id"]), row=1))
        picked = self.choices[chosen.word_id]
        if not is_correct and has_quiz_media(picked):
            self.add_item(compare_button(chosen.word_id, picked["word_name"], row=2))

        # 창을 둘 띄웠다면 이 창에 문제가 남아 있어도 다른 창에서 이미 풀어 여기서 끝날 수 있습니다.
        finished = result is not None and result.finished
        if self.index + 1 < len(self.questions) and not finished:
            following: discord.ui.Button[LessonQuizView] = discord.ui.Button(
                label="다음 문제", emoji="▶️", style=discord.ButtonStyle.primary, row=3
            )
            following.callback = self._on_next  # type: ignore[method-assign]
            self.add_item(following)
        else:
            self.embed.add_field(name="🏁 복습 끝!", value=self._summary(result), inline=False)
            if self.noted:  # 이번에 틀린 단어가 있으면 이어서 복습할 수 있게 (문제는 오답노트 전체에서 나옵니다)
                self.add_item(review_button("오답노트 복습하기", new_message=True, primary=True, row=3))
            self.stop()
        try:
            await send_with_media_fallback(interaction.edit_original_response, embed=self.embed, view=self)
        finally:
            if finished:  # 결과 화면을 못 고쳤어도 기록은 끝났으므로 채널의 인원수는 고칩니다
                await self.cog.update_finishers(self.post, self.review_id)

    def _summary(self, result: LessonAnswer | None) -> str:
        lines = [f"이번에 {self.index + 1}문제 중 **{self.correct}개**를 맞혔어요."]
        if self.unsaved:
            lines.append(f"⚠️ 저장하지 못한 답이 {self.unsaved}개 있어요. {RESUME_HINT}")
        elif result is not None and result.granted:
            lines.append(f"✨ {reward_text(LESSON_POINTS, LESSON_EXP, bold=True)}")
        elif result is not None and result.finished:
            lines.append("오늘의 수업 복습 보상은 이미 받아서 학습 기록만 남겼어요.")
        if self.more and not self.unsaved:
            lines.append(f"단어가 {self.more}개 더 있어요. {RESUME_HINT}")
        return "\n".join(lines)

    # ── 다음 문제 ───────────────────────────────────────────────
    async def _on_next(self, interaction: discord.Interaction) -> None:
        await run_safely(interaction, "수업 복습 다음 문제", self.advance(interaction))

    async def advance(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer()
        if self.phase != "scored":  # [다음 문제] 를 연달아 눌러도 한 문제만 넘어갑니다
            return
        self.phase = "loading"
        self.edit = interaction.edit_original_response
        before, embed_before, shown = self.index, self.embed, list(self.children)
        try:
            embed, content, photo = await self.render(before + 1)
            await send_with_media_fallback(
                replacing_photo(interaction.edit_original_response),
                embed=embed, view=self, photo=photo, content=content,
            )
        except Exception:
            # 화면은 아직 앞 문제이므로 [다음 문제] 를 다시 누를 수 있게 되돌립니다
            self.index, self.embed, self.phase = before, embed_before, "scored"
            restore_items(self, shown)
            raise

    async def on_timeout(self) -> None:
        if self.edit is None:
            return
        with contextlib.suppress(discord.HTTPException):
            await self.edit(
                content=None,
                embed=discord.Embed(
                    title="⏸️ 여기까지 저장했어요", description=RESUME_HINT, color=COLOR_NEUTRAL,
                ),
                attachments=[],
                view=None,
            )


# ── 수업 취소 (선생님) ──────────────────────────────────────────
class LessonStatusView(discord.ui.View):
    """/수업현황 아래의 취소 메뉴. 고르면 확인 버튼이 나옵니다."""

    def __init__(self, cog: Lessons, guild_id: int, lessons: Sequence[tuple[int, str, date]]) -> None:
        super().__init__(timeout=STATUS_TIMEOUT)
        self.cog = cog
        self.guild_id = guild_id
        self.labels = {lesson_id: label for lesson_id, label, _ in lessons}
        self.picked: int | None = None
        self.edit: Any = None  # 이 메시지를 고치는 가장 최근 방법
        self.select: discord.ui.Select[LessonStatusView] = discord.ui.Select(
            placeholder="🗑️ 취소할 수업 고르기",
            options=[
                discord.SelectOption(label=label[:100], value=str(lesson_id), description=f"다음 복습 {short_date(day)}")
                for lesson_id, label, day in lessons
            ],
        )
        self.select.callback = self._on_select  # type: ignore[method-assign]
        self.add_item(self.select)
        self.remove_item(self.confirm)

    async def _on_select(self, interaction: discord.Interaction) -> None:
        await run_safely(interaction, "취소할 수업 고르기", self._pick(interaction, int(self.select.values[0])))

    async def _pick(self, interaction: discord.Interaction, lesson_id: int) -> None:
        before, label, shown = self.picked, self.confirm.label, list(self.children)
        self.picked = lesson_id
        for option in self.select.options:
            option.default = option.value == str(lesson_id)
        self.confirm.label = f"'{self.labels[lesson_id]}' 남은 복습 취소"[:80]
        self.remove_item(self.confirm)
        self.add_item(self.confirm)
        try:
            await interaction.response.edit_message(view=self)
        except discord.HTTPException:
            # 화면에 보이는 수업과 실제로 취소될 수업이 달라지면 안 됩니다
            self.picked, self.confirm.label = before, label
            restore_items(self, shown)
            raise
        self.edit = interaction.edit_original_response

    @discord.ui.button(label="취소", emoji="🗑️", style=discord.ButtonStyle.danger, row=1)
    async def confirm(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        if self.picked is None:
            return
        await run_safely(interaction, "수업 취소", self._cancel_lesson(interaction, self.picked))

    async def _cancel_lesson(self, interaction: discord.Interaction, lesson_id: int) -> None:
        await interaction.response.defer()
        removed = await self.cog.db.delete_lesson(lesson_id, self.guild_id)
        self.stop()
        if removed:
            log.info("🗑️ 수업 취소: guild=%s lesson=%s", self.guild_id, lesson_id)
        await interaction.edit_original_response(
            embed=discord.Embed(
                title="✅ 수업을 취소했어요" if removed else "이미 취소된 수업이에요",
                description=f"**{plain(self.labels[lesson_id])}** 의 남은 복습은 올라가지 않아요. 이미 올라간 글은 그대로 남아요.",
                color=COLOR_NEUTRAL,
            ),
            view=None,
        )

    async def on_timeout(self) -> None:
        if self.edit is not None:
            with contextlib.suppress(discord.HTTPException):
                await self.edit(view=None)


# ── Cog ─────────────────────────────────────────────────────────
class Lessons(commands.Cog, name=COG_NAME):
    def __init__(self, bot: commands.Bot, db: Database) -> None:
        self.bot = bot
        self.db = db
        self.rng = random.Random()

    async def cog_load(self) -> None:
        self.bot.add_dynamic_items(*DYNAMIC_ITEMS)
        self.review_loop.start()

    async def cog_unload(self) -> None:
        self.review_loop.cancel()
        self.bot.remove_dynamic_items(*DYNAMIC_ITEMS)

    async def attach_photo(self, embed: discord.Embed, word: Row) -> Photo | None:
        """수어 Cog 의 사진 캐시로 수형 사진을 붙입니다. (그 Cog 가 꺼져 있으면 원래 주소 그대로 둠)"""
        photos = getattr(self.bot.get_cog(SIGN_COG_NAME), "photos", None)
        return await photos.attach(embed, word_images(word)) if photos is not None else None

    # ── /수업등록 ────────────────────────────────────────────────
    @app_commands.command(
        name="수업등록",
        description=f"수업에서 배운 단어를 등록하면 {REVIEW_DAYS_TEXT}일 뒤 이 채널에 복습 문제를 올립니다.",
    )
    @app_commands.describe(
        단어들=f"쉼표로 구분해 최대 {MAX_LESSON_WORDS}개 (예: 안녕하세요, 이름, 만나다)",
        제목="수업 이름 (비우면 날짜로 표시해요 · 예: 자기소개, 이번 주 단어)",
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.cooldown(1, COOLDOWN_SECONDS)
    async def register(
        self,
        interaction: discord.Interaction,
        단어들: app_commands.Range[str, 1, 200],
        제목: app_commands.Range[str, 0, 30] = "",
    ) -> None:
        await interaction.response.defer(ephemeral=True)
        channel = interaction.channel
        if not isinstance(channel, discord.TextChannel):
            await interaction.followup.send(
                "복습 글을 올릴 **일반 텍스트 채널**에서 실행해 주세요! 📢 (스레드 · 음성 채널에는 올릴 수 없어요)",
                ephemeral=True,
            )
            return
        lacking = [name for key, name in NEEDED_PERMISSIONS.items() if not getattr(interaction.app_permissions, key)]
        if lacking:
            await interaction.followup.send(
                f"이 채널에서 봇에게 **{' · '.join(lacking)}** 권한이 없어요. 권한을 준 뒤 다시 등록해 주세요! 🔐",
                ephemeral=True,
            )
            return

        terms, excluded = await self.find_words(단어들)
        if not terms:
            await interaction.followup.send(
                "사전에서 찾은 단어가 없어요 🔍 `/수어검색` 으로 단어명을 확인한 뒤 쉼표로 구분해 적어 주세요!",
                ephemeral=True,
            )
            return
        if len(terms) > MAX_LESSON_WORDS:
            await interaction.followup.send(
                f"수업 하나에 단어는 {MAX_LESSON_WORDS}개까지예요. 지금은 {len(terms)}개라 나눠서 등록해 주세요! ✂️",
                ephemeral=True,
            )
            return

        view = LessonDraftView(self, channel, " ".join(제목.split()), terms, excluded)
        message = await interaction.followup.send(embed=view.embed(), view=view, ephemeral=True, wait=True)
        view.edit = message.edit

    async def find_words(self, text: str) -> tuple[list[tuple[str, list[Row]]], list[str]]:
        """적은 말마다 고를 수 있는 단어 목록. 보여 줄 사진 · 영상이 없는 단어는 문제로 낼 수 없어 뺍니다."""
        matched, excluded = match_terms(WordIndex(await self.db.get_word_names()), text)
        rows = await self.db.get_words_by_ids([m.word_id for t in matched for m in t.matches])
        usable = {int(row["word_id"]): row for row in rows if has_quiz_media(row)}
        terms = []
        for item in matched:
            options = [usable[m.word_id] for m in item.matches if m.word_id in usable]
            if options:
                terms.append((item.term, options))
            else:
                excluded.append(item.term)
        return terms, excluded

    async def publish_lesson(
        self, channel: discord.TextChannel, title: str, words: Sequence[Row]
    ) -> discord.Message:
        """수업을 저장하고 카드를 올립니다. 카드를 올리지 못하면 저장한 것도 되돌립니다."""
        today = now_kst().date()
        guild_id = channel.guild.id
        lesson_id = await self.db.add_lesson(
            guild_id, channel.id, title, [int(w["word_id"]) for w in words], today
        )
        view = discord.ui.View(timeout=None)
        view.add_item(LessonWordSelect(lesson_id, [word_option(w) for w in words]))
        try:
            message = await channel.send(
                embed=build_lesson_card(lesson_label(title, today), words), view=view,
                allowed_mentions=discord.AllowedMentions.none(),
            )
        except Exception:
            await self.db.delete_lesson(lesson_id, guild_id)
            raise
        log.info("📚 수업 등록: guild=%s channel=%s lesson=%s 단어 %d개", guild_id, channel.id, lesson_id, len(words))
        return message

    async def show_word(self, interaction: discord.Interaction, word_id: int) -> None:
        # 메뉴를 처음 상태로 되돌려 같은 단어를 다시 골라도 열리게 합니다. (카드 내용은 그대로)
        if interaction.message is not None:
            reset = discord.ui.View.from_message(interaction.message, timeout=None)
            reset.stop()
            await interaction.response.edit_message(view=reset)
        else:
            await interaction.response.defer()
        word = await self.db.get_word_by_id(word_id)
        send_word_card = getattr(self.bot.get_cog(SIGN_COG_NAME), "send_word_card", None)
        if word is None or send_word_card is None:
            await send_error(interaction, "지금은 이 단어를 보여 드릴 수 없어요 🥲 `/수어검색` 으로 찾아봐 주세요.")
            return
        await send_word_card(interaction, word, title=f"📚 수업 단어 : {word_label(word)}")

    # ── 복습 글 올리기 ───────────────────────────────────────────
    @tasks.loop(time=REVIEW_TIMES)
    async def review_loop(self) -> None:
        await self.post_due_reviews()

    @review_loop.before_loop
    async def _review_on_boot(self) -> None:
        await self.bot.wait_until_ready()
        await self.post_due_reviews(boot=True)  # 12시에 봇이 꺼져 있었다면 켜질 때 바로 올립니다

    async def post_due_reviews(self, now: datetime | None = None, *, boot: bool = False) -> None:
        """
        오늘 복습할 수업을 채널별로 묶어 올립니다. 이미 올린 채널은 건너뜁니다.
        boot: 봇이 켜질 때. 자리만 잡고 올리지 못한 채 꺼졌을 수 있어 그 자리를 비우고 다시 시도합니다.
        """
        now = now or now_kst()
        if now.hour < REVIEW_HOUR:
            return
        today = now.date()
        try:
            if boot:
                await self.db.release_unposted_reviews(today)
            lessons = await self.db.get_lessons_on([today - timedelta(days=days) for days in REVIEW_DAYS])
        except Exception:
            log.exception("오늘의 수업 복습을 확인하지 못했습니다. (30분 뒤 다시 시도합니다)")
            return
        posted: list[Row] = []
        for channel_id, group in groupby(lessons, key=lambda lesson: int(lesson["channel_id"])):
            try:
                posted += await self._post_review(channel_id, list(group), today)
            except Exception:  # 한 채널의 문제로 다른 채널의 복습이 빠지지 않게 합니다
                log.exception("수업 복습 글을 올리는 중 오류 (channel=%s)", channel_id)

        photos = getattr(self.bot.get_cog(SIGN_COG_NAME), "photos", None)
        if posted and photos is not None:  # 첫 문제가 바로 뜨도록, 글을 모두 올린 뒤에 사진을 받아 둡니다
            try:
                await photos.prefetch([url for word in posted for url in word_images(word)])
            except Exception:
                log.exception("수업 복습 사진을 미리 받는 중 오류")

    async def _post_review(self, channel_id: int, lessons: list[Row], today: date) -> list[Row]:
        """한 채널의 복습 글을 올리고 그 단어들을 돌려줍니다. (올리지 않았으면 빈 목록)"""
        words = [w for w in await self.db.get_words_by_ids(merge_word_ids(lessons)) if has_quiz_media(w)]
        if not words:
            return []
        review_id = await self.db.claim_lesson_review(channel_id, today, [int(w["word_id"]) for w in words])
        if review_id is None:
            return []  # 오늘 이미 올렸습니다

        view = discord.ui.View(timeout=None)
        view.add_item(StartButton(review_id))
        try:
            channel: Any = self.bot.get_channel(channel_id) or await self.bot.fetch_channel(channel_id)
            message = await channel.send(
                embed=build_review_card(lessons, len(words), today), view=view,
                allowed_mentions=discord.AllowedMentions.none(),
            )
        except (discord.Forbidden, discord.NotFound) as error:
            # 채널이 지워졌거나 권한이 없으면 다시 해도 같습니다. 자리를 남겨 오늘은 멈추고 /수업현황 에 표시합니다.
            log.warning("수업 복습 글을 올릴 수 없는 채널입니다. (channel=%s · 코드 %s)", channel_id, error.code)
            return []
        except Exception:
            await self.db.release_lesson_review(review_id)  # 잠깐의 장애 - 30분 뒤 다시 시도합니다
            raise
        await self.db.set_lesson_review_message(review_id, message.id)
        log.info("🔁 수업 복습 글: channel=%s review=%s 단어 %d개", channel_id, review_id, len(words))
        return words

    # ── 복습 풀기 ────────────────────────────────────────────────
    async def start_review(self, interaction: discord.Interaction, review_id: int) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        user_id = interaction.user.id
        review = await self.db.get_lesson_review(review_id)
        if review is not None and review["message_id"] is None and interaction.message is not None:
            # 글은 올라갔는데 그 직후 DB 가 끊겼던 경우 - 눌린 글이 바로 그 글입니다
            await self.db.set_lesson_review_message(review_id, interaction.message.id)
        word_ids = load_word_ids(review["word_ids"]) if review is not None else []
        words = [w for w in await self.db.get_words_by_ids(word_ids) if has_quiz_media(w)]
        if not words:
            await interaction.followup.send("이 복습은 더 이상 열 수 없어요 🥲 다음 복습에서 만나요!", ephemeral=True)
            return

        answered = await self.db.get_answered_word_ids(review_id, user_id)
        weak = [int(row["word_id"]) for row in await self.db.get_user_wrong_words(user_id, limit=None)]
        goal, questions = pick_questions(words, answered=answered, weak=weak, rng=self.rng)
        if not questions:
            await interaction.followup.send(
                "이 복습은 모두 풀었어요! 🎉 다음 복습도 기다려 주세요.\n틀린 단어는 `/복습퀴즈` 로 다시 풀 수 있어요.",
                ephemeral=True,
            )
            return

        unanswered = sum(int(w["word_id"]) not in answered for w in words)
        view = LessonQuizView(
            self, user_id=user_id, review_id=review_id, goal=goal, questions=questions, lesson_words=words,
            fillers=await self.db.get_random_words(FILLER_WORDS), more=unanswered - len(questions),
            post=interaction.message,
        )
        embed, content, photo = await view.render(0)
        message = await send_with_media_fallback(
            interaction.followup.send, embed=embed, view=view, photo=photo, content=content,
            ephemeral=True, wait=True,
        )
        view.edit = message.edit

    async def record_answer(self, view: LessonQuizView, word: Row, is_correct: bool) -> LessonAnswer | None:
        """답 하나를 저장합니다. 저장하지 못하면 None (문제는 계속 풀 수 있게)"""
        word_id = int(word["word_id"])
        try:
            return await self.db.record_lesson_answer(
                view.user_id, view.review_id, word_id, is_correct, now_kst().date(),
                goal=view.goal, points=LESSON_POINTS, exp=LESSON_EXP,
            )
        except Exception:
            log.exception("수업 복습 답 저장 실패 (user=%s, review=%s, word=%s)", view.user_id, view.review_id, word_id)
            return None

    async def update_finishers(self, post: discord.Message | None, review_id: int) -> None:
        """채널 글의 '지금까지 N명' 을 고칩니다. 실패해도 학생의 결과에는 영향이 없습니다."""
        if post is None or not post.embeds:
            return
        try:
            embed = post.embeds[0].copy()
            embed.set_footer(text=finishers_text(await self.db.count_lesson_finishers(review_id)))
            await post.edit(embed=embed)
        except Exception as error:
            log.warning("수업 복습 글의 인원수를 고치지 못했습니다. (review=%s · %s)", review_id, error)

    # ── /수업현황 ────────────────────────────────────────────────
    @app_commands.command(
        name="수업현황", description="최근 수업의 다음 복습 날짜와 단어별 정답률을 봅니다. (이름은 보이지 않아요)"
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.cooldown(1, COOLDOWN_SECONDS)
    async def status(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        assert interaction.guild_id is not None  # guild_only
        lessons = await self.db.get_lessons(interaction.guild_id, limit=MENU_LESSONS)
        if not lessons:
            await interaction.followup.send(
                "아직 등록한 수업이 없어요. 복습을 올릴 채널에서 `/수업등록` 으로 시작해 보세요! 📚", ephemeral=True
            )
            return

        # 오늘 12시가 지났으면 다음 복습은 내일부터 찾습니다.
        now = now_kst() - POST_GRACE
        upcoming_from = now.date() + timedelta(days=now.hour >= REVIEW_HOUR)
        embed = discord.Embed(title="📚 최근 수업", color=COLOR_LESSON)
        embed.set_footer(text=f"정답률은 {MIN_PEOPLE}명 이상 푼 단어만, 이름 없이 보여 드려요.")
        active: list[tuple[int, str, date]] = []
        hidden = 0
        for order, lesson in enumerate(lessons):
            day = date.fromisoformat(lesson["lesson_date"])
            label = lesson_label(lesson["title"], day)
            following = next_review_date(day, upcoming_from)
            if following is not None:
                active.append((int(lesson["id"]), label, following))
            if order >= STATUS_LESSONS:
                hidden += following is not None
                continue
            embed.add_field(
                name=f"{plain(label)} · {short_date(day)} 등록",
                value=await self._lesson_status(lesson, day, following, upcoming_from),
                inline=False,
            )
        if hidden:
            embed.description = f"복습이 남은 수업이 {hidden}개 더 있어요. 아래 메뉴에서 날짜를 보고 취소할 수 있어요."
        if not active:
            await interaction.followup.send(embed=embed, ephemeral=True)
            return
        view = LessonStatusView(self, interaction.guild_id, active)
        message = await interaction.followup.send(embed=embed, view=view, ephemeral=True, wait=True)
        view.edit = message.edit

    async def _lesson_status(self, lesson: Row, day: date, following: date | None, upcoming_from: date) -> str:
        channel_id, word_ids = int(lesson["channel_id"]), load_word_ids(lesson["word_ids"])
        when = f"다음 복습 {short_date(following)} 낮 {REVIEW_HOUR}시" if following else "복습 끝"
        lines = [f"<#{channel_id}> · {when}"]

        past = [d for d in review_dates(day) if d < upcoming_from]
        if past:
            last = await self.db.get_lesson_review_on(channel_id, past[-1])
            if last is None or last["message_id"] is None:
                lines.append(
                    f"⚠️ {short_date(past[-1])} 복습 글이 올라가지 않았어요. (채널 권한이나 봇 상태를 확인해 주세요)"
                )

        names = {int(w["word_id"]): w["word_name"] for w in await self.db.get_words_by_ids(word_ids)}
        stats = [
            (round(int(row["correct"]) * 100 / int(row["total"])), names[int(row["word_id"])])
            for row in await self.db.get_lesson_word_stats(channel_id, past, word_ids)
            if int(row["people"]) >= MIN_PEOPLE and int(row["word_id"]) in names
        ]
        if stats:
            lines.append("어려워한 순서: " + " · ".join(f"{name} {rate}%" for rate, name in sorted(stats)))
        else:
            lines.append("단어: " + " · ".join(names.values()))
        return "\n".join(lines)[:1024]

    # ── 공통 에러 처리 ───────────────────────────────────────────
    async def cog_app_command_error(
        self, interaction: discord.Interaction, error: app_commands.AppCommandError
    ) -> None:
        original = getattr(error, "original", error)
        if isinstance(error, app_commands.CommandOnCooldown):
            msg = COOLDOWN_MESSAGE
        elif isinstance(original, discord.NotFound) and original.code == UNKNOWN_INTERACTION:
            log.warning("만료된 상호작용 (10062): %s", interaction.command)
            return
        else:
            log.exception("수업 명령어 처리 중 오류", exc_info=error)
            msg = ERROR_MESSAGE
        await send_error(interaction, msg)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Lessons(bot, bot.db))  # type: ignore[attr-defined]
