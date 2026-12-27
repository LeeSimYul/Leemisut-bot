"""ops/watch.py - 하트비트 · DB · 백업 · 복원 연습 감시. 판정(evaluate)은 순수 함수라 시각을 고정해 시험합니다."""
from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from ops import watch as module
from ops.paths import backup_root, guard_dir
from ops.watch import Observation, WatchState, evaluate, load_state, save_state

DB_NOW = datetime(2026, 12, 13, 3, 0, tzinfo=timezone.utc)  # 12:00 KST
NOW = DB_NOW  # PC 시계 (테스트마다 바꿔 봄)


def obs(beat_age: timedelta | None = timedelta(minutes=2), *, db_ok: bool = True,
        db_now: datetime = DB_NOW, backup_age: timedelta | None = timedelta(hours=8),
        drill_age: timedelta | None = timedelta(days=3), drill_ok: bool | None = True,
        now: datetime = NOW, pc_offline: bool = False) -> Observation:
    return Observation(
        db_ok=db_ok,
        db_now=db_now if db_ok else None,
        last_beat=(db_now - beat_age) if (db_ok and beat_age is not None) else None,
        has_health_row=db_ok and beat_age is not None,
        newest_backup_at=(now - backup_age) if backup_age is not None else None,
        last_drill_at=(now - drill_age) if drill_age is not None else None,
        drill_ok=drill_ok,
        db_error=None if db_ok else "ConnectionRefusedError",
        pc_offline=pc_offline,
    )


@pytest.fixture(autouse=True)
def online(monkeypatch: pytest.MonkeyPatch) -> None:
    """테스트는 진짜 인터넷 확인을 하지 않습니다 (기본: 집 PC 는 온라인)."""
    monkeypatch.setattr(module, "internet_reachable", lambda: True, raising=False)


def titles(alerts: list[Any]) -> list[tuple[str, str]]:
    return [(a.level, a.title) for a in alerts]


def test_fresh_beat_quiet() -> None:
    state, alerts = evaluate(WatchState(), obs(timedelta(minutes=2)), NOW)
    assert alerts == []
    assert state == WatchState()


def test_one_missed_beat_is_not_stale() -> None:
    from utils.runtime import HEARTBEAT_MINUTES

    assert module.STALE_AFTER > timedelta(minutes=2 * HEARTBEAT_MINUTES)
    assert evaluate(WatchState(), obs(timedelta(minutes=12)), NOW)[1] == []


def test_stale_beat_high_once() -> None:
    state, alerts = evaluate(WatchState(), obs(timedelta(minutes=13)), NOW)
    assert titles(alerts) == [("high", "소식이 끊겼어요")]
    assert alerts[0].detail == "마지막 소식 11:47 KST (13분 전)"

    later = NOW + timedelta(hours=1)
    state2, alerts2 = evaluate(state, obs(timedelta(minutes=73), db_now=DB_NOW + timedelta(hours=1),
                                          now=later), later)
    assert alerts2 == []
    assert state2.down_since == state.down_since


def test_stale_realert_after_6h() -> None:
    state, _ = evaluate(WatchState(), obs(timedelta(minutes=13)), NOW)
    later = NOW + timedelta(hours=6, minutes=1)
    _, alerts = evaluate(state, obs(timedelta(hours=6, minutes=14), db_now=later, now=later), later)
    assert titles(alerts) == [("high", "소식이 끊겼어요")]


def test_recovery_medium() -> None:
    state, _ = evaluate(WatchState(), obs(timedelta(minutes=13)), NOW)  # 마지막 소식 11:47
    later = NOW + timedelta(minutes=30)
    state2, alerts = evaluate(state, obs(timedelta(minutes=1), db_now=later, now=later), later)
    assert titles(alerts) == [("medium", "다시 살아났어요")]
    assert alerts[0].detail == "끊긴 시간 42분"  # 11:47 → 12:29
    assert state2.down_since is None
    assert "stale" not in state2.last_alert  # 다음 끊김은 바로 알림


def test_single_db_failure_quiet() -> None:
    state, alerts = evaluate(WatchState(), obs(db_ok=False), NOW)
    assert alerts == []
    assert state.db_failures == 1


def test_double_db_failure_high() -> None:
    state, _ = evaluate(WatchState(), obs(db_ok=False), NOW)
    later = NOW + timedelta(minutes=5)
    state2, alerts = evaluate(state, obs(db_ok=False, now=later), later)
    assert titles(alerts) == [("high", "Supabase 접속 실패")]
    assert alerts[0].detail == "ConnectionRefusedError"
    assert state2.db_failures == 2


def test_db_failures_hours_apart_do_not_alert() -> None:
    # 절전 · 재부팅 앞뒤로 한 번씩 실패한 것은 '연속'이 아닙니다
    state, _ = evaluate(WatchState(), obs(db_ok=False), NOW)
    later = NOW + timedelta(hours=3)
    state2, alerts = evaluate(state, obs(db_ok=False, now=later), later)
    assert alerts == []
    assert state2.db_failures == 1


