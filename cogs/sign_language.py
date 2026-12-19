"""
cogs/sign_language.py
조교 이미숫 - '오늘의 수어' · '수어 퀴즈' · '오답노트 · 복습 퀴즈' · '수어 검색' · '나만의 단어장'

관리자용 명령어(/수어동기화, /수어전체동기화, /수어삭제, /수어목록)는 cogs/admin.py 에 있습니다.

■ /오늘의수어 는 유저마다 다른 단어를 배정하고, 하루 한 번 출석 보상을 줍니다.
■ 링크 표기 원칙
   - 메시지 본문(content)에는 주소를 넣지 않습니다. 긴 URL이 그대로 보이기 때문입니다.
   - 단어 카드(/오늘의수어 · /수어검색 · 퀴즈 · 오답노트 상세)의 영상·사전 링크는 메시지 아래
     링크 버튼(🎬 수어 영상 보기 · 📖 국립국어원 사전)으로만 붙입니다. (본문 글 링크와 겹치지 않게)
     제목을 누르면 사전으로 가는 것은 그대로입니다.
   - 버튼을 붙일 수 없는 목록(/오답노트 · /수어단어장 페이지)은 단어마다 글 링크를 붙입니다.
■ 수어 설명의 HTML 문자 참조(&#8231; 등)는 보여 줄 때 글자로 바꿉니다. (clean_text)
■ 미디어 (utils/media.py)
   - 수형 이미지가 여러 장이면(API signImages · image_urls 컬럼) 순서 번호를 붙여 한 장으로 이어 붙인
     스토리보드로 보여 줍니다. 영상 캡처가 아닌 이미지(삽화)가 있으면 그것만 고릅니다. (word_images)
   - 수형 사진은 임베드 본문 아래 이미지(set_image)로 띄웁니다. 원본이 215×161 이라
     오른쪽 위 썸네일(80×80)로 줄이면 모바일에서 손 모양이 보이지 않습니다.
   - 사진은 봇이 직접 받아 첨부 파일(attachment://sign.jpg)로 올립니다. (PhotoFetcher)
     디스코드 프록시가 국립국어원 서버에서 사진을 받아 오지 못해도 보이게 하려는 것입니다.
     받은 사진은 디스크(data/cache/images/)에 영구 보관해, 두 번째부터는 국립국어원을 거치지 않습니다.
     끝내 받지 못하면 사진 칸을 비우고 '📷 사진' 안내 칸을 붙입니다.
   - 매일 자정(KST)과 봇이 켜질 때, 최근 PREFETCH_ACTIVE_DAYS 일 안에 /오늘의수어 를 쓴 유저들의
     오늘 단어 사진을 미리 받아 둡니다. (단어가 유저마다 달라서 유저 기준으로 고릅니다)
   - 국립국어원 링크(버튼 · 제목 · 글 링크)는 내보낼 때만 https 로 바꾸고, DB 원본은 그대로 둡니다.
   - 사진이 없거나 주소가 이상하면 사진 없이 설명 · 링크만 보여 줍니다.
     디스코드가 그래도 400 으로 거절하면 사진 · 링크 버튼만 빼고 한 번 더 보냅니다.
■ 정답 은닉 원칙
   사전 상세 페이지는 주소를 누르면 단어명이 보이므로 퀴즈가 끝난 뒤에만 붙입니다.
   (영상 파일 주소에는 단어명이 없어서 문제를 내는 동안에도 영상 버튼은 보여 줍니다)
■ 모든 슬래시 명령어는 시작 직후 safe_defer() 로 응답을 미룹니다.
   3초 타임아웃(10062)을 막고, 이미 응답된 상호작용이면 이중 응답 없이 조용히 끝냅니다.
   (같은 토큰으로 여러 PC·프로세스를 켜 두면 하나의 상호작용을 여러 봇이 함께 받습니다)
■ /수어검색 (스마트 검색)
   - 단어명이 정확히 같은 단어가 1개      → 바로 상세 카드 (검색어가 들어간 다른 단어는 카드 아래 메뉴로)
   - 같은 이름의 단어(동음이의어)가 여럿  → '찾으시는 의미를 선택해 주세요' + 분야별 선택 메뉴
   - 정확히 같은 단어가 없으면 다른 이름(동의어 · '감사' → '고맙다,감사')으로 한 번 더 찾습니다.
   - 검색어가 들어간 단어(부분 일치)       → 선택 메뉴 (25개씩 · 많으면 ◀ ▶ 로 넘김)
   - 0건                                  → 국립국어원 한국수어사전에서 찾아보는 링크 버튼
   메뉴에서 고른 단어 카드는 고른 사람에게만 열립니다. 메뉴는 누구나 쓸 수 있고, 페이지는 검색한 사람만 넘깁니다.
   (공용 컴포넌트: utils/paginator.py)
■ 오답노트: /수어퀴즈 · /복습퀴즈 에서 틀린 단어(시간 초과 포함)는 user_quiz_notes 에 자동으로
   쌓입니다. /오답노트 로 많이 틀린 순서대로 보고, /복습퀴즈 로 맞히면 해결(마스터)됩니다.
   /오답노트 의 '자세히 보기' 메뉴로 단어를 고르면 사진 · 설명 · 링크 카드가 나에게만 열립니다.
   /수어퀴즈 정답은 오답노트를 바꾸지 않습니다. (해결은 /복습퀴즈 로만)
■ /수어퀴즈 는 30% 확률로 오답노트의 미해결 단어를 정답으로 내는 복습 문제를 냅니다.
   풀이 결과(정답 · 오답 · 시간 초과)는 모두 quiz_logs 에 기록됩니다.
■ 퀴즈 카드·버튼·채점 결과는 명령어를 부른 본인에게만 보입니다. (ephemeral · 채널 도배 방지)
■ 보상 수치와 하루 상한선은 utils/rewards.py 한 곳에서 관리합니다.
   /수어퀴즈 · /복습퀴즈 는 상한을 따로 세며, 상한을 채운 뒤에도 풀이와 학습 기록은 계속됩니다.
■ /단어장저장 · /수어단어장 으로 나만의 단어장을 관리합니다. (본인에게만 보이는 메시지)
"""
from __future__ import annotations

import contextlib
import html
import logging
import random
import re
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from urllib.parse import quote
from datetime import date, datetime, timedelta, timezone
from datetime import time as dtime

import discord
from discord import app_commands
from discord.ext import commands, tasks

from database import QUIZ_TYPE_REVIEW, Database, Row
from utils.hangul import josa
from utils.media import (
    BUTTON_URL_LIMIT,
    PhotoFetcher,
    is_video_url,
    link_buttons,
    link_view,
    pick_images,
    secure_url,
    send_with_media_fallback,
)
from utils.paginator import PageRenderer, SignPaginatorView, page_count
from utils.rewards import (
    DAILY_EXP,
    DAILY_POINTS,
    MAX_DAILY_QUIZ_REWARDS,
    MAX_DAILY_REVIEW_REWARDS,
    REVIEW_REWARD_EXP,
    REVIEW_REWARD_POINTS,
    REWARD_EXP,
    REWARD_POINTS,
)

log = logging.getLogger(__name__)

# ── 설정값 ──────────────────────────────────────────────────────
KST = timezone(timedelta(hours=9))  # zoneinfo는 Windows에서 tzdata가 필요해서 고정 오프셋 사용
QUIZ_CHOICES = 4
QUIZ_TIMEOUT = 45  # 초 - /수어퀴즈 · /복습퀴즈 공통 제한 시간
# 보상 수치(REWARD_* · DAILY_* · REVIEW_REWARD_*)와 하루 상한선은 utils/rewards.py 에 있습니다.
SEARCH_PICK_PAGE_SIZE = 25    # /수어검색 고르기 메뉴 한 페이지 (디스코드 선택 메뉴 최대 25개)
SEARCH_VIEW_TIMEOUT = 300.0   # 초 - /수어검색 메뉴가 잠기기까지 (마지막 조작 기준)
# 결과가 없을 때 붙이는 국립국어원 한국수어사전 검색 링크 ({keyword} 자리에 검색어가 들어갑니다)
SLDICT_SEARCH_URL = "https://sldict.korean.go.kr/front/search/searchAllList.do?searchKeyword={keyword}"
BOOKMARK_PAGE_SIZE = 5  # /수어단어장 한 페이지에 보여 줄 건수
NOTES_PAGE_SIZE = 5     # /오답노트 한 페이지에 보여 줄 건수
NOTES_PAGINATOR_TIMEOUT = 180.0  # 초 - /오답노트 페이지 버튼이 잠기기까지 (마지막 조작 기준)

# /오늘의수어 사진 미리 받기: 자정 직후(날짜가 확실히 바뀐 뒤)와 봇이 켜질 때
PREFETCH_TIME = dtime(hour=0, minute=0, second=30, tzinfo=KST)
PREFETCH_ACTIVE_DAYS = 14   # 최근 이 기간에 /오늘의수어 를 쓴 유저의 오늘 단어를 미리 받습니다
PREFETCH_MAX_USERS = 500    # 한 번에 미리 받을 최대 유저 수

# 오답 복습: /수어퀴즈 에서 이 확률로 오답노트의 미해결 단어를 정답으로 냅니다.
REVIEW_PROBABILITY = 0.3
REVIEW_POOL_SIZE = 10   # 복습 후보로 볼 오답 수 (많이 틀린 → 최근에 틀린 순)
# /복습퀴즈 출제 후보 수. 이 안에서 많이 틀린 단어일수록 자주 나오도록 가중치를 줍니다.
REVIEW_QUIZ_POOL_SIZE = 30
REVIEW_NOTICE = "📒 틀린 단어는 오답노트에 담겨요. `/복습퀴즈` 로 다시 도전해 보세요!"
NOTES_EMPTY_MESSAGE = "현재 등록된 오답이 없습니다! 모든 수어 단어를 완벽히 마스터하셨네요 🎉"
SAVE_FAILED_NOTICE = (
    "⚠️ 기록을 저장하지 못해 이번에는 보상을 드리지 못했어요.\n"
    "잠시 후 다시 도전해 주세요!"
)

# /단어장저장 자동완성 후보를 고르면 들어오는 값 ('#단어ID') - 동음이의어를 정확히 구분합니다.
BOOKMARK_ID_PATTERN = re.compile(r"#(\d{1,19})")

