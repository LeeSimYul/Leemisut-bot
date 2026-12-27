"""우리 교실 표현 - 본인이 고른 수어문만, 같은 서버에서만, 이름 없이."""
from __future__ import annotations

from datetime import date

import pytest

from database import Database

TODAY = date(2026, 12, 27)
ME, OTHER = 101, 202
CLASS, ELSEWHERE = 11, 22


async def submit(db, text: str, *, user_id: int = ME, sentence_id: int = 1) -> int:
    *_, submission_id = await db.record_sentence_submission(user_id, sentence_id, text, TODAY, points=0, exp=0)
    return submission_id


@pytest.fixture
async def sdb(db):
    await db.sync_sentences([
        (1, "일상회화", "배고파요", "나 배고프다", "", 1, "", []),
        (2, "속담", "누워서 떡 먹기", "눕다 떡 먹다", "", 1, "", []),
    ])
    return db


async def texts(db, guild_id: int = CLASS, sentence_id: int = 1) -> list[str]:
    return [row["submission_text"] for row in await db.get_shared_texts(guild_id, sentence_id)]


async def test_submissions_stay_private_until_the_author_shares(sdb) -> None:
    mine = await submit(sdb, "나 배고프다")
    assert await sdb.get_shared_sentences(CLASS) == [] and await texts(sdb) == []

    assert await sdb.share_submission(OTHER, mine, CLASS) is False  # 남의 글은 실을 수 없습니다
    assert await texts(sdb) == []
    assert await sdb.share_submission(ME, mine, CLASS) is True
    assert await texts(sdb) == ["나 배고프다"]
    assert await texts(sdb, ELSEWHERE) == []  # 다른 서버에는 보이지 않습니다
    assert "user_id" not in (await sdb.get_shared_texts(CLASS, 1))[0].keys()  # 화면까지 누구 글인지 넘기지 않습니다


async def test_only_the_author_can_unshare(sdb) -> None:
    mine = await submit(sdb, "나 배고프다")
    await sdb.share_submission(ME, mine, CLASS)
    assert await sdb.unshare_submission(OTHER, mine) is False
    assert await texts(sdb) == ["나 배고프다"]
    assert await sdb.unshare_submission(ME, mine) is True
    assert await sdb.unshare_submission(ME, mine) is False and await texts(sdb) == []


async def test_list_is_newest_first_and_same_text_is_shown_once(sdb) -> None:
    for text, user, sentence in (
        ("가", ME, 1), ("나", OTHER, 1), ("가", OTHER, 1), ("다", ME, 2),
    ):
        await sdb.share_submission(user, await submit(sdb, text, user_id=user, sentence_id=sentence), CLASS)
    found = [(r["id"], r["korean_text"], r["cnt"]) for r in await sdb.get_shared_sentences(CLASS)]
    assert found == [(2, "누워서 떡 먹기", 1), (1, "배고파요", 2)]
    assert await texts(sdb) == ["나", "가"]


async def test_manager_takes_down_every_copy_but_only_in_their_server(sdb) -> None:
    first, second, far = [await submit(sdb, "나쁜 말", user_id=user) for user in (ME, OTHER, ME)]
    kept = await submit(sdb, "좋은 말")
    elsewhere = await submit(sdb, "나쁜 말", sentence_id=2)
    await sdb.share_submission(ME, elsewhere, CLASS)
    for user, item, guild in ((ME, first, CLASS), (OTHER, second, CLASS), (ME, far, ELSEWHERE), (ME, kept, CLASS)):
        await sdb.share_submission(user, item, guild)
    await sdb.unshare_submission(ME, first)  # 고르는 사이 한 사람이 스스로 내려도 남은 글은 내려가야 합니다
    assert await sdb.take_down_shared(CLASS, 1, "나쁜 말") == 1
    assert await sdb.take_down_shared(CLASS, 1, "나쁜 말") == 0
    assert await texts(sdb) == ["좋은 말"] and await texts(sdb, ELSEWHERE) == ["나쁜 말"]
    assert await texts(sdb, CLASS, 2) == ["나쁜 말"]  # 다른 문장의 글은 그대로
    assert len(await sdb.get_my_submissions(ME)) == 4  # 기록 자체는 남습니다


async def test_withdrawing_also_withdraws_my_identical_copies(sdb) -> None:
    """같은 글은 모음에 하나로 보이므로, 하나만 내리면 '내렸어요' 라고 해 놓고 계속 보입니다."""
    first, second, far = [await submit(sdb, "나 배고프다") for _ in range(3)]
    for item, guild in ((first, CLASS), (second, CLASS), (far, ELSEWHERE)):
        await sdb.share_submission(ME, item, guild)
    assert await sdb.unshare_submission(ME, second) is True
    assert await texts(sdb) == [] and await texts(sdb, ELSEWHERE) == ["나 배고프다"]


async def test_my_submissions_show_what_is_shared(sdb) -> None:
    items = [await submit(sdb, f"글{n}") for n in range(30)]
    await submit(sdb, "남의 글", user_id=OTHER)
    await sdb.share_submission(ME, items[-1], CLASS)
    rows = await sdb.get_my_submissions(ME, limit=25)
    assert [r["submission_text"] for r in rows] == [f"글{n}" for n in range(29, 4, -1)]
    assert rows[0]["shared_guild_id"] == CLASS and rows[1]["shared_guild_id"] is None
    assert rows[0]["korean_text"] == "배고파요"

    assert [r["submission_text"] for r in await sdb.get_my_submissions(ME, limit=25, offset=25)] == [
        f"글{n}" for n in range(4, -1, -1)
    ]

    await sdb.share_submission(ME, items[0], CLASS)  # 오래된 글이라도 실은 글은 목록에 있어야 내릴 수 있습니다
    assert [r["id"] for r in await sdb.get_my_submissions(ME, limit=3)] == [items[-1], items[0], items[-2]]


async def test_deleting_my_records_removes_my_shared_expressions(sdb) -> None:
    await sdb.share_submission(ME, await submit(sdb, "내 글"), CLASS)
    await sdb.share_submission(OTHER, await submit(sdb, "남의 글", user_id=OTHER), CLASS)
    await sdb.delete_user_data(ME)
    assert await texts(sdb) == ["남의 글"]


async def test_old_database_gets_the_column_and_old_submissions_stay_private(tmp_path) -> None:
    async def rows(*statements: str) -> list:
        """DB 를 켜서 문장을 실행하고 내 제출을 읽은 뒤 끕니다. (실패해도 닫아야 테스트가 멈추지 않습니다)"""
        db = Database(tmp_path / "old.db", dsn="", seed_mock=False)
        await db.connect()
        try:
            for statement in statements:
                await db.backend.execute(statement)
            return [] if statements else await db.get_my_submissions(ME)
        finally:
            await db.close()

    await rows(
        "INSERT INTO sign_sentences (id, category, korean_text, ksl_gloss, created_at) VALUES (1, '속담', '가', '나', '')",
        "DROP TABLE sentence_submissions",
        "CREATE TABLE sentence_submissions (id INTEGER PRIMARY KEY AUTOINCREMENT, sentence_id INTEGER NOT NULL, "
        "user_id INTEGER NOT NULL, submission_text TEXT NOT NULL, created_at TEXT NOT NULL)",
        "INSERT INTO sentence_submissions (sentence_id, user_id, submission_text, created_at) VALUES (1, 101, '옛 글', '')",
    )
    for _ in range(2):  # 여러 번 켜도 안전합니다
        assert [(r["submission_text"], r["shared_guild_id"]) for r in await rows()] == [("옛 글", None)]