def test_db_failure_window_is_twelve_minutes() -> None:
    state, _ = evaluate(WatchState(), obs(db_ok=False), NOW)
    at_12 = NOW + timedelta(minutes=12)
    _, alerts = evaluate(state, obs(db_ok=False, now=at_12), at_12)
    assert titles(alerts) == [("high", "Supabase 접속 실패")]


def test_offline_pc_is_not_a_db_failure() -> None:
    state = WatchState()
    for minutes in (0, 5, 10):
        t = NOW + timedelta(minutes=minutes)
        state, alerts = evaluate(state, obs(db_ok=False, pc_offline=True, now=t), t)
        assert alerts == []
    assert state.db_failures == 0


def test_db_failure_realert_and_reset() -> None:
    state = WatchState(db_failures=1, last_db_failure=(NOW - timedelta(minutes=5)).isoformat())
    state, first = evaluate(state, obs(db_ok=False), NOW)
    state, again = evaluate(state, obs(db_ok=False, now=NOW + timedelta(hours=1)),
                            NOW + timedelta(hours=1))
    assert len(first) == 1 and again == []
    state, ok = evaluate(state, obs(now=NOW + timedelta(hours=2)), NOW + timedelta(hours=2))
    assert ok == [] and state.db_failures == 0 and "db" not in state.last_alert


def test_no_health_row_medium_daily() -> None:
    state, alerts = evaluate(WatchState(), obs(beat_age=None), NOW)
    assert titles(alerts) == [("medium", "아직 하트비트가 없어요")]
    assert alerts[0].detail == "새 버전 배포 전이면 정상이에요"

    t23 = NOW + timedelta(hours=23)
    state, alerts = evaluate(state, obs(beat_age=None, now=t23), t23)
    assert alerts == []
    t24 = NOW + timedelta(hours=24)
    _, alerts = evaluate(state, obs(beat_age=None, now=t24), t24)
    assert titles(alerts) == [("medium", "아직 하트비트가 없어요")]


def test_backup_too_old() -> None:
    _, alerts = evaluate(WatchState(), obs(backup_age=timedelta(hours=37)), NOW)
    assert titles(alerts) == [("medium", "백업이 하루 넘게 없어요")]


def test_backup_35_hours_fine() -> None:
    assert evaluate(WatchState(), obs(backup_age=timedelta(hours=35)), NOW)[1] == []


def test_backup_missing() -> None:
    _, alerts = evaluate(WatchState(), obs(backup_age=None), NOW)
    assert titles(alerts) == [("medium", "백업이 하루 넘게 없어요")]


def test_drill_failed() -> None:
    _, alerts = evaluate(WatchState(), obs(drill_ok=False), NOW)
    assert titles(alerts) == [("medium", "복원 연습이 오래됐거나 실패했어요")]


def test_drill_too_old() -> None:
    _, alerts = evaluate(WatchState(), obs(drill_age=timedelta(days=41)), NOW)
    assert titles(alerts) == [("medium", "복원 연습이 오래됐거나 실패했어요")]


def test_pc_clock_ignored_for_beat() -> None:
    wrong_pc_clock = NOW + timedelta(hours=1)
    observation = obs(timedelta(minutes=2), now=wrong_pc_clock)
    assert evaluate(WatchState(), observation, wrong_pc_clock)[1] == []


def test_evaluate_does_not_mutate_state() -> None:
    state = WatchState()
    evaluate(state, obs(timedelta(minutes=13)), NOW)
    assert state == WatchState() and dict(state.last_alert) == {}


def test_state_roundtrip(tmp_path: Path) -> None:
    path = tmp_path / "state.json"
    state = WatchState(db_failures=1, down_since="2026-12-13T02:52:00+00:00",
                       last_alert={"stale": "2026-12-13T03:00:00+00:00"},
                       last_db_failure="2026-12-13T02:55:00+00:00")
    save_state(path, state)
    assert load_state(path) == state
    assert not path.with_name("state.json.tmp").exists()


def test_corrupt_state_file(tmp_path: Path) -> None:
    path = tmp_path / "state.json"
    path.write_text("{", encoding="utf-8")
    assert load_state(path) == WatchState()


def test_wrong_types_in_state_file(tmp_path: Path) -> None:
    path = tmp_path / "state.json"
    path.write_text(json.dumps({"db_failures": "x", "last_alert": []}), encoding="utf-8")
    assert load_state(path) == WatchState()


def test_missing_state_file(tmp_path: Path) -> None:
    assert load_state(tmp_path / "none.json") == WatchState()


# ── main: 실제 Postgres 대신 가짜 백엔드 ────────────────────────────────
class FakeReader:
    def __init__(self, row: Any = None, error: Exception | None = None) -> None:
        self.row, self.error, self.closed = row, error, False

    async def connect(self) -> None:
        if self.error is not None:
            raise self.error

    async def close(self) -> None:
        self.closed = True

    async def fetch_one(self, sql: str, params: Any = ()) -> Any:
        assert "now()" in sql and "bot_health" in sql
        return self.row


