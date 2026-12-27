"""
scripts/backup_db.py
조교 이미숫 - 운영 DB(Supabase PostgreSQL) 백업 (Sprint 4 · 안전망)

■ 하는 일
    1) pg_dump 로 public 스키마(봇이 쓰는 테이블 전부)를 custom 형식(-Fc) 파일로 받습니다.
    2) pg_restore --list 로 파일을 다시 읽어, 복구할 수 있는 덤프인지 확인합니다.
    3) 확인이 끝난 파일만 backups/leemisut_<시각>.dump 로 남기고, 오래된 덤프는 정리합니다.
    실패하면 ALERT_WEBHOOK_URL(관리 채널 웹훅)이 있을 때 알림을 보냅니다.

■ 실행 (저장소 폴더 · .env 에 DATABASE_URL 필요 · pg_dump 17 이상)
    venv/bin/python scripts/backup_db.py                  # 백업 + 확인 + 14일 지난 덤프 정리
    venv/bin/python scripts/backup_db.py --keep-days 30   # 보관 기간 바꾸기
    venv/bin/python scripts/backup_db.py --dry-run        # 무엇을 할지 보여 주기만
    venv/bin/python scripts/backup_db.py --verify FILE    # 덤프 목차만 확인 (복구 훈련 1단계)
    venv/bin/python scripts/backup_db.py --restore FILE --target URL
                                        # 빈 시험용 DB 에 복구하고 테이블별 행 수를 보여 줌 (복구 훈련 2단계)
    매일 자동 실행은 deploy/leemisut-backup.timer 를 쓰세요. (README '운영 → 백업')

■ 접속 주소
    - BACKUP_DATABASE_URL 이 있으면 그 주소를 그대로 씁니다.
    - 없으면 DATABASE_URL 을 쓰되, Supabase 풀러의 6543(트랜잭션 모드)은 pg_dump 와 맞지 않아
      같은 호스트의 5432(세션 모드)로 바꿉니다.
    - 비밀번호는 명령줄(다른 사용자가 ps 로 볼 수 있음)에 올리지 않고 PGPASSWORD 로만 넘깁니다.

■ 복구(--restore)는 '빈 시험용 DB' 에만 합니다
    운영 DB(DATABASE_URL 과 같은 곳)를 대상으로 주면 거부합니다. 실제 사고 때는 새 Supabase 프로젝트
    (또는 빈 DB)에 복구해 행 수를 확인한 뒤 .env 의 DATABASE_URL 을 그쪽으로 바꾸는 방식을 권합니다.

⚠️ 덤프에는 유저 포인트 · 출석 · 퀴즈 기록이 들어 있습니다. backups/ 는 git 에 올리지 않으며
   (.gitignore), 파일 권한을 소유자만 읽도록(600) 맞춥니다.
"""
from __future__ import annotations

import argparse
import asyncio
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit, urlunsplit

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))  # 저장소 루트의 utils 를 불러오기 위해

from dotenv import load_dotenv  # noqa: E402

load_dotenv(BASE_DIR / ".env")

from utils.runtime import send_alert  # noqa: E402

DEFAULT_BACKUP_DIR = BASE_DIR / "backups"
DEFAULT_KEEP_DAYS = 14
MIN_KEEP_COUNT = 3              # 보관 기간이 지나도 가장 최근 덤프 이만큼은 남깁니다 (시계가 틀려도 안전하게)
DUMP_TIMEOUT = 30 * 60          # 초 - pg_dump 가 이보다 오래 걸리면 멈춥니다
REQUIRED_PG_MAJOR = 17          # Supabase 서버가 PostgreSQL 17 - pg_dump 는 서버보다 낮으면 거부합니다
DUMP_PREFIX = "leemisut_"
DUMP_SUFFIX = ".dump"

# pg_dump(libpq) 가 모르는 접속 옵션 - Prisma · 풀러용으로 붙은 값들
_DROP_QUERY_KEYS = frozenset({"pgbouncer", "schema", "connection_limit", "statement_cache_size"})
_SUPABASE_POOLER_HINT = "pooler.supabase.com"


class BackupError(RuntimeError):
    """사람이 읽을 안내가 담긴 백업 실패."""