# 연타 방지: 유저당 COOLDOWN_SECONDS 초에 1회 (명령어마다 따로 계산)
COOLDOWN_SECONDS = 3.0
COOLDOWN_MESSAGE = f"조교가 조금 바빠요! {COOLDOWN_SECONDS:g}초 후에 다시 시도해 주세요 ⏱️"

# True로 바꾸면 본문에 영상 주소를 넣어 디스코드 플레이어가 뜹니다.
# 대신 긴 주소가 글로 보입니다. (기본값 False = 깔끔한 마스크 링크만)
SHOW_VIDEO_PLAYER = False

EMBED_FIELD_LIMIT = 1024  # 디스코드 임베드 필드 한 칸의 최대 길이
MAX_FIELD_CHUNKS = 4      # 임베드 전체 6000자 제한을 넘지 않도록 한 설명의 최대 칸 수
                          # (실제 수어 설명은 100~200자라 여기에 걸릴 일은 거의 없습니다)

COLOR_DAILY = discord.Color.from_rgb(255, 183, 77)
COLOR_SEARCH = discord.Color.from_rgb(126, 179, 255)
COLOR_QUIZ = discord.Color.blurple()
COLOR_CORRECT = discord.Color.green()
COLOR_WRONG = discord.Color.red()
COLOR_TIMEOUT = discord.Color.light_grey()
COLOR_BOOKMARK = discord.Color.from_rgb(122, 198, 160)
COLOR_NOTES = discord.Color.from_rgb(239, 154, 154)  # 오답노트 · 복습 퀴즈


def today_kst() -> date:
    return datetime.now(KST).date()


def command_name(interaction: discord.Interaction) -> str:
    """로그에 남길 명령어 이름."""
    return interaction.command.qualified_name if interaction.command else "알 수 없음"


async def safe_defer(interaction: discord.Interaction, *, ephemeral: bool = False) -> bool:
    """
    응답을 미루고(defer), 명령을 계속 처리해도 되면 True 를 돌려줍니다.

    ⚠️ 같은 봇 토큰으로 여러 PC·프로세스를 켜 두면 하나의 상호작용을 여러 봇이 함께 받아
       먼저 응답한 쪽만 성공하고 나머지는 실패합니다. 아래 세 경우가 그때 나타나는데,
       우리가 더 할 수 있는 일이 없으므로 오류 로그를 남기지 않고 조용히 False 를 돌려줍니다.
         - is_done()                  : 이미 응답된 상호작용 (다른 프로세스·앞선 호출이 처리함)
         - discord.NotFound (10062)   : 3초가 지나 만료됐거나 다른 세션이 먼저 응답함
         - discord.InteractionResponded : 같은 상호작용에 이미 응답함
       False 를 받으면 명령어는 아무 메시지도 보내지 말고 곧바로 return 해야 합니다.
       (여기서 굳이 followup 을 보내면 그것도 10062 로 실패합니다)

    ephemeral 은 defer 단계에서 정해집니다. 여기서 True 로 미뤄야 뒤따르는 followup.send 도
    본인에게만 보이는 메시지로 나갑니다.
    """
    if interaction.response.is_done():
        log.debug("이미 응답된 상호작용이라 건너뜁니다. (command=%s)", command_name(interaction))
        return False

    try:
        await interaction.response.defer(ephemeral=ephemeral)
        return True
    except discord.NotFound as error:
        # 10062 Unknown interaction - 봇이 중복 실행 중인지 확인해 주세요.
        log.debug(
            "만료된 상호작용입니다. (command=%s, code=%s)", command_name(interaction), error.code
        )
        return False
    except discord.InteractionResponded:
        log.debug("다른 곳에서 이미 응답했습니다. (command=%s)", command_name(interaction))
        return False


def _row_get(row: Row, key: str, default: str = "") -> str:
    """예전 DB에 없는 컬럼(image_url, detail_url)을 안전하게 읽습니다."""
    try:
        value = row[key]
    except (IndexError, KeyError):
        return default
    return value if value else default


def word_images(word: Row) -> list[str]:
    """임베드에 띄울 수형 이미지 주소들. (여러 장이면 스토리보드로 이어 붙임 · 없으면 빈 목록)"""
    return pick_images(_row_get(word, "image_urls"), _row_get(word, "image_url"), word["video_url"])


def word_image(word: Row) -> str:
    """대표 수형 이미지 1장. (검증만 한 원본 주소, 없으면 빈 문자열)"""
    images = word_images(word)
    return images[0] if images else ""


def has_quiz_media(word: Row) -> bool:
    """퀴즈 문제로 보여 줄 수형 사진이나 영상이 있는지 확인합니다."""
    return bool(word_image(word)) or is_video_url(word["video_url"])


def word_link_view(word: Row) -> discord.ui.View | None:
    """단어 카드 아래에 붙일 '🎬 수어 영상 보기' · '📖 국립국어원 사전' 버튼. (없으면 None)"""
    return link_view(video_url=word["video_url"], detail_url=_row_get(word, "detail_url"))


def masked(label: str, url: str) -> str:
    """디스코드 마스크 링크. 쓸 수 없는 주소면 빈 문자열을 돌려줍니다."""
    url = secure_url(url)
    return f"[{label}]({url})" if url else ""


def clean_text(text: str | None) -> str:
    """DB 에 남아 있는 HTML 문자 참조를 글자로 바꿉니다. (4&#8231;5지 → 4‧5지 · &amp; → &)"""
    return html.unescape(text or "")


def summarize(meaning: str, limit: int = 45) -> str:
    """목록에서 동음이의어를 구분할 수 있을 만큼만 뜻을 줄입니다."""
    text = " ".join(clean_text(meaning).split())
    return text if len(text) <= limit else text[:limit] + "…"


def add_full_text_field(embed: discord.Embed, name: str, text: str) -> None:
    """
    긴 글을 잘라내지 않고 넣습니다.
    한 칸(1024자)을 넘으면 문장 단위로 나눠 '(이어서)' 칸을 추가합니다.
    """
    text = clean_text(text).strip()
    if not text:
        return

    chunks: list[str] = []
    remaining = text
    while len(remaining) > EMBED_FIELD_LIMIT:
        window = remaining[:EMBED_FIELD_LIMIT]
        # 문장이 끊기지 않도록 마침표 → 공백 순으로 자를 자리를 찾습니다.
        cut = max(window.rfind(". "), window.rfind("다. "), window.rfind("\n"))
        if cut < EMBED_FIELD_LIMIT // 2:
            cut = window.rfind(" ")
        if cut <= 0:
            cut = EMBED_FIELD_LIMIT
        chunks.append(remaining[:cut].strip())
        remaining = remaining[cut:].strip()
    chunks.append(remaining)

    # 임베드 전체 길이 제한(6000자)을 넘지 않도록 안전장치를 둡니다.
    if len(chunks) > MAX_FIELD_CHUNKS:
        chunks = chunks[:MAX_FIELD_CHUNKS]
        chunks[-1] += "\n…(이어지는 내용은 아래 사전 링크에서 확인해 주세요)"

    for index, chunk in enumerate(chunks):
        embed.add_field(name=name if index == 0 else f"{name} (이어서)", value=chunk, inline=False)


def set_media(embed: discord.Embed, word: Row) -> str | None:
    """
    수형 사진을 임베드 본문 아래 이미지로 띄웁니다. 사진이 없으면 건너뜁니다. (설명 · 링크만 남음)
    반환값은 메시지 본문에 넣을 내용입니다. (기본 설정에서는 항상 None)
    """
    image = word_image(word)  # 영상 자리에 gif 가 들어온 단어도 여기서 골라집니다
    if image:
        embed.set_image(url=image)

    if SHOW_VIDEO_PLAYER and is_video_url(word["video_url"]):
        # 본문 영상 플레이어도 디스코드가 직접 받아 오므로 사진처럼 원본 주소를 씁니다.
        return secure_url(word["video_url"], upgrade=False)
    return None


def link_field_value(word: Row, *, include_detail: bool) -> str:
    """영상·사전 링크를 한 줄로 모읍니다."""
    links = [masked("🎬 수어 영상", word["video_url"])]
    if include_detail:
        links.append(masked("📖 국립국어원 사전", _row_get(word, "detail_url")))
    return " · ".join(link for link in links if link)


def build_word_embed(
    word: Row, *, title: str, color: discord.Color
) -> tuple[discord.Embed, str | None]:
    """
    단어 하나를 자세히 보여 주는 임베드를 만듭니다. (/오늘의수어, /수어검색 공용)
    반환: (임베드, 메시지 본문에 넣을 내용)
    """
    detail_url = secure_url(_row_get(word, "detail_url"))
    embed = discord.Embed(title=title, url=detail_url or None, color=color)
    add_full_text_field(embed, "✋ 수어 설명", word["meaning"])
    # 영상 · 사전 링크는 메시지 아래 버튼(word_link_view)으로만 붙입니다.
    content = set_media(embed, word)
    return embed, content


def search_option(word: Row) -> discord.SelectOption:
    """검색 결과 고르기 메뉴의 한 줄. ('배 [식생활]' + 수어 설명 앞부분)"""
    return discord.SelectOption(
        label=f"{word['word_name']} [{word['category']}]"[:100],
        value=str(word["word_id"]),
        description=summarize(word["meaning"], 90)[:100] or None,
    )


def build_search_pick_embed(
    *, title: str, description: str, words: list[Row], label: str
) -> discord.Embed:
    """/수어검색 고르기 화면. 긴 설명 목록 대신 단어 이름만 한 줄로 보여 주고, 고르기는 메뉴로 합니다."""
    embed = discord.Embed(title=title, description=description, color=COLOR_SEARCH)
    if words:
        # 같은 이름이 겹치면(동음이의어) 분야를 붙여 구분합니다. ('배 · 배 · 배' → '배 [개념] · 배 [식생활]')
        repeated = len({w["word_name"] for w in words}) < len(words)
        names = " · ".join(
            f"`{w['word_name']} [{w['category']}]`" if repeated else f"`{w['word_name']}`" for w in words
        )
        embed.add_field(name=label, value=names[:1024], inline=False)
    embed.set_footer(text="아래 메뉴에서 고르면 수형 삽화 · 설명 카드가 나에게만 열려요 🤟")
    return embed