def write_backup_and_drill(created_at: datetime, drill_at: datetime, drill_ok: bool = True) -> None:
    daily = backup_root() / "daily"
    daily.mkdir(parents=True)
    (daily / f"leemisut-{created_at:%y%m%d}.manifest.json").write_text(
        json.dumps({"created_at": created_at.isoformat()}), encoding="utf-8")
    guard_dir().mkdir(parents=True, exist_ok=True)
    (guard_dir() / "drill-result.json").write_text(
        json.dumps({"ok": drill_ok, "at": drill_at.isoformat()}), encoding="utf-8")


def test_main_quiet_when_all_fresh(run: Any, monkeypatch: pytest.MonkeyPatch,
                                   fake_alert_sink: Any) -> None:
    now = datetime.now(timezone.utc)
    write_backup_and_drill(now - timedelta(hours=2), now - timedelta(days=2))
    reader = FakeReader(row={"last_beat": now - timedelta(minutes=1), "db_now": now})
    monkeypatch.setenv("KSLGUARD_READER_DSN", "postgresql://x")
    monkeypatch.setattr(module, "PostgresBackend", lambda dsn, **kw: reader)

    assert run(module.main_async()) == 0
    assert fake_alert_sink.alerts == []
    assert reader.closed
    assert load_state(guard_dir() / "state.json") == WatchState()


def test_main_connect_failure_counts(run: Any, monkeypatch: pytest.MonkeyPatch,
                                     fake_alert_sink: Any) -> None:
    now = datetime.now(timezone.utc)
    write_backup_and_drill(now - timedelta(hours=2), now - timedelta(days=2))
    reader = FakeReader(error=ConnectionRefusedError("pw-not-shown"))
    monkeypatch.setenv("KSLGUARD_READER_DSN", "postgresql://x")
    monkeypatch.setattr(module, "PostgresBackend", lambda dsn, **kw: reader)

    assert run(module.main_async()) == 1
    assert run(module.main_async()) == 1
    assert titles(fake_alert_sink.alerts) == [("high", "Supabase 접속 실패")]
    assert "pw-not-shown" not in fake_alert_sink.alerts[0].detail


def test_main_reports_the_underlying_error_type(run: Any, monkeypatch: pytest.MonkeyPatch,
                                                fake_alert_sink: Any) -> None:
    now = datetime.now(timezone.utc)
    write_backup_and_drill(now - timedelta(hours=2), now - timedelta(days=2))
    wrapped = RuntimeError("PostgreSQL 에 연결하지 못했습니다")
    wrapped.__cause__ = ConnectionRefusedError("pw-not-shown")
    monkeypatch.setenv("KSLGUARD_READER_DSN", "postgresql://x")
    monkeypatch.setattr(module, "PostgresBackend", lambda dsn, **kw: FakeReader(error=wrapped))

    run(module.main_async())
    run(module.main_async())
    assert [a.detail for a in fake_alert_sink.alerts] == ["ConnectionRefusedError"]


def test_main_offline_pc_does_not_count(run: Any, monkeypatch: pytest.MonkeyPatch,
                                        fake_alert_sink: Any) -> None:
    now = datetime.now(timezone.utc)
    write_backup_and_drill(now - timedelta(hours=2), now - timedelta(days=2))
    monkeypatch.setenv("KSLGUARD_READER_DSN", "postgresql://x")
    monkeypatch.setattr(module, "PostgresBackend",
                        lambda dsn, **kw: FakeReader(error=OSError("no route")))
    monkeypatch.setattr(module, "internet_reachable", lambda: False)

    run(module.main_async())
    run(module.main_async())
    assert fake_alert_sink.alerts == []
    assert load_state(guard_dir() / "state.json").db_failures == 0


def test_main_without_secret_counts_as_db_failure(run: Any, fake_alert_sink: Any) -> None:
    assert run(module.main_async()) == 1
    assert load_state(guard_dir() / "state.json").db_failures == 1


def test_newest_backup_reads_latest_manifest() -> None:
    daily = backup_root() / "daily"
    daily.mkdir(parents=True)
    for day, hour in (("261211", 4), ("261212", 4)):
        (daily / f"leemisut-{day}.manifest.json").write_text(
            json.dumps({"created_at": f"20{day[:2]}-{day[2:4]}-{day[4:]}T0{hour}:00:00+09:00"}),
            encoding="utf-8")
    (daily / "leemisut-261213.manifest.json").write_text("{broken", encoding="utf-8")
    assert module.newest_backup_at(backup_root()) == datetime(2026, 12, 12, 4, 0,
                                                             tzinfo=timezone(timedelta(hours=9)))


def test_drill_result_reading() -> None:
    assert module.read_drill_result(guard_dir()) == (None, None)
    guard_dir().mkdir(parents=True, exist_ok=True)
    (guard_dir() / "drill-result.json").write_text(
        json.dumps({"ok": False, "at": "2026-12-01T05:00:00+09:00"}), encoding="utf-8")
    at, ok = module.read_drill_result(guard_dir())
    assert ok is False and at is not None and at.day == 1


def test_observation_defaults() -> None:
    base = obs()
    assert replace(base, db_error="x").db_error == "x"