def dump_target(dsn: str) -> tuple[str, str | None]:
    """
    DATABASE_URL 을 pg_dump 에 넘길 주소로 바꿉니다. 반환: (비밀번호를 뺀 주소, 비밀번호)

      - postgresql+asyncpg:// 같은 드라이버 표기를 떼고 postgresql:// 로 맞춥니다.
      - Supabase 풀러 6543(트랜잭션 모드)은 같은 호스트의 5432(세션 모드)로 바꿉니다.
      - libpq 가 모르는 옵션(pgbouncer 등)을 떼고, 클라우드 주소면 sslmode=require 를 넣습니다.
    """
    raw = (dsn or "").strip()
    if not raw:
        raise BackupError("DATABASE_URL(또는 BACKUP_DATABASE_URL)이 비어 있습니다.")
    parts = urlsplit(raw)
    scheme = parts.scheme.split("+", 1)[0]
    if scheme == "postgres":
        scheme = "postgresql"
    if scheme != "postgresql":
        raise BackupError(f"PostgreSQL 주소가 아닙니다: {parts.scheme}://")

    host = parts.hostname or ""
    port = parts.port
    if port == 6543 and _SUPABASE_POOLER_HINT in host.lower():
        port = 5432

    query = [
        (key, value)
        for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if key.lower() not in _DROP_QUERY_KEYS
    ]
    is_local = host.lower() in {"localhost", "127.0.0.1", "::1", ""}
    if not is_local and not any(key.lower() == "sslmode" for key, _ in query):
        query.append(("sslmode", "require"))

    user = parts.username or ""
    host_text = f"[{host}]" if ":" in host else host
    netloc = f"{user}@{host_text}" if user else host_text
    if port:
        netloc += f":{port}"
    password = unquote(parts.password) if parts.password is not None else None
    return urlunsplit((scheme, netloc, parts.path, urlencode(query), "")), password


def redact(url: str) -> str:
    """로그에 남길 주소. (사용자 이름까지 가립니다)"""
    parts = urlsplit(url)
    host = parts.hostname or "?"
    port = f":{parts.port}" if parts.port else ""
    return f"{parts.scheme}://***@{host}{port}{parts.path}"


def pg_major_version(binary: str = "pg_dump") -> int | None:
    """pg_dump --version 의 주 버전. 설치돼 있지 않으면 None."""
    path = shutil.which(binary)
    if path is None:
        return None
    result = subprocess.run([path, "--version"], capture_output=True, text=True, check=False)
    match = re.search(r"(\d+)(?:\.\d+)?", result.stdout)
    return int(match.group(1)) if match else None


def count_table_data(listing: str) -> int:
    """pg_restore --list 목차에서 실제 데이터가 담긴 테이블 수를 셉니다."""
    return sum(1 for line in listing.splitlines() if " TABLE DATA " in line and not line.startswith(";"))


def verify_dump(path: Path) -> int:
    """덤프 목차를 읽어 복구 가능한지 확인하고, 데이터가 담긴 테이블 수를 돌려줍니다."""
    restore = shutil.which("pg_restore")
    if restore is None:
        raise BackupError("pg_restore 를 찾지 못했습니다. postgresql-client 를 설치해 주세요.")
    result = subprocess.run(
        [restore, "--list", str(path)], capture_output=True, text=True, check=False
    )
    if result.returncode != 0:
        raise BackupError(f"덤프 목차를 읽지 못했습니다: {result.stderr.strip()[:300]}")
    tables = count_table_data(result.stdout)
    if tables == 0:
        raise BackupError("덤프에 데이터가 담긴 테이블이 하나도 없습니다.")
    return tables


def restore_toc(listing: str) -> str:
    """
    복구 목차에서 새 DB 에 그대로 넣을 수 없는 항목을 뺍니다.
    - public 스키마 자체: 새 DB 에 이미 있어 'schema "public" already exists' 오류가 납니다.
    - RLS 읽기 규칙(POLICY): 집 PC 용 계정(leemisut_reader)이 새 서버에는 없어 복구가 멈춥니다.
      봇은 규칙 없이도 동작하고, 집 PC 백업은 복구 뒤 sql/reader_role.sql 로 다시 켭니다.
    """
    skip = re.compile(r" SCHEMA - public | COMMENT - SCHEMA public | POLICY public ")
    return "\n".join(line for line in listing.splitlines() if not skip.search(line + " "))