def build_bookmark_page_embed(
    words: list[Row], *, owner_name: str, total: int, offset: int
) -> discord.Embed:
    """/수어단어장 한 페이지. 단어마다 영상·사전 링크를 붙여 바로 복습할 수 있게 합니다."""
    lines = []
    for number, w in enumerate(words, start=offset + 1):
        line = f"`{number}.` **{w['word_name']}** [{w['category']}] — {summarize(w['meaning'])}"
        links = link_field_value(w, include_detail=True)
        if links:
            line += f"\n└ {links}"
        lines.append(line)

    embed = discord.Embed(
        title=f"📒 {owner_name} 님의 수어 단어장 (총 {total}개)",
        description="\n".join(lines),
        color=COLOR_BOOKMARK,
    )
    embed.set_footer(text="최근에 담은 순서 · 빼려면 /단어장저장 에서 같은 단어를 한 번 더 🤟")
    return embed


def format_kst_date(iso_text: str) -> str:
    """DB 의 UTC 시각 문자열을 KST 날짜(2026.10.06)로 바꿉니다."""
    try:
        return datetime.fromisoformat(iso_text).astimezone(KST).strftime("%Y.%m.%d")
    except (TypeError, ValueError):
        return (iso_text or "")[:10]


def build_notes_page_embed(
    words: list[Row], *, owner_name: str, total: int, mastered: int, offset: int
) -> discord.Embed:
    """/오답노트 한 페이지. 많이 틀린 순서대로 오답 횟수 · 마지막 오답일 · 영상 · 사전 링크를 보여 줍니다."""
    lines = []
    for number, w in enumerate(words, start=offset + 1):
        line = (
            f"`{number}.` **{w['word_name']}** [{w['category']}] — "
            f"❌ **{w['wrong_count']}**회 · 🗓️ {format_kst_date(w['last_wrong_at'])}"
        )
        links = link_field_value(w, include_detail=True)
        if links:
            line += f"\n└ {links}"
        lines.append(line)

    embed = discord.Embed(
        title=f"📒 {owner_name} 님의 오답노트 (미해결 {total}개)",
        description="\n".join(lines) or "이 페이지의 단어가 방금 삭제되었어요 🥲",
        color=COLOR_NOTES,
    )
    embed.set_footer(
        text=f"많이 틀린 순 · 복습으로 해결한 단어 {mastered}개 · /복습퀴즈 로 하나씩 해결해 봐요 🤟"
    )
    return embed


def build_note_detail_embed(word: Row) -> tuple[discord.Embed, str | None]:
    """/오답노트 '자세히 보기'로 연 단어 카드. (수형 사진 · 설명 · 링크 + 오답 기록)"""
    embed, content = build_word_embed(
        word, title=f"📒 오답노트 : {word['word_name']} [{word['category']}]", color=COLOR_NOTES
    )
    embed.description = (
        f"❌ 오답 **{word['wrong_count']}**회 · "
        f"🗓️ 마지막으로 틀린 날 {format_kst_date(word['last_wrong_at'])}"
    )
    embed.set_footer(text="/복습퀴즈 에서 맞히면 오답노트에서 해결돼요 🤟")
    return embed, content


def build_quiz_embed(
    answer: Row, *, title: str, intro: str, footer: str
) -> tuple[discord.Embed, str | None]:
    """
    퀴즈 문제 카드를 만듭니다. (/수어퀴즈 · /복습퀴즈 공용)
    정답이 드러날 만한 정보(단어명 · 분류 · 사전 주소)는 넣지 않습니다.
    반환: (임베드, 메시지 본문에 넣을 내용)
    """
    embed = discord.Embed(
        title=title,
        description=(
            f"{intro}이 수어 동작은 어떤 뜻일까요?\n"
            f"**{QUIZ_TIMEOUT}초** 안에 아래 버튼에서 골라 주세요!"
        ),
        color=COLOR_QUIZ,
    )
    content = set_media(embed, answer)
    # 영상은 보기 아래 '🎬 수어 영상 보기' 버튼으로만 (주소에 단어가 드러나지 않습니다)
    embed.set_footer(text=footer)
    return embed, content


@dataclass
class QuizOutcome:
    """한 문제의 기록 · 보상 결과. (채점 화면 문구를 고르는 데 씁니다)"""

    granted: bool = False              # 보상을 받았는지
    used_today: int = 0                # 오늘 사용한 보상 횟수 (-1 = DB 오류로 기록 실패)
    user: Row | None = None  # 보상 뒤 최신 유저 정보
    mastered: bool = False             # /복습퀴즈: 이번 정답으로 오답노트에서 해결했는지
    wrong_count: int = 0               # 오답일 때 이 단어의 누적 오답 횟수

    @property
    def failed(self) -> bool:
        return self.used_today < 0


def notes_notice(outcome: QuizOutcome) -> str:
    """오답 · 시간 초과 화면 맨 아래 안내. 오답노트에 담겼으면 누적 횟수를 함께 보여 줍니다."""
    if outcome.failed:
        return "⚠️ 기록을 저장하지 못해 오답노트에 담지 못했어요."
    if outcome.wrong_count > 0:
        return (
            f"📒 오답노트에 담았어요 (이 단어 오답 **{outcome.wrong_count}**회) · "
            "`/복습퀴즈` 로 다시 도전해 보세요!"
        )
    return REVIEW_NOTICE


# ── 퀴즈 UI ─────────────────────────────────────────────────────
class QuizChoiceButton(discord.ui.Button["SignQuizView"]):
    def __init__(self, word_id: int, label: str) -> None:
        super().__init__(label=label, style=discord.ButtonStyle.secondary, row=0)
        self.word_id = word_id

    async def callback(self, interaction: discord.Interaction) -> None:
        assert self.view is not None
        await self.view.handle_answer(interaction, self)


