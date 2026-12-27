"""/수어검색 - 동음이의어 후보 · 결과 없음 · 나에게만 보이는 안내."""
from __future__ import annotations

import discord

from cogs.sign_language import SearchCardView, SearchPickView, SignLanguage
from quiz_helpers import add_word, click, last, make_cog


async def search(cog: SignLanguage, name: str = "", category: str = "", interaction=None):
    interaction = interaction or click()
    await SignLanguage.search_sign.callback(cog, interaction, name, category)
    return interaction


async def suggest(cog: SignLanguage, text: str) -> list[tuple[str, str]]:
    return [(c.name, c.value) for c in await SignLanguage.word_autocomplete(cog, click(), text)]


async def two_pears(db) -> tuple[int, int]:
    food = await add_word(db, "배", category="식생활", video_url="https://example.com/a.mp4",
                          meaning="오른 주먹을 왼 손바닥 위에 올린다.")
    ship = await add_word(db, "배", category="교통", video_url="https://example.com/b.mp4",
                          meaning="두 손을 모아 앞으로 내민다.")
    return food, ship


async def test_homonyms_are_offered_one_by_one_and_open_directly(db) -> None:
    food, ship = await two_pears(db)
    await add_word(db, "배구", category="운동")
    cog = make_cog(db)
    offered = await suggest(cog, "배")
    assert {value for _, value in offered} == {f"#{food}", f"#{ship}", "배구"}
    assert any("식생활" in name and "주먹" in name for name, _ in offered)

    sent = last((await search(cog, f"#{ship}")).followup.send)
    assert sent["embed"].title.endswith("배 [교통]") and isinstance(sent["view"], SearchCardView)
    assert f"#{ship}" not in sent["embed"].description  # 번호가 아니라 단어로 안내합니다
    others = {option.value for option in sent["view"].pick_select.options}
    assert str(food) in others and str(ship) not in others


async def test_alias_is_offered_first(db) -> None:
    word_id = await add_word(db, "고맙다", aliases="감사\n감사하다")
    await add_word(db, "감사패")
    offered = await suggest(make_cog(db), "감사")
    assert offered[0][1] == f"#{word_id}" and "고맙다 (= 감사)" in offered[0][0]
    assert offered[1][1] == "감사패"


async def test_typed_homonym_menu_says_what_the_small_text_is(db) -> None:
    await two_pears(db)
    sent = last((await search(make_cog(db), "배")).followup.send)
    assert isinstance(sent["view"], SearchPickView)
    text = sent["embed"].description
    assert "이름이 같은 수어가 2개" in text and "[분야]" in text and "뜻이 아니라" in text


async def test_empty_search_is_private_from_the_start(db) -> None:
    interaction = await search(make_cog(db), "  ")
    interaction.response.defer.assert_awaited_once_with(ephemeral=True)
    assert last(interaction.followup.send)["ephemeral"] is True


async def test_no_result_removes_the_public_placeholder(db) -> None:
    """공개로 미룬 뒤 첫 안내는 ephemeral=True 여도 모두에게 보여서, 자리를 지우고 보냅니다."""
    cog = make_cog(db)
    interaction = await search(cog, "없는말")
    interaction.delete_original_response.assert_awaited_once()
    sent = last(interaction.followup.send)
    assert sent["ephemeral"] is True and "분류" not in sent["content"]
    assert "분류" in last((await search(cog, "없는말", "감정")).followup.send)["content"]

    gone = click()
    gone.delete_original_response.side_effect = discord.HTTPException(
        type("R", (), {"status": 500, "reason": "x"})(), "x"
    )
    assert "찾지 못했어요" in last((await search(cog, "없는말", interaction=gone)).followup.send)["content"]


async def test_deleted_word_number_is_explained(db) -> None:
    interaction = await search(make_cog(db), "#999999")
    interaction.delete_original_response.assert_awaited_once()
    sent = last(interaction.followup.send)
    assert "사전에 없어요" in sent["content"] and sent["ephemeral"] is True
