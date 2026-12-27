"""
utils/word_card.py
조교 이미숫 - 단어 카드 · 퀴즈 카드를 그리는 공용 도우미

cogs/sign_language.py(사전 · 퀴즈)와 cogs/lessons.py(수업 복습)가 함께 씁니다.
(cogs 끼리 import 하면 확장 모듈이 두 번 만들어지므로 공용 함수는 utils 에 둡니다)
"""
from __future__ import annotations

import html

import discord

from database import Row
from utils.media import is_video_url, pick_images, secure_url

# True로 바꾸면 본문에 영상 주소를 넣어 디스코드 플레이어가 뜹니다.
# 대신 긴 주소가 글로 보입니다. (기본값 False = 깔끔한 마스크 링크만)
SHOW_VIDEO_PLAYER = False

EMBED_FIELD_LIMIT = 1024  # 디스코드 임베드 필드 한 칸의 최대 길이
MAX_FIELD_CHUNKS = 4      # 임베드 전체 6000자 제한을 넘지 않도록 한 설명의 최대 칸 수
                          # (실제 수어 설명은 100~200자라 여기에 걸릴 일은 거의 없습니다)


def row_get(row: Row, key: str, default: str = "") -> str:
    """예전 DB에 없는 컬럼(image_url, detail_url)을 안전하게 읽습니다."""
    try:
        value = row[key]
    except (IndexError, KeyError):
        return default
    return value if value else default


def word_images(word: Row) -> list[str]:
    """임베드에 띄울 수형 이미지 주소들. (여러 장이면 스토리보드로 이어 붙임 · 없으면 빈 목록)"""
    return pick_images(row_get(word, "image_urls"), row_get(word, "image_url"), word["video_url"])


def word_image(word: Row) -> str:
    """대표 수형 이미지 1장. (검증만 한 원본 주소, 없으면 빈 문자열)"""
    images = word_images(word)
    return images[0] if images else ""


def has_quiz_media(word: Row) -> bool:
    """퀴즈 문제로 보여 줄 수형 사진이나 영상이 있는지 확인합니다."""
    return bool(word_image(word)) or is_video_url(word["video_url"])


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