class SignQuizView(discord.ui.View):
    # 하위 클래스(ReviewQuizView)가 바꿔 쓰는 안내 문구
    command_hint = "/수어퀴즈"
    finish_footer = "한 문제 더 풀어 볼까요? /수어퀴즈 🤟"

    def __init__(
        self,
        db: Database,
        owner: discord.abc.User,
        answer: Row,
        choices: list[Row],
        embed: discord.Embed,
        *,
        is_review: bool = False,
    ) -> None:
        super().__init__(timeout=QUIZ_TIMEOUT)
        self.db = db
        self.owner = owner
        self.answer = answer
        self.embed = embed
        self.is_review = is_review  # 오답 복습으로 나온 문제인지 (결과 문구가 달라집니다)
        # followup.send(wait=True) 로 받은 메시지 (시간 초과 시 수정용)
        self.message: discord.Message | discord.WebhookMessage | None = None
        self.answered = False
        # 정답이 드러나는 주소는 여기에만 보관하고, 끝난 뒤에 꺼냅니다.
        self.detail_url = secure_url(_row_get(answer, "detail_url"))

        for word in choices:
            self.add_item(QuizChoiceButton(word["word_id"], word["word_name"]))
        # 보기 아래 줄에 영상 버튼. (사전 버튼은 정답 공개 뒤 _finish_embed 에서 붙입니다)
        for button in link_buttons(video_url=answer["video_url"], row=1):
            self.add_item(button)

    def _reveal(self, chosen: QuizChoiceButton | None = None) -> None:
        """버튼을 모두 잠그고 정답(초록)/내가 고른 오답(빨강)을 표시합니다."""
        for item in self.children:
            if isinstance(item, QuizChoiceButton):
                item.disabled = True
                if item.word_id == self.answer["word_id"]:
                    item.style = discord.ButtonStyle.success
                elif item is chosen:
                    item.style = discord.ButtonStyle.danger

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id == self.owner.id:
            return True
        # 버튼 클릭은 별개의 상호작용이라 defer 없이 바로 응답해도 됩니다.
        await interaction.response.send_message(
            f"이 문제는 **{self.owner.display_name}** 님의 퀴즈예요! 🙌\n"
            f"`{self.command_hint}` 로 직접 도전해 보세요!",
            ephemeral=True,
        )
        return False

    async def handle_answer(self, interaction: discord.Interaction, chosen: QuizChoiceButton) -> None:
        # 버튼 연타로 보상이 두 번 들어가는 것 방지 (await 전에 플래그를 세움)
        if self.answered:
            # 이미 채점이 끝난 문제라 버튼만 조용히 풀어 줍니다.
            # (만료·중복 응답이면 할 수 있는 일이 없으므로 그냥 넘어갑니다)
            with contextlib.suppress(discord.HTTPException, discord.InteractionResponded):
                await interaction.response.defer()
            return
        self.answered = True
        self.stop()
        self._reveal(chosen)

        # 1) 3초 안에 먼저 응답합니다. 버튼을 잠그고 정답 · 선택 색만 바로 보여 줍니다.
        #    (DB 가 느려도 상호작용이 만료(10062)되지 않도록 기록보다 응답을 앞에 둡니다)
        responded = await self._acknowledge(interaction)

        # 2) 기록 · 보상 · 오답노트를 한 번에 처리합니다. (판단은 DB 안에서 원자적으로 이뤄집니다)
        is_correct = chosen.word_id == self.answer["word_id"]
        outcome = await self._record(is_correct)

        if is_correct:
            self.embed.color = COLOR_CORRECT
            self.embed.title, self.embed.description = self._correct_message(outcome)
        else:
            self.embed.color = COLOR_WRONG
            self.embed.title, self.embed.description = self._wrong_message(chosen, outcome)

        self._finish_embed()
        # 3) 채점 결과로 바꿉니다. 비공개(ephemeral) 메시지를 '그 자리에서' 고치므로 본인에게만 보입니다.
        #    먼저 응답하지 못했다면(만료 · 다른 프로세스가 응답) 처음 보낸 메시지를 직접 고칩니다.
        #    어느 쪽이든 채점 · 보상은 이미 DB 에 반영된 뒤라 실패해도 오류 화면은 띄우지 않습니다.
        edit = interaction.edit_original_response if responded else (
            self.message.edit if self.message is not None else None
        )
        if edit is None:
            return
        try:
            await send_with_media_fallback(edit, embed=self.embed, view=self)
        except discord.HTTPException as exc:
            log.warning(
                "채점 화면을 갱신하지 못했습니다. (HTTP %s · code=%s) 기록은 저장되었습니다.",
                exc.status, exc.code,
            )

    async def _acknowledge(self, interaction: discord.Interaction) -> bool:
        """버튼을 잠근 화면으로 먼저 응답합니다. 응답했으면 True, 만료 · 중복이면 False."""
        try:
            await interaction.response.edit_message(view=self)
            return True
        except discord.InteractionResponded:
            log.warning("퀴즈 버튼에 이미 응답한 상호작용입니다. (같은 토큰의 봇이 두 곳에서 켜져 있는지 확인)")
        except discord.HTTPException as exc:
            # 10062: 3초가 지났거나 다른 프로세스가 먼저 응답함 · 40060: 이미 응답됨
            log.warning(
                "퀴즈 버튼에 제때 응답하지 못했습니다. (HTTP %s · code=%s) 결과는 메시지를 직접 고쳐 보여 줍니다.",
                exc.status, exc.code,
            )
        return False

    async def on_timeout(self) -> None:
        if self.answered:
            return
        self.answered = True
        self._reveal()

        outcome = await self._record(False)  # 시간 초과도 오답으로 기록하고 오답노트에 담습니다
        self.embed.color = COLOR_TIMEOUT
        self.embed.title, self.embed.description = self._timeout_message(outcome)
        self._finish_embed()

        if self.message is not None:
            try:
                await send_with_media_fallback(self.message.edit, embed=self.embed, view=self)
            except discord.HTTPException:
                pass  # 메시지가 삭제된 경우 등

    async def _record(self, is_correct: bool) -> QuizOutcome:
        """
        풀이 결과를 기록합니다. (handle_answer · on_timeout 모두 answered 플래그 뒤에서 불러
        한 문제에 한 번만 기록)
          - 정답          : quiz_logs 기록 + 일일 상한선 안에서 보상 (오답노트는 그대로)
          - 오답·시간 초과 : quiz_logs 기록 + 오답노트에 담기 (누적 횟수 +1)
        DB 오류로 기록하지 못하면 used_today=-1 로 돌려줍니다. (상한선 도달과 구분하기 위한 값)
        """
        word_id = self.answer["word_id"]
        try:
            if is_correct:
                granted, used, user = await self.db.record_quiz_reward(
                    self.owner.id,
                    word_id,
                    today_kst(),
                    points=REWARD_POINTS,
                    exp=REWARD_EXP,
                    max_daily_rewards=MAX_DAILY_QUIZ_REWARDS,
                )
                return QuizOutcome(granted=granted, used_today=used, user=user)
            wrong_count = await self.db.record_quiz_wrong(self.owner.id, word_id)
            return QuizOutcome(wrong_count=wrong_count)
        except Exception:
            log.exception("퀴즈 기록 저장 실패 (user=%s, word=%s)", self.owner.id, word_id)
            return QuizOutcome(used_today=-1)

    # ── 채점 화면 문구 (ReviewQuizView 가 바꿔 씁니다) ──────────
    def _answer_label(self) -> str:
        return f"{self.answer['word_name']} [{self.answer['category']}]"

    def _correct_message(self, outcome: QuizOutcome) -> tuple[str, str]:
        praise = (
            "🎓 전에 틀렸던 단어를 이번엔 맞히셨어요! "
            "`/복습퀴즈` 에서도 맞히면 오답노트에서 해결돼요."
            if self.is_review else "눈썰미가 대단하시네요 👏"
        )
        if outcome.granted and outcome.user is not None:
            reward_line = (
                f"✨ 포인트 **+{REWARD_POINTS}** · 경험치 **+{REWARD_EXP}** "
                f"(오늘 보상 {outcome.used_today}/{MAX_DAILY_QUIZ_REWARDS}회)\n"
                f"현재 포인트 {outcome.user['points']} · 경험치 {outcome.user['exp']}"
            )
        elif outcome.failed:
            # DB 오류로 기록조차 남기지 못한 경우 (상한선과 무관) - 솔직하게 알려 줍니다.
            reward_line = SAVE_FAILED_NOTICE
        else:
            # 상한선 도달: 보상은 0이지만 학습 기록은 _record 에서 이미 남겼습니다.
            reward_line = (
                f"🎯 오늘의 퀴즈 보상 상한선"
                f"({MAX_DAILY_QUIZ_REWARDS}/{MAX_DAILY_QUIZ_REWARDS}회)에 달성하여 "
                "보상 없이 학습 기록만 남습니다.\n"
                "내일 다시 도전하면 보상을 받을 수 있어요! 🌙"
            )
        return f"🎉 정답이에요! — {self._answer_label()}", f"{praise}\n{reward_line}"

    def _wrong_message(self, chosen: QuizChoiceButton, outcome: QuizOutcome) -> tuple[str, str]:
        return (
            f"😅 아쉬워요! — 정답은 {self._answer_label()}",
            f"고르신 답은 **{chosen.label}** 였어요.\n"
            "손 모양을 한 번 더 따라 해 보고 다시 도전해 봐요! 💪\n"
            f"{notes_notice(outcome)}",
        )

    def _timeout_message(self, outcome: QuizOutcome) -> tuple[str, str]:
        return (
            f"⏰ 시간 초과! — 정답은 {self._answer_label()}",
            f"다음엔 꼭 맞혀 봐요! 🤟\n{notes_notice(outcome)}",
        )

    def _finish_embed(self) -> None:
        """정답 공개 후에만 설명 전문과 사전 링크(제목 · 버튼)를 붙입니다."""
        self.embed.clear_fields()
        # 제목을 누르면 사전 상세 페이지로 이동합니다. (정답 공개 후이므로 안전)
        if self.detail_url:
            self.embed.url = self.detail_url
        add_full_text_field(self.embed, "✋ 수어 설명", self.answer["meaning"])
        for button in link_buttons(detail_url=self.detail_url, row=1):
            self.add_item(button)
        self.embed.set_footer(text=self.finish_footer)

    async def on_error(
        self, interaction: discord.Interaction, error: Exception, item: discord.ui.Item
    ) -> None:
        log.exception("수어 퀴즈 처리 중 오류", exc_info=error)
        msg = "앗, 채점하다가 문제가 생겼어요 😢 잠시 후 다시 시도해 주세요!"
        if interaction.response.is_done():
            await interaction.followup.send(msg, ephemeral=True)
        else:
            await interaction.response.send_message(msg, ephemeral=True)


class ReviewQuizView(SignQuizView):
    """
    /복습퀴즈 문제. 버튼 · 시간 초과 · 비공개 처리 · 남의 클릭 차단은 SignQuizView 그대로이고,
    기록과 채점 문구만 다릅니다.
      - 정답          : 오답노트에서 해결(마스터) + 하루 MAX_DAILY_REVIEW_REWARDS 회까지 복습 보상
      - 오답·시간 초과 : 오답노트 누적 횟수 +1 (해결될 때까지 계속 출제 대상)
    """

    command_hint = "/복습퀴즈"
    finish_footer = "다음 복습 문제도 풀어 볼까요? /복습퀴즈 · 남은 오답은 /오답노트 🤟"

    async def _record(self, is_correct: bool) -> QuizOutcome:
        word_id = self.answer["word_id"]
        try:
            if is_correct:
                mastered, granted, used, user = await self.db.record_review_correct(
                    self.owner.id,
                    word_id,
                    today_kst(),
                    points=REVIEW_REWARD_POINTS,
                    exp=REVIEW_REWARD_EXP,
                    max_daily_rewards=MAX_DAILY_REVIEW_REWARDS,
                )
                return QuizOutcome(granted=granted, used_today=used, user=user, mastered=mastered)
            wrong_count = await self.db.record_quiz_wrong(
                self.owner.id, word_id, quiz_type=QUIZ_TYPE_REVIEW
            )
            return QuizOutcome(wrong_count=wrong_count)
        except Exception:
            log.exception("복습 퀴즈 기록 저장 실패 (user=%s, word=%s)", self.owner.id, word_id)
            return QuizOutcome(used_today=-1)

    def _correct_message(self, outcome: QuizOutcome) -> tuple[str, str]:
        if outcome.failed:
            return f"🎉 정답이에요! — {self._answer_label()}", SAVE_FAILED_NOTICE
        if not outcome.mastered:
            # 같은 단어로 띄운 다른 /복습퀴즈 에서 방금 해결된 경우 (해결 1번에 보상은 1번만 드려요)
            return (
                f"✅ 정답이에요! — {self._answer_label()}",
                "이 단어는 방금 다른 복습 문제에서 이미 해결됐어요. (해결 1번에 보상은 1번만 드려요)",
            )

        headline = (
            f"🎉 **{self.answer['word_name']}** 단어를 완벽히 복습하여 마스터했습니다! "
            "(오답노트에서 해결됨)"
        )
        if outcome.granted and outcome.user is not None:
            reward_line = (
                f"✨ 포인트 **+{REVIEW_REWARD_POINTS}** · 경험치 **+{REVIEW_REWARD_EXP}** "
                f"(오늘 복습 보상 {outcome.used_today}/{MAX_DAILY_REVIEW_REWARDS}회)\n"
                f"현재 포인트 {outcome.user['points']} · 경험치 {outcome.user['exp']}"
            )
        else:
            # 상한선 도달: 해결 처리는 됐고 보상만 0 입니다.
            reward_line = (
                f"🎯 오늘의 복습 보상 상한선"
                f"({MAX_DAILY_REVIEW_REWARDS}/{MAX_DAILY_REVIEW_REWARDS}회)에 달성하여 "
                "보상 없이 학습 기록만 남습니다."
            )
        return f"🏆 복습 성공! — {self._answer_label()}", f"{headline}\n{reward_line}"

    def _wrong_message(self, chosen: QuizChoiceButton, outcome: QuizOutcome) -> tuple[str, str]:
        return (
            f"😅 아쉬워요! — 정답은 {self._answer_label()}",
            f"고르신 답은 **{chosen.label}** 였어요.\n"
            "아래 설명과 영상으로 한 번 더 익혀 봐요! 💪\n"
            f"{self._still_open_notice(outcome)}",
        )

    def _timeout_message(self, outcome: QuizOutcome) -> tuple[str, str]:
        return (
            f"⏰ 시간 초과! — 정답은 {self._answer_label()}",
            f"아래 설명과 영상으로 한 번 더 익혀 봐요! 🤟\n{self._still_open_notice(outcome)}",
        )

    @staticmethod
    def _still_open_notice(outcome: QuizOutcome) -> str:
        if outcome.failed:
            return "⚠️ 기록을 저장하지 못했어요. 잠시 후 다시 도전해 주세요!"
        return (
            f"📒 이 단어 오답 **{outcome.wrong_count}**회 · "
            "해결될 때까지 `/복습퀴즈` 에 다시 나와요."
        )


