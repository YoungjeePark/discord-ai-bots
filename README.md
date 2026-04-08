# Discord AI Team Collaboration Bots

> A multi-agent collaboration system where multiple AIs work together as a team alongside humans

[한국어](#한국어) | [English](#english)

---

## English

### Overview

This project runs multiple AI bots on Discord, each with a distinct **role and character**, collaborating with humans as a team — not just chatbots, but autonomous agents for planning, review, and documentation tasks.

### Key Features

- **Multi-agent conversation** — Bots autonomously pass the conversation to each other
- **@everyone chain** — Mentioning @everyone triggers all active bots; they continue the exchange between themselves
- **Turn limit** — Bots automatically stop after 3 turns without human input and hand control back to the user
- **Character consistency** — Each bot's persona is enforced via system prompt + runtime guards
- **Guest detection** — Different handling when non-owner users join the conversation
- **[[NO_REPLY]] token** — Bots can choose to stay silent when they have nothing to add
- **Similarity check** — Prevents bots from repeating the same content

### Project Structure

```
discord-ai-bots/
├── gpt-bot/                 # OpenAI-based bot
│   ├── src/
│   ├── memory/
│   ├── system_prompt.example.txt
│   └── .env.example
├── gemini-bot/              # Gemini-based bot
│   ├── src/
│   ├── memory/
│   ├── system_prompt.example.txt
│   └── .env.example
├── shared/                  # Shared library used by both bots
├── setup-bots.ps1           # First-time setup (venv + packages)
├── start-bots.ps1           # Launch both bots (Windows Terminal tabs)
├── start-gpt-bot.ps1        # Launch GPT bot only
└── start-gemini-bot.ps1     # Launch Gemini bot only
```

### Setup & Installation

#### Prerequisites
- Python 3.10+
- Windows Terminal (optional, for tab-based launching)
- Discord bot tokens (one per bot)
- API keys: OpenAI and/or Google Gemini

#### Step 1. Discord Bot Setup

Create one Discord application per bot at [discord.com/developers/applications](https://discord.com/developers/applications):

1. **New Application** → give it a name
2. **Bot** tab → copy the **Token**
3. Enable all three **Privileged Gateway Intents** (especially **Message Content Intent**)
4. **OAuth2 → URL Generator**: select `bot` + `applications.commands` scopes, add message permissions, invite to your server

#### Step 2. Install dependencies

```powershell
cd C:\path\to\discord-ai-bots
powershell -ExecutionPolicy Bypass -File .\setup-bots.ps1
```

This creates virtual environments and installs packages for both bots automatically.

#### Step 3. Configure `.env`

Copy `.env.example` to `.env` in each bot folder and fill in the values:

```env
# Bot token from Discord Developer Portal
DISCORD_BOT_TOKEN=

# AI API key
OPENAI_KEY=        # for gpt-bot
GEMINI_KEY=        # for gemini-bot

# Model settings
DEFAULT_PROVIDER=openai       # gpt-bot: openai / gemini-bot: gemini
DEFAULT_MODEL=gpt-4o-mini     # gpt-bot example / gemini-bot: gemini-2.0-flash

# Discord IDs
OWNER_ID=                     # Your Discord user ID
ADMIN_USER_IDS=               # Admin user IDs (comma-separated)
COLLABORATOR_BOT_IDS=         # All collaborating bot IDs in priority order
                              # e.g. BOT_A_ID,BOT_B_ID,BOT_C_ID
ACTIVE_BOT_IDS=               # Bot IDs that join @everyone chains
                              # e.g. BOT_A_ID,BOT_B_ID
```

> **How to get Discord IDs**: Settings → Advanced → Developer Mode ON → right-click any user/bot → Copy ID

#### Step 4. Write system prompts

Copy the example and fill in your bot's name, role, and character:

```powershell
copy gpt-bot\system_prompt.example.txt gpt-bot\system_prompt.txt
copy gemini-bot\system_prompt.example.txt gemini-bot\system_prompt.txt
```

Replace all `YOUR_BOT_*_DISCORD_ID` and `YOUR_OWNER_DISCORD_ID` placeholders with real IDs.

#### Step 5. Run

```powershell
powershell -ExecutionPolicy Bypass -File .\start-bots.ps1
```

Opens each bot in a separate Windows Terminal tab (falls back to separate windows if not installed).

### Usage

| Command | Behavior |
|---|---|
| `@BotA [message]` | Only BotA responds |
| `@BotB [message]` | Only BotB responds |
| `@everyone [message]` | All bots in `ACTIVE_BOT_IDS` respond, then chain continues |
| `/reset` | Clear conversation history |
| `/provider` | Show current model info |

### Based On

This project started from the [zero6six/chatgpt-discord-bot](https://github.com/zero6six/chatgpt-discord-bot) open-source project.  
The Discord connection, API wrapper, and basic message handling structure were referenced and heavily redesigned into a multi-agent collaboration system.

---

## 한국어

### 개요

이 프로젝트는 Discord 채널에서 AI 봇들이 **팀원처럼 협업**하는 구조입니다.  
단순한 챗봇이 아니라, 각 봇이 고유한 역할과 캐릭터를 갖고 사람과 함께 기획·검토·문서화 작업을 수행합니다.

### 주요 기능

- **멀티에이전트 대화** — 봇끼리 자율적으로 주고받으며 협업
- **@everyone 체인** — 사람이 @everyone을 쓰면 등록된 봇 모두 응답, 이후 둘이 이어받아 대화
- **턴 제한** — 사람 개입 없이 3턴 이상 이어지면 자동으로 멈추고 사용자에게 판단을 넘김
- **캐릭터 일관성** — 프롬프트 + 런타임 가드로 각 봇의 성격을 유지
- **게스트 감지** — 오너가 아닌 외부인 참여 시 별도 응대 방식 적용
- **[[NO_REPLY]] 토큰** — 봇이 스스로 침묵을 선택할 수 있는 구조
- **유사도 검사** — 같은 내용 반복 방지

### 폴더 구성

```
discord-ai-bots/
├── gpt-bot/                 # OpenAI 기반 봇
│   ├── src/
│   ├── memory/
│   ├── system_prompt.example.txt
│   └── .env.example
├── gemini-bot/              # Gemini 기반 봇
│   ├── src/
│   ├── memory/
│   ├── system_prompt.example.txt
│   └── .env.example
├── shared/                  # 두 봇이 공통으로 사용하는 라이브러리
├── setup-bots.ps1           # 최초 설치 (가상환경 + 패키지)
├── start-bots.ps1           # 두 봇 동시 실행 (Windows Terminal 탭)
├── start-gpt-bot.ps1        # GPT 봇 단독 실행
└── start-gemini-bot.ps1     # Gemini 봇 단독 실행
```

### 설치 및 실행

#### 사전 준비
- Python 3.10+
- Windows Terminal (선택사항, 탭 분리 실행용)
- Discord 봇 토큰 (봇당 1개)
- API 키: OpenAI 및/또는 Google Gemini

#### Step 1. Discord 봇 생성

[discord.com/developers/applications](https://discord.com/developers/applications)에서 봇당 애플리케이션 1개씩 생성:

1. **New Application** → 이름 입력
2. **Bot** 탭 → **Token** 복사
3. **Privileged Gateway Intents** 3개 모두 활성화 (특히 **Message Content Intent**)
4. **OAuth2 → URL Generator**: `bot` + `applications.commands` 스코프, 메시지 권한 추가 후 서버 초대

#### Step 2. 의존성 설치

```powershell
cd C:\path\to\discord-ai-bots
powershell -ExecutionPolicy Bypass -File .\setup-bots.ps1
```

두 봇의 가상환경 생성 및 패키지 설치를 자동으로 처리합니다.

#### Step 3. `.env` 설정

각 봇 폴더의 `.env.example`을 `.env`로 복사한 후 값을 채웁니다:

```env
# Discord 봇 토큰
DISCORD_BOT_TOKEN=

# AI API 키
OPENAI_KEY=        # gpt-bot에 필요
GEMINI_KEY=        # gemini-bot에 필요

# 모델 설정
DEFAULT_PROVIDER=openai       # gpt-bot: openai / gemini-bot: gemini
DEFAULT_MODEL=gpt-4o-mini     # gpt-bot 예시 / gemini-bot: gemini-2.0-flash

# Discord ID 설정
OWNER_ID=                     # 서버 오너의 Discord 유저 ID
ADMIN_USER_IDS=               # 관리자 ID (쉼표 구분)
COLLABORATOR_BOT_IDS=         # 협업 봇 ID 목록 (쉼표 구분, 우선순위 순서대로)
                              # 예: 봇A_ID,봇B_ID,봇C_ID
ACTIVE_BOT_IDS=               # @everyone 체인에 참여할 봇 ID (쉼표 구분)
                              # 예: 봇A_ID,봇B_ID
```

> **Discord ID 확인 방법**: Discord 설정 → 고급 → 개발자 모드 ON → 대상 우클릭 → "ID 복사"

#### Step 4. 시스템 프롬프트 작성

예시 파일을 복사해 봇의 이름·역할·캐릭터를 정의합니다:

```powershell
copy gpt-bot\system_prompt.example.txt gpt-bot\system_prompt.txt
copy gemini-bot\system_prompt.example.txt gemini-bot\system_prompt.txt
```

프롬프트 안의 `YOUR_BOT_*_DISCORD_ID`, `YOUR_OWNER_DISCORD_ID` 등을 실제 ID로 교체하세요.

#### Step 5. 실행

```powershell
powershell -ExecutionPolicy Bypass -File .\start-bots.ps1
```

Windows Terminal이 설치되어 있으면 탭 2개로 열립니다.

### 사용 방법

| 명령 | 동작 |
|---|---|
| `@봇A [메시지]` | 해당 봇만 응답 |
| `@봇B [메시지]` | 해당 봇만 응답 |
| `@everyone [메시지]` | `ACTIVE_BOT_IDS`에 등록된 봇 모두 응답 후 자동 티키타카 |
| `/reset` | 대화 기록 초기화 |
| `/provider` | 현재 사용 중인 모델 확인 |

### 기반 프로젝트

이 프로젝트는 [zero6six/chatgpt-discord-bot](https://github.com/zero6six/chatgpt-discord-bot) 오픈소스를 기반으로 시작했습니다.  
Discord 연결, API 래퍼, 기본 메시지 처리 구조를 참고했으며, 멀티에이전트 협업 시스템으로 대폭 재설계되었습니다.
