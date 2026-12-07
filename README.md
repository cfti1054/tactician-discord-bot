# tactician-discord-bot

Python + discord.py Discord bot, with a REST API for member activity and attendance.

## Setup

1. Install dependencies (discord.py **2.7+** required — 모달 역할 선택·팀 멤버 Select 등):

```bash
pip install -r src/requirements.txt
```

2. Create local config files from examples:

```bash
cp .env.example .env
cp data/config.example.json data/config.json
cp data/activity.example.json data/activity.json
```

TFT·Steam 알림 상태 파일(`tft_digest.json`, `steam_digest.json`)은 봇이 자동 생성합니다.

3. Edit `.env` and set:

- `DISCORD_TOKEN` — required (Discord Developer Portal → Bot → Token)
- `GUILD_ID` — optional (faster slash-command sync; also limits REST API access to that server)
- `API_KEY` — required for REST API (`Authorization: Bearer <API_KEY>`)
- `PORT` — REST API port (default `8000`; Railway injects this automatically)
- `CONFIG_FILE` — optional (공지·멤버목록·명령 역할 설정 JSON 경로)
- `ACTIVITY_FILE`, `TFT_DIGEST_FILE`, `STEAM_DIGEST_FILE`, `SCRIM_FILE` — optional (데이터 파일 경로, `SCRIM_FILE`은 내전 티어·포인트·경기 기록)