# ── 오답노트 UI ─────────────────────────────────────────────────
class NoteDetailSelect(discord.ui.Select["NotesPaginatorView"]):
    """지금 페이지의 단어 중 하나를 골라 상세 카드를 엽니다. (선택지는 페이지마다 바뀝니다)"""

    def __init__(self) -> None:
        super().__init__(placeholder="🔍 자세히 볼 단어를 골라 주세요", row=1)

    async def callback(self, interaction: discord.Interaction) -> None:
        assert self.view is not None
        await self.view.show_detail(interaction, int(self.values[0]))


class NotesPaginatorView(SignPaginatorView):
    """
    /오답노트 목록. 페이지 버튼 아래 '자세히 보기' 메뉴로 단어 카드를 엽니다.
    카드는 고른 사람에게만 새 메시지로 열리고(ephemeral), 목록은 그대로 남습니다.
    메뉴도 페이지 버튼과 함께 마지막 조작 NOTES_PAGINATOR_TIMEOUT(180초) 뒤 잠깁니다.
    """

    def __init__(
        self,
        owner: discord.abc.User,
        words: list[Row],
        render_page: PageRenderer,
        photos: PhotoFetcher,
    ) -> None:
        super().__init__(
            owner,
            page_count(len(words), NOTES_PAGE_SIZE),
            render_page,
            timeout=NOTES_PAGINATOR_TIMEOUT,
        )
        self.words = words
        self.photos = photos
        self.detail_select = NoteDetailSelect()
        self.add_item(self.detail_select)

    def on_page_change(self) -> None:
        """메뉴의 선택지를 지금 페이지의 단어로 바꿉니다. (값은 전체 목록에서의 위치)"""
        offset = self.page * NOTES_PAGE_SIZE
        self.detail_select.options = [
            discord.SelectOption(
                label=f"{index + 1}. {w['word_name']} [{w['category']}]"[:100],
                description=(
                    f"❌ {w['wrong_count']}회 · 🗓️ {format_kst_date(w['last_wrong_at'])}"
                )[:100],
                value=str(index),
            )
            for index, w in enumerate(
                self.words[offset: offset + NOTES_PAGE_SIZE], start=offset
            )
        ]

    async def show_detail(self, interaction: discord.Interaction, index: int) -> None:
        # 페이지 이동처럼 먼저 응답을 미루고, 메뉴를 처음 상태로 되돌려
        # 같은 단어를 다시 골라도 카드가 열리게 합니다.
        await interaction.response.defer()
        async with self._lock:
            self._last_interaction = interaction  # 시간 초과 잠금에 가장 최근 토큰을 씁니다
            await interaction.edit_original_response(view=self)

        word = self.words[index]
        embed, content = build_note_detail_embed(word)
        photo = await self.photos.attach(embed, word_images(word))
        await send_with_media_fallback(
            interaction.followup.send,
            embed=embed, view=word_link_view(word), photo=photo, content=content, ephemeral=True,
        )


