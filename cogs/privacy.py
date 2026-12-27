"""
cogs/privacy.py
조교 이미숫 - 내 기록 삭제 (/내기록삭제)

개인정보 처리방침의 '삭제 요청'을 회원이 직접 할 수 있게 합니다. 화면은 모두 본인에게만 보입니다.

■ 지우는 것: users · quiz_logs · user_quiz_notes · user_bookmarks · sentence_submissions ·
  lesson_answers 의 내 행 전부 (우리 교실 표현에 실은 글은 sentence_submissions 에 있어 함께 사라집니다)
■ 남는 것
    - 삭제 요청 목록(deletion_requests): 유저 ID 와 지운 시각. 옛 백업을 복구했을 때 다시 지우는 데
      쓰고, 보관 기간이 지나면 이 Cog 가 하루 한 번 지웁니다.
    - 토론 스레드에 이미 올라간 수어문: 어느 메시지인지 저장하지 않아 봇이 지울 수 없습니다.
    - 백업: 보관 기간이 지나면 사라집니다. (서버 14일 · 집 PC 최대 1년)
"""
from __future__ import annotations

import logging

import discord
from discord import app_commands
from discord.ext import commands, tasks

from database import Database, Row
from utils.rewards import level_progress

log = logging.getLogger(__name__)

CONFIRM_TIMEOUT = 60.0  # 초 - 이 안에 누르지 않으면 취소합니다
COOLDOWN_SECONDS = 3.0
COOLDOWN_MESSAGE = f"조교가 조금 바빠요! {COOLDOWN_SECONDS:g}초 후에 다시 시도해 주세요 ⏱️"
POLICY_URL = "https://likeable-bucket-c21.notion.site/Discord-Bot-3d9a401b5418801c9f0afbcae52fca29"

COLOR_WARNING = discord.Color.from_rgb(231, 76, 60)
COLOR_DONE = discord.Color.from_rgb(126, 179, 255)
COLOR_NEUTRAL = discord.Color.light_grey()

THREAD_NOTICE = (
    "💬 토론 스레드에 이미 올라간 수어문은 봇이 지울 수 없어요. "
    "지우고 싶다면 운영자에게 알려 주세요. (문의처는 개인정보 처리방침에 있어요)"
)


def build_summary(user: Row | None, counts: dict[str, int]) -> str:
    """지금 저장된 내 기록 요약. (users 행이 없는 회원은 0으로 보여 줍니다)"""
    exp = user["exp"] if user else 0
    points = user["points"] if user else 0
    streak = user["streak"] if user else 0
    return (
        f"레벨 {level_progress(exp)[0]} · 포인트 {points} · 연속 출석 {streak}일\n"
        f"퀴즈 기록 {counts['quiz_logs']}건 · 오답노트 {counts['user_quiz_notes']}개 · "
        f"단어장 {counts['user_bookmarks']}개 · 제출한 수어문 {counts['sentence_submissions']}건"
        "(우리 교실 표현에 실은 글 포함) · "
        f"수업 복습 {counts['lesson_answers']}문제"
    )


def _notice(title: str, description: str, color: discord.Color) -> discord.Embed:
    return discord.Embed(title=title, description=description, color=color)


