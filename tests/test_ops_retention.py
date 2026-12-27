"""ops/retention.py - 일간 30개 · 월간 12개 보관. 이름 규칙에 맞지 않는 파일은 절대 지우지 않습니다."""
from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

from ops.retention import apply_retention, manifest_name, plan_retention


def daily_names(start: date, days: int) -> list[str]:
    return [f"leemisut-{start + timedelta(days=i):%y%m%d}.sqlite" for i in range(days)]


def with_manifests(names: list[str]) -> list[str]:
    return names + [manifest_name(n) for n in names]


def test_manifest_name() -> None:
    assert manifest_name("leemisut-261213.sqlite") == "leemisut-261213.manifest.json"


def test_keeps_30_daily() -> None:
    names = daily_names(date(2026, 11, 13), 31)  # 261113 ~ 261213
    plan = plan_retention(with_manifests(names), ["leemisut-261201.sqlite"])
    assert plan.delete_daily == ("leemisut-261113.sqlite", "leemisut-261113.manifest.json")
    assert plan.delete_monthly == ()


def test_ignores_foreign_files() -> None:
    names = daily_names(date(2026, 11, 1), 40)
    foreign = ["notes.txt", "leemisut-2612.sqlite", "leemisut-261101.sqlite.bak", "x.partial"]
    plan = plan_retention(names + foreign, foreign + ["leemisut-261101.sqlite"])
    deleted = set(plan.delete_daily) | set(plan.delete_monthly)
    assert deleted.isdisjoint(foreign)
    assert len(plan.delete_daily) == 10


def test_promotes_first_of_month() -> None:
    plan = plan_retention(["leemisut-261204.sqlite", "leemisut-261203.sqlite"], [])
    assert plan.promote_to_monthly == "leemisut-261203.sqlite"


def test_promotes_newest_month_only() -> None:
    plan = plan_retention(["leemisut-261130.sqlite", "leemisut-261201.sqlite"],
                          ["leemisut-261101.sqlite"])
    assert plan.promote_to_monthly == "leemisut-261201.sqlite"


def test_no_double_promote() -> None:
    plan = plan_retention(["leemisut-261203.sqlite", "leemisut-261204.sqlite"],
                          ["leemisut-261203.sqlite"])
    assert plan.promote_to_monthly is None


def test_keeps_12_monthly() -> None:
    monthly = [f"leemisut-{y:02d}{m:02d}01.sqlite" for y, m in
               [(25, 12)] + [(26, month) for month in range(1, 13)]]  # 13개
    plan = plan_retention(["leemisut-261213.sqlite"], with_manifests(monthly))
    assert plan.promote_to_monthly is None
    assert plan.delete_monthly == ("leemisut-251201.sqlite", "leemisut-251201.manifest.json")


def test_promotion_counts_toward_monthly_limit() -> None:
    monthly = [f"leemisut-26{m:02d}01.sqlite" for m in range(1, 13)]  # 1~12월 12개, 1월 것이 가장 오래됨
    plan = plan_retention(["leemisut-270101.sqlite"], monthly)
    assert plan.promote_to_monthly == "leemisut-270101.sqlite"
    assert plan.delete_monthly == ("leemisut-260101.sqlite",)


def test_empty_folders() -> None:
    plan = plan_retention([], [])
    assert plan.delete_daily == () and plan.delete_monthly == () and plan.promote_to_monthly is None


def test_apply_retention_copies_and_deletes(tmp_path: Path) -> None:
    daily, monthly = tmp_path / "daily", tmp_path / "monthly"
    daily.mkdir()
    monthly.mkdir()
    for name in with_manifests(daily_names(date(2026, 11, 12), 32)) + ["notes.txt"]:
        (daily / name).write_text(name, encoding="utf-8")
    (monthly / "leemisut-261101.sqlite").write_text("nov", encoding="utf-8")

    plan = plan_retention(sorted(p.name for p in daily.iterdir()),
                          sorted(p.name for p in monthly.iterdir()))
    apply_retention(tmp_path, plan)

    left = sorted(p.name for p in daily.iterdir())
    assert "notes.txt" in left
    assert "leemisut-261112.sqlite" not in left and "leemisut-261113.sqlite" not in left
    assert len([n for n in left if n.endswith(".sqlite")]) == 30
    assert (monthly / "leemisut-261201.sqlite").read_text(encoding="utf-8") == "leemisut-261201.sqlite"
    assert (monthly / "leemisut-261201.manifest.json").exists()
    assert (daily / "leemisut-261201.sqlite").exists()  # 승격은 복사이지 이동이 아님
