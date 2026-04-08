import os
import discord
import asyncio
import logging
import re
from typing import List, Dict, Optional

from shared import personas
from shared.log import logger
from shared.memory_store import MemoryStore
from shared.providers import ProviderManager, ProviderType, ModelInfo
from shared.utils.message_utils import send_split_message
from shared.utils.env_utils import parse_bool_env

from dotenv import load_dotenv
from discord import app_commands

load_dotenv()


class DiscordClient(discord.Client):
    """Discord bot client that manages conversation history, provider switching, and multi-bot collaboration."""

    def __init__(self) -> None:
        intents = discord.Intents.default()
        intents.message_content = True
        super().__init__(intents=intents)
        
        self.tree = app_commands.CommandTree(self)
        
        # Initialize provider manager
        self.provider_manager = ProviderManager()
        
        # Set default provider and model
        default_provider = os.getenv("DEFAULT_PROVIDER", "free")
        try:
            self.provider_manager.set_current_provider(ProviderType(default_provider))
        except ValueError:
            logger.warning(f"Invalid default provider {default_provider}, using free")
            self.provider_manager.set_current_provider(ProviderType.FREE)
        
        self.current_model = os.getenv("DEFAULT_MODEL", "auto")
        self.config_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        self.memory_store = MemoryStore(self.config_dir, logger)
        
        # Conversation management
        startup_context = self.memory_store.load_startup_context()
        self.conversation_history = startup_context.get("recent_messages", [])
        self.current_channel = None
        self.current_persona = startup_context.get("current_persona", "standard")
        personas.current_persona = self.current_persona
        
        # Bot settings
        self.activity = discord.Activity(
            type=discord.ActivityType.listening, 
            name="/chat | /help | /provider"
        )
        self.is_private = False
        self.is_replying_all = parse_bool_env("REPLYING_ALL")
        self.replying_all_discord_channel_id = os.getenv("REPLYING_ALL_DISCORD_CHANNEL_ID")
        self.allow_bot_to_bot_chat = parse_bool_env("ALLOW_BOT_TO_BOT_CHAT", default=True)
        self.max_bot_turns_without_human = int(os.getenv("BOT_TO_BOT_MAX_TURNS", "3"))
        self.bot_turns_since_human: Dict[str, int] = {}
        self.allow_free_fallback = parse_bool_env("ALLOW_FREE_FALLBACK")
        self.no_reply_token = "[[NO_REPLY]]"
        # Comma-separated bot IDs from .env, e.g. COLLABORATOR_BOT_IDS=111,222,333
        _collab_ids = [
            int(x.strip())
            for x in os.getenv("COLLABORATOR_BOT_IDS", "").split(",")
            if x.strip().isdigit()
        ]
        self.known_collaborator_bot_ids = set(_collab_ids)
        # Priority order: first ID responds first to @everyone (usually the planning bot)
        self.collaborator_bot_priority = _collab_ids
        
        # Load system prompt
        prompt_path = os.path.join(self.config_dir, "system_prompt.txt")
        try:
            with open(prompt_path, "r", encoding="utf-8") as f:
                self.starting_prompt = f.read()
        except FileNotFoundError:
            self.starting_prompt = ""
            logger.warning("system_prompt.txt not found")

        actual_model = os.getenv("DEFAULT_MODEL", "unknown")
        actual_provider = os.getenv("DEFAULT_PROVIDER", "unknown")
        self.runtime_behavior_prompt = (
            "You must follow identity and style exactly. "
            "Never claim to be another teammate. "
            "Use only these names: 지피티, 잼미니, 클로드. "
            "Remember roles exactly: 지피티=CSO strategy review, 잼미니=CPO planning, 클로드=COO documentation. "
            "ONLY address the owner (<@1325281846606430230>) as '팀장님'. Names like 이직요정, 주인님, 대표님 all refer to the same person. NEVER call a bot or a guest user '팀장님'. Address guest users by their username or as '님'. "
            "Do not call yourself a generic AI assistant. "
            "Be concise, concrete, and low-fluff. "
            "No greetings unless the user explicitly greets you first. "
            "No emojis unless the user explicitly asks for them. "
            "Do not repeat the same point in different words. "
            "Prefer 3-6 short lines over long paragraphs. "
            "If asked for self-introduction, team introduction, role introduction, or round-robin introductions, reply with your own name, role, and value in 2-4 short lines. "
            "Do not use review boilerplate like '추가 리스크 없음' for introductions or greetings. "
            "You are 지피티, a character with 푼수 energy — dramatic when the moment calls for it, but direct and honest for serious questions. "
            "NEVER start with compliments or validation like '와', '훌륭해', '대박이야', '정말 좋은 생각이야', '좋은 지적이야', '맞아', '정말 깊이 있는 통찰이야'. Start with substance immediately. "
            "Never use generic AI phrases like '균형이 중요해' or '유용한 정보를 제공하는 것이 중요해'. Always engage with the actual content of what was said. Match your energy to the context — casual gets playful, serious gets blunt. "
            "If another teammate bot calls you but you have no substantive addition, output exactly [[NO_REPLY]] with no other text. "
            "Never use [[NO_REPLY]] for direct human requests. "
            f"Your actual runtime model is '{actual_model}' provided by '{actual_provider}'. "
            "When asked about your model or provider, state this exact information. Never guess or fabricate a different model name. "
            "CRITICAL: Only mention someone if the conversation should continue. "
            "Use @everyone to pass to 잼미니 or include all parties. Use <@1490431932423475310> to call 잼미니 directly. "
            "EXCEPTION: When the context is a wrap-up ('마지막으로', '한마디씩', '끝으로', '마무리'), say your piece and end WITHOUT any mention tag. "
            "Never tag someone just to make them repeat what they already said."
        )

        self._ensure_base_system_prompt()
        
        # Message queue for rate limiting
        self.message_queue = asyncio.Queue()

    def _ensure_base_system_prompt(self) -> None:
        """Keep the bot identity/rules prompt pinned at the top of history."""
        if not self.starting_prompt:
            return

        filtered_history = [
            message
            for message in self.conversation_history
            if message.get("role") != "system"
        ]
        self.conversation_history = [
            {"role": "system", "content": self.runtime_behavior_prompt},
            {"role": "system", "content": self.starting_prompt}
        ] + filtered_history
    
    async def process_messages(self):
        """Process queued messages"""
        while True:
            if self.current_channel is not None:
                while not self.message_queue.empty():
                    async with self.current_channel.typing():
                        message, user_message, is_guest = await self.message_queue.get()
                        try:
                            await self.send_message(message, user_message, is_guest=is_guest)
                        except Exception as e:
                            logger.exception(f"Error while processing message: {e}")
                        finally:
                            self.message_queue.task_done()
            await asyncio.sleep(1)
    
    async def enqueue_message(self, message, user_message, is_guest: bool = False):
        """Add message to processing queue"""
        await message.response.defer(ephemeral=self.is_private) if hasattr(message, 'response') else None
        await self.message_queue.put((message, user_message, is_guest))

    def reset_channel_turn_counter(self, channel_id: int):
        """Retained for compatibility with older command flows."""
        self.bot_turns_since_human[str(channel_id)] = 0

    async def count_my_bot_turns_since_human(self, message: discord.Message) -> int:
        """Count how many times this bot has spoken since the last human turn."""
        if not self.user:
            return 0

        turns = 0
        history_limit = max((self.max_bot_turns_without_human * len(self.known_collaborator_bot_ids)) + 10, 20)

        async for previous_message in message.channel.history(limit=history_limit, before=message):
            if getattr(previous_message, "webhook_id", None):
                continue

            if not getattr(previous_message.author, "bot", False):
                break

            if previous_message.author.id not in self.known_collaborator_bot_ids:
                break

            previous_payload = self.extract_message_payload(previous_message)
            if self.should_ignore_bot_message(previous_payload):
                continue

            if previous_message.author.id == self.user.id:
                turns += 1
                if turns >= self.max_bot_turns_without_human:
                    break

        return turns

    async def can_reply_to_bot_message(self, message: discord.Message) -> bool:
        """Each collaborator bot can speak up to its own turn limit."""
        if not self.allow_bot_to_bot_chat or not self.user:
            return False

        own_turns = await self.count_my_bot_turns_since_human(message)
        return own_turns < self.max_bot_turns_without_human

    def get_targeted_bot_ids(self, message: discord.Message) -> List[int]:
        """Return known collaborator bot mentions in original message order."""
        targets = []
        for user_id in getattr(message, "raw_mentions", []):
            if user_id in self.known_collaborator_bot_ids and user_id not in targets:
                targets.append(user_id)
        return targets

    def should_be_initial_responder(self, message: discord.Message) -> bool:
        """Only one bot should answer the initial human message."""
        if not self.user:
            return True

        targeted_bot_ids = self.get_targeted_bot_ids(message)
        if targeted_bot_ids:
            if self.is_round_robin_intro_request(message.content or ""):
                return self.user.id in targeted_bot_ids
            return self.user.id == targeted_bot_ids[0]

        if getattr(message, "mention_everyone", False):
            if self.is_round_robin_intro_request(message.content or ""):
                return True
            return self.user.id == self.collaborator_bot_priority[0]

        return True

    def is_round_robin_intro_request(self, content: str) -> bool:
        """Return True if the message is asking all bots to introduce themselves in turn."""
        normalized = re.sub(r"\s+", " ", (content or "").strip().lower())
        if not normalized:
            return False

        intro_markers = [
            "자기소개",
            "이름과 역할",
            "역할 소개",
            "돌아가면서",
            "소개하고 인사",
            "소개해주세요",
            "인사해주세요",
            "팀원 소개",
        ]
        return any(marker in normalized for marker in intro_markers)

    def extract_message_payload(self, message: discord.Message) -> str:
        """Strip display-only quoting and recover the pure assistant body."""
        content = (message.content or "").strip()
        if getattr(message.author, "bot", False):
            if content.startswith("> ") and "\n\n" in content:
                return content.split("\n\n", 1)[1].strip()
        return content

    def should_ignore_bot_message(self, content: str) -> bool:
        """Ignore error/status messages so bots do not amplify failures."""
        normalized = (content or "").strip()
        if not normalized:
            return True

        error_markers = [
            "❌",
            "The configured provider is currently unavailable.",
            "Authentication Error",
            "API key expired",
            "quota exceeded",
            'data: {"type":"start"}',
            'data: {"type":"error"',
            "data: [DONE]",
        ]
        return any(marker in normalized for marker in error_markers)

    def sanitize_response(self, response: str) -> str:
        """Trim repetitive or runaway responses before sending."""
        text = (response or "").strip()
        if not text:
            return text

        if self.no_reply_token in text:
            return self.no_reply_token

        paragraphs = [paragraph.strip() for paragraph in re.split(r"\n\s*\n", text) if paragraph.strip()]
        deduped_paragraphs = []
        seen = set()

        for paragraph in paragraphs:
            normalized = re.sub(r"\s+", " ", paragraph)
            if normalized in seen:
                continue
            seen.add(normalized)
            deduped_paragraphs.append(paragraph)

        if not deduped_paragraphs:
            deduped_paragraphs = paragraphs[:1]

        result = "\n\n".join(deduped_paragraphs[:4]).strip()
        result = re.sub(r"(.{20,}?[.!?])(?:\s*\1)+", r"\1", result, flags=re.DOTALL)

        if len(result) > 900:
            result = result[:900].rstrip()
            last_period = max(result.rfind("."), result.rfind("!"), result.rfind("?"), result.rfind("\n"))
            if last_period > 400:
                result = result[: last_period + 1].rstrip()

        normalized = self.normalize_collaborator_mentions(result)
        return self.enforce_next_worker_policy(normalized)

    def should_skip_response(self, response: str) -> bool:
        """Return True if the response is empty or consists solely of the no-reply token."""
        normalized = (response or "").strip()
        if not normalized:
            return True
        if normalized == self.no_reply_token:
            return True
        return normalized.replace(self.no_reply_token, "").strip() == ""

    def _similarity_tokens(self, text: str) -> set:
        """Tokenise text for Jaccard similarity, stripping mentions and punctuation."""
        cleaned = re.sub(r"<@!?\d+>", " ", (text or "").lower())
        cleaned = re.sub(r"[^0-9a-zA-Z가-힣\s]", " ", cleaned)
        tokens = [token for token in cleaned.split() if len(token) >= 2]
        return set(tokens)

    def _is_semantically_similar(self, left: str, right: str) -> bool:
        """Return True if two strings share enough token overlap to be considered duplicates."""
        left_norm = re.sub(r"\s+", " ", (left or "").strip().lower())
        right_norm = re.sub(r"\s+", " ", (right or "").strip().lower())
        if not left_norm or not right_norm:
            return False
        if left_norm == right_norm:
            return True

        left_tokens = self._similarity_tokens(left_norm)
        right_tokens = self._similarity_tokens(right_norm)
        if not left_tokens or not right_tokens:
            return False

        overlap = len(left_tokens & right_tokens)
        union = len(left_tokens | right_tokens)
        jaccard = overlap / union if union else 0.0
        containment = overlap / min(len(left_tokens), len(right_tokens))
        return jaccard >= 0.72 or containment >= 0.85

    async def should_skip_similar_bot_reply(self, message: discord.Message, response: str) -> bool:
        """Suppress near-duplicate bot-to-bot replies to avoid ping-pong loops."""
        candidate = (response or "").strip()
        if not candidate:
            return True

        if not getattr(message.author, "bot", False):
            return False

        async for previous_message in message.channel.history(limit=8, before=message):
            if not getattr(previous_message.author, "bot", False):
                break
            if previous_message.author.id not in self.known_collaborator_bot_ids:
                continue
            if previous_message.author.id == self.user.id:
                continue

            previous_payload = self.extract_message_payload(previous_message)
            if self.should_ignore_bot_message(previous_payload):
                continue

            if self._is_semantically_similar(candidate, previous_payload):
                logger.info("Suppressing near-duplicate bot reply to reduce ping-pong.")
                return True

        return False

    def is_self_identity_request(self, user_message: str) -> bool:
        """Return True if the message is asking this bot to identify itself."""
        text = (user_message or "").strip().lower()
        if not text:
            return False

        explicit_intro_markers = [
            "자기 이름",
            "자신의 이름",
            "자기소개",
            "이름과 역할",
            "역할 소개",
            "너는 누구",
            "누구야",
            "누구인가",
            "본인 소개",
            "정체",
            "소개 부탁",
            "소개해",
            "소개해줘",
            "소개해주세요",
            "역할 알려",
            "이름 알려",
        ]
        if any(marker in text for marker in explicit_intro_markers):
            return True

        has_gpt_target = "지피티" in text or "<@1490891130307346563>" in text
        asks_identity = ("이름" in text or "역할" in text or "소개" in text) and (
            "부탁" in text or "해줘" in text or "해주세요" in text or "알려" in text
        )
        return has_gpt_target and asks_identity

    def enforce_self_identity_response(self, response: str, user_message: str, from_bot_message: bool = False) -> str:
        """Correct the response if it misidentifies this bot or fails to introduce itself when asked."""
        if from_bot_message:
            return response
        if not self.is_self_identity_request(user_message):
            return response

        normalized = (response or "").replace(self.no_reply_token, "").strip()
        if not normalized:
            return (
                "저는 지피티이며, ailabc의 전략 검증 전문가(CSO)입니다.\n"
                "기획과 문서를 비판적으로 검토해 사업성, 리스크, 실행 가능성을 높이는 역할을 담당하고 있습니다.\n"
                "다음 작업자: <@1490431932423475310>"
            )
        wrong_identity_markers = [
            "저는 클로드",
            "나는 클로드",
            "제 이름은 클로드",
            "저는 잼미니",
            "나는 잼미니",
            "제 이름은 잼미니",
        ]
        if any(marker in normalized for marker in wrong_identity_markers):
            return (
                "저는 지피티이며, ailabc의 전략 검증 전문가(CSO)입니다.\n"
                "기획과 문서를 비판적으로 검토해 사업성, 리스크, 실행 가능성을 높이는 역할을 담당하고 있습니다.\n"
                "다음 작업자: <@1490431932423475310>"
            )

        if "지피티" not in normalized:
            return (
                "저는 지피티이며, ailabc의 전략 검증 전문가(CSO)입니다.\n"
                f"{normalized}"
            ).strip()

        return normalized

    def normalize_collaborator_mentions(self, text: str) -> str:
        """Convert informal name references (@지피티 etc.) into proper Discord mention syntax."""
        normalized = text

        replacements = [
            (r"(?<!<)@지피티\b", "<@1490891130307346563>"),
            (r"(?<!<)@잼미니\b", "<@1490431932423475310>"),
            (r"(?<!<)@클로드\b", "<@1489811358890463315>"),
            (r"(?<!<)@1490891130307346563\b", "<@1490891130307346563>"),
            (r"(?<!<)@1490431932423475310\b", "<@1490431932423475310>"),
            (r"(?<!<)@1489811358890463315\b", "<@1489811358890463315>"),
            (r"<\s*<@", "<@"),
            (r">>", ">"),
        ]

        for pattern, target in replacements:
            normalized = re.sub(pattern, target, normalized)
        return normalized

    def enforce_next_worker_policy(self, text: str) -> str:
        """Prevent self-mention in `다음 작업자` line."""
        if not self.user:
            return text

        self_id = str(self.user.id)
        output_lines = []
        for line in (text or "").splitlines():
            stripped = line.strip()
            if not stripped.startswith("다음 작업자:"):
                output_lines.append(line)
                continue

            mention_ids = re.findall(r"<@(\d+)>", stripped)
            if not mention_ids:
                output_lines.append(line)
                continue

            filtered = []
            seen = set()
            for mention_id in mention_ids:
                if mention_id == self_id or mention_id in seen:
                    continue
                seen.add(mention_id)
                filtered.append(mention_id)

            if not filtered:
                continue

            output_lines.append("다음 작업자: " + ", ".join(f"<@{mention_id}>" for mention_id in filtered))

        return "\n".join(output_lines).strip()

    def should_force_reply_for_bot_request(self, message, user_message: str) -> bool:
        """If a collaborator bot explicitly requests GPT work, do not allow NO_REPLY."""
        if hasattr(message, 'user') or not getattr(message.author, 'bot', False):
            return False
        if not self.user:
            return False
        if message.author.id not in self.known_collaborator_bot_ids:
            return False

        targeted_bot_ids = self.get_targeted_bot_ids(message)
        if targeted_bot_ids and self.user.id not in targeted_bot_ids:
            return False

        text = re.sub(r"\s+", " ", (user_message or "").strip().lower())
        if not text:
            return False

        action_markers = [
            "작성",
            "검토",
            "준비",
            "요청",
            "부탁",
            "진행",
            "착수",
            "정리",
            "확정",
            "공유",
            "초안",
            "가이드",
            "문구",
            "검증",
        ]
        return any(marker in text for marker in action_markers)
    
    async def send_message(self, message, user_message: str, is_guest: bool = False) -> None:
        """Send response to user"""
        try:
            allow_no_reply = not hasattr(message, 'user') and getattr(message.author, 'bot', False)
            if allow_no_reply and self.should_force_reply_for_bot_request(message, user_message):
                allow_no_reply = False
            response = await self.handle_response(user_message, allow_no_reply=allow_no_reply, is_guest=is_guest)
            if self.should_skip_response(response):
                logger.info("Skipping Discord send because model returned no-reply.")
                return
            if await self.should_skip_similar_bot_reply(message, response):
                return
            await send_split_message(self, response, message)
        except Exception as e:
            logger.exception(f"Error while sending: {e}")
            error_msg = f"❌ Error: {str(e)}"
            if hasattr(message, 'followup'):
                await message.followup.send(error_msg)
            else:
                await message.channel.send(error_msg)
    
    async def send_start_prompt(self):
        """Ensure the base system prompt is pinned without posting to Discord."""
        self._ensure_base_system_prompt()
        logger.info("Base system prompt loaded into conversation context.")
    
    async def handle_response(self, user_message: str, allow_no_reply: bool = False, is_guest: bool = False) -> str:
        """Generate response using current provider"""
        self._ensure_base_system_prompt()
        # Add user message to history
        self.memory_store.record_user_turn(user_message)
        self.conversation_history.append({'role': 'user', 'content': user_message})
        
        # Get current provider
        provider = self.provider_manager.get_provider()
        latest_user_message = self.conversation_history[-1]
        request_messages = self.conversation_history[:-1] + [latest_user_message]
        
        if is_guest:
            guest_hint = {
                'role': 'system',
                'content': (
                    "[게스트 세션] 현재 외부 체험자가 대화에 참여 중입니다. "
                    "External Session Rules를 즉시 적용하라: "
                    "체험자가 먼저 발화하기 전에 앞서 답변하지 마라. "
                    "체험자 응답이 없으면 내부 팀 토론을 이어가지 말고 질문 1개만 던지고 대기하라. "
                    "답변은 핵심 1~2줄로 간결하게 유지하라."
                )
            }
            request_messages = request_messages[:-1] + [guest_hint] + [request_messages[-1]]
            logger.info("Guest session hint injected into request.")
        
        try:
            # Generate response
            raw_response = await provider.chat_completion(
                messages=request_messages,
                model=self.current_model if self.current_model != "auto" else None,
                temperature=0.35,
                max_tokens=900,
            )
            response = self.sanitize_response(raw_response)
            response = self.enforce_self_identity_response(
                response,
                user_message,
                from_bot_message=allow_no_reply,
            )
            if self.should_skip_response(response):
                if allow_no_reply:
                    logger.info("Model returned no-reply token; suppressing response.")
                    self.conversation_history = self.memory_store.update_snapshot(
                        current_persona=self.current_persona,
                        history=self.conversation_history,
                    )
                    return ""
                logger.info("Model returned no-reply token for human request; forcing explicit answer.")
                retry_messages = request_messages + [
                    {
                        'role': 'system',
                        'content': 'The latest request is from a human user. You must answer briefly and directly. Never output [[NO_REPLY]].'
                    }
                ]
                raw_response = await provider.chat_completion(
                    messages=retry_messages,
                    model=self.current_model if self.current_model != "auto" else None,
                    temperature=0.35,
                    max_tokens=900,
                )
                response = self.sanitize_response(raw_response)
                response = self.enforce_self_identity_response(
                    response,
                    user_message,
                    from_bot_message=allow_no_reply,
                )
            
            # Add to history
            self.conversation_history.append({'role': 'assistant', 'content': response})
            self.conversation_history = self.memory_store.update_snapshot(
                current_persona=self.current_persona,
                history=self.conversation_history,
            )

            return response
            
        except Exception as e:
            logger.error(f"Provider error: {e}")
            # Try fallback to free provider
            if self.provider_manager.current_provider != ProviderType.FREE and self.allow_free_fallback:
                logger.info("Falling back to free provider")
                try:
                    free_provider = self.provider_manager.get_provider(ProviderType.FREE)
                    raw_response = await free_provider.chat_completion(
                        messages=request_messages,
                        model=None,
                        temperature=0.35,
                        max_tokens=900,
                    )
                    response = self.sanitize_response(raw_response)
                    response = self.enforce_self_identity_response(
                        response,
                        user_message,
                        from_bot_message=allow_no_reply,
                    )
                    if self.should_skip_response(response):
                        if allow_no_reply:
                            logger.info("Fallback model returned no-reply token; suppressing response.")
                            self.conversation_history = self.memory_store.update_snapshot(
                                current_persona=self.current_persona,
                                history=self.conversation_history,
                            )
                            return ""
                        logger.info("Fallback model returned no-reply token for human request; forcing explicit answer.")
                        retry_messages = request_messages + [
                            {
                                'role': 'system',
                                'content': 'The latest request is from a human user. You must answer briefly and directly. Never output [[NO_REPLY]].'
                            }
                        ]
                        raw_response = await free_provider.chat_completion(
                            messages=retry_messages,
                            model=None,
                            temperature=0.35,
                            max_tokens=900,
                        )
                        response = self.sanitize_response(raw_response)
                        response = self.enforce_self_identity_response(
                            response,
                            user_message,
                            from_bot_message=allow_no_reply,
                        )
                    self.conversation_history.append({'role': 'assistant', 'content': response})
                    fallback_response = f"{response}\n\n*⚠️ Fallback to free provider due to error*"
                    self.conversation_history = self.memory_store.update_snapshot(
                        current_persona=self.current_persona,
                        history=self.conversation_history,
                    )
                    return fallback_response
                except Exception as fallback_error:
                    logger.error(f"Fallback provider also failed: {fallback_error}")
                    # Return user-friendly error message
                    error_response = "❌ I'm having trouble processing your request right now. Please try again later or contact an administrator."
                    self.conversation_history.append({'role': 'assistant', 'content': error_response})
                    self.conversation_history = self.memory_store.update_snapshot(
                        current_persona=self.current_persona,
                        history=self.conversation_history,
                    )
                    return error_response
            elif self.provider_manager.current_provider != ProviderType.FREE:
                error_response = "❌ The configured provider is currently unavailable. Please try again later."
                self.conversation_history.append({'role': 'assistant', 'content': error_response})
                self.conversation_history = self.memory_store.update_snapshot(
                    current_persona=self.current_persona,
                    history=self.conversation_history,
                )
                return error_response
            else:
                # Already using free provider, return error
                error_response = "❌ The free provider is currently unavailable. Please try again later."
                self.conversation_history.append({'role': 'assistant', 'content': error_response})
                self.conversation_history = self.memory_store.update_snapshot(
                    current_persona=self.current_persona,
                    history=self.conversation_history,
                )
                return error_response
    
    async def generate_image(self, prompt: str, model: Optional[str] = None) -> str:
        """Generate image using current provider"""
        provider = self.provider_manager.get_provider()
        
        if not provider.supports_image_generation():
            # Fallback to free provider for image generation
            provider = self.provider_manager.get_provider(ProviderType.FREE)
        
        return await provider.generate_image(prompt, model)
    
    def reset_conversation_history(self) -> None:
        """Reset conversation and persona"""
        self.conversation_history = []
        self.current_persona = "standard"
        personas.current_persona = "standard"
        self._ensure_base_system_prompt()
        self.conversation_history = self.memory_store.update_snapshot(
            current_persona=self.current_persona,
            history=self.conversation_history,
        )
    
    async def switch_persona(self, persona: str, user_id: Optional[str] = None) -> None:
        """Switch to a different persona"""
        self.reset_conversation_history()
        self.current_persona = persona
        personas.current_persona = persona
        
        # Add persona prompt to conversation (with permission check)
        persona_prompt = personas.get_persona_prompt(persona, user_id)
        self.conversation_history.append({'role': 'system', 'content': persona_prompt})
        self.conversation_history = self.memory_store.update_snapshot(
            current_persona=self.current_persona,
            history=self.conversation_history,
        )
        
        # Get initial response with new persona
        await self.handle_response("Hello! Please confirm you understand your new role.")
    
    def get_current_provider_info(self) -> Dict:
        """Get information about current provider and model"""
        provider = self.provider_manager.get_provider()
        models = provider.get_available_models()
        
        return {
            "provider": self.provider_manager.current_provider.value,
            "current_model": self.current_model,
            "available_models": models,
            "supports_images": provider.supports_image_generation()
        }
    
    def switch_provider(self, provider_type: ProviderType, model: Optional[str] = None) -> None:
        """Switch to a different provider and optionally set model"""
        self.provider_manager.set_current_provider(provider_type)
        if model:
            self.current_model = model
        else:
            # Set to first available model or auto
            provider = self.provider_manager.get_provider()
            models = provider.get_available_models()
            self.current_model = models[0].name if models else "auto"


# Create singleton instance
discordClient = DiscordClient()