class DeleteMyRecordsView(discord.ui.View):
    """[모두 삭제] [취소]. 본인에게만 보이는 메시지라 다른 사람은 누를 수 없습니다."""

    def __init__(self, db: Database, user_id: int, *, has_submissions: bool) -> None:
        super().__init__(timeout=CONFIRM_TIMEOUT)
        self.db = db
        self.user_id = user_id
        self.has_submissions = has_submissions
        self.message: discord.WebhookMessage | None = None
        self.finished = False
        self.add_item(discord.ui.Button(label="개인정보 처리방침", emoji="📃", url=POLICY_URL))

    def _finish(self) -> None:
        self.finished = True
        for item in self.children:
            if isinstance(item, discord.ui.Button) and item.url is None:
                item.disabled = True
        self.stop()

    @discord.ui.button(label="모두 삭제", emoji="🗑️", style=discord.ButtonStyle.danger)
    async def confirm(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        if self.finished:
            return
        self._finish()
        await interaction.response.edit_message(view=self)  # 두 번 눌러도 한 번만 지우도록 먼저 잠급니다

        try:
            await self.db.delete_user_data(self.user_id)
        except Exception:
            log.exception("내 기록 삭제 실패 (user=%s)", self.user_id)
            await interaction.edit_original_response(
                embed=_notice(
                    "기록을 지우지 못했어요 😢",
                    "저장소에 문제가 생겼어요. 잠시 후 `/내기록삭제` 를 다시 열면 "
                    "남아 있는 기록을 확인하고 지울 수 있어요.",
                    COLOR_WARNING,
                ),
                view=None,
            )
            return

        # 마지막 백업 뒤에 DB 가 사라지면 이 로그가 유일한 근거입니다. (VM 로그는 4주 보관)
        log.warning("🗑️ 내 기록 삭제: user=%s", self.user_id)
        lines = ["저장된 학습 기록을 모두 지웠어요. 다시 시작하고 싶을 땐 `/오늘의수어` 부터 해 보세요."]
        if self.has_submissions:
            lines.append(THREAD_NOTICE)
        await interaction.edit_original_response(
            embed=_notice("✅ 내 기록을 모두 지웠어요", "\n\n".join(lines), COLOR_DONE), view=self
        )

    @discord.ui.button(label="취소", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        if self.finished:
            return
        self._finish()
        await interaction.response.edit_message(
            embed=_notice("취소했어요", "아무것도 지우지 않았어요. 🙆", COLOR_NEUTRAL), view=None
        )

    async def on_timeout(self) -> None:
        if self.finished:
            return
        self._finish()
        if self.message is None:
            return
        try:
            await self.message.edit(
                embed=_notice("⌛ 시간이 지나 취소했어요", "아무것도 지우지 않았어요.", COLOR_NEUTRAL),
                view=None,
            )
        except discord.HTTPException:
            pass  # 안내를 못 바꿔도 삭제는 일어나지 않았으므로 괜찮습니다


class Privacy(commands.Cog, name="개인정보"):
    def __init__(self, bot: commands.Bot, db: Database) -> None:
        self.bot = bot
        self.db = db

    async def cog_load(self) -> None:
        self.purge_old_requests.start()

    async def cog_unload(self) -> None:
        self.purge_old_requests.cancel()

    # ── 오래된 삭제 요청 정리 ────────────────────────────────────
    @tasks.loop(hours=24)
    async def purge_old_requests(self) -> None:
        try:
            removed = await self.db.purge_deletion_requests()
        except Exception:  # 다음 날 다시 시도합니다
            log.exception("오래된 삭제 요청 정리 중 오류 (봇 동작에는 영향 없음)")
            return
        if removed:
            log.info("🧹 보관 기간이 지난 삭제 요청 %d건을 지웠습니다.", removed)

    # ── /내기록삭제 ──────────────────────────────────────────────
    @app_commands.command(
        name="내기록삭제",
        description="봇에 저장된 내 학습 기록을 모두 지웁니다. (확인 버튼을 눌러야 지워져요 · 나만 보여요)",
    )
    @app_commands.checks.cooldown(1, COOLDOWN_SECONDS)
    async def delete_my_records(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)

        user_id = interaction.user.id
        user = await self.db.get_user(user_id)
        counts = await self.db.get_user_data_counts(user_id)
        if user is None and not any(counts.values()):
            await interaction.followup.send(
                embed=_notice("🗑️ 내 기록 삭제", "저장된 기록이 없어요. 지울 것이 없습니다. 🙂", COLOR_NEUTRAL),
                ephemeral=True,
            )
            return

        has_submissions = counts["sentence_submissions"] > 0
        lines = [
            build_summary(user, counts),
            "⚠️ **되돌릴 수 없어요.** 백업에는 최대 1년 남을 수 있어요.",
        ]
        if has_submissions:
            lines.append(THREAD_NOTICE)
        embed = _notice("🗑️ 내 기록을 모두 지울까요?", "\n\n".join(lines), COLOR_WARNING)
        embed.set_footer(text=f"{CONFIRM_TIMEOUT:g}초 안에 [모두 삭제] 를 누르지 않으면 취소돼요.")

        view = DeleteMyRecordsView(self.db, user_id, has_submissions=has_submissions)
        view.message = await interaction.followup.send(embed=embed, view=view, ephemeral=True, wait=True)

    # ── 공통 에러 처리 ───────────────────────────────────────────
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
            log.exception("내 기록 삭제 명령어 처리 중 오류", exc_info=error)
            msg = "앗, 조교가 잠깐 헷갈렸어요 😵 아무것도 지우지 않았어요. 잠시 후 다시 시도해 주세요!"

        try:
            if interaction.response.is_done():
                await interaction.followup.send(msg, ephemeral=True)
            else:
                await interaction.response.send_message(msg, ephemeral=True)
        except discord.HTTPException:
            log.warning("오류 안내 메시지를 보내지 못했습니다.")


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Privacy(bot, bot.db))  # type: ignore[attr-defined]