def same_database(a: str, b: str) -> bool:
    """두 주소가 같은 DB(호스트 · 포트 · DB 이름)를 가리키는지. 풀러 포트 차이는 무시합니다."""
    def key(url: str) -> tuple[str, str]:
        parts = urlsplit(dump_target(url)[0])
        return ((parts.hostname or "").lower(), parts.path.strip("/") or "postgres")
    return key(a) == key(b)


async def _count_rows(url: str, password: str | None) -> dict[str, int]:
    import asyncpg  # 봇 의존성에 포함돼 있습니다

    conn = await asyncpg.connect(url, password=password, statement_cache_size=0)
    try:
        tables = await conn.fetch(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename"
        )
        counts: dict[str, int] = {}
        for row in tables:
            name = row["tablename"]
            counts[name] = await conn.fetchval(f'SELECT COUNT(*) FROM public."{name}"')
        return counts
    finally:
        await conn.close()


def restore_dump(path: Path, target: str) -> dict[str, int]:
    """덤프를 빈 시험용 DB 에 복구하고, 복구된 테이블별 행 수를 돌려줍니다."""
    production = os.getenv("DATABASE_URL") or ""
    if production and same_database(production, target):
        raise BackupError(
            "복구 대상이 운영 DB(DATABASE_URL)와 같습니다. 빈 시험용 DB 나 새 프로젝트에 복구해 주세요."
        )
    restore = shutil.which("pg_restore")
    if restore is None:
        raise BackupError("pg_restore 를 찾지 못했습니다. postgresql-client 를 설치해 주세요.")
    verify_dump(path)
    url, password = dump_target(target)
    listing = subprocess.run(
        [restore, "--list", str(path)], capture_output=True, text=True, check=True
    ).stdout
    toc = path.with_name(path.name + ".toc")
    toc.write_text(restore_toc(listing), encoding="utf-8")
    env = os.environ.copy()
    if password:
        env["PGPASSWORD"] = password
    try:
        result = subprocess.run(
            [restore, "--no-owner", "--no-privileges", "--exit-on-error", "--no-password",
             f"--use-list={toc}", f"--dbname={url}", str(path)],
            env=env, capture_output=True, text=True, timeout=DUMP_TIMEOUT, check=False,
        )
    finally:
        toc.unlink(missing_ok=True)
    if result.returncode != 0:
        raise BackupError(f"복구 실패: {result.stderr.strip()[:500]}")
    return asyncio.run(_count_rows(url, password))


def prune_old_dumps(
    backup_dir: Path, keep_days: int, *, now: float | None = None, min_keep: int = MIN_KEEP_COUNT
) -> list[Path]:
    """보관 기간이 지난 덤프를 지웁니다. 가장 최근 min_keep 개는 날짜와 상관없이 남깁니다."""
    dumps = sorted(
        backup_dir.glob(f"{DUMP_PREFIX}*{DUMP_SUFFIX}"), key=lambda p: p.stat().st_mtime, reverse=True
    )
    cutoff = (now if now is not None else time.time()) - keep_days * 86400
    removed: list[Path] = []
    for path in dumps[min_keep:]:
        if path.stat().st_mtime < cutoff:
            path.unlink()
            removed.append(path)
    return removed


