"""
utils/rewards.py
조교 이미숫 - 보상 밸런스 (포인트 · 경험치 · 일일 상한선)

여러 Cog 가 함께 쓰는 값이라 utils 에 둡니다. (cogs 끼리 import 하면 확장 모듈이 두 번 만들어집니다)
여기 숫자만 바꾸면 봇 전체의 보상 밸런스가 함께 바뀝니다.

■ 하루 최대 획득량 (기본값 기준)
    /오늘의수어 출석    +5           →   5 pt ·   5 exp
    /수어퀴즈 정답      +10 × 10회   → 100 pt · 100 exp
    /복습퀴즈 해결      +5  ×  5회   →  25 pt ·  25 exp
    /문장수어 첫 제출   +10 / +15    →  10 pt ·  15 exp
    수업 복습 첫 완주   +10          →  10 pt ·  10 exp
    ──────────────────────────────────────────────
    합계                              150 pt · 155 exp  (레벨 약 1.5개 분량)

■ /복습퀴즈 를 일반 퀴즈보다 낮게 잡은 이유 (파밍 방지)
    복습 문제는 이미 한 번 본 단어라 맞히기 쉽고, '/수어퀴즈 에서 일부러 틀리고 → /복습퀴즈 로
    맞히기'를 반복하면 보상을 찍어 낼 수 있습니다. 그래서
      - 보상은 일반 퀴즈의 절반 (+5)
      - 하루 5회까지 (/수어퀴즈 상한과는 따로 셉니다)
      - 해결 1번에 보상 1번 (같은 단어로 복습 퀴즈를 여러 개 띄워 동시에 맞혀도 1번)
    로 묶어, 파밍을 해도 하루 +25 를 넘지 못합니다.
    게다가 /수어퀴즈 상한(10회)을 채우기 전에 일부러 틀리면 +10 을 버리는 셈이라 손해입니다.

■ /문장수어 는 하루 '첫 제출' 한 번만 보상합니다
    수어문은 몇 번이든 제출해 토론할 수 있지만, 보상은 그날(KST) 첫 제출에만 나갑니다.
    문장을 하나 고르고 생각해서 적는 데 시간이 들어 경험치를 퀴즈 한 문제보다 조금 높게 잡았습니다.
"""
from __future__ import annotations

# /오늘의수어 출석 보상 (하루 1회)
DAILY_POINTS = 5
DAILY_EXP = 5

# /수어퀴즈 정답 보상 · 하루 상한
REWARD_POINTS = 10
REWARD_EXP = 10
MAX_DAILY_QUIZ_REWARDS = 10

# /복습퀴즈 해결 보상 · 하루 상한 (/수어퀴즈 상한과 별도)
REVIEW_REWARD_POINTS = 5
REVIEW_REWARD_EXP = 5
MAX_DAILY_REVIEW_REWARDS = 5

# /문장수어 수어문 제출 보상 (하루 첫 제출 1회)
SENTENCE_POINTS = 10
SENTENCE_EXP = 15

# 수업 복습을 끝까지 푼 보상 (하루 첫 완주 1회)
LESSON_POINTS = 10
LESSON_EXP = 10

# 경험치 100마다 레벨 1 상승 (30 exp → 레벨 1, 130 exp → 레벨 2)
EXP_PER_LEVEL = 100


def reward_text(points: int, exp: int, *, bold: bool = False) -> str:
    """보상 표기를 한 가지로 맞춥니다. ('포인트 +10 · 경험치 +15')"""
    mark = "**" if bold else ""
    return f"포인트 {mark}+{points}{mark} · 경험치 {mark}+{exp}{mark}"


def level_progress(exp: int) -> tuple[int, int]:
    """
    경험치로 레벨을 계산합니다. 반환: (레벨, 이번 레벨에서 쌓은 경험치)
    ※ DB 의 users.level 은 지금까지 올려 주는 곳이 없어 늘 1이므로, 표시할 때 경험치로 계산합니다.
    """
    exp = max(0, exp)
    return exp // EXP_PER_LEVEL + 1, exp % EXP_PER_LEVEL
