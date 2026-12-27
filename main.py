"""
main.py
조교 이미숫 - 엔트리 포인트 (Cog 자동 로드 + DB 연결)

오라클 클라우드 VM 에서 systemd 서비스로 상시 가동합니다. 디스코드가 잠깐 5xx 를
돌려주거나 네트워크가 흔들려도 프로세스를 죽이지 않고, 점점 긴 간격으로 다시
접속을 시도합니다. (run_bot_forever) 서비스 재시작보다 조용하고, 끊긴 동안 쌓이는
재접속 요청도 줄어듭니다.

■ Sprint 4 안전망
  - 헬스비트: 5분마다 DB 의 bot_health 한 행을 갱신하고, HEALTHCHECK_URL 이 있으면 바깥 감시
    서비스에 '살아 있음' 핑을 보냅니다. (봇이 멈추면 핑이 끊겨 감시 서비스가 알려 줍니다)
  - 운영 알림: ALERT_WEBHOOK_URL 이 있으면 시작 · Cog 로드 실패 · DB 기록 실패를 관리 채널로 보냅니다.
  - 운영 DB 필수화: REQUIRE_DATABASE_URL=1 이면 DATABASE_URL 없이 시작하지 않습니다.
  - 명령어 동기화 가드: Cog 가 하나라도 로드에 실패하면 동기화를 건너뜁니다. (그 Cog 의
    명령어가 디스코드 목록에서 지워지지 않게) 동기화는 프로세스당 한 번만 합니다.
  - 정상 종료: systemd 의 SIGTERM 을 받으면 봇과 DB 연결을 정리하고 끝냅니다.
  - 특권 인텐트(메시지 내용 · 멤버 목록)를 쓰지 않습니다. 슬래시 명령어만으로 동작합니다.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import signal
import time
from datetime import datetime, timezone
from pathlib import Path

import discord
from aiohttp import ClientError
from discord import app_commands
from discord.ext import commands, tasks
from dotenv import load_dotenv

from database import Database, load_admin_user_ids
from utils.runtime import (
    HEARTBEAT_MINUTES,
    SEED_MOCK_WORDS_ENV,
    SYNC_COMMANDS_ENV,
    database_config_error,
    env_flag,
    ping_healthcheck,
    read_git_version,
    send_alert,
)

BASE_DIR = Path(__file__).resolve().parent
COGS_DIR = BASE_DIR / "cogs"

load_dotenv(BASE_DIR / ".env")
TOKEN = os.getenv("DISCORD_TOKEN")
DEV_GUILD_ID = os.getenv("DEV_GUILD_ID")  # (선택) 테스트 서버 ID - 설정하면 해당 서버에 즉시 동기화
DB_PATH = os.getenv("DB_PATH", str(BASE_DIR / "data" / "imisut.db"))

# ── 헬스비트 ───────────────────────────────────────────────────
HEARTBEAT_ALERT_AFTER = 3      # DB 기록이 이만큼 연속 실패하면 관리 채널로 알립니다 (약 15분)
# 이 프로세스가 켜진 시각. 재접속으로 봇 객체를 새로 만들어도 그대로 유지합니다.
PROCESS_STARTED_AT = datetime.now(timezone.utc).isoformat(timespec="seconds")
BOT_VERSION = read_git_version(BASE_DIR)
# 슬래시 명령어 동기화는 프로세스당 한 번이면 충분합니다. (같은 코드이므로)
_commands_synced = False

# ── 접속 재시도 간격 ───────────────────────────────────────────
RETRY_BASE_DELAY = 30.0        # 첫 재시도까지 기다리는 시간(초). 실패할수록 2배씩 늘립니다
RETRY_MAX_DELAY = 600.0        # 아무리 늘어나도 이 간격(10분)을 넘기지 않습니다
RETRY_COOLDOWN_DELAY = 300.0   # Cloudflare 차단(429)은 금방 풀리지 않아 최소 5분은 쉽니다
RETRY_STABLE_UPTIME = 300.0    # 이만큼(5분) 붙어 있었다면 정상 가동으로 보고 간격을 초기화합니다
# 잠시 뒤 다시 시도해 볼 만한 오류들. 토큰·인텐트처럼 사람이 고쳐야 하는 오류는 넣지 않습니다.
RETRYABLE_ERRORS: tuple[type[BaseException], ...] = (
    discord.HTTPException,     # 5xx · 429 만 재시도합니다 (_is_retryable_http 로 가립니다)
    discord.GatewayNotFound,  # 게이트웨이 주소를 못 받아온 경우
    discord.ConnectionClosed, # 게이트웨이가 예상 밖 코드로 끊은 경우
    ClientError,              # 연결 실패 · DNS 오류 등 aiohttp 쪽 문제
    OSError,                  # 네트워크가 잠깐 끊긴 경우
    TimeoutError,             # 응답이 오지 않는 경우 (asyncio.TimeoutError 와 같습니다)
)

log = logging.getLogger("imisut")


def _count_admins() -> int:
    """ADMIN_USER_IDS 에 등록된 봇 관리자 수. (값이 잘못돼 있으면 0 - Admin Cog 가 따로 막습니다)"""
    try:
        return len(load_admin_user_ids())
    except ValueError:
        return 0


class ImisutTree(app_commands.CommandTree):
    async def on_error(self, interaction: discord.Interaction, error: app_commands.AppCommandError) -> None:
        """
        우리 것이 아닌 명령어는 조용히 넘깁니다.
        같은 봇 계정을 MEE6(봇 꾸미기) 같은 다른 서비스와 함께 쓰면 그쪽 명령어(/help 등)도 이 봇에 옵니다.
        그 서비스가 대답하므로 여기서는 응답하지 않습니다.
        """
        # Cog 가 로드되지 않았다면 우리 명령어일 수 있으므로 오류로 남깁니다.
        if isinstance(error, app_commands.CommandNotFound) and not getattr(self.client, "failed_cogs", None):
            log.info("다른 서비스의 명령어라 넘어갑니다: /%s", error.name)
            return
        await super().on_error(interaction, error)


class ImisutBot(commands.Bot):
    def __init__(self) -> None:
        # 슬래시 명령어만 쓰므로 특권 인텐트(message_content · members)는 요청하지 않습니다.
        # 접두사 명령어는 쓰지 않으며, 기본 !help 도 닫아 둡니다. (멘션 접두사는 형식상 값)
        super().__init__(
            command_prefix=commands.when_mentioned,
            help_command=None,
            intents=discord.Intents.default(),
            tree_cls=ImisutTree,
        )
        self.db = Database(DB_PATH, seed_mock=env_flag(SEED_MOCK_WORDS_ENV))
        self.ready_count = 0  # on_ready 실행 횟수 (첫 접속인지 재접속인지 구분용)
        self.failed_cogs: list[str] = []  # 로드에 실패한 Cog (/상태 · 알림에 표시)
        self.version = BOT_VERSION
        self.process_started_at = PROCESS_STARTED_AT
        self.last_beat_ok: str | None = None  # 마지막으로 헬스비트를 기록한 시각 (ISO)
        self._beat_failures = 0
        self._alert_task: asyncio.Task[bool] | None = None

    async def setup_hook(self) -> None:
        """로그인 직후, 게이트웨이 접속 전에 딱 한 번 실행됩니다."""
        await self.db.connect()
        # 클라우드(PostgreSQL)인지 로컬 파일(SQLite)인지 콘솔에서 바로 알 수 있게 남깁니다.
        log.info("🗄️ DB 연결 완료: %s", self.db.describe())
        # 임베드에 띄울 수형 사진이 실제로 저장돼 있는지 확인합니다. (0개면 /수어전체동기화 를 다시)
        # image_urls 가 0 이면 아직 /수어전체동기화 전이라 대표 사진 1장만 씁니다.
        log.info(
            "🖼️ 수형 이미지: 대표 사진 %d개 · 이미지 목록(삽화) %d개 / 전체 %d개",
            await self.db.count_words_with_image(), await self.db.count_words_with_image_urls(),
            await self.db.count_words(),
        )
        if self.db.dialect == "sqlite":
            log.warning(
                "⚠️ 로컬 SQLite 로 켜졌습니다. 운영 서버라면 .env 의 DATABASE_URL 을 확인하고, "
                "REQUIRE_DATABASE_URL=1 로 이런 시작을 막아 두세요."
            )
        await self.load_cogs()
        await self.sync_commands()
        self.heartbeat.start()

    async def on_message(self, message: discord.Message) -> None:
        """글로 부르는 명령어가 없으므로 멘션 · 답장을 명령어로 풀이하지 않습니다. (멘션마다 오류 로그가 남던 것)"""

    async def load_cogs(self) -> None:
        """cogs 폴더의 .py 파일을 모두 확장으로 로드합니다. (_로 시작하는 파일 제외)"""
        for file in sorted(COGS_DIR.glob("*.py")):
            if file.stem.startswith("_"):
                continue
            extension = f"cogs.{file.stem}"
            try:
                await self.load_extension(extension)
                log.info("🧩 Cog 로드 완료: %s", extension)
            except Exception:
                self.failed_cogs.append(extension)
                log.exception("❌ Cog 로드 실패: %s", extension)

    async def sync_commands(self) -> None:
        """
        슬래시 명령어 목록을 디스코드에 올립니다.

        ⚠️ Cog 가 하나라도 로드에 실패했다면 올리지 않습니다. 이 상태로 동기화하면 실패한 Cog 의
           명령어가 디스코드 목록에서 지워져, 고쳐서 다시 켤 때까지 유저 메뉴에서 사라집니다.
           건너뛰면 디스코드에는 이전 목록이 남습니다. (그 명령어를 누르면 오류가 나지만, 고친 뒤
           다시 켜면 바로 돌아옵니다)
        """
        global _commands_synced
        if self.failed_cogs:
            log.critical(
                "🚫 Cog 로드 실패(%s)가 있어 슬래시 명령어 동기화를 건너뜁니다. "
                "로그의 오류를 고친 뒤 다시 켜 주세요.",
                ", ".join(self.failed_cogs),
            )
            return
        if not env_flag(SYNC_COMMANDS_ENV, default=True):
            log.info("⏭️ SYNC_COMMANDS=0 - 슬래시 명령어 동기화를 건너뜁니다.")
            return
        if _commands_synced:
            log.info("⏭️ 이 프로세스에서 이미 동기화했으므로 재접속 때는 건너뜁니다.")
            return
        try:
            if DEV_GUILD_ID:
                guild = discord.Object(id=int(DEV_GUILD_ID))
                self.tree.copy_global_to(guild=guild)
                synced = await self.tree.sync(guild=guild)
                scope = f"테스트 서버({DEV_GUILD_ID})"
            else:
                synced = await self.tree.sync()
                scope = "전역"
            log.info("🔗 %s 슬래시 명령어 %d개 동기화", scope, len(synced))
            _commands_synced = True
        except discord.HTTPException:
            log.exception("❌ 슬래시 명령어 동기화 실패")

    # ── 헬스비트 ───────────────────────────────────────────────
    @tasks.loop(minutes=HEARTBEAT_MINUTES)
    async def heartbeat(self) -> None:
        """
        5분마다 bot_health 를 갱신하고, 모두 정상일 때만 바깥 감시 서비스에 핑을 보냅니다.

        '모두 정상' = 디스코드에 붙어 있고 · DB 에 기록했고 · 로드 실패한 Cog 가 없음.
        하나라도 어긋나면 핑을 보내지 않으므로, 반쯤 망가진 상태도 감시 서비스가 알려 줍니다.
        """
        try:
            await self.db.record_heartbeat(
                started_at=self.process_started_at,
                version=self.version,
                admin_count=_count_admins(),
                guild_count=len(self.guilds),
                discord_py=discord.__version__,
            )
        except Exception as exc:
            self._beat_failures += 1
            log.warning(
                "💔 헬스비트를 DB 에 기록하지 못했습니다 (%d회 연속): %s",
                self._beat_failures, type(exc).__name__,
            )
            if self._beat_failures == HEARTBEAT_ALERT_AFTER:
                await send_alert(
                    f"⚠️ 이미숫: DB 에 {self._beat_failures}회 연속 기록하지 못했습니다. "
                    f"({type(exc).__name__}) Supabase 상태와 VM 네트워크를 확인해 주세요."
                )
            return

        if self._beat_failures >= HEARTBEAT_ALERT_AFTER:
            await send_alert("✅ 이미숫: DB 기록이 다시 정상으로 돌아왔습니다.")
        self._beat_failures = 0
        self.last_beat_ok = datetime.now(timezone.utc).isoformat(timespec="seconds")

        if self.is_ready() and not self.failed_cogs:
            await ping_healthcheck()

    @heartbeat.before_loop
    async def _before_heartbeat(self) -> None:
        await self.wait_until_ready()

    def status_summary(self) -> str:
        """시작 알림 · /상태 에 함께 쓰는 한 줄 요약."""
        cogs = f"Cog 실패 {len(self.failed_cogs)}개" if self.failed_cogs else "Cog 정상"
        return (
            f"버전 {self.version} · {self.db.describe()} · 서버 {len(self.guilds)}곳 · {cogs}"
        )

    async def on_ready(self) -> None:
        """
        접속이 끝날 때마다 실행됩니다. (첫 접속 + 끊겼다 붙는 재접속)

        같은 토큰으로 여러 PC·프로세스에서 봇을 켜 두면 하나의 상호작용을 여러 봇이 함께 받아
        /명령어가 10062(만료된 상호작용)로 실패합니다. 콘솔만 보고도 '지금 이 창이 어느 봇이고
        몇 번째 접속인지' 바로 알 수 있도록 신원을 또렷하게 남깁니다.
        """
        self.ready_count += 1
        user = self.user
        name = user.name if user else "이미숫"

        log.info("✨ 수어 연구학 조교 %s(이)가 성공적으로 디스코드에 접속했습니다!", name)
        log.info(
            "🆔 로그인 계정: %s (User ID: %s) · Application ID: %s",
            user,
            user.id if user else "?",
            self.application_id,
        )
        log.info(
            "🖥️ 프로세스 PID: %s · 게이트웨이 세션: %s · 참여 서버: %d곳",
            os.getpid(),
            getattr(self.ws, "session_id", "?"),
            len(self.guilds),
        )

        if self.ready_count == 1:
            alert = f"🟢 이미숫이 켜졌습니다. {self.status_summary()}"
            if self.failed_cogs:
                alert += f"\n🚫 로드 실패: {', '.join(self.failed_cogs)} (명령어 동기화를 건너뛰었습니다)"
            if self.db.dialect == "sqlite":
                alert += "\n⚠️ 로컬 SQLite 로 켜졌습니다. DATABASE_URL 을 확인해 주세요."
            # 알림이 늦어져도 접속 처리를 붙잡지 않도록 따로 보냅니다. (참조를 들고 있어야 중간에 사라지지 않습니다)
            self._alert_task = asyncio.create_task(send_alert(alert))
            log.info(
                "☝️ 봇은 한 번에 한 곳에서만 켜 주세요. 다른 PC나 터미널에서 같은 토큰으로 또 켜면 "
                "슬래시 명령어가 10062 오류로 실패할 수 있습니다."
            )
        else:
            log.warning(
                "🔁 이 프로세스에서 %d번째 접속입니다. 잠깐 끊겼다 붙은 재접속이면 정상이지만, "
                "자주 반복되면 다른 곳에서도 같은 토큰으로 봇이 켜져 있는지 확인해 주세요.",
                self.ready_count,
            )

    async def close(self) -> None:
        if self.heartbeat.is_running():
            self.heartbeat.cancel()
        try:
            await super().close()
        finally:
            await self.db.close()


def _is_retryable_http(exc: discord.HTTPException) -> bool:
    """잠시 뒤 다시 시도해 볼 만한 HTTP 오류인가? (디스코드 5xx · Cloudflare 429)"""
    return exc.status >= 500 or exc.status == 429


def _retry_delay(exc: BaseException, delay: float) -> float:
    """이번에 기다릴 시간. 요청 제한에 걸렸다면 더 오래 쉽니다."""
    if isinstance(exc, discord.HTTPException) and exc.status == 429:
        return max(delay, RETRY_COOLDOWN_DELAY)
    return delay


def _one_line(exc: BaseException, limit: int = 200) -> str:
    """
    오류 내용을 로그 한 줄로 줄입니다.

    디스코드가 JSON 대신 Cloudflare 오류 페이지를 돌려주면 그 HTML 전체가 오류 메시지에
    실려 옵니다. 그대로 찍으면 로그가 HTML로 뒤덮여 정작 필요한 줄이 묻히므로 잘라 냅니다.
    """
    try:
        text = " ".join(str(exc).split())
    except Exception:
        # 오류 메시지를 만드는 것조차 실패할 수 있습니다. 로그 때문에 재시도가 멈추면 안 됩니다.
        text = ""
    if not text:
        return type(exc).__name__
    return text if len(text) <= limit else f"{text[:limit]} …(이하 생략)"


async def run_bot_forever(shutdown: asyncio.Event | None = None) -> None:
    """
    봇을 접속시키고, 일시적인 오류로 끊기면 점점 긴 간격으로 다시 시도합니다.

    systemd 의 자동 재시작(Restart=)에만 맡기지 않는 이유가 있습니다. 재시작은 매번 새
    프로세스로 디스코드에 다시 로그인해 요청 제한·차단을 오히려 길게 만들고, 간격도 고정입니다.
    한 프로세스 안에서 점점 길게 기다리는 편이 조용하고, DB 커넥션 풀도 그대로 살아 있습니다.
    (systemd 재시작은 프로세스 자체가 죽는 사고에 대비한 바깥쪽 안전망으로 남겨 둡니다)

    토큰이 틀렸거나 특권 인텐트가 꺼져 있는 것처럼 '사람이 고쳐야 하는' 문제는
    몇 번 다시 시도해도 똑같으므로, 무엇을 고쳐야 하는지 알리고 바로 멈춥니다.

    shutdown 이벤트가 켜지면(SIGTERM) 지금 봇을 닫고, 재시도 대기 중이면 기다리지 않고 끝냅니다.
    """
    delay = RETRY_BASE_DELAY
    attempt = 0
    stop = shutdown or asyncio.Event()

    while not stop.is_set():
        attempt += 1
        bot = ImisutBot()  # 한 번 닫은 봇은 다시 쓸 수 없어 시도마다 새로 만듭니다
        started_at = time.monotonic()
        closer = asyncio.create_task(_close_on(stop, bot))
        try:
            async with bot:  # 나갈 때 bot.close() 가 불려 DB 연결까지 정리됩니다
                await bot.start(TOKEN, reconnect=True)
        except discord.LoginFailure:
            log.error(
                "❌ 디스코드가 토큰을 거부했습니다. DISCORD_TOKEN 값을 확인해 주세요. "
                "(따옴표·공백이 섞였거나 토큰을 재발급했을 수 있습니다) 재시도하지 않고 종료합니다."
            )
            raise
        except discord.PrivilegedIntentsRequired:
            # 지금은 특권 인텐트를 요청하지 않으므로 나오지 않아야 합니다. (코드를 되돌린 경우 대비)
            log.error(
                "❌ 디스코드가 특권 인텐트를 거부했습니다. 개발자 포털 → Bot → Privileged Gateway "
                "Intents 설정과 main.py 의 intents 를 확인해 주세요. 재시도하지 않고 종료합니다."
            )
            raise
        except RETRYABLE_ERRORS as exc:
            if isinstance(exc, discord.HTTPException) and not _is_retryable_http(exc):
                raise  # 401 · 403 처럼 다시 시도해도 결과가 같은 오류는 그대로 알립니다

            if time.monotonic() - started_at >= RETRY_STABLE_UPTIME:
                # 한참 정상 가동한 뒤 끊긴 경우라면 처음 간격부터 다시 셉니다.
                delay, attempt = RETRY_BASE_DELAY, 1

            wait = _retry_delay(exc, delay)
            log.warning(
                "⚠️ 디스코드 접속이 끊겼습니다(%d번째 시도). %.0f초 뒤 다시 붙어 봅니다. · %s: %s",
                attempt,
                wait,
                type(exc).__name__,
                _one_line(exc),
            )
            # 기다리는 동안 종료 신호가 오면 바로 끝냅니다.
            with contextlib.suppress(asyncio.TimeoutError):
                await asyncio.wait_for(stop.wait(), timeout=wait)
            delay = min(delay * 2, RETRY_MAX_DELAY)
        else:
            log.info("🛑 봇이 정상적으로 종료되었습니다.")
            return
        finally:
            if stop.is_set():
                # 종료 신호로 닫는 중이면 정리가 끝날 때까지 기다립니다. (중간에 끊으면 DB 가 덜 닫힙니다)
                with contextlib.suppress(Exception):
                    await closer
            else:
                closer.cancel()
    log.info("🛑 종료 신호를 받아 재접속을 멈추고 끝냅니다.")


async def _close_on(stop: asyncio.Event, bot: ImisutBot) -> None:
    """종료 신호가 오면 봇을 닫습니다. 닫히면 bot.start() 가 돌아오고 정상 종료로 끝납니다."""
    await stop.wait()
    log.info("🧹 종료 신호(SIGTERM)를 받았습니다. 봇과 DB 연결을 정리합니다…")
    await bot.close()


async def run_with_signals() -> None:
    """SIGTERM · SIGINT 를 받으면 정리하고 끝내도록 신호 처리기를 걸고 봇을 돌립니다."""
    shutdown = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, shutdown.set)
        except (NotImplementedError, RuntimeError):
            # Windows 에서는 신호 처리기를 걸 수 없습니다. (Ctrl+C 는 KeyboardInterrupt 로 처리)
            pass
    await run_bot_forever(shutdown)


def main() -> None:
    if not TOKEN:
        raise SystemExit("❌ .env 파일에 DISCORD_TOKEN이 설정되어 있지 않습니다.")
    if (problem := database_config_error()) is not None:
        raise SystemExit(problem)

    discord.utils.setup_logging(level=logging.INFO)  # discord + 우리 봇 로그를 함께 출력
    log.info("🏷️ 코드 버전: %s", BOT_VERSION)
    try:
        asyncio.run(run_with_signals())
    except KeyboardInterrupt:
        log.info("👋 종료 신호를 받아 봇을 정리했습니다.")


if __name__ == "__main__":
    main()