def run_dump(url: str, password: str | None, target: Path) -> None:
    """pg_dump 를 실행해 target 에 custom 형식 덤프를 만듭니다."""
    binary = shutil.which("pg_dump")
    if binary is None:
        raise BackupError(
            "pg_dump 를 찾지 못했습니다. VM 에서 sudo apt install postgresql-client 를 실행해 주세요. "
            "(README '운영 → 백업')"
        )
    major = pg_major_version()
    if major is not None and major < REQUIRED_PG_MAJOR:
        raise BackupError(
            f"pg_dump {major} 은(는) 운영 DB(PostgreSQL {REQUIRED_PG_MAJOR})보다 낮아 백업을 거부당합니다. "
            f"postgresql-client {REQUIRED_PG_MAJOR} 이상을 설치해 주세요."
        )
    env = os.environ.copy()
    if password:
        env["PGPASSWORD"] = password  # 명령줄에는 올리지 않습니다
    command = [
        binary,
        "--format=custom",
        "--schema=public",       # Supabase 내부 스키마(auth · storage 등)는 빼고 봇 테이블만
        "--no-password",         # 비밀번호를 물어보며 멈추지 않도록
        f"--file={target}",
        f"--dbname={url}",
    ]
    try:
        result = subprocess.run(
            command, env=env, capture_output=True, text=True, timeout=DUMP_TIMEOUT, check=False
        )
    except subprocess.TimeoutExpired as exc:
        raise BackupError(f"pg_dump 가 {DUMP_TIMEOUT // 60}분 안에 끝나지 않았습니다.") from exc
    if result.returncode != 0:
        message = result.stderr.strip()[:500]
        if "server version" in message:
            message += f"\n→ postgresql-client {REQUIRED_PG_MAJOR} 이상을 설치해 주세요."
        raise BackupError(f"pg_dump 실패 (코드 {result.returncode}): {message}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="운영 DB(PostgreSQL)를 백업합니다.")
    parser.add_argument("--keep-days", type=int, default=DEFAULT_KEEP_DAYS, help="덤프 보관 기간(일)")
    parser.add_argument(
        "--dir", type=Path, default=Path(os.getenv("BACKUP_DIR") or DEFAULT_BACKUP_DIR),
        help="덤프를 둘 폴더 (기본: 저장소의 backups/)",
    )
    parser.add_argument("--dry-run", action="store_true", help="무엇을 할지 보여 주기만 합니다")
    parser.add_argument("--verify", type=Path, metavar="FILE", help="이 덤프의 목차만 확인합니다")
    parser.add_argument("--restore", type=Path, metavar="FILE", help="이 덤프를 --target DB 에 복구합니다")
    parser.add_argument("--target", metavar="URL", help="복구할 빈 시험용 DB 주소 (운영 DB 는 거부)")
    parser.add_argument("--no-alert", action="store_true", help="실패해도 관리 채널에 알리지 않습니다")
    return parser.parse_args()


def backup(args: argparse.Namespace) -> Path | None:
    dsn = os.getenv("BACKUP_DATABASE_URL") or os.getenv("DATABASE_URL") or ""
    url, password = dump_target(dsn)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    final = args.dir / f"{DUMP_PREFIX}{stamp}{DUMP_SUFFIX}"

    print(f"🗄️ 백업 대상: {redact(url)} (public 스키마)")
    print(f"📁 저장 위치: {final}")
    if args.dry_run:
        print(f"🧪 --dry-run: 실제로 받지 않습니다. (보관 {args.keep_days}일 · 최소 {MIN_KEEP_COUNT}개)")
        return None

    args.dir.mkdir(parents=True, exist_ok=True)
    os.chmod(args.dir, 0o700)
    partial = final.with_name(final.name + ".partial")
    started = time.monotonic()
    try:
        run_dump(url, password, partial)
        os.chmod(partial, 0o600)
        tables = verify_dump(partial)
        partial.replace(final)  # 확인이 끝난 파일만 정식 이름으로 남깁니다
    finally:
        if partial.exists():
            partial.unlink()

    size_mb = final.stat().st_size / 1024 / 1024
    print(f"✅ 백업 완료: 테이블 {tables}개 · {size_mb:.2f}MB · {time.monotonic() - started:.0f}초")
    removed = prune_old_dumps(args.dir, args.keep_days)
    if removed:
        print(f"🧹 {args.keep_days}일 지난 덤프 {len(removed)}개를 지웠습니다.")
    return final


def main() -> int:
    args = parse_args()
    if args.restore is not None:
        if not args.target:
            print("❌ --restore 에는 --target(빈 시험용 DB 주소)이 필요합니다.")
            return 2
        try:
            counts = restore_dump(args.restore, args.target)
        except BackupError as exc:
            print(f"❌ {exc}")
            return 1
        print(f"✅ 복구 완료: 테이블 {len(counts)}개")
        for name, count in counts.items():
            print(f"   {name:<24} {count:>8,}행")
        return 0
    if args.verify is not None:
        try:
            tables = verify_dump(args.verify)
        except BackupError as exc:
            print(f"❌ {exc}")
            return 1
        print(f"✅ 복구할 수 있는 덤프입니다. 데이터가 담긴 테이블 {tables}개")
        return 0

    try:
        backup(args)
    except BackupError as exc:
        print(f"❌ 백업 실패: {exc}")
        if not args.no_alert and not args.dry_run:
            asyncio.run(send_alert(f"🚨 이미숫 DB 백업 실패: {exc}"))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