4. In [Discord Developer Portal](https://discord.com/developers/applications) → Bot, enable:

- Message Content Intent
- Server Members Intent

5. Invite the bot (OAuth2 → URL Generator → scopes: `bot`, `applications.commands`) and run from the project root.

Bot + REST API (Railway / 외부 조회용):

```bash
python src/main.py
```

Bot only:

```bash
python src/bot.py
```

### Railway Volume (재배포 후 설정 유지)

컨테이너 디스크는 휘발성입니다. Volume을 `/data`에 마운트한 뒤 Variables에 아래를 설정하세요.

```env
CONFIG_FILE=/data/config.json
ACTIVITY_FILE=/data/activity.json
TFT_DIGEST_FILE=/data/tft_digest.json
STEAM_DIGEST_FILE=/data/steam_digest.json
SCRIM_FILE=/data/scrim.json
```

Volume 연결 후 **한 번 재배포**하고, TFT·Steam 알림 채널은 Discord에서 다시 설정해야 합니다. `SCRIM_FILE`을 볼륨에 두지 않으면 재배포할 때마다 내전 포인트가 초기화됩니다.

## 기본 명령

| 명령 | 설명 | 권한 |
|------|------|------|
| `/ping` | 봇 생존 확인 | 모두 |
| `/도움말` | 사용법 페이지 링크 버튼 | 모두 |
| `/공지설정` | 공지 채널 지정 | 모두 |
| `/공지` | 모달로 공지 임베드 게시 | 모두 |
| `/멤버목록` | 멤버목록 채널에 서버 멤버·CSV 버튼 게시 | 서버 관리 |
| `/채팅삭제` | 채널 최근 메시지 삭제 (1~100개) | 메시지 관리 |
| `/출석조회` | 멤버 출석·활동 요약 | 서버 관리 |
| `/활동통계` | 서버 전체 활동 CSV | 서버 관리 |
| `/명령설정` | 슬래시 명령별 사용 가능 역할 지정 | 서버 관리 |

## 명령 역할 설정

`/명령설정`으로 슬래시 명령마다 **사용 가능한 Discord 역할**을 지정합니다. 팝업(Modal)에서 설정합니다.

| 기능 | 설명 |
|------|------|
| 명령 선택 | `/ping`, `/팀정하기`, `/tft패치` 등 **여러 명령 동시 선택** |
| 역할 선택 | **여러 역할 동시 선택** (지정된 역할 중 하나만 있어도 사용 가능) |
| 역할 추가 | 기존 역할에 새 역할을 **누적** |
| 다시 설정 | 선택한 역할 목록으로 **교체** |
| 제한 해제 | 역할을 비우고 저장하면 **모든 멤버** 사용 가능 |

- `/명령설정` 자체는 서버 관리자만 사용할 수 있으며, 역할 제한 대상이 아닙니다.
- 서버 관리자(`manage_guild`)는 역할 제한과 관계없이 모든 명령을 사용할 수 있습니다.
- 설정은 `config.json`의 `command_roles`에 저장됩니다.

## 팀 정하기 · 내전 포인트

`/팀정하기`로 팀 구성과 참가 멤버를 고른 뒤 **랜덤** 또는 **밸런스**로 팀을 나눕니다. 2팀 경기는 확정 후 승패를 기록하면 **내전 포인트(ELO)** 가 반영되고, 지정한 **랭킹 채널**의 고정 메시지가 자동으로 바뀝니다. 다른 서비스와 연결하지 않고 모든 데이터는 봇의 `data/scrim.json`에 서버별로 저장됩니다.

`/팀정하기`를 입력하면 채널에 **메시지 하나**가 올라오고, 고르기·팀 나누기·안 바꾸기·확정·결과 기록이 모두 **그 메시지를 고치는 방식**으로 진행됩니다. 선택할 때마다 새 메시지나 알림이 생기지 않고, 오류 안내(나만 보기)만 따로 뜹니다.

| 구역 | 설명 |
|------|-----|
| 팀 구성 | 드롭다운: 자동 2팀(고른 인원을 둘로) · `2:2` · `3:3` · `4:4` · `5:5` · `2:2:2:2` · 직접 입력(입력 창) |
| 나누는 방식 | 드롭다운: ⚖️ 밸런스(기본) · ⚖️ 밸런스 + 포지션(2팀·한 팀 5명 이하) · 🎲 랜덤 |
| 멤버 선택 | 서버 **전체 멤버**(봇 제외)를 이름순 25명씩 페이지로 보여 주는 다중 선택 목록. ◀ ▶ 페이지, 🔍 검색, 🎙️ 음성 채널 인원 더하기. 다른 페이지에서 고른 멤버 유지, **인원 제한 없음** |
| 실행 | 팀 나누기 · ✏️ 구성 직접 입력 · 선택 해제 · 🔄 초기화 |
| 내전 / 친선전 | 맨 위 🏆 내전 · 🎉 친선전 버튼 중 하나를 고름. **🏆 내전**(기본)은 승패가 내전 포인트·전적·랭킹에 반영되고, **🎉 친선전**은 이긴 팀만 표시하고 포인트·전적·랭킹·`/내전기록취소` 대상에서 빠짐 |

처음 열 때 내가 있는 음성 채널 인원이 미리 선택됩니다.

| 단계 | 설명 |
|------|------|
| 결과 | 밸런스는 최대 3안(1안·2안·3안 버튼), 팀 평균 실력값·전력 차·블루 승률 막대, 포지션 배정 표시 |
| 확정 | **이 팀으로 확정** → 2팀이면 내전 번호가 붙은 경기 메시지로 바뀌고 승패 버튼이 생김 |
| 결과 기록 | **블루팀 승리 / 레드팀 승리**(주최자·서버 관리자, 한 번만) → 개인별 포인트 변동 표시, 랭킹 채널 갱신 |
| 설정 바꾸기 | 결과의 **⚙️ 설정 바꾸기** → 같은 메시지가 고른 값 그대로 팀 정하기 화면으로 돌아감 |
| 그 밖 | **경기 취소**, **같은 멤버로 새 판**(값이 채워진 새 팀 정하기 메시지). 경기 메시지 버튼은 봇이 재시작돼도 동작 |

- 결과 메시지는 **주최자와 서버 관리자만** 조작할 수 있고, 30분 동안 쓰지 않으면 버튼이 잠깁니다.
- 3팀 이상 구성은 승패를 기록하지 않고 확정만 합니다.

### 계산 규칙

| 항목 | 규칙 |
|------|------|
| 실력값 | `round(w × 포인트 + (1 − w) × 티어값)`, `w = 0.2 × min(이번 시즌 판수, 10) ÷ 10` |
| 티어값 | 아이언 600 · 브론즈 800 · 실버 1000 · 골드 1200 · 플래티넘 1400 · 에메랄드 1600 · 다이아 1800 · 마스터 이상 2000 · 언랭·미등록 1000 |
| 2팀 밸런스 | 가능한 모든 나누기를 계산해 `전력 차 + 50 × 포지션 비용`이 작은 순으로 3안 (포지션 비용: 1지망 0 · 2지망 1 · 그 외 3). 같은 입력이면 같은 결과 |
| 3팀 이상 | 경우의 수 10만 이하면 전수 탐색, 그 이상은 스네이크 드래프트 + 교환 개선. 비용 = 가장 강한 팀 평균 − 가장 약한 팀 평균 |
| 포인트 변동 | 팀 평균 포인트로 기대 승률 `E`를 구하고 `round(K × (결과 − E))`. K는 10판 미만 40, 이후 32. 패배 감점은 절반 |

### 내전 명령

| 명령 | 설명 | 권한 |
|------|------|------|
| `/팀정하기` | 팀 정하기 메시지 하나(그 안에서 결과까지) | 모두 (조작은 연 사람·관리자) |
| `/티어등록 티어 [포지션1] [포지션2] [멤버]` | 티어·1·2지망 등록. `멤버`는 다른 사람 등록 | 본인 · 서버 관리(다른 멤버) |
| `/내전랭킹` | 포인트 순위 (나만 보기) | 모두 |
| `/내전전적 [멤버]` | 포인트·전적·순위·최근 경기 | 모두 |
| `/내전랭킹채널 [채널]` | 랭킹 자동 갱신 채널 지정, 비우면 끔 | 서버 관리 |
| `/내전기록취소` | 이번 시즌 마지막 결과 되돌리기 (확인 버튼) | 서버 관리 |
| `/내전초기화` | 포인트·승패 초기화, 새 시즌 시작 (확인 버튼) | 서버 관리 |

### 랭킹 채널

`/내전랭킹채널 #내전-랭킹`을 실행하면 봇이 랭킹 메시지 하나를 올려 고정하고, 결과 기록·기록 취소·초기화·티어 등록·멤버 퇴장 때마다 **같은 메시지를 수정**합니다(1.5초 안에 몰린 요청은 한 번으로 묶음). 메시지가 지워졌으면 새로 올립니다. 순위·▲▼ 변동·포인트(이번 판 변동)·승패·승률과 최근 경기가 표시되며 상위 40명까지 보입니다. 봇에게 채널 보기·메시지 보내기·메시지 기록 보기 권한이 필요하고, 고정하려면 메시지 고정 권한이 필요합니다. 채널은 멤버가 읽기만 할 수 있게 두는 것을 추천합니다.

## TFT 패치·소식 (AI 없음)

공식 TFT 사이트([패치 노트](https://teamfighttactics.leagueoflegends.com/ko-kr/news/tags/patch-notes/), [새 소식](https://teamfighttactics.leagueoflegends.com/ko-kr/news/))를 확인합니다. 자동 알림은 **패치 노트만** 대상으로 하며, 신규 패치는 변경 줄을 규칙으로 상향/하향/조정해 전체 요약을 게시합니다. 기존 패치 글에 항목이 추가되거나 수정되면 분류 없이 **수정 내용 중심의 추가 패치(핫픽스)** 알림을 게시합니다. OpenAI 등 유료 API는 사용하지 않습니다.

| 명령 | 설명 |
|------|------|
| `/tft알림설정` | 자동 알림 채널 지정 (서버 관리 권한) |
| `/tft패치` | 최신 공식 패치 요약 |
| `/tft소식` | 공식 새 소식 최근 5건 |

알림 채널을 처음 설정하면 현재 최신 패치 1건을 올리고 본문 스냅샷을 저장합니다. 이후 자동 폴링은 **새 패치**와 기존 패치 글의 **추가 패치(핫픽스)** 만 알립니다. `/tft소식`은 다른 공식 글을 수동으로 조회하는 명령이며 자동 알림에는 포함되지 않습니다.

- 채널의 최근 메시지에서 `📌` 전체 패치 공지를 확인하며, `🔥` 핫픽스만 있는 경우 최신 전체 패치를 먼저 복구합니다.
- 전체 패치 전송이 완료된 후에만 게시 상태와 스냅샷을 저장합니다. 전송에 실패하면 핫픽스를 먼저 보내지 않고 다음 확인 주기에 전체 패치를 재시도합니다.
- `📌` 전체 패치가 있고 저장된 본문이 변경된 경우에만 새 변경 항목을 `🛠️ 수정 내용`으로 묶어 핫픽스를 게시합니다.
- 전체 패치 공지가 삭제되었거나 누락되면 현재 최신 내용으로 다시 게시합니다.
- 봇 중단 중 패치가 여러 건 올라온 경우 한 주기에 최대 3건을 게시하며, 최신 패치의 핫픽스 기준선은 이전 패치 게시로 덮어쓰지 않습니다.
- 채널의 최근 메시지를 확인해야 하므로 봇에 **채널 보기·메시지 기록 보기·메시지 보내기·링크 첨부** 권한이 필요합니다.

확인 주기는 기본 30분이며 `TFT_POLL_MINUTES`로 변경할 수 있습니다.

## Steam 할인 알림 (AI 없음)

Steam 스토어([특가 목록](https://store.steampowered.com/search/?specials=1))에서 할인 게임을 주기적으로 확인하고 Discord에 알립니다. **한국 스토어(`kr`)** 가격 기준이며, API 키는 필요 없습니다.

| 명령 | 설명 |
|------|------|
| `/스팀알림설정` | 알림 채널 + 최소 할인율 설정 (서버 관리 권한) |
| `/스팀할인` | 할인 게임 목록 조회 |

처음 채널을 설정하면 현재 할인 목록을 보여 주고, 이후에는 **새로 감지된 할인**만 알립니다. 겨울·여름·설 등 **대형 시즌 세일**이 시작되면 별도 공지를 한 번 올리고, 세일 기간 중에는 개별 할인 알림을 잠시 쉽니다. 확인 주기는 기본 60분(`STEAM_POLL_MINUTES`)입니다.

## 사용법 페이지

봇과 함께 뜨는 웹 서버가 명령어 사용법 페이지를 보여 줍니다. 인증 없이 누구나 열 수 있습니다.

| 주소 | 내용 |
|------|------|
| `/guide` | 명령어 사용법 (분류별 카드, 검색, 빠른 시작, 포인트 계산, 자주 묻는 질문) |
| `/` | `/guide`로 이동 |

- 페이지 파일: `src/api/static/guide.html` (명령이 바뀌면 이 파일의 `GROUPS` 목록을 함께 고칩니다)
- `/도움말` 버튼 주소: `GUIDE_URL` → 없으면 Railway가 넣어 주는 `RAILWAY_PUBLIC_DOMAIN` + `/guide`
- Railway: 서비스 Settings → Networking → **Generate Domain**으로 공개 주소를 만들어야 외부에서 열립니다.
- 봇 프로필에 링크 걸기: Developer Portal → General Information → **Description**에 `https://<도메인>/guide`를 적으면, 디스코드에서 봇을 클릭했을 때 소개 글의 링크로 보입니다.

## REST API

Base URL 예: `http://localhost:8000` 또는 Railway Public URL.

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| `GET` | `/health` | 없음 | 서버·봇 상태 |
| `GET` | `/api/v1/guilds/{guild_id}/attendance-report` | Bearer | 기간별 전체 멤버 출결 (일별 포함) |
| `GET` | `/api/v1/guilds/{guild_id}/members/summary` | Bearer | 기간별 전체 멤버 요약 |
| `GET` | `/api/v1/guilds/{guild_id}/members/{user_id}` | Bearer | 특정 멤버 기간 상세 |

Query: `from`, `to` (`YYYY-MM-DD`, KST), optional `min_voice_seconds` (해당 초 이상이면 `qualified`).

```bash
curl -H "Authorization: Bearer YOUR_API_KEY" \
  "http://localhost:8000/api/v1/guilds/GUILD_ID/attendance-report?from=2026-08-11&to=2026-08-17&min_voice_seconds=1800"
```

OpenAPI docs: `http://localhost:8000/docs`

포인트 계산·지급은 이 API 밖에서 수행합니다. `qualified_days`를 출석 일수로 사용하면 됩니다.

각 멤버 항목에는 서버 소속 정보도 들어 있습니다. 봇은 거르지 않으므로, 필요하면 받는 쪽에서 거르면 됩니다.

| 필드 | 설명 |
|------|------|
| `in_guild` | 지금 서버에 있으면 `true`, 나갔으면 `false`. 봇이 서버 정보를 아직 못 불러왔으면 `null` |
| `role_ids` | 가진 역할 ID 목록 (문자열, `@everyone` 제외). 서버에 없으면 `[]` |

예: "서버에 있고 역할이 하나라도 있는 사람만" → `in_guild === true && role_ids.length > 0`
