"""
scripts/forget_users.py
회원 기록 삭제 (운영자용) - DM 으로 받은 삭제 요청 처리 · 백업을 복구한 뒤 다시 지우기

기본은 미리보기입니다. 실제로 지우려면 --yes 를 붙이세요. 지운 기록은 되돌릴 수 없습니다.

■ DM 으로 삭제 요청을 받았을 때 (서버를 나가 /내기록삭제 를 쓸 수 없는 회원 등)
    python scripts/forget_users.py --user 123456789012345678
    python scripts/forget_users.py --user 123456789012345678 --yes

■ 백업을 복구했을 때 (봇을 다시 켜기 전에)
    1. DATABASE_URL 을 복구한 DB 로 바꿉니다.
    2. 가장 최근 집 PC 백업(leemisut-YYMMDD.sqlite)을 --ledger 로 줍니다. 복구한 백업보다 나중에
       지운 사람은 복구한 DB 안의 목록에는 없기 때문입니다.
    3. 시각에는 '복구한 백업'이 만들어진 때를 KST 로 적습니다. 애매하면 조금 이른 시각을 적으세요.
    python scripts/forget_users.py --after-restore "2026-12-27 04:00" --ledger leemisut-261228.sqlite
    python scripts/forget_users.py --after-restore "2026-12-27 04:00" --ledger leemisut-261228.sqlite --yes

    마지막 백업 뒤에 지운 사람은 VM 로그에서 찾아 --user 로 지웁니다.
    journalctl -u leemisut | grep '내 기록 삭제'
"""
from __future__ import annotations

import argparse
import asyncio
import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))  # 저장소 루트의 database 를 불러오기 위해

from dotenv import load_dotenv  # noqa: E402

from database import DATABASE_URL_ENV, KST, Database  # noqa: E402


class ForgetError(RuntimeError):
    """사용자에게 그대로 보여 줄 오류."""


def parse_kst(text: str) -> str:
    """'2026-12-27 04:17' (KST) → DB 와 같은 형식의 UTC 문자열. 형식이 틀리면 ValueError."""
    return datetime.strptime(text, "%Y-%m-%d %H:%M").replace(tzinfo=KST).astimezone(timezone.utc).isoformat()


def read_ledger(path: Path) -> list[tuple[int, str]]:
    """집 PC 백업 파일에서 삭제 요청 목록을 읽습니다. (읽기 전용으로만 엽니다)"""
    if not path.is_file():
        raise ForgetError(f"백업 파일을 찾지 못했습니다: {path}")
    conn = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        rows = conn.execute("SELECT user_id, deleted_at FROM deletion_requests").fetchall()
    except sqlite3.DatabaseError as exc:
        raise ForgetError(f"삭제 요청 목록을 읽지 못했습니다: {path.name} ({exc})") from exc
    finally:
        conn.close()
    return [(int(user_id), str(deleted_at)) for user_id, deleted_at in rows]


async def restore_targets(db: Database, after: str, ledger: Path | None) -> dict[int, str]:
    """복구한 백업(after)보다 나중에 지운 사람 → {유저 ID: 지운 시각}. 그 전에 지운 사람은 백업에 없습니다."""
    entries = [(int(row["user_id"]), str(row["deleted_at"])) for row in await db.get_deletion_requests()]
    if ledger is not None:
        entries += read_ledger(ledger)
    targets: dict[int, str] = {}
    for user_id, deleted_at in entries:
        if deleted_at > after:
            targets[user_id] = max(deleted_at, targets.get(user_id, ""))
    return targets


async def forget(db: Database, targets: dict[int, str | None], *, apply: bool) -> None:
    for user_id, deleted_at in targets.items():
        counts = await db.get_user_data_counts(user_id)
        has_profile = await db.get_user(user_id) is not None
        if apply:
            await db.delete_user_data(user_id, deleted_at=deleted_at)
        print(f"  {'삭제함' if apply else '지울 예정'}: {user_id} · 기록 {sum(counts.values())}건"
              f" · 프로필 {'있음' if has_profile else '없음'}")


async def main_async(args: argparse.Namespace) -> int:
    if not os.getenv(DATABASE_URL_ENV, "").strip():
        raise ForgetError(f"{DATABASE_URL_ENV} 이 없습니다. 저장소 폴더의 .env 를 확인해 주세요.")
    db = Database(seed_mock=False)
    await db.connect()
    try:
        print(f"대상 DB: {db.describe()}")
        if args.user:
            targets: dict[int, str | None] = {user_id: None for user_id in args.user}
        else:
            targets = dict(await restore_targets(db, args.after_restore, args.ledger))
        if not targets:
            print("다시 지울 사람이 없습니다.")
            return 0
        await forget(db, targets, apply=args.yes)
    finally:
        await db.close()
    print("✅ 모두 지웠습니다." if args.yes else "미리보기입니다. 지우려면 같은 명령에 --yes 를 붙이세요.")
    return 0


def _kst_argument(text: str) -> str:
    try:
        return parse_kst(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError('"2026-12-27 04:17" 처럼 적어 주세요 (KST)') from exc


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="회원 기록 삭제 (기본은 미리보기)")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--user", type=int, action="append", metavar="ID", help="지울 디스코드 유저 ID (여러 번 가능)")
    mode.add_argument("--after-restore", type=_kst_argument, metavar="시각", help="복구한 백업이 만들어진 시각 (KST)")
    parser.add_argument("--ledger", type=Path, help="가장 최근 집 PC 백업 (.sqlite) - --after-restore 와 함께")
    parser.add_argument("--yes", action="store_true", help="실제로 지웁니다")
    args = parser.parse_args(argv)
    if args.ledger is not None and args.user:
        parser.error("--ledger 는 --after-restore 와 함께 씁니다")
    return args


def main() -> int:
    args = parse_args()
    load_dotenv(BASE_DIR / ".env")
    try:
        return asyncio.run(main_async(args))
    except ForgetError as exc:
        print(f"❌ {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