# ── /수어검색 UI ───────────────────────────────────────────────
class SearchPickSelect(discord.ui.Select):
    """검색 결과에서 단어를 고르는 메뉴. 고르면 그 단어 카드가 고른 사람에게만 열립니다."""

    def __init__(self, *, placeholder: str, options: list[discord.SelectOption] | None = None,
                 row: int | None = None) -> None:
        super().__init__(
            placeholder=placeholder[:150],
            options=options or [discord.SelectOption(label="(단어 없음)", value="0")],
            row=row,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        view = self.view
        if isinstance(view, (SearchPickView, SearchCardView)) and self.values:
            await view.pick(interaction, int(self.values[0]))


class SearchPickView(SignPaginatorView):
    """
    동음이의어 · 부분 일치 결과를 고르는 화면. 메뉴 1개(+ 다른 단어 메뉴 1개)와 페이지 버튼.
    메뉴는 채널의 누구나 쓸 수 있고(카드는 고른 사람에게만), 페이지 넘기기는 검색한 사람만 합니다.
    """

    def __init__(
        self,
        cog: SignLanguage,
        owner: discord.abc.User,
        *,
        total: int,
        load_page: Callable[[int], Awaitable[list[Row]]],
        title: str,
        description: str,
        label: str,
        placeholder: str,
        extra: list[Row] | None = None,
        extra_placeholder: str = "",
    ) -> None:
        self.cog = cog
        self.load_page = load_page
        self.title, self.description, self.label = title, description, label
        self._words: dict[int, list[Row]] = {}
        super().__init__(
            owner, page_count(total, SEARCH_PICK_PAGE_SIZE), self._render, timeout=SEARCH_VIEW_TIMEOUT
        )
        self.pick_select = SearchPickSelect(placeholder=placeholder, row=1)
        self.add_item(self.pick_select)
        if extra:
            self.add_item(SearchPickSelect(
                placeholder=extra_placeholder, options=[search_option(w) for w in extra[:25]], row=2,
            ))

    async def _render(self, page: int) -> discord.Embed:
        words = await self.load_page(page)
        self._words[page] = words
        title = self.title + (f" ({page + 1}/{self.total_pages})" if self.total_pages > 1 else "")
        return build_search_pick_embed(
            title=title, description=self.description, words=words, label=self.label
        )

    def on_page_change(self) -> None:
        words = self._words.get(self.page, [])
        self.pick_select.options = [search_option(w) for w in words] or [
            discord.SelectOption(label="(단어 없음)", value="0")
        ]

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        data = interaction.data or {}
        if data.get("component_type") == discord.ComponentType.select.value:
            return True  # 메뉴는 누구나 (카드는 고른 사람에게만 열립니다)
        return await super().interaction_check(interaction)

    async def pick(self, interaction: discord.Interaction, word_id: int) -> None:
        # 메뉴를 처음 상태로 되돌려 같은 단어를 다시 골라도 열리게 합니다. (/오답노트 와 같은 방식)
        await interaction.response.defer()
        async with self._lock:
            self._last_interaction = interaction
            await interaction.edit_original_response(view=self)
        await self.cog.show_search_word(interaction, word_id)


class SearchCardView(discord.ui.View):
    """검색 결과 카드 아래의 영상 · 사전 버튼 + '검색어가 들어간 다른 단어' 메뉴."""

    def __init__(self, cog: SignLanguage, word: Row, others: list[Row], placeholder: str) -> None:
        super().__init__(timeout=SEARCH_VIEW_TIMEOUT)
        self.cog = cog
        self.message: discord.WebhookMessage | None = None
        self._last_interaction: discord.Interaction | None = None
        for button in link_buttons(
            video_url=word["video_url"], detail_url=_row_get(word, "detail_url"), row=0
        ):
            self.add_item(button)
        self.pick_select = SearchPickSelect(
            placeholder=placeholder, options=[search_option(w) for w in others[:25]], row=1
        )
        self.add_item(self.pick_select)

    async def pick(self, interaction: discord.Interaction, word_id: int) -> None:
        await interaction.response.edit_message(view=self)  # 메뉴 되돌리기 (사진 첨부는 그대로)
        self._last_interaction = interaction
        await self.cog.show_search_word(interaction, word_id)

    async def on_timeout(self) -> None:
        self.pick_select.disabled = True  # 링크 버튼은 그대로 둡니다
        try:
            if self._last_interaction is not None:
                await self._last_interaction.edit_original_response(view=self)
            elif self.message is not None:
                await self.message.edit(view=self)
        except discord.HTTPException:
            pass

    async def on_error(
        self, interaction: discord.Interaction, error: Exception, item: discord.ui.Item
    ) -> None:
        log.exception("검색 결과 메뉴 처리 중 오류", exc_info=error)
        with contextlib.suppress(discord.HTTPException):
            message = "앗, 단어를 여는 중에 문제가 생겼어요 😢 다시 골라 주세요!"
            if interaction.response.is_done():
                await interaction.followup.send(message, ephemeral=True)
            else:
                await interaction.response.send_message(message, ephemeral=True)


# ── Cog ─────────────────────────────────────────────────────────
class SignLanguage(commands.Cog, name="수어"):
    def __init__(self, bot: commands.Bot, db: Database) -> None:
        self.bot = bot
        self.db = db
        # 수형 사진을 봇이 직접 받아 첨부합니다. (명령어마다 defer 한 뒤에 부름)
        # 국립국어원 사진 서버는 http(80번)가 닫혀 있고 https(443번)만 열려 있어 https 로 받습니다.
        # (DB 주소 · 디스크 캐시 파일 이름은 원래 http 주소 그대로라 이미 옮겨 둔 캐시도 그대로 씁니다)
        self.photos = PhotoFetcher(https_download=True)

    async def cog_load(self) -> None:
        self.prefetch_daily_photos.start()

    async def cog_unload(self) -> None:
        self.prefetch_daily_photos.cancel()
        await self.photos.close()

    # ── 다른 Cog 에서 쓰는 단어 카드 ─────────────────────────────
    async def send_word_card(
        self, interaction: discord.Interaction, word: Row, *, title: str, footer: str = ""
    ) -> None:
        """
        단어 카드(수형 삽화 · 설명 · 영상/사전 버튼)를 나에게만 보이는 메시지로 보냅니다.
        /문장수어 의 '📚 관련 단어 수형 보기'가 bot.get_cog("수어") 로 불러 씁니다.
        (cogs 끼리 import 하지 않고, 사진 캐시 · 400 재전송도 이 Cog 의 것을 그대로 씁니다)
        ⚠️ interaction 은 이미 응답(defer 등)한 상태여야 합니다. followup 으로 보냅니다.
        """
        embed, content = build_word_embed(word, title=title, color=COLOR_SEARCH)
        if footer:
            embed.set_footer(text=footer)
        photo = await self.photos.attach(embed, word_images(word))
        await send_with_media_fallback(
            interaction.followup.send,
            embed=embed, view=word_link_view(word), photo=photo, content=content, ephemeral=True,
        )

    # ── 오늘의 수어 사진 미리 받기 ──────────────────────────────
    @tasks.loop(time=PREFETCH_TIME)
    async def prefetch_daily_photos(self) -> None:
        await self._prefetch_daily_photos()

    @prefetch_daily_photos.before_loop
    async def _prefetch_on_boot(self) -> None:
        await self.bot.wait_until_ready()
        await self._prefetch_daily_photos()  # 봇이 켜질 때 한 번 (그 뒤로는 매일 자정)

    async def _prefetch_daily_photos(self) -> None:
        """
        최근에 /오늘의수어 를 쓴 유저들의 오늘 단어 사진을 디스크에 미리 받아 둡니다.
        실패해도 봇 동작에는 영향이 없습니다. (그 유저가 명령어를 쓸 때 다시 시도)
        """
        try:
            today = today_kst()
            user_ids = await self.db.get_recent_daily_user_ids(
                today - timedelta(days=PREFETCH_ACTIVE_DAYS), limit=PREFETCH_MAX_USERS
            )
            urls: list[str] = []
            for user_id in user_ids:
                word = await self.db.get_daily_word_for_user(user_id, today)
                if word is not None:
                    urls.extend(word_images(word))  # 여러 장이면 모두 (스토리보드 재료)
            if not urls:
                log.info("🖼️ 오늘의 수어 사진 미리 받기 (%s): 받을 사진 없음 (최근 유저 %d명)", today, len(user_ids))
                return

            started = time.monotonic()
            stats = await self.photos.prefetch(urls)
            log.info(
                "🖼️ 오늘의 수어 사진 미리 받기 (%s): 유저 %d명 · 사진 %d장 → "
                "이미 있음 %d · 새로 받음 %d · 실패 %d (%.1f초)",
                today, len(user_ids), len(set(urls)),
                stats["cached"], stats["fetched"], stats["failed"], time.monotonic() - started,
            )
        except Exception:
            log.exception("오늘의 수어 사진 미리 받기 중 오류 (봇 동작에는 영향 없음)")

    # ── /오늘의수어 ──────────────────────────────────────────────
    @app_commands.command(
        name="오늘의수어",
        description="오늘 나에게 배정된 수어 단어를 확인하고 출석 도장을 받아요!",
    )
    @app_commands.checks.cooldown(1, COOLDOWN_SECONDS)
    async def daily_sign(self, interaction: discord.Interaction) -> None:
        # 공개 메시지. 중복 응답·만료(10062)면 아무것도 하지 않고 끝냅니다.
        if not await safe_defer(interaction):
            return

        today = today_kst()
        # 유저마다 다른 단어를 배정합니다. (유저 ID + 날짜) % 전체 단어 수
        word = await self.db.get_daily_word_for_user(interaction.user.id, today)
        if word is None:
            await interaction.followup.send(
                "앗, 아직 등록된 수어 단어가 없어요! 🥲 `/수어전체동기화` 로 단어를 채워 주세요.",
                ephemeral=True,
            )
            return

        # 오늘 처음이면 출석 인정, 이미 확인했으면 보상 없이 안내만
        claimed, user = await self.db.claim_daily(
            interaction.user.id, today, DAILY_POINTS, DAILY_EXP
        )

        embed, content = build_word_embed(
            word,
            title=f"🤟 오늘의 수어 : {word['word_name']} [{word['category']}]",
            color=COLOR_DAILY,
        )

        if claimed:
            embed.description = (
                f"🎯 **출석 완료!** 🔥 연속 **{user['streak']}일차**\n"
                f"✨ 포인트 **+{DAILY_POINTS}** · 경험치 **+{DAILY_EXP}** "
                f"(현재 {user['points']}점 · {user['exp']}exp)"
            )
        else:
            embed.description = (
                f"오늘의 수어를 이미 확인하셨어요! (오늘 배운 단어: **{word['word_name']}**)\n"
                f"🔥 연속 **{user['streak']}일차** · 출석 보상은 하루에 한 번만 드려요 😊"
            )

        embed.set_footer(
            text=f"{today:%Y년 %m월 %d일} · {interaction.user.display_name} 님의 오늘 단어예요 🤟"
        )
        photo = await self.photos.attach(embed, word_images(word))
        await send_with_media_fallback(
            interaction.followup.send,
            embed=embed, view=word_link_view(word), photo=photo, content=content,
        )

    # ── /수어검색 ────────────────────────────────────────────────
    @app_commands.command(
        name="수어검색",
        description="단어명이나 분야(카테고리) 조건으로 수어 사전을 검색합니다.",
    )
    @app_commands.describe(
        단어명="찾고 싶은 단어 (일부만 입력해도 돼요)",
        분류="분야로 좁히기 (입력하면 후보가 자동으로 떠요)",
    )
    @app_commands.checks.cooldown(1, COOLDOWN_SECONDS)
    async def search_sign(
        self, interaction: discord.Interaction, 단어명: str = "", 분류: str = ""
    ) -> None:
        # 공개 메시지. 중복 응답·만료(10062)면 아무것도 하지 않고 끝냅니다.
        if not await safe_defer(interaction):
            return

        keyword, category = 단어명.strip(), 분류.strip()
        if not keyword and not category:
            categories = await self.db.get_all_categories()
            sample = " · ".join(f"`{name}`" for name, _ in categories[:8]) or "(없음)"
            await interaction.followup.send(
                "찾을 조건을 하나는 알려 주세요! 🔍\n"
                "예시: `/수어검색 단어명:사랑` · `/수어검색 분류:감정`\n"
                f"\n등록된 분야: {sample}",
                ephemeral=True,
            )
            return

        conditions = " · ".join(
            part for part in (f"단어명 `{keyword}`" if keyword else "",
                              f"분류 `{category}`" if category else "") if part
        )

        # 1) 단어명이 정확히 같은 단어 → 없으면 다른 이름(동의어)이 같은 단어
        exact: list[Row] = []
        via_alias = False
        if keyword:
            exact = await self.db.search_words_exact(keyword, category)
            if not exact:
                exact = await self.db.search_words_by_alias(keyword, category)
                via_alias = bool(exact)
        total = await self.db.count_words_by_filter(keyword, category)  # 부분 일치 전체

        if not exact and total == 0:
            await self._send_no_result(interaction, keyword, conditions)
            return

        # 2) 검색어가 들어간 다른 단어 (정확히 같은 단어는 빼고 메뉴 한 개 분량만)
        exact_ids = {int(w["word_id"]) for w in exact}
        partial = await self.db.search_words_by_filter(
            keyword, category, limit=SEARCH_PICK_PAGE_SIZE + len(exact_ids)
        )
        others = [w for w in partial if int(w["word_id"]) not in exact_ids][:SEARCH_PICK_PAGE_SIZE]
        others_total = total - sum(1 for w in partial if int(w["word_id"]) in exact_ids)

        if len(exact) == 1 or (not exact and total == 1):
            await self._send_search_card(
                interaction, exact[0] if exact else others[0], keyword=keyword, conditions=conditions,
                via_alias=via_alias, others=others if exact else [], others_total=others_total if exact else 0,
            )
            return

        if exact:
            # 3) 같은 이름의 여러 수어 (동음이의어 · 다의어)
            subject = f"'{keyword}'{josa(keyword, '을', '를')} 다른 이름으로 가진" if via_alias else "동일한 이름의"
            description = f"{subject} 여러 수어가 있어요. 찾으시는 의미를 선택해 주세요:"
            if others:
                description += (
                    f"\n🔍 '{keyword}'{josa(keyword, '이', '가')} 들어간 다른 단어 **{others_total}**개는 "
                    "두 번째 메뉴에서 볼 수 있어요."
                )

            async def load_exact(page: int) -> list[Row]:
                start = page * SEARCH_PICK_PAGE_SIZE
                return exact[start:start + SEARCH_PICK_PAGE_SIZE]

            view = SearchPickView(
                self, interaction.user, total=len(exact), load_page=load_exact,
                title=f"🔍 수어 검색 : {keyword}", description=description, label="🗂️ 같은 이름의 수어",
                placeholder="🔍 찾으시는 의미를 선택해 주세요 (나에게만 보여요)",
                extra=others, extra_placeholder=f"🔍 '{keyword}'{josa(keyword, '이', '가')} 들어간 다른 단어",
            )
            await view.start(interaction)
            return

        # 4) 검색어가 들어간 단어 여러 개 (또는 분야 전체)
        async def load_partial(page: int) -> list[Row]:
            return await self.db.search_words_by_filter(
                keyword, category, limit=SEARCH_PICK_PAGE_SIZE, offset=page * SEARCH_PICK_PAGE_SIZE
            )

        view = SearchPickView(
            self, interaction.user, total=total, load_page=load_partial,
            title="🔍 수어 검색 결과",
            description=f"{conditions} · 총 **{total}**개\n원하는 단어를 아래 메뉴에서 골라 주세요.",
            label="📋 이 메뉴의 단어",
            placeholder="🔍 단어를 골라 상세 카드 보기 (나에게만 보여요)",
        )
        await view.start(interaction)

    async def _send_search_card(
        self,
        interaction: discord.Interaction,
        word: Row,
        *,
        keyword: str,
        conditions: str,
        via_alias: bool,
        others: list[Row],
        others_total: int,
    ) -> None:
        """검색 결과 1건을 바로 상세 카드로. (다른 단어가 있으면 카드 아래 메뉴로)"""
        embed, content = build_word_embed(
            word, title=f"🔍 수어 검색 : {word['word_name']} [{word['category']}]", color=COLOR_SEARCH,
        )
        if via_alias:
            embed.description = (
                f"'{keyword}'{josa(keyword, '은', '는')} **{word['word_name']}** 수어와 같은 표제어에 "
                "함께 실린 말이에요."
            )
        else:
            embed.description = f"{conditions} 으로 찾은 결과예요."
        view: discord.ui.View | None
        if others:
            embed.description += (
                f"\n🔍 '{keyword}'{josa(keyword, '이', '가')} 들어간 다른 단어도 **{others_total}**개 있어요. "
                "아래 메뉴에서 골라 보세요!"
            )
            view = SearchCardView(
                self, word, others,
                placeholder=f"🔍 '{keyword}'{josa(keyword, '이', '가')} 들어간 다른 단어 (나에게만 보여요)",
            )
        else:
            view = word_link_view(word)
        embed.set_footer(text="다른 단어도 찾아볼까요? /수어검색 🤟")
        photo = await self.photos.attach(embed, word_images(word))
        message = await send_with_media_fallback(
            interaction.followup.send,
            embed=embed, view=view, photo=photo, content=content, wait=True,
        )
        if isinstance(view, SearchCardView):
            view.message = message

    async def _send_no_result(
        self, interaction: discord.Interaction, keyword: str, conditions: str
    ) -> None:
        """결과 0건: 안내 + 국립국어원 한국수어사전 검색 링크 버튼."""
        message = (
            f"{conditions} 조건에 맞는 수어를 찾지 못했어요 🥲\n"
            "단어의 일부만 넣어 보시거나, 분류를 비워 두고 다시 찾아 보세요!"
        )
        view = discord.utils.MISSING
        url = secure_url(SLDICT_SEARCH_URL.format(keyword=quote(keyword)), limit=BUTTON_URL_LIMIT) if keyword else ""
        if url:
            message += "\n이미숫 사전에 아직 없는 단어일 수 있어요. 국립국어원 한국수어사전에서 직접 찾아볼 수도 있어요 👇"
            view = discord.ui.View(timeout=None)
            view.add_item(discord.ui.Button(label="국립국어원 한국수어사전에서 찾기", emoji="🔎", url=url))
        await interaction.followup.send(message, view=view, ephemeral=True)

    async def show_search_word(self, interaction: discord.Interaction, word_id: int) -> None:
        """검색 결과 메뉴에서 고른 단어 카드를 고른 사람에게만 보냅니다. (응답을 미룬 뒤에 부름)"""
        word = await self.db.get_word_by_id(word_id)
        if word is None:
            await interaction.followup.send(
                "이 단어는 사전에서 찾을 수 없어요 🥲 (사전이 새로 동기화됐을 수 있어요)", ephemeral=True
            )
            return
        await self.send_word_card(
            interaction, word,
            title=f"🔍 수어 검색 : {word['word_name']} [{word['category']}]",
            footer="검색 결과에서 고른 단어예요 · 다른 단어도 찾아볼까요? /수어검색 🤟",
        )

    @search_sign.autocomplete("분류")
    async def category_autocomplete(
        self, interaction: discord.Interaction, current: str
    ) -> list[app_commands.Choice[str]]:
        """DB에 실제로 있는 분류만 후보로 띄웁니다. (자동완성은 defer가 안 되므로 가볍게)"""
        try:
            categories = await self.db.get_all_categories()
        except Exception:
            log.exception("분류 자동완성 조회 실패")
            return []

        current = current.strip()
        return [
            app_commands.Choice(name=f"{name} ({count}개)"[:100], value=name)
            for name, count in categories
            if not current or current in name
        ][:25]

    @search_sign.autocomplete("단어명")
    async def word_autocomplete(
        self, interaction: discord.Interaction, current: str
    ) -> list[app_commands.Choice[str]]:
        """입력 중인 글자로 시작하는 단어를 후보로 띄웁니다."""
        if not current.strip():
            return []
        try:
            words = await self.db.search_words(current, limit=25)
        except Exception:
            log.exception("단어 자동완성 조회 실패")
            return []

        seen: set[str] = set()
        choices: list[app_commands.Choice[str]] = []
        for w in words:
            if w["word_name"] in seen:  # 선택값이 같으므로 한 번만 노출
                continue
            seen.add(w["word_name"])
            choices.append(
                app_commands.Choice(
                    name=f"{w['word_name']} ({w['category']})"[:100], value=w["word_name"]
                )
            )
        return choices

    # ── /수어퀴즈 ────────────────────────────────────────────────
    @app_commands.command(name="수어퀴즈", description="수어 동작을 보고 알맞은 단어를 골라 보세요!")
    @app_commands.checks.cooldown(1, COOLDOWN_SECONDS)
    async def sign_quiz(self, interaction: discord.Interaction) -> None:
        # 퀴즈 카드는 부른 사람에게만 보여 채널 도배를 막습니다. (ephemeral)
        # 여기서 ephemeral=True 로 미뤄야 아래 followup.send 도 모두 비공개로 나갑니다.
        if not await safe_defer(interaction, ephemeral=True):
            return

        # 30% 확률로 오답노트의 미해결 단어에서 정답을 고릅니다. (오답 복습)
        answer = await self._pick_review_answer(interaction.user.id)
        is_review = answer is not None
        if answer is not None:
            choices = await self._choices_with(answer)
        else:
            # 보기에 같은 단어명이 두 번 나오지 않도록 단어명 기준으로 뽑습니다.
            choices = await self.db.get_random_words(QUIZ_CHOICES)

        if len(choices) < 2:
            await interaction.followup.send(
                "퀴즈를 내려면 단어가 최소 2개는 있어야 해요! 📚", ephemeral=True
            )
            return

        if answer is None:
            # 정답은 '보여 줄 미디어가 있는' 단어 중에서 고릅니다.
            playable = [w for w in choices if has_quiz_media(w)]
            if not playable:
                await interaction.followup.send(
                    "보여 드릴 수어 자료를 찾지 못했어요 😢 잠시 후 다시 시도해 주세요!",
                    ephemeral=True,
                )
                return
            answer = random.choice(playable)

        embed, content = build_quiz_embed(
            answer,
            title="🧩 수어 퀴즈!",
            intro="🔁 **복습 문제!** 오답노트에 있던 단어가 나왔어요.\n" if is_review else "",
            footer=(
                f"정답 시 포인트 +{REWARD_POINTS} · 경험치 +{REWARD_EXP}"
                f" · 보상은 하루 {MAX_DAILY_QUIZ_REWARDS}회까지"
            ),
        )

        # 사진은 처음 보낼 때 첨부 파일로 올리고, 채점 화면으로 고칠 때는 그 파일이 그대로 남습니다.
        photo = await self.photos.attach(embed, word_images(answer))
        view = SignQuizView(self.db, interaction.user, answer, choices, embed, is_review=is_review)
        # wait=True 를 줘야 메시지 객체가 돌아옵니다 (시간 초과 시 수정에 필요)
        # ephemeral=True 로 보내도 채점 화면까지 계속 비공개로 유지됩니다.
        #   - 버튼 클릭: interaction.response.edit_message() 가 같은 비공개 메시지를 고침
        #   - 시간 초과: 여기서 받은 WebhookMessage.edit() 가 상호작용 토큰으로 같은 메시지를 고침
        #     (토큰 유효 15분 > QUIZ_TIMEOUT 45초라 안전)
        # 디스코드가 사진 · 영상 버튼 때문에 거절(400)하면 그것만 빼고 보기 버튼은 둔 채 다시 보냅니다.
        view.message = await send_with_media_fallback(
            interaction.followup.send,
            embed=embed, view=view, photo=photo, content=content, ephemeral=True, wait=True,
        )

    async def _pick_review_answer(self, user_id: int) -> Row | None:
        """
        REVIEW_PROBABILITY(30%) 확률로 오답노트의 미해결 단어에서 복습 문제의 정답을 고릅니다.
        미해결 오답이 없거나, 보여 줄 미디어가 있는 오답이 없으면 None → 기존처럼 무작위 출제.
        """
        if random.random() >= REVIEW_PROBABILITY:
            return None  # 70% 는 DB를 조회하지 않고 바로 무작위 출제
        wrong_words = await self.db.get_user_wrong_words(user_id, limit=REVIEW_POOL_SIZE)
        playable = [w for w in wrong_words if has_quiz_media(w)]
        return random.choice(playable) if playable else None

    async def _choices_with(self, answer: Row) -> list[Row]:
        """보기 = 정답 + 이름이 다른 무작위 단어들. (같은 이름이 보기에 두 번 뜨지 않게, 섞어서)"""
        others = await self.db.get_random_words(QUIZ_CHOICES)
        distractors = [w for w in others if w["word_name"] != answer["word_name"]]
        choices = [answer, *distractors[: QUIZ_CHOICES - 1]]
        random.shuffle(choices)  # 정답이 늘 첫 번째 버튼에 오지 않도록 섞습니다
        return choices

    # ── /오답노트 ────────────────────────────────────────────────
    @app_commands.command(
        name="오답노트",
        description="내가 틀린 수어 단어를 많이 틀린 순서로 모아 봅니다. (나만 보여요)",
    )
    @app_commands.checks.cooldown(1, COOLDOWN_SECONDS)
    async def wrong_notes(self, interaction: discord.Interaction) -> None:
        # 나만 보이는 메시지. 중복 응답·만료(10062)면 아무것도 하지 않고 끝냅니다.
        if not await safe_defer(interaction, ephemeral=True):
            return

        user_id = interaction.user.id
        words = await self.db.get_user_wrong_words(user_id, limit=None)
        mastered = await self.db.count_mastered_notes(user_id)

        if not words:
            embed = discord.Embed(
                title="📒 오답노트", description=NOTES_EMPTY_MESSAGE, color=COLOR_NOTES
            )
            embed.set_footer(
                text=f"지금까지 복습으로 해결한 단어 {mastered}개 🏆" if mastered
                else "/수어퀴즈 에서 틀린 단어가 여기에 자동으로 모여요 🤟"
            )
            await interaction.followup.send(embed=embed, ephemeral=True)
            return

        owner_name = interaction.user.display_name

        async def render_page(page: int) -> discord.Embed:
            """처음에 한 번 불러온 오답 목록을 NOTES_PAGE_SIZE 개씩 잘라 보여 줍니다."""
            offset = page * NOTES_PAGE_SIZE
            return build_notes_page_embed(
                words[offset: offset + NOTES_PAGE_SIZE],
                owner_name=owner_name, total=len(words), mastered=mastered, offset=offset,
            )

        # 마지막 조작 후 NOTES_PAGINATOR_TIMEOUT(180초)가 지나면 버튼 · 메뉴가 모두 잠깁니다.
        view = NotesPaginatorView(interaction.user, words, render_page, self.photos)
        await view.start(interaction, ephemeral=True)

    # ── /복습퀴즈 ────────────────────────────────────────────────
    @app_commands.command(
        name="복습퀴즈",
        description="오답노트에 담긴 단어만 골라 다시 풀어요. 맞히면 오답노트에서 해결돼요!",
    )
    @app_commands.checks.cooldown(1, COOLDOWN_SECONDS)
    async def review_quiz(self, interaction: discord.Interaction) -> None:
        # /수어퀴즈 처럼 퀴즈 카드부터 채점 결과까지 본인에게만 보입니다. (ephemeral)
        if not await safe_defer(interaction, ephemeral=True):
            return

        notes = await self.db.get_user_wrong_words(
            interaction.user.id, limit=REVIEW_QUIZ_POOL_SIZE
        )
        if not notes:
            # 미해결 오답이 없으면 퀴즈를 만들지 않고 바로 안내합니다.
            embed = discord.Embed(
                title="📒 복습 퀴즈", description=NOTES_EMPTY_MESSAGE, color=COLOR_NOTES
            )
            embed.set_footer(text="/수어퀴즈 에서 틀린 단어가 생기면 여기서 다시 풀 수 있어요 🤟")
            await interaction.followup.send(embed=embed, ephemeral=True)
            return

        playable = [w for w in notes if has_quiz_media(w)]
        if not playable:
            await interaction.followup.send(
                "오답노트 단어 중에 문제로 보여 드릴 수어 사진·영상이 있는 단어가 없어요 😢\n"
                "`/오답노트` 의 사전 링크로 먼저 복습해 보세요!",
                ephemeral=True,
            )
            return

        # 많이 틀린 단어일수록 자주 나오도록 누적 오답 횟수를 가중치로 씁니다.
        answer = random.choices(playable, weights=[w["wrong_count"] for w in playable], k=1)[0]
        choices = await self._choices_with(answer)
        if len(choices) < 2:
            await interaction.followup.send(
                "퀴즈를 내려면 단어가 최소 2개는 있어야 해요! 📚", ephemeral=True
            )
            return

        embed, content = build_quiz_embed(
            answer,
            title="📒 복습 퀴즈!",
            intro=(
                "오답노트에서 골라 온 문제예요. "
                f"(지금까지 **{answer['wrong_count']}번** 틀린 단어)\n"
            ),
            footer=(
                f"맞히면 오답노트에서 해결 · 포인트 +{REVIEW_REWARD_POINTS} · "
                f"경험치 +{REVIEW_REWARD_EXP} · 보상은 하루 {MAX_DAILY_REVIEW_REWARDS}회까지"
            ),
        )
        embed.color = COLOR_NOTES

        photo = await self.photos.attach(embed, word_images(answer))
        view = ReviewQuizView(self.db, interaction.user, answer, choices, embed)
        # /수어퀴즈 와 같은 이유로 ephemeral + wait=True (시간 초과 때 같은 비공개 메시지를 고침)
        view.message = await send_with_media_fallback(
            interaction.followup.send,
            embed=embed, view=view, photo=photo, content=content, ephemeral=True, wait=True,
        )

    # ── /단어장저장 ──────────────────────────────────────────────
    @app_commands.command(
        name="단어장저장",
        description="수어 단어를 내 단어장에 담습니다. 이미 담긴 단어면 단어장에서 뺍니다.",
    )
    @app_commands.describe(
        단어명="담을(또는 뺄) 단어 — 입력하면 후보가 떠요. 뜻이 여러 개인 단어는 후보에서 골라 주세요."
    )
    @app_commands.checks.cooldown(1, COOLDOWN_SECONDS)
    async def bookmark_save(
        self, interaction: discord.Interaction, 단어명: app_commands.Range[str, 1, 100]
    ) -> None:
        # 나만 보이는 메시지. 중복 응답·만료(10062)면 아무것도 하지 않고 끝냅니다.
        if not await safe_defer(interaction, ephemeral=True):
            return

        word = await self._resolve_bookmark_word(interaction, 단어명)
        if word is None:
            return  # 안내 메시지는 _resolve_bookmark_word 에서 보냈습니다

        added = await self.db.toggle_bookmark(interaction.user.id, word["word_id"])
        label = f"**{word['word_name']}** [{word['category']}]"
        if added:
            msg = f"📌 {label} 을(를) 내 단어장에 담았어요!\n`/수어단어장` 에서 모아 볼 수 있어요."
        else:
            msg = f"🗑️ {label} 을(를) 내 단어장에서 뺐어요.\n다시 담으려면 `/단어장저장` 을 한 번 더 해 주세요."
        await interaction.followup.send(msg, ephemeral=True)

    async def _resolve_bookmark_word(
        self, interaction: discord.Interaction, raw: str
    ) -> Row | None:
        """
        입력값을 단어 한 건으로 바꿉니다. 못 정하면 안내를 보내고 None 을 돌려줍니다.
          - 자동완성 후보를 고르면 '#단어ID' 가 들어옵니다. (동음이의어도 정확히 구분)
          - 직접 친 단어명은 이름으로 찾고, 뜻이 여럿이면 후보에서 고르도록 안내합니다.
        """
        text = raw.strip()
        if not text:
            await interaction.followup.send("담을 단어를 입력해 주세요! ✏️", ephemeral=True)
            return None

        if match := BOOKMARK_ID_PATTERN.fullmatch(text):
            word = await self.db.get_word_by_id(int(match.group(1)))
            if word is None:
                await interaction.followup.send(
                    "앗, 그 단어는 사전에서 지워졌어요 🥲 다시 검색해서 골라 주세요!", ephemeral=True
                )
            return word

        words = await self.db.get_words_by_name(text)
        if len(words) == 1:
            return words[0]
        if len(words) > 1:
            lines = "\n".join(
                f"• {w['word_name']} [{w['category']}] — {summarize(w['meaning'])}" for w in words[:10]
            )
            await interaction.followup.send(
                f"**{text}** 은(는) 뜻이 다른 단어가 {len(words)}개 있어요! 🤔\n"
                f"입력칸에 단어를 치면 뜨는 후보에서 원하는 뜻을 골라 주세요.\n{lines}",
                ephemeral=True,
            )
            return None

        similar = await self.db.search_words(text, limit=5)
        hint = "\n비슷한 단어: " + ", ".join(f"`{w['word_name']}`" for w in similar) if similar else ""
        await interaction.followup.send(f"`{text}` 은(는) 사전에 없는 단어예요! 🔍{hint}", ephemeral=True)
        return None

    @bookmark_save.autocomplete("단어명")
    async def bookmark_word_autocomplete(
        self, interaction: discord.Interaction, current: str
    ) -> list[app_commands.Choice[str]]:
        """
        동음이의어('배')도 따로 고를 수 있게 단어 한 건마다 후보를 띄웁니다. (값은 '#단어ID')
        아무것도 치지 않았으면 내 단어장에 담긴 단어를 띄워 바로 뺄 수 있게 합니다.
        """
        try:
            if current.strip():
                words, prefix = await self.db.search_words(current, limit=25), ""
            else:
                words, prefix = (await self.db.get_user_bookmarks(interaction.user.id))[:25], "📌 "
        except Exception:
            log.exception("단어장 자동완성 조회 실패")
            return []

        return [
            app_commands.Choice(
                name=f"{prefix}{w['word_name']} [{w['category']}] — {summarize(w['meaning'], 30)}"[:100],
                value=f"#{w['word_id']}",
            )
            for w in words
        ]

    # ── /수어단어장 ──────────────────────────────────────────────
    @app_commands.command(name="수어단어장", description="내 단어장에 담아 둔 수어 단어를 모아 봅니다.")
    @app_commands.checks.cooldown(1, COOLDOWN_SECONDS)
    async def bookmark_list(self, interaction: discord.Interaction) -> None:
        # 나만 보이는 메시지. 중복 응답·만료(10062)면 아무것도 하지 않고 끝냅니다.
        if not await safe_defer(interaction, ephemeral=True):
            return

        words = await self.db.get_user_bookmarks(interaction.user.id)
        if not words:
            await interaction.followup.send(
                "아직 단어장이 비어 있어요! 📭\n"
                "`/단어장저장 단어명:사랑` 처럼 마음에 드는 단어를 담아 보세요 📌",
                ephemeral=True,
            )
            return

        owner_name = interaction.user.display_name

        async def render_page(page: int) -> discord.Embed:
            """처음에 한 번 불러온 단어장을 BOOKMARK_PAGE_SIZE 개씩 잘라 보여 줍니다."""
            offset = page * BOOKMARK_PAGE_SIZE
            return build_bookmark_page_embed(
                words[offset: offset + BOOKMARK_PAGE_SIZE],
                owner_name=owner_name, total=len(words), offset=offset,
            )

        view = SignPaginatorView(
            interaction.user, page_count(len(words), BOOKMARK_PAGE_SIZE), render_page
        )
        await view.start(interaction, ephemeral=True)

    # ── 공통 에러 처리 ───────────────────────────────────────────
    async def cog_app_command_error(
        self, interaction: discord.Interaction, error: app_commands.AppCommandError
    ) -> None:
        original = getattr(error, "original", error)

        if isinstance(error, app_commands.CommandOnCooldown):
            # 연타 방지 - 오류가 아니므로 로그 없이 본인에게만 안내합니다.
            # (쿨다운은 명령어 실행 전에 걸리므로 defer 전이라 send_message 로 응답됩니다)
            msg = COOLDOWN_MESSAGE
        elif isinstance(original, discord.NotFound) and original.code == 10062:
            # 이미 만료된 상호작용 - 응답을 보낼 대상이 없으므로 로그만 남깁니다.
            log.warning("만료된 상호작용 (10062): %s", interaction.command)
            return
        else:
            log.exception("슬래시 명령어 처리 중 오류", exc_info=error)
            msg = "앗, 조교가 잠깐 헷갈렸어요 😵 잠시 후 다시 시도해 주세요!"

        try:
            if interaction.response.is_done():
                await interaction.followup.send(msg, ephemeral=True)
            else:
                await interaction.response.send_message(msg, ephemeral=True)
        except discord.HTTPException:
            log.warning("오류 안내 메시지를 보내지 못했습니다.")


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(SignLanguage(bot, bot.db))  # type: ignore[attr-defined]
