"""scripts/backup_db.py - 백업 주소 변환 · 목차 확인 · 정리 (pg_dump 없이)"""
from __future__ import annotations

import os
import time
from pathlib import Path

import pytest

import backup_db
from backup_db import (
    BackupError,
    count_table_data,
    dump_target,
    prune_old_dumps,
    redact,
    restore_toc,
    same_database,
)


def test_dump_target_switches_supabase_pooler_to_session_port() -> None:
    url, password = dump_target(
        "postgresql+asyncpg://postgres.abcd:p%40ss@aws-0-ap-southeast-1.pooler.supabase.com:6543/postgres?pgbouncer=true"
    )
    assert password == "p@ss"                 # 비밀번호는 따로 (PGPASSWORD 로 넘김)
    assert "p%40ss" not in url and "p@ss" not in url
    assert ":5432/postgres" in url            # 트랜잭션 풀러 → 세션 풀러
    assert "pgbouncer" not in url and "sslmode=require" in url


def test_dump_target_keeps_direct_connection() -> None:
    url, password = dump_target("postgresql://postgres:pw@db.abcd.supabase.co:5432/postgres")
    assert url.startswith("postgresql://postgres@db.abcd.supabase.co:5432/postgres")
    assert password == "pw"


def test_dump_target_rejects_empty_and_other_schemes() -> None:
    with pytest.raises(BackupError):
        dump_target("")
    with pytest.raises(BackupError):
        dump_target("sqlite:///x.db")


def test_redact_hides_user() -> None:
    assert redact("postgresql://postgres.abcd@host:5432/postgres?sslmode=require") == "postgresql://***@host:5432/postgres"


def test_same_database_ignores_pooler_port() -> None:
    a = "postgresql://postgres.x:pw@aws-0.pooler.supabase.com:6543/postgres"
    b = "postgresql://postgres.x:other@aws-0.pooler.supabase.com:5432/postgres"
    assert same_database(a, b)
    assert not same_database(a, "postgresql://u:p@localhost:5432/restore_test")


LISTING = """;
; Archive created at 2026-12-19
3; 2615 2200 SCHEMA - public pg_database_owner
4123; 0 0 COMMENT - SCHEMA public pg_database_owner
215; 1259 16390 TABLE public sign_words postgres
3401; 0 16390 TABLE DATA public sign_words postgres
3402; 0 16400 TABLE DATA public users postgres
"""


def test_count_table_data_and_restore_toc() -> None:
    assert count_table_data(LISTING) == 2
    toc = restore_toc(LISTING)
    assert "SCHEMA - public" not in toc and "COMMENT - SCHEMA public" not in toc
    assert "TABLE public sign_words" in toc


def test_restore_toc_skips_policies_for_missing_roles() -> None:
    """새 서버에는 읽기 계정(leemisut_reader)이 없어, 규칙을 되살리려 하면 복구 전체가 멈춥니다."""
    listing = (
        "3535; 0 16779 ROW SECURITY public users postgres\n"
        "3544; 3256 16867 POLICY public users leemisut_reader_select postgres\n"
        "3390; 0 16779 TABLE DATA public users postgres"
    )
    toc = restore_toc(listing)
    assert "POLICY" not in toc
    assert "ROW SECURITY public users" in toc and "TABLE DATA public users" in toc


def test_prune_keeps_recent_and_minimum(tmp_path: Path) -> None:
    now = time.time()
    names = []
    for days_old in (0, 1, 20, 30, 40):
        path = tmp_path / f"leemisut_{days_old:02d}.dump"
        path.write_bytes(b"x")
        stamp = now - days_old * 86400
        os.utime(path, (stamp, stamp))
        names.append(path)
    removed = prune_old_dumps(tmp_path, keep_days=14, now=now, min_keep=3)
    # 최근 3개(0 · 1 · 20일)는 남고, 14일이 지난 나머지(30 · 40일)만 지웁니다.
    assert sorted(p.name for p in removed) == ["leemisut_30.dump", "leemisut_40.dump"]
    assert (tmp_path / "leemisut_20.dump").exists()


def test_restore_refuses_production(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://postgres.x:pw@aws-0.pooler.supabase.com:6543/postgres")
    with pytest.raises(BackupError, match="운영 DB"):
        backup_db.restore_dump(tmp_path / "x.dump", "postgresql://postgres.x:pw@aws-0.pooler.supabase.com:5432/postgres")
