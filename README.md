# 🤟 VRChat 한국수어교실 보조선생님 디스코드 봇: '이미숫' (Leemisut Bot)

<div align="center">

<!-- 프로필 이미지 (assets/leemisut_profile.png 경로에 이미지를 올린 후 연동) -->
<img src="./assets/leemisut_profile.png" width="180" height="180" alt="조교 이미숫 프로필" style="border-radius: 50%;">

> **"오늘도 한 단어씩, 천천히 같이 익혀 봐요!"**  
> VRChat 한국수어교실 서버를 위한 교육적이고 유쾌한 수어 학습 & 퀴즈 디스코드 봇입니다.

![Python Version](https://img.shields.io/badge/Python-3.12%2B-blue?logo=python)
![discord.py](https://img.shields.io/badge/discord.py-2.4%2B-5865F2?logo=discord)
![Database](https://img.shields.io/badge/PostgreSQL-Supabase_%C2%B7_Neon-4169E1?logo=postgresql&logoColor=white)
![Fallback](https://img.shields.io/badge/Fallback-SQLite_WAL-003B57?logo=sqlite&logoColor=white)
![Deploy](https://img.shields.io/badge/Oracle_Cloud-Always_Free_VM-F80000?logo=oracle&logoColor=white)
![License](https://img.shields.io/badge/Code_License-MIT-green.svg)
![Brand Copyright](https://img.shields.io/badge/Brand-CC%20BY--NC--ND%204.0-orange.svg)

</div>

## 📖 프로젝트 소개

**이미숫 (Leemisut Bot)** 은 VRChat 한국수어교실에서 **보조선생님** 역할을 맡은 디스코드 봇입니다.
국립국어원 한국수어사전의 일상생활수어 자료(약 3,700건)를 DB에 담아 두고, 디스코드 안에서 수어 공부를 이어 갈 수 있게 돕습니다.

- 📅 매일 **나에게 맞춘 단어**로 출석하고
- 🔍 궁금한 수어는 **스마트 검색**으로 바로 찾아 고화질 수어 삽화로 확인하고
- 🧩 **퀴즈**로 확인하고, 틀린 단어는 **오답 복습**으로 다시 만나고
- 📒 마음에 드는 단어는 **나만의 단어장**에 모아 두고
- 🗣️ 속담 · 명언 · 일상/VRChat 회화 **문장을 수어 어순으로 옮겨 보고**, 스레드에서 함께 토론하고
- 👤 쌓인 **레벨 · 포인트 · 연속 출석**을 프로필로 확인합니다.
- ☁️ 이 기록은 **클라우드 DB(PostgreSQL)** 에 둘 수 있어, 봇을 켜는 컴퓨터가 바뀌어도 그대로 이어집니다.

> 💬 서버에서 `/안녕` 을 입력하면 언제든 이미숫 조교의 명령어 안내판을 볼 수 있어요.

## ☕ 이미숫 가이드라인(Notion)
- 🤖 **[Discord Bot 이미숫 공식 설명서](https://likeable-bucket-c21.notion.site/Discord-Bot-c7dc1254368c4a4fbcdf2e1ef6ca23a4?source=copy_link)**
- 📜 **[Discord Bot 이미숫 서비스 이용 약관](https://likeable-bucket-c21.notion.site/Discord-Bot-27213199bb4f43f49d679a2842c87c1c?source=copy_link)**
- 📃 **[Discord Bot 이미숫 개인정보 보호 정책](https://likeable-bucket-c21.notion.site/Discord-Bot-3d9a401b5418801c9f0afbcae52fca29?source=copy_link)**

## ✨ 주요 기능

### 🤟 수어 학습
| 명령어 | 설명 |
|---|---|
| `/오늘의수어` | 유저마다 다른 **1일 1회 맞춤 단어**(KST 기준)를 **수형 이미지**(여러 장이면 순서 번호를 붙인 한 장의 스토리보드) · 수어 설명과 함께 보여 주고, 아래에 **🎬 수어 영상 보기 · 📖 국립국어원 사전** 버튼을 붙입니다. 하루 첫 확인 시 **출석 보상**(+5 pt · +5 exp)과 **연속 출석일수**가 쌓입니다. |
| `/수어검색` | **단어명 · 분야(분류)** 조건으로 수어사전을 검색합니다. (자동완성 지원 · 스마트 검색) 단어명이 **정확히 같은 단어가 1개면 곧바로 상세 카드**(수형 삽화 · 설명 · 영상/사전 버튼)를 보여 주고, 검색어가 들어간 다른 단어는 카드 아래 메뉴로 골라 볼 수 있습니다. 같은 이름의 수어가 여럿이면(**동음이의어**) "찾으시는 의미를 선택해 주세요" 와 함께 **분야별 선택 메뉴**를, 검색어가 들어간 단어만 있으면 **선택 메뉴**(25개씩 · 많으면 ◀ ▶)를 보여 줍니다. 정확히 같은 단어가 없으면 표제어의 **다른 이름(동의어)** 으로도 찾습니다(`감사` → `고맙다`). 메뉴에서 고른 단어 카드는 **고른 사람에게만** 열리고, 결과가 없으면 **국립국어원 한국수어사전에서 찾기** 링크 버튼을 붙입니다. |

### 🧩 퀴즈 & 복습
| 명령어 | 설명 |
|---|---|
| `/수어퀴즈` | 수어 동작(사진 · 영상)을 보고 4지선다 버튼에서 정답을 고릅니다. (제한 45초, 정답 시 +10 pt · +10 exp) (정답 보상은 하루 10회까지) 틀린 단어(시간 초과 포함)는 **오답노트에 자동 저장**되고, 30% 확률로 오답노트의 단어가 복습 문제로 출제됩니다. 문제를 푸는 동안에는 영상 버튼만 보이고, 단어명이 드러나는 사전 버튼은 정답 공개 뒤에 나타납니다. |
| `/오답노트` | 틀린 단어를 **많이 틀린 순서**로 모아 봅니다. 단어마다 오답 횟수 · 마지막으로 틀린 날짜 · 영상 · 국립국어원 사전 링크가 붙고, 5개씩 페이지 버튼으로 넘겨 봅니다. **🔍 자세히 보기** 메뉴에서 단어를 고르면 수형 사진 · 설명 · 링크 버튼이 담긴 카드가 열립니다. 나에게만 보입니다. |
| `/복습퀴즈` | 오답노트의 미해결 단어만으로 내는 맞춤 퀴즈입니다. 많이 틀린 단어일수록 자주 나오고, **맞히면 오답노트에서 해결(마스터)**됩니다. 복습 보상은 +5 pt · +5 exp, 하루 5회까지(파밍 방지). |
| `/단어장저장` | 단어를 **나만의 수어 단어장**에 담거나 뺍니다. (토글) 자동완성으로 '배(과일)' · '배(신체)' 같은 동음이의어도 뜻별로 정확히 고를 수 있습니다. |
| `/수어단어장` | 담아 둔 단어를 최근에 담은 순서로 **5개씩 페이지 버튼**으로 넘겨 봅니다. 단어마다 영상 · 사전 링크가 붙어 있고, 나에게만 보입니다. |

### 🗣️ 문장 수어 · 실전 회화 (참여형)
| 명령어 | 설명 |
|---|---|
| `/문장수어` | **한국 속담 · 격언/사자성어 · 명언/문학(수능 필적확인란 포함) · 일상 회화 · VRChat 실전 수어** 문장(기본 95개) 중 하나를 카드로 올립니다. 카테고리를 비워 두면 **갈래를 고르게 섞어** 무작위로 나옵니다. 카드는 원문(강조) · 난이도 · 두 줄 가이드 · 핵심 단어만 담고, 참여 방법 · 보상은 맨 아래 한 줄로 안내합니다. |

카드 아래 버튼 · 메뉴 (누구나 누를 수 있고, 봇을 다시 켜도 예전 카드에서 그대로 동작합니다)
- **✍️ 내 수어문 작성하기**: 모달 창에 수어 어순을 단어 단위로 적어 제출하면, 카드 아래에 **공개 스레드**(`💬 수어 토론: …`)가 열리고 내 수어문이 올라갑니다. 다른 학생들도 같은 스레드에 수어문 · 댓글을 달며 토론합니다. 하루(KST) **첫 제출**이면 **+10 pt · +15 exp**, 제출한 사람에게는 참고 예시를 나란히 보여 줍니다. 스레드의 첫 메시지는 문장에 맞춘 **토론 화두**(어떤 단어를 먼저 보여 줄지 · 질문 · 부정 표정 등)를 던집니다.
  - 제출 완료 메시지(나에게만)의 **🔎 내가 쓴 단어 수형 확인하기** 메뉴: 내 수어문(`[하나] + [더] + [천천히]` 처럼 적어도 됨)에서 사전 단어를 찾아, 고르면 수형 삽화 카드를 열어 줍니다. 대표 단어명 · 표제어의 다른 이름(동의어) · `-하다` 형태로 찾고, 찾지 못한 말도 알려 줍니다.
- **💡 참고용 예시 어순 보기**: 하나의 참고 예시 수어문(글로스)과 표현 팁 · 비수지 신호를 **누른 사람에게만** 보여 줍니다. 수어는 맥락 · 위치에 따라 여러 표현이 존중되는 언어라, 정답이 아니라 '참고 예시'로 안내합니다.
- **📚 관련 단어 수형 보기**: 문장의 핵심 단어를 고르면 수형 삽화 · 설명 · 영상/사전 버튼이 담긴 단어 카드가 **나에게만** 열립니다.

> 예전 `/명언` · `/격언` 은 `/문장수어` 로 합쳤습니다. 예전 문구(수능 필적확인란 21 · 문학 · 사자성어 · 명언)는 모두 **'명언 · 문학' · '격언 · 사자성어'** 갈래로 옮겼으니 `/문장수어 카테고리:명언 · 문학` 처럼 골라 보세요.

### 👤 개인 프로필
| 명령어 | 설명 |
|---|---|
| `/내정보` | **레벨**(경험치 100마다 +1) · **경험치** 진행 막대 · **보유 포인트** · **연속 출석일수** · **단어장 개수** · **오늘 받은 퀴즈 보상 횟수** · **오늘 문장 수어 참여 여부**를 한 장의 카드로 보여 줍니다. |
| `/내기록삭제` | 봇에 저장된 **내 기록을 직접 모두 삭제** (요약을 보고 확인 버튼을 눌러야 지워짐 · 나만 보임 · 되돌릴 수 없음) |

### 🛠️ 관리자 전용
| 명령어 | 설명 |
|---|---|
| `/수어동기화` | 검색어(쉼표로 최대 5개)로 수어사전 Open API에서 자료를 받아 저장합니다. 저장하지 않고 결과만 보는 미리보기 모드를 지원합니다. |
| `/수어전체동기화` | 일상생활수어 전체를 페이지 단위로 순회하며 DB를 구축합니다. 진행률이 실시간으로 표시됩니다. |
| `/수어삭제` | 잘못 저장된 단어 **하나**를 지웁니다. 자동완성 후보(동음이의어는 `단어 (분류 · 뜻)` 으로 구분)에서 고르면, 함께 사라질 단어장 · 오답노트 수를 보여 준 뒤 **[삭제] 버튼을 눌러야** 지웁니다. (60초 안에 누르지 않으면 취소 · 누가 무엇을 지웠는지 로그에 남음) |
| `/수어목록` | 저장된 단어 전체 또는 검색 결과를 **10개씩 페이지 버튼**으로 확인합니다. |
| `/상태` | 봇 가동 상태를 한눈에 봅니다. 코드 버전 · 켜진 시간 · 지연, **헬스비트**(마지막 기록 시각), DB 연결, Cog 로드, 사진 서버 차단기. |

> 🔐 관리자 명령어는 모두 **서버 관리자 권한 + `ADMIN_USER_IDS` 목록** 2중 검증을 통과해야 실행되고, 일반 멤버의 명령어 목록에는 아예 보이지 않습니다. (서버 설정 → 연동 → 이미숫 에서 역할별로 다시 열 수 있습니다)

## 🌈 문장 수어 참여 가이드라인

VRChat 한국수어교실은 누구나 함께 배우는 **비영리 스터디 커뮤니티**입니다. `/문장수어` 는 정답을 맞히는 시험이 아니라, 서로의 표현을 나누며 함께 배우는 연습 공간이에요.

> 🌈 **수어는 시각-공간 언어로서 화자의 상황, 맥락, 비수지신호(표정)에 따라 다양한 표현이 존중되는 언어입니다.**
>
> 💡 **봇이 제공하는 어순은 단 하나의 정답이 아닌 '참고용 예시'이며, 유저 간의 자유롭고 평등한 수어 토론과 다양한 표현 시도를 적극 권장합니다.**

- ✍️ **먼저 내 어순으로 적어 보세요.** 참고 예시는 제출한 뒤 내 수어문과 나란히 놓고 살펴보면 좋아요. (`💡 참고용 예시 어순 보기` 는 누른 사람에게만 보입니다)
- 💬 **스레드에서는 서로의 표현을 존중해 주세요.** 다른 분의 수어문에는 "틀렸어요" 대신 "이렇게도 표현할 수 있어요" 처럼 내 표현을 함께 나눠 주세요.
- 🙂 **표정 · 고개 · 손동작의 크기도 문법이에요.** 봇의 표현 팁은 판정 의문문(눈썹 올림 · 턱 살짝 듦) · 의문사 의문문(미간 찌푸림) · 부정(고개 좌우로 흔들기) · 정도(손동작 크기 · 속도와 표정 일치) 네 가지를 기준으로 안내합니다.
- 🧑‍🏫 **참고 예시 · 표현 팁은 학습용 초안입니다.** 지역 · 사람마다 표현이 다양하므로 수업에서는 강사님의 안내를 우선해 주세요. 문장과 팁은 `utils/sentence_seed.py` 에서 고칠 수 있습니다.
- 🎁 참여 보상(하루 첫 제출 +10 pt · +15 exp)은 하루 한 번뿐이라, 몇 번을 제출하든 보상보다 토론이 중심이 되도록 했습니다.

## 🗓️ 스프린트별 업데이트 (Sprint 1 ~ 4)

### Sprint 1 · 복습과 안정성
- 📒 **`/오답노트` · `/복습퀴즈`**: 틀린 단어(시간 초과 포함)를 자동으로 모으고, 많이 틀린 순서로 다시 풀어 해결(마스터)합니다. `/수어퀴즈` 는 30% 확률로 오답노트 단어를 복습 문제로 냅니다.
- ☁️ **클라우드 PostgreSQL(Supabase)**: `asyncpg` 커넥션 풀(1~5개)과 Supabase 풀러(Session Pooler · prepared statement 자동 끔)를 지원하고, 로컬 SQLite 와 같은 코드로 동작합니다.
- 🔒 **동시성 제어**: 보상 트랜잭션마다 유저 행을 먼저 잠그고 조건부 UPDATE 로 지급해, 같은 유저가 동시에 여러 번 맞히거나 제출해도 일일 상한을 넘지 않습니다.

### Sprint 2 · 미디어 인프라
- 🖼️ **고화질 수어 삽화**: 국립국어원 삽화(`IMG…_700X466.jpg`)를 대표 사진으로 쓰고, 삽화가 없는 단어만 영상 캡처를 씁니다.
- 🎞️ **Pillow 스토리보드**: 수형 이미지가 여러 장이면 `① ➔ ②` 순서 번호를 붙여 한 장으로 이어 붙입니다. (모바일 가독성을 위해 한 줄에 2장)
- 💾 **디스크 캐시 · 자정 프리페치**: 받은 사진은 `data/cache/images/` 에 영구 보관하고, 매일 자정과 봇 시작 때 최근 유저들의 오늘의 단어 사진을 미리 받아 둡니다. (https 다운로드 · 서버 차단기 · 400 거절 시 재전송)
- 🧹 **UI 정리**: 영상 · 사전 링크는 버튼으로만 붙여 글 링크와 겹치지 않게 하고, 수어 설명의 HTML 문자 참조(`4&#8231;5지` 등)를 글자로 바꿔 보여 줍니다.

### Sprint 3 · 실전 회화와 지능형 검색
- 🗣️ **`/문장수어`**: 한국 속담 · 격언/사자성어 · 명언/문학(수능 필적확인란) · 일상 회화 · VRChat 실전 수어 95문장. 예전 `/명언` · `/격언` 을 이 명령어로 통합했습니다.
  - ✍️ 모달로 수어문을 적으면 카드 아래 **공개 스레드**에 올라가고, 스레드 첫 메시지가 문장에 맞춘 **토론 화두**를 던집니다.
  - 💡 **참고용 예시 어순**(글로스 · 비수지 신호 팁)은 누른 사람에게만 보이고, 제출 직후에는 내 수어문과 나란히 보여 줍니다.
  - 🔎 제출한 수어문에서 사전 단어를 찾아 **고화질 수형 삽화**로 바로 연결합니다. (대표 단어명 · 동의어 · `-하다` 형태)
  - 봇을 다시 켜도 예전 카드의 버튼이 그대로 동작합니다. (`discord.ui.DynamicItem`)
- 🔍 **`/수어검색` 스마트 검색**: 정확히 같은 단어가 1개면 바로 상세 카드, 동음이의어 · 다의어는 분야별 선택 메뉴, 검색어가 들어간 단어는 선택 메뉴, 결과가 없으면 국립국어원 한국수어사전 검색 링크를 보여 줍니다. 표제어의 동의어로도 찾습니다.
- 🔤 **동의어 저장**: 수어사전 표제어에 함께 적힌 다른 이름(`고맙다,감사` 의 `감사`)을 `sign_words.aliases` 에 저장해 단어 찾기 정확도를 높였습니다. VM 에서 수어 API 가 안 될 때는 국내 PC 에서 `scripts/sync_db_local.py` 로 동기화합니다.

### Sprint 4 · 안전망 (점검 · 안정화)
- 💾 **매일 DB 백업 · 복구 훈련**: `scripts/backup_db.py` 가 운영 DB 를 `pg_dump` 로 받아 목차까지 확인하고 14일치를 보관합니다. `systemd` 타이머로 매일 새벽 4시 17분에 돌고, 실패하면 관리 채널에 알립니다. `--restore` 로 빈 시험용 DB 에 되살려 행 수를 확인할 수 있습니다. PC 동기화(`sync_db_local.py`)도 저장 직전 단어 표를 스냅샷으로 남깁니다.
- 🩺 **헬스비트 · 데드맨 스위치 · `/상태`**: 봇이 5분마다 `bot_health` 에 살아 있음을 기록하고, 모두 정상일 때만 바깥 감시 서비스(`HEALTHCHECK_URL`)에 핑을 보냅니다. 핑이 끊기면 감시 서비스가 알려 줍니다. 시작 · Cog 로드 실패 · DB 기록 연속 실패는 관리 채널 웹훅(`ALERT_WEBHOOK_URL`)으로 알립니다.
- 🗄️ **운영 DB 필수화**: `REQUIRE_DATABASE_URL=1` 이면 `DATABASE_URL` 없이 시작하지 않습니다. (로컬 SQLite 로 조용히 켜져 포인트가 '초기화된 것처럼' 보이는 사고 방지) 빈 DB 에 더미 단어도 넣지 않습니다.
- 🧷 **명령어 동기화 가드 · 정상 종료**: Cog 가 하나라도 로드에 실패하면 슬래시 명령어 동기화를 건너뛰어, 그 Cog 의 명령어가 디스코드 목록에서 지워지지 않게 합니다. `systemd` 의 종료 신호(SIGTERM)를 받으면 봇과 DB 연결을 정리하고 끝냅니다.
- 🔐 **권한 최소화**: 특권 인텐트(메시지 내용 · 멤버 목록)와 접두사 명령어(`!help`)를 쓰지 않습니다. 관리자 명령어는 일반 멤버 목록에서 숨기고, `/수어삭제` 는 단어 ID 로 한 건만 확인 후 지웁니다.
- ⚡ **퀴즈 선응답 · DB 타임아웃**: 퀴즈 버튼을 누르면 DB 기록보다 먼저 응답해 3초 만료(10062)를 막고, DB 연결 · 대기에 10초 상한을 둬 한쪽이 멈춰도 봇 전체가 묶이지 않게 했습니다.
- ✅ **테스트 · CI**: `tests/` (pytest) 와 GitHub Actions 로 문법 · 린트 · 테스트 · 의존성 취약점을 매번 확인하고, 라이브러리는 취약점이 고쳐진 버전 이상 · 다음 주 버전 미만으로 묶었습니다. (Dependabot 주간 PR)

## 🧠 기술적 특징 (Technical Highlights)

- **discord.py v2.x Async & Slash Commands**
  모든 슬래시 명령어는 시작 직후 `defer()` 로 응답을 미뤄, 디스코드의 3초 응답 제한(`10062 Unknown Interaction`)에 걸리지 않습니다. 기능별 Cog(`cogs/`)는 봇이 시작할 때 자동으로 로드됩니다.
- **클라우드 · 로컬 이중 DB 지원 (PostgreSQL / SQLite)**
  `.env` 의 `DATABASE_URL` 하나로 **클라우드 PostgreSQL**(`asyncpg` 커넥션 풀 1~5개)과 **로컬 SQLite** 를 갈아탑니다. SQL은 한 벌만 쓰고 자리표시자(`?` ↔ `$1`)와 방언 차이는 얇은 백엔드 어댑터가 흡수하기 때문에, `cogs/` 코드는 어느 쪽에서도 수정 없이 그대로 동작합니다. 접속 문자열의 `sslmode` 보정 · 풀러(pooler) 감지 · 절전 상태 재접속까지 자동으로 처리합니다.
- **aiosqlite WAL 모드 및 PRAGMA 최적화 (로컬 모드)**
  `journal_mode=WAL` 로 읽기와 쓰기가 서로를 막지 않고, `synchronous=NORMAL` 로 커밋마다 디스크 동기화를 하지 않아 쓰기가 빠릅니다. LIKE 검색은 `%` · `_` 와일드카드 이스케이프와 검색어 50자 제한으로 패턴 폭주(DoS)를 막습니다.
- **인메모리 캐싱 (In-Memory Caching)**
  전체 단어 수 · 분류 목록처럼 자주 읽는 집계값은 메모리에 보관해 즉시 돌려줍니다. 동기화 · 삭제가 일어나면 캐시가 자동으로 비워지고, 조회 도중 데이터가 바뀐 경우에는 옛값을 저장하지 않도록 세대(generation) 검사를 합니다.
- **수형 사진 임베드 & 미디어 Fallback (`utils/media.py`)**
  국립국어원 수형 이미지(`signImages`)를 임베드 **본문 아래 이미지**로 띄워, 외부 링크를 누르지 않고도 디스코드 안에서 손 모양을 바로 볼 수 있습니다. 원본이 215×161 이라 오른쪽 위 썸네일(80×80)로 줄이면 모바일에서 알아보기 어려워 본문 이미지를 씁니다. 영상 · 사전은 모바일에서 누르기 쉬운 **링크 버튼으로만** 붙입니다. (본문에 같은 글 링크를 겹쳐 두지 않으며, 디스코드가 메시지를 거절해 버튼을 빼고 다시 보낼 때만 글 링크로 대신 붙입니다)
  - **수형 이미지 스토리보드**: API 의 `signImages` 에는 국립국어원 **수어 삽화**(`IMG…_700X466.jpg`, 단어마다 1~3장)가 옵니다. 모두 `image_urls` 컬럼에 저장하고, 대표 사진(`image_url`)도 삽화 1장째를 씁니다. (삽화가 없는 단어만 영상 캡처 `MOV…_215X161.jpg`) 여러 장이면 Pillow 로 **①▶② 순서 번호를 붙여 한 장으로 이어 붙여** 보냅니다. 모바일 디스코드는 이미지를 화면 폭에 맞춰 줄이므로 **한 줄에 2장**(칸마다 화면의 절반 · 약 481×320)씩 놓고, 3장째는 다음 줄 가운데에 둡니다. (최대 6장) `image_urls` 가 빈 예전 데이터는 대표 사진 1장을 씁니다.
  - 수어 설명의 HTML 문자 참조(`4&#8231;5지` 등)는 글자로 바꿔 보여 줍니다. (동기화할 때도 바꿔서 저장)
  - 국립국어원 **링크**(버튼 · 제목 · 글 링크, `*.korean.go.kr`)는 **화면에 내보낼 때만** `https://` 로 바꿉니다. DB 에 저장된 원본은 그대로 둡니다. (동기화가 원본 주소로 중복을 판정하기 때문입니다)
  - 임베드 **사진은 봇이 직접 받아 첨부 파일로 올립니다** (`attachment://sign.jpg`). 주소만 넘기면 디스코드 서버가 국립국어원에서 사진을 받아 와야 하는데, 운영 환경에서 사진이 표시되지 않았기 때문입니다.
  - **디스크 영구 캐시**: 받은 사진은 `data/cache/images/` 에 저장해 두고, 다음부터는 국립국어원을 거치지 않고 디스크에서 바로 꺼냅니다. (찾는 순서: 메모리 512장 → 디스크 → 국립국어원 · 전체 3,600장을 모아도 수십 MB)
  - 국립국어원에서 받을 때는 연결 **3초** · 한 번에 **5초**까지 기다리고, 시간 초과 · 연결 끊김 · 5xx 면 **한 번 더** 받습니다. 끝내 받지 못한 주소는 10분 동안 다시 시도하지 않습니다.
  - **서버 차단기**: 같은 서버에서 연결 실패가 3번 이어지면 10분 동안 그 서버에 요청하지 않습니다. 서버 장애 중에는 디스크에 없는 사진을 기다림 없이 바로 안내 문구로 넘기고(`🚧 … 사진 받기를 멈춥니다` 로그), 10분 뒤 한 번 다시 시도해 복구되면 `✅ … 다시 응답합니다` 로그와 함께 정상으로 돌아옵니다.
  - 요청은 일반 브라우저와 같은 헤더(User-Agent · Referer · Accept)로 보냅니다.
  - ⚠️ 국립국어원 사진 서버(`sldict.korean.go.kr`)는 **http(80번)가 닫혀 있고 https(443번)만 응답**합니다. (2026-10-08 확인 · 국내 PC · 운영 VM 모두 https 200) 그래서 봇은 DB 의 `http://` 주소를 **받을 때만 `https://` 로 바꿔** 요청합니다. 디스크 캐시 파일 이름은 원래 주소 기준이라, 이전에 옮겨 둔 캐시도 그대로 씁니다. 필요하면 국내 PC 에서 일괄로 받아 옮길 수도 있습니다. → [수형 사진 캐시 옮기기](#️-수형-사진-캐시-옮기기-국내-pc--vm)
  - **오늘의 수어 미리 받기**: 매일 자정(KST)과 봇이 켜질 때, 최근 14일 안에 `/오늘의수어` 를 쓴 유저들의 오늘 단어 사진을 미리 받아 둡니다. (단어가 유저마다 달라서 유저 기준으로 고르며, 기다리는 사람이 없으니 한 번에 20초까지 기다립니다)
  - 끝내 사진을 받지 못하면 사진 칸을 비우고 `📷 사진` 칸에 "국립국어원 미디어 서버가 늦게 응답해 사진을 불러오지 못했어요" 안내를 붙입니다.
  - 사진이 없거나 주소가 이상하면(공백 · 잘못된 형식 · 2,048자 초과, 버튼은 512자 초과) 미리 걸러 사진 없이 설명 · 링크만 보여 줍니다.
  - 그래도 디스코드가 `400 Bad Request` 로 거절하면 **사진 · 제목 링크 · 링크 버튼만 빼고 한 번 더** 보냅니다. 퀴즈 보기 버튼은 그대로 남습니다.
  - 사진은 명령어가 응답을 미룬(`defer`) 뒤에 받으므로 3초 응답 제한에 걸리지 않습니다. 퀴즈 채점 화면처럼 메시지를 고칠 때는 다시 받지 않고 처음 올린 첨부 파일을 그대로 씁니다.
- **클릭형 페이지네이션 (`SignPaginatorView`)**
  `discord.ui.View` 기반의 `◀ 이전 · 1 / N 페이지 · ▶ 다음` 버튼 컴포넌트입니다. 페이지는 필요할 때만 DB에서 불러오고(LIMIT/OFFSET) 한 번 본 페이지는 다시 쓰며, 명령어를 실행한 사람만 조작할 수 있고 마지막 조작 60초 뒤 버튼이 자동으로 잠깁니다. (`utils/paginator.py`)
- **보안: 유저별 쿨다운 & 관리자 2중 검증**
  일반 명령어는 유저당 3초에 1회로 제한(Rate Limit)되고, 초과하면 본인에게만 안내가 보입니다. 관리자 명령어는 `has_permissions(administrator=True)` 와 `.env` 의 `ADMIN_USER_IDS` 를 함께 확인하며, 목록이 잘못 적혀 있으면 관리자 명령어가 잠기는 fail-closed 방식입니다. 목록 밖 사용자의 시도는 로그로 남습니다.
- **끊겨도 스스로 돌아오는 상시 가동**
  디스코드가 잠깐 5xx 를 돌려주거나 네트워크가 흔들려도 프로세스를 죽이지 않고 30초 → 60초 → … → 최대 10분 간격으로 다시 접속합니다. 토큰이 틀렸거나 특권 인텐트가 꺼진 것처럼 사람이 고쳐야 하는 문제는 무엇을 고쳐야 하는지 알리고 즉시 멈춥니다. DB 쪽도 오래 쉰 커넥션을 풀이 먼저 정리하고, 그래도 끊긴 커넥션을 잡으면 **조회에 한해** 한 번 다시 시도합니다. (쓰기를 다시 보내면 포인트가 두 번 지급될 수 있어 일부러 재시도하지 않습니다)
- **스마트 수어 검색 (`/수어검색`)**
  검색 결과를 '정확히 같은 단어 → 같은 이름의 여러 수어 → 다른 이름(동의어) → 검색어가 들어간 단어' 순으로 판단해, 바로 카드 · 의미 고르기 메뉴 · 단어 고르기 메뉴 중 알맞은 화면을 보여 줍니다. 고르기 메뉴는 채널의 누구나 쓸 수 있고(카드는 고른 사람에게만), 페이지 넘기기는 검색한 사람만 합니다. 메뉴는 마지막 조작 5분 뒤 잠깁니다.
- **참여형 문장 수어 (`cogs/sentences.py`)**
  카드 버튼은 `custom_id` 에 문장 번호를 담은 **`discord.ui.DynamicItem`** 이라 봇을 다시 켜도 예전 카드에서 그대로 동작합니다. 수어문은 **디스코드 모달(Modal)** 로 받아 카드 메시지의 **공개 스레드**에 올리며, 같은 카드에 여러 명이 동시에 제출해도 스레드는 하나만 열립니다. (스레드를 열 수 없는 곳이면 카드에 답장으로) 유저가 적은 글은 마크다운 · 멘션을 무력화하고 알림 없이 올립니다. 하루 첫 제출 보상은 퀴즈 보상과 같은 방식(유저 행 잠금 + 조건부 UPDATE)이라 동시에 여러 번 제출해도 한 번만 지급됩니다.
  문장 · 참고 예시 수어문 · 표현 팁은 `utils/sentence_seed.py` 에서 관리하고, 봇이 켜질 때 DB(`sign_sentences`)로 맞춥니다. 관련 단어는 시드에 **단어명**으로 적고 켜질 때 이 DB 의 `word_id` 로 바꿔 넣으므로, 로컬 SQLite · 클라우드 DB 처럼 단어 ID 가 서로 달라도 그대로 연결됩니다.
  단어 찾기는 메모리 색인(`utils/word_index.py`)으로 합니다. 대표 단어명이 같은 단어가 있으면 그것만 쓰고, 없을 때만 다른 이름 · `-하다` 형태로 찾습니다. 수어사전 표제어는 `고맙다,감사` 처럼 낱말 여러 개를 묶어 두는 경우가 많아, 대표 단어명 말고도 함께 적힌 **다른 이름(동의어 · `sign_words.aliases`)** 과 `부탁 ↔ 부탁하다` 형태로도 찾습니다. 단어가 동기화 · 삭제되면 색인을 새로 만듭니다.
  표현 팁의 비수지 신호는 판정 의문문(눈썹 올림 · 턱 살짝 듦) · 의문사 의문문(미간 찌푸림) · 부정(고개 좌우) · 정도(손동작 크기 · 속도와 표정 일치) 네 가지 표준 문구로만 씁니다.
- **개인화 학습 데이터**
  `quiz_logs`(퀴즈 풀이 기록) · `user_quiz_notes`(오답노트) · `user_bookmarks`(단어장) 테이블로 유저별 학습 이력을 관리합니다. 오답노트는 `UNIQUE(user_id, word_id)` 로 단어당 한 줄만 두고 틀릴 때마다 횟수를 쌓으며, 보상 상한 확인 · 오답 누적 · 복습 해결 판정을 SQL 한 문장(조건부 UPDATE · UPSERT)으로 처리합니다. PostgreSQL 에서는 보상 트랜잭션마다 유저 행을 먼저 잠가, 같은 유저가 여러 문제를 동시에 맞혀도 상한을 넘겨 지급되지 않습니다. 기존 DB는 봇 시작 시 데이터를 유지한 채 자동으로 마이그레이션됩니다.

## 🛠️ 기술 스택 (Tech Stack)
- **Language**: Python 3.11+ 권장 (3.10 동작 · CI 는 3.10 · 3.13 에서 확인)
- **Framework**: `discord.py` v2.x (Slash Commands, Discord UI Components)
- **Database**: `asyncpg` (Cloud PostgreSQL · Supabase / Neon) · `aiosqlite` (로컬 Fallback, WAL mode)
- **Network / Config**: `aiohttp`, `python-dotenv`
- **Infra**: Oracle Cloud Always Free Ubuntu VM (`systemd` 상시 서비스 · 백업 타이머) · Supabase PostgreSQL
- **Quality**: `pytest` · `ruff` · GitHub Actions CI · `pip-audit` · Dependabot
- **Open API**: 국립국어원 한국수어사전 / 문화공공데이터광장 API
> 본 프로젝트는 국립국어원(한국수어사전) 및 문화공공데이터광장의 Open API 데이터를 활용하여 제작되었습니다.

## 🗂️ 프로젝트 구조
```text
Leemisut-bot/
├── main.py                # 엔트리 포인트 (Cog 자동 로드 · DB 연결 · 동기화 가드 · 헬스비트 · 정상 종료)
├── database.py            # DB 계층 (PostgreSQL · SQLite 이중 지원 · 스키마 · 캐시 · 퀴즈 기록 · 오답노트 · 단어장)
├── migrate_to_cloud.py    # 로컬 SQLite ➔ 클라우드 PostgreSQL 데이터 이전 스크립트
├── scripts/
│   ├── backup_db.py             # 운영 DB 백업 · 목차 확인 · 오래된 덤프 정리 · 복구 훈련(--restore)
│   ├── forget_users.py          # 회원 기록 삭제 (DM 요청 처리 · 백업을 복구한 뒤 다시 지우기)
│   ├── sync_db_local.py         # 수어사전 전체 동기화를 PC 에서 실행 (VM 에서 수어 API 가 안 될 때)
│   ├── bulk_download_images.py  # 수형 사진 일괄 다운로드 (국내 PC ➔ 압축 ➔ VM 디스크 캐시)
│   └── inspect_sign_images.py   # 수어 API 의 signImages 에 무엇이 오는지 확인 (DB 는 건드리지 않음)
├── cogs/
│   ├── general.py         # /안녕 · /내정보
│   ├── privacy.py         # /내기록삭제 · 오래된 삭제 요청 정리
│   ├── sign_language.py   # /오늘의수어 · /수어검색 · /수어퀴즈 · /오답노트 · /복습퀴즈 · /단어장저장 · /수어단어장
│   ├── sentences.py       # /문장수어 (문장 카드 · 수어문 모달 · 토론 스레드 · 참고 예시 · 관련 단어 · 내가 쓴 단어)
│   └── admin.py           # /수어동기화 · /수어전체동기화 · /수어삭제 · /수어목록 · /상태 (관리자)
├── utils/
│   ├── ksl_api.py         # 수어사전 Open API 클라이언트 (수집 · 검증 필터)
│   ├── runtime.py         # 운영 안전장치 (켜기/끄기 값 · 운영 DB 필수화 · 코드 버전 · 알림 웹훅 · 감시 핑)
│   ├── media.py           # 미디어 주소 다듬기 (https 변환 · 검증) · 링크 버튼 · 400 거절 시 재전송
│   ├── paginator.py       # SignPaginatorView (공용 페이지 버튼 UI)
│   ├── rewards.py         # 보상 밸런스 (포인트 · 경험치 · 일일 상한선)
│   ├── sentence_seed.py   # /문장수어 기본 문장 · 참고 예시 수어문 · 표현 팁 · 관련 단어 (여기서 고치고 봇 재시작)
│   ├── word_index.py      # 낱말 → 사전 단어 색인 (대표 단어명 · 다른 이름 · -하다 형태)
│   └── hangul.py          # 한글 조사 고르기 ('무엇'을 · '배'가)
├── sql/
│   ├── schema_postgres.sql  # 클라우드 DB 테이블 생성 DDL (Supabase · Neon SQL 편집기용)
│   ├── reader_role.sql        # 집 PC 도구가 쓰는 읽기 전용 DB 계정 (비밀번호는 들어 있지 않음)
│   └── revoke_public_api.sql  # Supabase 공개 API 권한 회수 · 되돌리기 (2026-12-27 적용)
├── ops/                   # 집 PC(Windows)에서 도는 감시 · 백업 도구 KslGuard
├── deploy/                # systemd 기준본: leemisut.service · leemisut-backup.service · leemisut-backup.timer
├── tests/                 # pytest (DB · 안전장치 · 백업 · 봇 조립 · 집 PC 도구) - 디스코드 · 운영 DB 에 접속하지 않음
├── .github/               # CI (컴파일 · ruff · pytest · pip-audit) · Dependabot
├── assets/                # 프로필 이미지
├── data/                  # 로컬 SQLite DB (DATABASE_URL 이 없을 때) · cache/images/ 수형 사진 캐시 (자동 생성 · Git 제외)
├── .env.example           # 환경 변수 예시
├── requirements.txt       # 운영 라이브러리 (취약점 수정 버전 이상 · 다음 주 버전 미만)
└── requirements-dev.txt   # 개발 · CI 용 (pytest · ruff)
```

## 🚀 실행 가이드 (로컬 · 개발용)

> 🖥️ 실제 서버에서 24시간 돌리는 방법은 아래 [운영 환경](#️-운영-환경-oracle-cloud-vm) 을 봐 주세요.

### 0. 준비물
- **Python 3.11 이상 권장** (3.10 도 동작하지만 Pillow 최신 보안 패치를 받으려면 3.11 이상이 필요합니다)
- **디스코드 봇 토큰**: [Discord Developer Portal](https://discord.com/developers/applications)에서 봇을 만들어 주세요. Sprint 4부터 **특권 인텐트(Privileged Gateway Intents)는 쓰지 않으므로** `MESSAGE CONTENT` · `SERVER MEMBERS` 는 꺼 두면 됩니다. 서버에 초대할 때는 `bot` · `applications.commands` 권한 범위(scope)가 필요합니다.
  `/문장수어` 토론 스레드를 위해 봇 역할에 **공개 스레드 만들기 · 스레드에서 메시지 보내기** 권한도 주세요. (없으면 카드에 답장으로 올립니다)
- **(동기화용) 수어 API 인증키**: [문화공공데이터광장](https://www.culture.go.kr/data)에서 발급받은 인증키가 있어야 `/수어동기화` · `/수어전체동기화` 로 실제 자료를 받아올 수 있습니다.

### 1. 저장소 복제 & 패키지 설치
```bash
git clone https://github.com/LeeSimYul/Leemisut-bot.git
cd Leemisut-bot
python -m venv venv
```

가상환경을 켠 뒤 패키지를 설치합니다. (Windows: `venv\Scripts\activate` · macOS/Linux: `source venv/bin/activate`)

```bash
pip install -r requirements.txt
```

### 2. 환경 변수 설정 (`.env`)
`.env.example` 을 복사해 `.env` 를 만들고 값을 채워 주세요. (Windows: `copy .env.example .env`)

```bash
cp .env.example .env
```

| 변수 | 필수 | 설명 |
|---|:---:|---|
| `DISCORD_TOKEN` | ✅ | 디스코드 봇 토큰 |
| `KSL_API_KEY` | 동기화 시 | 문화공공데이터광장 수어 API 인증키 |
| `DATABASE_URL` | 선택 | 클라우드 PostgreSQL 주소. 넣으면 클라우드 DB, 비우면 로컬 `data/imisut.db` 를 씁니다. → [클라우드 DB 연동](#️-클라우드-db-연동-supabase--neon) |
| `DEV_GUILD_ID` | 선택 | 테스트 서버 ID. 넣으면 그 서버에 슬래시 명령어가 즉시 반영됩니다. |
| `ADMIN_USER_IDS` | 선택 | 봇 관리자 디스코드 유저 ID (쉼표로 여러 명). 비우면 서버 관리자 권한만 확인합니다. |
| `DB_PATH` | 선택 | 로컬 SQLite 파일 경로 (기본값: `data/imisut.db` · `DATABASE_URL` 이 없을 때만 씁니다) |
| `KSL_API_ENDPOINT` | 선택 | 다른 수어 API를 쓸 때만 지정 (기본값: 국립국어원 일상생활수어) |

> 💡 선택 항목은 `.env.example` 에 주석(`#`)으로 들어 있습니다. 쓰려면 맨 앞의 `#` 을 지우고 값을 넣어 주세요. (`DEV_GUILD_ID` 는 반드시 숫자로 된 서버 ID여야 합니다)  
> ⚠️ `.env` 에는 봇 토큰이 들어 있으므로 **절대 커밋하지 마세요.** (`.gitignore` 에 이미 포함되어 있습니다)

### 3. 봇 실행
```bash
python main.py
```

아래와 같은 로그가 보이면 정상입니다.
```text
🗄️ DB 연결 완료: SQLite 파일 .../data/imisut.db          ← DATABASE_URL 이 없을 때
🗄️ DB 연결 완료: PostgreSQL db.xxxx.supabase.co:5432/postgres  ← 클라우드에 붙었을 때
🧩 Cog 로드 완료: cogs.admin / cogs.general / cogs.sign_language
🔗 전역 슬래시 명령어 N개 동기화
✨ 수어 연구학 조교 이미숫(이)가 성공적으로 디스코드에 접속했습니다!
```

### 4. 첫 설정
1. 처음 실행하면 DB 테이블이 자동으로 만들어지고(로컬 모드면 `data/imisut.db` 파일까지) 테스트용 단어 4개가 들어갑니다.
2. 관리자 계정으로 `/수어전체동기화` 를 실행하면 실제 수어 자료(약 3,700건)가 채워집니다.
3. `DEV_GUILD_ID` 없이 전역으로 동기화하면 슬래시 명령어가 목록에 뜨기까지 최대 1시간쯤 걸릴 수 있습니다.
4. `/문장수어` 문장은 봇이 켜질 때 자동으로 들어갑니다. 시작 로그의 `🗣️ 문장 수어: 문장 N개 준비 · 관련 단어 M개 연결` 로 확인하세요. 사전에 없는 관련 단어명은 같은 줄에 나오니, `utils/sentence_seed.py` 에서 사전에 있는 단어명으로 고쳐 주세요. (`/수어전체동기화` 뒤에는 봇을 다시 켜야 관련 단어가 다시 연결됩니다)
   같은 줄의 `다른 이름 N개로 찾음` 이 0 이면 아직 동의어가 저장되지 않은 DB 입니다. 전체 동기화(`/수어전체동기화` 또는 PC 의 `scripts/sync_db_local.py`)를 한 번 하면 채워집니다.

## 🖥️ 운영 환경 (Oracle Cloud VM)

실제 서비스는 **오라클 클라우드 Always Free 우분투 VM**에서 `systemd` 백그라운드 서비스로 24시간 돌고, 데이터는 **Supabase PostgreSQL**에 저장됩니다. 봇이 켜져 있는 컴퓨터와 데이터가 분리되어 있어, 서버를 옮기거나 다시 만들어도 포인트 · 출석 · 퀴즈 기록 · 단어장이 그대로 이어집니다.

| 구분 | 구성 |
|---|---|
| 서버 | Oracle Cloud Always Free · Ubuntu (`~/Leemisut-bot`) |
| 실행 | `systemd` 서비스 `leemisut` (부팅 시 자동 시작 · 비정상 종료 시 자동 재시작) |
| 데이터베이스 | Supabase PostgreSQL (Transaction Pooler · 6543 / 백업은 같은 호스트의 Session Pooler · 5432) |
| 파이썬 | 저장소 안의 가상환경 `venv` |
| 서비스 설정 | 저장소의 `deploy/leemisut.service` 가 기준본입니다 |
| 백업 | `leemisut-backup.timer` 가 매일 04:17(KST) `scripts/backup_db.py` 실행 → `backups/` (14일 보관) |
| 감시 | 5분마다 헬스비트(`bot_health`) · 바깥 감시 핑(`HEALTHCHECK_URL`) · 관리 채널 알림(`ALERT_WEBHOOK_URL`) |

### 서버 업데이트 · 배포
코드를 고쳐 GitHub `main` 에 올리고 **CI 가 초록색(✅)인지 확인한 뒤**, VM에서 반영합니다. 배포 전에 지금 버전을 태그로 표시해 두면 문제가 생겼을 때 바로 되돌릴 수 있습니다.

```bash
cd ~/Leemisut-bot && git tag -f before-deploy && git pull && venv/bin/pip install -r requirements.txt && sudo systemctl restart leemisut
```

반영 뒤에는 로그의 `🏷️ 코드 버전: xxxxxxx` 가 GitHub 의 최신 커밋과 같은지, 디스코드에서 `/상태` 가 `정상` 인지 확인해 주세요.

### 롤백 (이전 버전으로 되돌리기)
새 버전에서 문제가 생기면 배포 전에 붙여 둔 태그로 돌아갑니다. (코드만 되돌리며 DB 는 그대로입니다)

```bash
cd ~/Leemisut-bot && git checkout before-deploy && venv/bin/pip install -r requirements.txt && sudo systemctl restart leemisut
```

원인을 고쳐 `main` 에 다시 올린 뒤에는 `git checkout main && git pull` 로 돌아오면 됩니다. 롤백 중에는 `/상태` 의 버전이 태그의 커밋으로 보입니다.

### 서비스 · 백업 타이머 설치 (처음 한 번)
저장소의 `deploy/` 에 있는 systemd 설정을 VM 에 깝니다. VM 사용자 이름이 `ubuntu` 가 아니거나 저장소 위치가 다르면 파일 안의 `User` · 경로를 먼저 고쳐 주세요.

```bash
systemctl cat leemisut                                    # 지금 설정과 비교
sudo cp deploy/leemisut.service deploy/leemisut-backup.service deploy/leemisut-backup.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl restart leemisut
sudo systemctl enable --now leemisut-backup.timer
systemctl list-timers leemisut-backup                     # 다음 실행 시각 확인
```

### 백업 · 복구 훈련
백업에는 서버(PostgreSQL 17)보다 낮지 않은 `pg_dump` 가 필요합니다. 운영 VM(Ubuntu 26.04)은 기본 저장소의 `postgresql-client` 가 18 이라 그대로 설치하면 됩니다. 기본 버전이 17 보다 낮은 우분투(24.04 이하)에서는 PostgreSQL 공식(PGDG) 저장소를 먼저 추가해 주세요.

```bash
# 우분투 24.04 이하만: sudo apt install -y postgresql-common && sudo /usr/share/postgresql-common/pgdg/apt.postgresql.org.sh
sudo apt update && sudo apt install -y postgresql-client && pg_dump --version
cd ~/Leemisut-bot && venv/bin/python scripts/backup_db.py          # 지금 한 번 백업 → backups/leemisut_<시각>.dump
venv/bin/python scripts/backup_db.py --verify backups/leemisut_<시각>.dump   # 목차 확인
journalctl -u leemisut-backup -n 30                                 # 타이머 실행 결과
```

**복구 훈련(분기에 한 번 권장)**: 빈 시험용 DB 에 덤프를 되살려 테이블별 행 수를 확인합니다. 운영 DB(`DATABASE_URL` 과 같은 곳)를 대상으로 주면 스크립트가 거부합니다.

```bash
# 예: Docker 가 있는 PC 에서 시험용 PostgreSQL 17 을 잠깐 띄워 복구
docker run -d --name restore-test -e POSTGRES_PASSWORD=test -p 55432:5432 postgres:17
python scripts/backup_db.py --restore backups/leemisut_<시각>.dump --target postgresql://postgres:test@localhost:55432/postgres
docker rm -f restore-test
```

> 💡 실제 사고 때는 새 Supabase 프로젝트(또는 빈 DB)에 `--restore` 로 되살려 행 수를 확인한 뒤, `.env` 의 `DATABASE_URL` 을 그쪽으로 바꾸고 봇을 다시 켜는 방식을 권합니다.  
> ⚠️ `backups/` 에는 유저 기록이 담겨 있어 Git 에 올라가지 않습니다. VM 이 사라지면 백업도 함께 사라지므로, 가끔 덤프 한 개를 운영자 PC 등 다른 곳에도 보관해 주세요.

### 회원 기록 삭제
회원은 `/내기록삭제` 로 자기 기록을 직접 지웁니다. 서버를 나간 회원이 DM 으로 요청하면 운영자가 대신 지웁니다. 두 경우 모두 유저 ID 와 지운 시각만 `deletion_requests` 표에 366일 남습니다. 옛 백업을 복구했을 때 다시 지우기 위해서입니다.

```bash
cd ~/Leemisut-bot
venv/bin/python scripts/forget_users.py --user 123456789012345678         # 미리보기
venv/bin/python scripts/forget_users.py --user 123456789012345678 --yes   # 삭제 (되돌릴 수 없음)
```

**백업을 복구했다면 봇을 켜기 전에** 그 백업보다 나중에 지운 회원을 다시 지워 주세요. `--ledger` 에는 가장 최근 집 PC 백업 파일을, 시각에는 복구한 백업이 만들어진 때(KST)를 적습니다.

```bash
venv/bin/python scripts/forget_users.py --after-restore "2026-12-27 04:00" --ledger leemisut-261228.sqlite         # 미리보기
venv/bin/python scripts/forget_users.py --after-restore "2026-12-27 04:00" --ledger leemisut-261228.sqlite --yes
journalctl -u leemisut | grep '내 기록 삭제'      # 마지막 백업 뒤에 지운 회원은 여기서 찾아 --user 로 지웁니다
```

새 DB 로 옮겼다면 집 PC 백업을 위해 `sql/reader_role.sql` 도 다시 실행합니다. (덤프에는 읽기 계정 규칙을 넣지 않고 복구합니다)

### 헬스비트 · 알림 · 감시
- `.env` 에 `ALERT_WEBHOOK_URL`(관리 채널 웹훅)을 넣으면 **시작 · Cog 로드 실패 · SQLite 로 켜짐 · DB 기록 3회 연속 실패(약 15분) · 백업 실패**를 알려 줍니다.
- `HEALTHCHECK_URL` 에 바깥 감시 서비스(예: healthchecks.io, 주기 5분 · 유예 10분)의 핑 주소를 넣으면, 봇이 **디스코드에 붙어 있고 · DB 에 기록했고 · Cog 실패가 없을 때만** 5분마다 핑을 보냅니다. VM 이 꺼지거나 봇이 멈추면 핑이 끊겨 감시 서비스가 알려 줍니다.
- 디스코드에서 `/상태` 로 마지막 헬스비트 · DB 연결 · 사진 서버 상태를 바로 볼 수 있습니다.

### 집 PC 감시 · 백업 (KslGuard)
VM 과 따로, 운영자의 Windows PC 에서도 DB 를 지켜봅니다. VM 이 사라져도 백업이 남게 하려는 두 번째 안전망입니다.

| 예약 작업 | 언제 | 하는 일 |
|---|---|---|
| `\KslGuard\Watch` | 5분마다 | 봇 헬스비트가 12분 넘게 없거나 DB 에 연달아 못 붙으면 알림 |
| `\KslGuard\Backup` | 매일 04:00 | 표 9개를 SQLite 파일로 받아 원본과 해시 비교 (일간 30개 · 월간 12개 보관) |
| `\KslGuard\RestoreDrill` | 매달 1일 05:00 | 최신 백업의 사본을 열어 읽기 · 쓰기 연습 |

- DB 에는 **읽기 전용 계정**(`sql/reader_role.sql`)으로만 붙습니다. 접속 주소는 저장소가 아니라 PC 에 Windows 암호화(DPAPI)로 보관합니다.
- 설치 · 다시 등록: `powershell -ExecutionPolicy Bypass -File ops\windows\install.ps1`
- 예약 작업은 저장소 폴더의 코드를 그대로 실행합니다. PC 에서 `git pull` 한 뒤에는 `venv\Scripts\python.exe ops\run_job.py backup` 으로 한 번 확인해 주세요.

### 상태 확인 · 문제 해결

```bash
sudo systemctl status leemisut
```
지금 살아 있는지 확인합니다. `active (running)` 이면 정상입니다.

```bash
journalctl -u leemisut -f
```
로그를 실시간으로 봅니다. (`Ctrl+C` 로 빠져나옵니다) 시작할 때 아래 순서로 나오면 정상입니다.

```text
🏷️ 코드 버전: xxxxxxx
🗄️ DB 연결 완료: PostgreSQL aws-0-xxxx.pooler.supabase.com:6543/postgres · 풀러(prepared statement 끔)
🖼️ 수형 이미지: 대표 사진 N개 · 이미지 목록(삽화) K개 / 전체 M개
🔐 봇 관리자 1명 등록 (ADMIN_USER_IDS)
🧩 Cog 로드 완료: cogs.admin / cogs.general / cogs.sentences / cogs.sign_language
🔗 전역 슬래시 명령어 15개 동기화
✨ 수어 연구학 조교 이미숫(이)가 성공적으로 디스코드에 접속했습니다!
```

| 증상 | 확인할 것 |
|---|---|
| `status=1/FAILURE` 로 계속 재시작 | VM의 `.env` 가 비었거나 값이 잘못됨. `.env` 는 Git에 올라가지 않으므로 서버에서 직접 채워야 합니다 |
| `❌ REQUIRE_DATABASE_URL=1 인데 .env 에 DATABASE_URL 이 없습니다` | 운영 DB 주소가 빠졌습니다. `.env` 의 `DATABASE_URL` 을 확인해 주세요. 일부러 로컬 SQLite 로 켜려면 `REQUIRE_DATABASE_URL=0` |
| `🚫 Cog 로드 실패(...)가 있어 슬래시 명령어 동기화를 건너뜁니다` | 바로 위의 `❌ Cog 로드 실패` 오류를 고쳐 다시 켜 주세요. 그 사이 디스코드 목록에는 예전 명령어가 그대로 남아 있습니다 (누르면 오류). `/상태` 의 Cog 칸에도 표시됩니다 |
| `💔 헬스비트를 DB 에 기록하지 못했습니다` | DB 연결 문제입니다. Supabase 상태 페이지 · VM 네트워크를 확인해 주세요. 3번 이어지면 관리 채널로 알림이 갑니다 |
| `⚠️ 디스코드 접속이 끊겼습니다(N번째 시도)` | 디스코드 · 네트워크 일시 장애. 봇이 스스로 다시 붙으므로 기다리면 됩니다 |
| `❌ 디스코드가 토큰을 거부했습니다` | `DISCORD_TOKEN` 오타 · 따옴표 · 재발급 여부 확인 |
| 슬래시 명령어가 `10062` 로 실패 · `응답할 수 없는 상호작용` · `이미 다른 곳에서 응답한 상호작용` 로그 | 같은 토큰으로 **다른 PC에서도 봇이 켜져 있는지** 확인 (한 번에 한 곳만). VM 서비스를 멈춘 뒤에도 봇이 명령어에 답하면 다른 곳에서 켜져 있는 것입니다. 찾기 어려우면 개발자 포털에서 토큰을 재발급하고 VM `.env` 에만 넣어 주세요 |
| `🖼️ 수형 이미지: … 이미지 목록(삽화) 0개` | 삽화 목록이 저장되기 전에 동기화한 DB입니다. `/수어전체동기화` 를 한 번 더 실행하면 (VM 에서 수어 API 가 안 되면 [PC 에서 동기화](#-수어사전-동기화를-pc-에서-하기-vm-에서-수어-api-가-안-될-때)) 기존 단어의 대표 사진 · 삽화 목록이 삽화(`IMG…_700X466.jpg`)로 갱신됩니다 (같은 단어 · 같은 영상이면 같은 행을 갱신 · 중복 없음). 받은 삽화는 봇이 https 로 직접 받아 캐시합니다 |
| `디스코드가 사진 · 링크가 담긴 메시지를 거절해(400)` 로그 | 그 메시지는 사진 · 링크 버튼만 빠진 채로 이미 나갔습니다. 로그에 함께 찍힌 제목 · 사진 주소 · 오류 위치(`In embeds.0.image.url` 등)로 문제 단어를 찾아 주세요 |
| 임베드에 사진 대신 `📷 사진` 안내가 나옴 | 로그에서 `수형 사진을 받지 못했습니다` 줄의 이유를 확인해 주세요. 예외 종류가 앞에 붙습니다 (`ConnectionTimeoutError` = 서버가 연결을 받지 않음 · `TimeoutError` = 다 받지 못함 · `ClientConnectorError` = 연결 거부/DNS · `PhotoError · HTTP 404` 등). `🚧 … 사진 받기를 멈춥니다` 가 보이면 서버 장애로 보고 10분 동안 요청을 쉬는 중입니다. 한 번 받은 사진은 디스크에 남아 다음부터는 바로 나옵니다 |
| `🖼️ 오늘의 수어 사진 미리 받기` 로그 | 자정과 봇 시작 때 미리 받은 결과입니다 (`이미 있음` · `새로 받음` · `실패` 장수). 실패한 사진은 그 유저가 명령어를 쓸 때 다시 시도합니다 |
| 캐시를 비우고 싶을 때 | 봇을 멈추고 `rm -rf ~/Leemisut-bot/data/cache/images` 후 다시 켜면 됩니다 (폴더는 자동으로 다시 만들어집니다) |
| `🖼️ 수형 사진 직접 첨부 동작 확인` 로그 | 봇이 사진을 처음 받아 첨부에 성공했다는 뜻입니다. 봇을 켤 때마다 한 번만 나옵니다 |
| `저장된 사진 주소의 형식이 올바르지 않아 건너뜁니다` | DB 의 `image_url` 값에 공백 등이 섞여 있습니다. 로그에 찍힌 값으로 해당 단어를 찾아 주세요 |
| 영상 · 사전 버튼이 모바일에서 안 열림 | `utils/media.py` 의 `HTTPS_UPGRADE_DOMAINS` 를 `()` 로 비우면 링크도 원래 http 주소로 돌아갑니다 |
| `/수어전체동기화` 가 `도메인을 찾을 수 없습니다` | VM 에서 `getent hosts api.kcisa.kr` 를 실행해 아무것도 안 나오면 VM 에서 수어 API 주소를 찾지 못하는 것입니다 (http 로 바꿔도 같습니다). 국내 PC 에서 [`sync_db_local.py`](#-수어사전-동기화를-pc-에서-하기-vm-에서-수어-api-가-안-될-때) 로 동기화해 주세요 (이미 저장된 단어는 그대로 쓸 수 있습니다) |
| `/문장수어` 수어문이 스레드 대신 카드 **답장**으로 올라감 · `⚠️ 토론 스레드에 올리지 못했어요` | 봇 역할(또는 채널 권한)에 **공개 스레드 만들기 · 스레드에서 메시지 보내기 · 메시지 기록 보기** 권한이 있는지 확인해 주세요. 로그의 `수어 토론 스레드를 열지 못했습니다 (HTTP 403 · 코드 50013 …)` 줄에 이유가 나옵니다. 제출 기록 · 보상은 이 경우에도 저장됩니다 |
| `🗣️ 문장 수어: … 사전에 없는 단어 N개: …` | 시드의 관련 단어명이 사전(`sign_words`)의 대표 단어명 · 다른 이름 어디에도 없다는 뜻입니다. `다른 이름 0개로 찾음` 이면 먼저 전체 동기화로 동의어를 채워 주세요. `utils/sentence_seed.py` 에서 사전에 있는 단어명으로 고치거나 `'A\|B'` 로 대체어를 적어 주세요. `/수어전체동기화` 로 단어가 새로 들어왔다면 봇을 다시 켜면 다시 연결됩니다 |
| `/수어검색` 결과 없음의 **국립국어원 한국수어사전에서 찾기** 버튼이 엉뚱한 곳으로 감 | 국립국어원 사이트 주소가 바뀌었을 수 있습니다. `cogs/sign_language.py` 의 `SLDICT_SEARCH_URL` 을 사이트에서 직접 검색했을 때의 주소로 고쳐 주세요 (`{keyword}` 자리에 검색어가 들어갑니다) |
| 업데이트 뒤에도 `/명언` · `/격언` 이 목록에 보임 | 전역 명령어 목록은 디스코드 쪽 반영에 최대 1시간쯤 걸립니다. 디스코드 앱을 새로 고침(`Ctrl+R`)해 보고, 그 사이 눌러도 아무 일도 일어나지 않습니다 |

> ⚠️ **`.env` 는 저장소에 없습니다.** VM을 새로 만들었다면 `git clone` 뒤 `.env` 를 직접 만들어야 합니다. (`DISCORD_TOKEN` · `DATABASE_URL` · `KSL_API_KEY` · `ADMIN_USER_IDS`)  
> ⚠️ 봇은 **한 번에 한 곳에서만** 켜 주세요. VM에서 돌리는 동안 집 PC에서도 켜면 하나의 상호작용을 두 봇이 함께 받아 슬래시 명령어가 실패합니다.

## 🔄 수어사전 동기화를 PC 에서 하기 (VM 에서 수어 API 가 안 될 때)

운영 VM(Oracle 오사카 리전)에서 `api.kcisa.kr` 주소를 찾지 못하면 `/수어전체동기화` 가 `도메인을 찾을 수 없습니다` 로 실패합니다. 이때는 수어 API 에 접속되는 **국내 PC** 에서 같은 동기화를 실행해 운영 DB(`DATABASE_URL`)에 바로 저장합니다.

> 스크립트는 `/수어전체동기화` 와 **같은 코드**(`fetch_all_sign_words` · `Database.sync_api_words`)를 씁니다. 같은 단어 · 같은 영상이면 같은 행을 갱신하고(설명 · 대표 사진 · 분류 · 사전 주소 · 수형 이미지 목록 · 다른 이름), 새 단어만 추가합니다. 포인트 · 출석 · 퀴즈 기록 · 단어장 · 오답노트는 건드리지 않습니다. 저장은 한 번의 트랜잭션이라 중간에 실패하면 모두 취소됩니다.

### 1. 국내 PC 에서 동기화
PC 의 `.env` 에 **VM 과 같은** `DATABASE_URL` 과 `KSL_API_KEY` 를 적어 두세요. (`DISCORD_TOKEN` 은 필요 없습니다)

```bash
git pull
pip install -r requirements.txt
python scripts/sync_db_local.py --dry-run   # 받아서 운영 DB 와 비교만 (저장하지 않음)
python scripts/sync_db_local.py             # 받아서 비교 → 확인 질문(y) → 저장
```

`--dry-run` 결과에서 이렇게 나오면 정상입니다.
- `기존 단어와 같은 행(갱신)` 이 지금 단어 수와 비슷하고, `새 단어(추가)` 는 적음
- `영상 캡처 → 삽화` 가 수천 개 (예전 `MOV…_215X161.jpg` 대표 사진이 삽화 `IMG…_700X466.jpg` 로 바뀜)
- `다른 이름(동의어)이 있는 단어` 가 0 보다 큼 (`고맙다,감사` 처럼 함께 적힌 이름 · `/문장수어` 단어 찾기에 씀)

`🚨 새 단어가 … 너무 많습니다` 가 나오면 저장하지 말고 결과를 공유해 주세요. (영상 주소가 바뀌었다면 갱신 대신 같은 단어가 새 행으로 한 번 더 들어갈 수 있습니다)

| 옵션 | 설명 |
|---|---|
| `--dry-run` | 받아서 비교만 하고 저장하지 않습니다 |
| `--yes` | 저장 전 확인 질문을 건너뜁니다 |
| `--pages 40` | 가져올 최대 페이지 수 (1페이지 = 100건, 기본 40) |
| `--dsn "postgresql://..."` | `.env` 대신 DB 주소를 직접 지정 |

> ⚠️ PC 에서 `python main.py`(봇)는 켜지 마세요. 이 스크립트는 디스코드에 접속하지 않습니다.  
> 💡 PC 에서 DB 연결이 안 되면: Supabase 직접 연결 주소(`db.xxxx.supabase.co:5432`)는 IPv6 전용이라 가정용 인터넷에서 안 될 수 있습니다. 풀러 주소(`…pooler.supabase.com`)를 써 주세요.

### 2. VM 에 적용
```bash
cd ~/Leemisut-bot && git pull
sudo systemctl restart leemisut                                   # 단어 수 · 분류 목록을 새로 읽기
venv/bin/python scripts/bulk_download_images.py --no-archive      # 새 삽화를 디스크 캐시에 미리 받기
```
봇을 다시 켜면 `🖼️ 수형 이미지: 대표 사진 N개 · 이미지 목록(삽화) M개` 의 M 이 수천 개로 나옵니다. 사진 받기는 이미 있는 사진을 건너뛰고 새 삽화만 받습니다. (받지 않아도 봇이 명령어를 쓸 때 직접 받습니다)

## 🖼️ 수형 사진 캐시 옮기기 (국내 PC → VM)

운영 VM(Oracle 오사카 리전)에서 국립국어원(`sldict.korean.go.kr`) 사진을 받지 못할 때, 국립국어원에 접속되는 PC 에서 사진 전체를 받아 VM 으로 옮기면 봇은 국립국어원에 가지 않고 디스크에 있는 사진을 바로 씁니다. (전체 약 3,600장 · 수십 MB)

> 💡 2026-10-08 확인 결과 사진 서버는 http(80번)가 닫혀 있고 https 만 됩니다. 스크립트는 **0. 연결 진단** 으로 이를 알아내 자동으로 https 로 받습니다. 운영 VM 도 https 로 직접 받을 수 있으므로, 보통은 이 과정 없이 봇이 알아서 채웁니다.

> 스크립트는 봇과 같은 코드(`utils/media.py` 의 `pick_image` · `PhotoFetcher`)로 주소를 고르고 저장하므로, 파일 이름(`data/cache/images/{주소 해시}.jpg`)이 봇이 찾는 이름과 똑같습니다.

### 1. 국내 PC 에서 받기
PC 의 저장소를 최신으로 맞추고, `.env` 의 `DATABASE_URL` 이 **VM 과 같은 운영 DB** 를 가리키는지 확인한 뒤 실행합니다. (`DISCORD_TOKEN` 은 필요 없습니다)

```bash
git pull
pip install -r requirements.txt
python scripts/bulk_download_images.py --probe     # 0. 연결 진단 (사진 한 장으로 DNS · 연결 80/443 · http/https 받기)
python scripts/bulk_download_images.py             # 1. 전체 받기
```

전체 받기도 시작할 때 사진 한 장으로 같은 진단을 먼저 하고, http · https 중 **되는 쪽으로** 받습니다. 둘 다 안 되면 수천 장을 기다리지 않고 바로 끝내며, 받는 도중 서버가 멈추면 남은 사진은 건너뜁니다. 처음 실패 5건은 예외 종류와 함께 바로 화면에 나옵니다.

진행 막대가 100% 가 되면 `data/images_cache.tar.gz` 로 압축됩니다. 실패하거나 건너뛴 사진이 있으면 나중에 같은 명령을 한 번 더 실행해 주세요. 이미 받은 사진은 건너뛰고 나머지만 다시 받습니다.

| 옵션 | 설명 |
|---|---|
| `--probe [사진주소]` | 연결 진단만 하고 끝냅니다 (주소를 생략하면 DB 의 첫 사진) |
| `--scheme https` | 진단 없이 https 로 받기 (`http` · `auto` 도 가능 · 기본 `auto`) |
| `--concurrency 15` | 동시에 받을 장수 (1~15, 기본 10) |
| `--timeout 10` | 한 번 요청에 기다리는 초 (기본 5 · 연결은 3초 · 실패하면 1번 더 시도) |
| `--dsn "postgresql://..."` | `.env` 대신 DB 주소를 직접 지정 |
| `--no-archive` | 압축하지 않고 받기만 |

> ⚠️ PC 에서 `python main.py`(봇)는 켜지 마세요. VM 의 봇과 같은 토큰이라 슬래시 명령어가 `10062` 로 실패합니다. 이 스크립트는 DB 를 읽기만 하고 디스코드에는 접속하지 않습니다.

### 2. VM 으로 보내기
**Windows (PowerShell)**
```powershell
scp -i "$HOME\.ssh\오라클_키파일.key" data\images_cache.tar.gz ubuntu@<VM_공인_IP>:~/
```
**macOS · Linux**
```bash
scp -i ~/.ssh/오라클_키파일.key data/images_cache.tar.gz ubuntu@<VM_공인_IP>:~/
```
> 💡 Windows 에서 `UNPROTECTED PRIVATE KEY FILE` 오류가 나면 키 파일 권한을 본인만 읽게 바꿔 주세요:
> `icacls "$HOME\.ssh\오라클_키파일.key" /inheritance:r /grant:r "$($env:USERNAME):R"`

### 3. VM 에서 풀기
```bash
mkdir -p ~/Leemisut-bot/data/cache
tar -xzf ~/images_cache.tar.gz -C ~/Leemisut-bot/data/cache/
ls ~/Leemisut-bot/data/cache/images | wc -l
```
마지막 숫자가 스크립트가 알려 준 장수와 같으면 됩니다. (`sudo` 없이 풀어야 봇이 파일을 읽을 수 있습니다)

### 4. 봇 다시 시작 · 확인
```bash
sudo systemctl restart leemisut
journalctl -u leemisut -f
```
시작하고 조금 뒤 `🖼️ 오늘의 수어 사진 미리 받기 … 이미 있음 N · 새로 받음 0 · 실패 0` 이 보이면 캐시를 쓰고 있는 것입니다. 확인이 끝나면 `rm ~/images_cache.tar.gz` 로 압축 파일을 지워 주세요.

> 📌 나중에 `/수어전체동기화` 로 새 단어가 생기면 PC 에서 1~3 단계를 다시 하면 됩니다. (이미 받은 사진은 건너뜁니다)

## ☁️ 클라우드 DB 연동 (Supabase / Neon)

자취집 PC · 고향 PC · 클라우드 호스팅처럼 **봇을 켜는 곳이 바뀌어도 포인트 · 출석 · 퀴즈 기록 · 단어장이 그대로 이어지도록**, 무료 클라우드 PostgreSQL을 쓸 수 있습니다.

| `.env` 의 `DATABASE_URL` | 저장 위치 | 쓰임새 |
|---|---|---|
| 채워져 있으면 | ☁️ 클라우드 PostgreSQL (`asyncpg` 커넥션 풀) | 여러 PC · 호스팅에서 같은 기록 공유 |
| 비어 있거나 주석(`#`) 처리하면 | 💾 로컬 SQLite `data/imisut.db` (WAL) | 혼자 쓰는 PC · 오프라인 개발 |

두 경우 모두 명령어 동작은 똑같습니다. 봇을 켤 때 나오는 `🗄️ DB 연결 완료:` 로그 한 줄로 **지금 어디에 저장하고 있는지** 바로 확인할 수 있습니다.

### 1. 클라우드 DB 만들기
1. [Supabase](https://supabase.com) 또는 [Neon](https://neon.tech) 에서 무료 프로젝트를 만듭니다. (둘 다 지원합니다)
2. 접속 문자열(Connection string)을 복사합니다.
   - **Supabase**: 프로젝트 → **Connect** → URI
     - 직접 연결(5432): `postgresql://postgres:비밀번호@db.xxxx.supabase.co:5432/postgres`
     - 풀러(6543): `postgresql://postgres.xxxx:비밀번호@aws-0-ap-northeast-2.pooler.supabase.com:6543/postgres`
   - **Neon**: 대시보드 → Connection string
3. **테이블은 따로 만들지 않아도 됩니다.** 봇이나 마이그레이션 스크립트가 처음 접속할 때 자동으로 만듭니다.
   SQL 편집기에서 미리 만들어 두고 싶다면 [`sql/schema_postgres.sql`](./sql/schema_postgres.sql) 을 붙여 넣어 실행하세요.

### 2. `.env` 에 주소 적기
```dotenv
DATABASE_URL=postgresql://postgres:비밀번호@db.xxxx.supabase.co:5432/postgres
```

> ⚠️ 비밀번호에 `@` `?` `#` `/` `:` 같은 기호가 있으면 `%40` `%3F` `%23` `%2F` `%3A` 처럼 **URL 인코딩**해서 넣어야 합니다.  
> 💡 `sslmode` 를 적지 않으면 `require` 로 자동 설정되고, 풀러(6543 · `pooler.supabase.com`) 주소는 prepared statement 를 자동으로 끕니다. `postgresql+asyncpg://` 처럼 적어도 알아서 정리합니다.  
> 🔐 이 주소에는 **DB 전체 권한을 가진 비밀번호**가 들어 있습니다. `.env` 는 절대 커밋하지 마세요.

### 3. 기존 데이터 옮기기 (`migrate_to_cloud.py`)
로컬 `data/imisut.db` 에 쌓인 **단어 · 문장 · 유저 · 퀴즈 기록 · 단어장 · 오답노트 · 문장 제출**을 클라우드로 한 번에 복사합니다. 원본 SQLite 는 **읽기 전용으로만** 열기 때문에 그대로 남습니다.

```bash
python migrate_to_cloud.py --dry-run
```
먼저 무엇이 몇 건 옮겨질지 확인합니다. (아무것도 쓰지 않습니다)

```bash
python migrate_to_cloud.py
```
실제로 옮깁니다. 테이블이 없으면 만들고, 이미 있는 행은 건너뛰며(`ON CONFLICT DO NOTHING`), `word_id` 같은 번호와 자동 증가 시퀀스까지 맞춰 줍니다. **여러 번 실행해도 중복이 생기지 않습니다.**

```bash
python migrate_to_cloud.py --verify-only
```
옮기지 않고 양쪽 건수 · 합계(포인트 · 경험치)만 대조합니다.

| 옵션 | 설명 |
|---|---|
| `--sqlite <경로>` | 원본 SQLite 파일 (기본: `data/imisut.db`) |
| `--dsn <주소>` | 대상 PostgreSQL 주소 (기본: `.env` 의 `DATABASE_URL`) |
| `--batch-size <숫자>` | 한 번에 보낼 행 수 (기본: 500) |
| `--dry-run` | 세어만 보고 쓰지 않습니다 |
| `--verify-only` | 옮기지 않고 숫자만 대조합니다 |
| `--yes` | 대상 DB에 이미 데이터가 있을 때의 확인 질문을 건너뜁니다 |

> 💡 대량 삽입은 **직접 연결(5432)** 주소를 권합니다. 풀러(6543)로도 동작하지만, 풀러 뒤에서는 대량 삽입이 불안정할 수 있습니다.

### 4. 비상 롤백 (Fallback)
클라우드가 점검 중이거나 인터넷이 안 될 때는 `.env` 의 `DATABASE_URL` 을 주석 처리하면 **곧바로 로컬 SQLite 로 되돌아갑니다.** 운영 VM 에서 `REQUIRE_DATABASE_URL=1` 로 막아 두었다면 그 값도 잠시 `0` 으로 바꿔야 켜집니다.

```dotenv
# DATABASE_URL=postgresql://postgres:비밀번호@db.xxxx.supabase.co:5432/postgres
REQUIRE_DATABASE_URL=0
```

봇을 다시 켜면(`sudo systemctl restart leemisut`) `🗄️ DB 연결 완료: SQLite 파일 ...` 로그와 함께 `data/imisut.db` 로 동작합니다. 코드를 고칠 필요도, 패키지를 지울 필요도 없습니다.

> 📌 롤백 기간에 로컬에 쌓인 기록을 나중에 클라우드로 올리려면 `migrate_to_cloud.py` 를 한 번 더 실행하면 됩니다. 이때 **새로 생긴 행만 올라가고, 같은 키를 가진 행(예: 이미 클라우드에 있는 유저의 포인트)은 건너뛰므로 덮어써지지 않습니다.**  
> ⚠️ 봇은 **한 번에 한 곳에서만** 켜 주세요. 클라우드 DB를 쓰더라도 같은 토큰으로 두 PC에서 켜면 하나의 상호작용을 두 봇이 함께 받아 슬래시 명령어가 `10062` 오류로 실패합니다.

## 🔒 데이터 & 보안 안내
- 유저의 포인트 · 출석 · 퀴즈 기록 · 단어장 · `/문장수어` 로 제출한 수어문은 `DATABASE_URL` 을 설정했다면 **운영자 본인의 클라우드 PostgreSQL**에, 설정하지 않았다면 서버 컴퓨터의 `data/` 폴더 SQLite DB에 저장됩니다. 어느 쪽이든 제3자에게 전송되지 않습니다.
- `data/` · `backups/` 폴더와 `*.db` · `*.db-wal` · `*.db-shm` 파일, `.env` 는 `.gitignore` 로 GitHub에 올라가지 않도록 막혀 있습니다. 백업 덤프는 소유자만 읽을 수 있게(600) 저장합니다.
- 봇은 슬래시 명령어만 쓰므로 **메시지 내용 · 멤버 목록 같은 특권 인텐트를 요청하지 않습니다.** 관리자 명령어는 일반 멤버에게 보이지 않고, 실행할 때마다 서버 관리자 권한과 `ADMIN_USER_IDS` 를 함께 확인합니다.
- 봇은 Supabase 의 공개 API(REST · GraphQL)를 쓰지 않습니다. 모든 테이블에 RLS 를 켜고, 공개 키(`anon` · `authenticated`)의 테이블 권한도 회수해 두었습니다. (2026-12-27 적용 · 되돌리기는 `sql/revoke_public_api.sql`)
- `DATABASE_URL` 에는 DB 전체 권한 비밀번호가 들어 있으므로 `.env` 안에만 두고, 화면 공유 · 이슈 · 로그에 노출되지 않도록 주의해 주세요.
- 운영 서버(VM)의 `.env` 는 그 서버에만 있습니다. 서버를 폐기할 때는 `.env` 부터 지우고, 토큰이 노출됐다고 판단되면 디스코드 개발자 포털에서 **토큰을 재발급**해 주세요.
- 개인정보 처리 방침은 위 [이미숫 가이드라인(Notion)](#-이미숫-가이드라인notion)의 개인정보 보호 정책을 참고해 주세요.

## 📜 라이선스 및 저작권 (License & Copyright)
- **Code Engine:** Licensed under the [MIT License](./LICENSE).
- **Brand & Assets:** Copyright (c) 2026 LeeSimYul. All rights reserved.
- 본 프로젝트는 코드와 캐릭터 자산에 대해 라이선스(License)를 적용합니다.
  - Source Code: MIT License에 따라 소스코드의 자유로운 참고 및 재사용이 가능합니다.
  - Brand & Persona: '조교 이미숫(Leemisut)' 캐릭터 이름, 프로필 이미지, 고유 대사 템플릿의 소유권은 이심율(LeeSimYul) 및 VRChat 한국수어교실에 있으며 무단 상업적 도용을 금지합니다.

## 🤝 기술 협업 (Credits)
- **Author**: 이심율 ([LeeSimYul](https://github.com/LeeSimYul)) — 기획 · 운영 · VRChat 한국수어교실
- **AI Collaborators**: Gemini (기획 / 아키텍처 설계), Claude (코드 구현)
- **Data**: 국립국어원 한국수어사전 · 문화공공데이터광장 Open API
