import os
import asyncio
import discord
from discord import app_commands
from typing import Optional

from src.aclient import discordClient
from shared.providers import ProviderType
from shared import log, personas
from shared.log import logger


OWNER_ID = int(os.getenv("OWNER_ID", "0"))
# 이 봇과 쌍을 이루는 상대 봇 ID 목록 (@everyone을 서로에게만 전달)
ACTIVE_BOT_PAIR = {
    int(x.strip())
    for x in os.getenv("ACTIVE_BOT_IDS", "").split(",")
    if x.strip().isdigit()
}


def run_discord_bot():
    @discordClient.event
    async def on_ready():
        await discordClient.send_start_prompt()
        await discordClient.tree.sync()
        loop = asyncio.get_event_loop()
        loop.create_task(discordClient.process_messages())
        logger.info(f'{discordClient.user} is now running!')

    @discordClient.tree.command(name="chat", description="Have a chat with AI")
    async def chat(interaction: discord.Interaction, *, message: str):
        # Input validation
        if len(message) > 2000:
            await interaction.response.send_message(
                "❌ Message too long (max 2000 characters)", 
                ephemeral=True
            )
            return
        
        # Sanitize input
        message = message.replace('\x00', '')  # Remove null bytes
        message = message.strip()
        
        if not message:
            await interaction.response.send_message(
                "❌ Please provide a message", 
                ephemeral=True
            )
            return
        
        if interaction.user == discordClient.user:
            return
        username = str(interaction.user)
        discordClient.current_channel = interaction.channel
        logger.info(
            f"\x1b[31m{username}\x1b[0m : /chat [{message}] in ({discordClient.current_channel})")

        await discordClient.enqueue_message(interaction, message)

    @discordClient.tree.command(name="provider", description="Show the fixed provider for this bot")
    async def provider(interaction: discord.Interaction):
        info = discordClient.get_current_provider_info()

        embed = discord.Embed(
            title="OpenAI Bot",
            description="This bot is locked to the OpenAI provider.",
            color=discord.Color.green()
        )
        embed.add_field(name="Provider", value=info["provider"], inline=False)
        embed.add_field(name="Model", value=info["current_model"], inline=False)
        embed.add_field(
            name="Switching",
            value="Provider switching is disabled on this bot. Use the Gemini bot if you want Gemini responses.",
            inline=False
        )

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True
        )

    @discordClient.tree.command(name="draw", description="Generate an image")
    async def draw(interaction: discord.Interaction, *, prompt: str):
        # Input validation
        if len(prompt) > 500:
            await interaction.response.send_message(
                "❌ Prompt too long (max 500 characters)", 
                ephemeral=True
            )
            return
        
        prompt = prompt.strip()
        if not prompt:
            await interaction.response.send_message(
                "❌ Please provide a prompt", 
                ephemeral=True
            )
            return
        
        await interaction.response.defer()
        
        try:
            # Generate image using current provider
            image_url = await discordClient.generate_image(prompt)
            
            embed = discord.Embed(
                title="🎨 Generated Image",
                description=f"**Prompt:** {prompt}",
                color=discord.Color.green()
            )
            embed.set_image(url=image_url)
            
            await interaction.followup.send(embed=embed)
            
        except Exception as e:
            logger.error(f"Image generation error: {e}")
            await interaction.followup.send(
                f"❌ Failed to generate image: {str(e)}"
            )

    @discordClient.tree.command(name="switchpersona", description="Switch AI personality")
    async def switchpersona(interaction: discord.Interaction, persona: str):
        user_id = str(interaction.user.id)
        
        try:
            available_personas = personas.get_available_personas(user_id)
            
            if persona not in available_personas:
                await interaction.response.send_message(
                    f"❌ Invalid persona. Available personas: {', '.join(available_personas)}",
                    ephemeral=True
                )
                return
            
            # Check permissions for jailbreak personas
            if personas.is_jailbreak_persona(persona):
                try:
                    personas.get_persona_prompt(persona, user_id)
                except PermissionError:
                    await interaction.response.send_message(
                        f"❌ You don't have permission to use the '{persona}' persona. "
                        f"This persona is restricted to administrators only.",
                        ephemeral=True
                    )
                    return
                
                # Warn about jailbreak usage
                await interaction.response.send_message(
                    f"⚠️ **WARNING**: The '{persona}' persona is designed to bypass safety measures. "
                    f"Use at your own risk and responsibility. This action has been logged.",
                    ephemeral=False
                )
                logger.warning(f"User {user_id} activated jailbreak persona: {persona}")
            else:
                await interaction.response.defer(ephemeral=False)
            
            await discordClient.switch_persona(persona, user_id)
            
            message = f"🎭 Switched to **{persona}** persona"
            if personas.is_jailbreak_persona(persona):
                message += " (Jailbreak Mode Active - Admin Only)"
            
            if hasattr(interaction, 'followup'):
                await interaction.followup.send(message)
            else:
                await interaction.channel.send(message)
                
        except Exception as e:
            logger.error(f"Error switching persona: {e}")
            await interaction.response.send_message(
                f"❌ Failed to switch persona: {str(e)}",
                ephemeral=True
            )

    @discordClient.tree.command(name="private", description="Toggle private access")
    async def private(interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=False)
        if not discordClient.is_private:
            discordClient.is_private = not discordClient.is_private
            logger.warning("\x1b[31mSwitch to private mode\x1b[0m")
            await interaction.followup.send(
                "> **INFO: Next, the response will be sent as ephemeral message and only visible to you.**")
        else:
            discordClient.is_private = not discordClient.is_private
            logger.info("Switch to public mode")
            await interaction.followup.send(
                "> **INFO: Next, the response will be sent as normal message and visible to everyone.**")

    @discordClient.tree.command(name="replyall", description="Show the fixed mention-only reply policy")
    async def replyall(interaction: discord.Interaction):
        discordClient.is_replying_all = False
        await interaction.response.send_message(
            "> **INFO: This bot now only replies when it is explicitly mentioned or when `@everyone` is used. `/chat` still works normally.**",
            ephemeral=False
        )

    @discordClient.tree.command(name="reset", description="Clear conversation history")
    async def reset(interaction: discord.Interaction):
        discordClient.reset_conversation_history()
        await interaction.response.send_message(
            "🔄 Conversation history has been cleared. Starting fresh!",
            ephemeral=False
        )

    @discordClient.tree.command(name="help", description="Show all available commands")
    async def help(interaction: discord.Interaction):
        embed = discord.Embed(
            title="🤖 AI Discord Bot - Help",
            description="Here are all available commands:",
            color=discord.Color.blue()
        )
        
        commands = [
            ("💬 **Chat Commands**", [
                ("/chat [message]", "Chat with the AI"),
                ("/reset", "Clear conversation history"),
                ("/replyall", "Show the fixed mention-only reply policy")
            ]),
            ("🤖 **Provider & Model**", [
                ("/provider", "Show the fixed OpenAI provider for this bot")
            ]),
            ("🎨 **Image Generation**", [
                ("/draw [prompt]", "Generate an image from text")
            ]),
            ("🎭 **Personas**", [
                ("/switchpersona [name]", "Change AI personality"),
                ("Available", "standard, creative, technical, casual"),
                ("Admin Only", "jailbreak-v1, jailbreak-v2, jailbreak-v3 (restricted)")
            ]),
            ("⚙️ **Settings**", [
                ("/private", "Toggle private/public responses"),
                ("/help", "Show this help message")
            ])
        ]
        
        for category, cmds in commands:
            value = "\n".join([f"`{cmd}` - {desc}" for cmd, desc in cmds])
            embed.add_field(name=category, value=value, inline=False)
        
        # Add provider info
        info = discordClient.get_current_provider_info()
        embed.add_field(
            name="📊 Current Settings",
            value=f"**Provider:** {info['provider']}\n**Model:** {info['current_model']}",
            inline=False
        )
        
        await interaction.response.send_message(embed=embed, ephemeral=False)

    # Handle regular messages when replyall is on or the bot is explicitly mentioned.
    @discordClient.event
    async def on_message(message):
        if message.author == discordClient.user:
            return

        if getattr(message, "webhook_id", None):
            return

        bot_was_mentioned = bool(
            discordClient.user and any(user.id == discordClient.user.id for user in message.mentions)
        )
        is_targeted_message = bot_was_mentioned or message.mention_everyone

        should_reply = is_targeted_message
        if not should_reply:
            return

        if getattr(message.author, "bot", False):
            if message.author.id not in discordClient.known_collaborator_bot_ids:
                return

            targeted_bot_ids = discordClient.get_targeted_bot_ids(message)
            if targeted_bot_ids:
                if not discordClient.user or discordClient.user.id not in targeted_bot_ids:
                    logger.info(
                        f"Skipping collaborator response in channel {message.channel.id} because this bot was not explicitly called."
                    )
                    return
            elif message.mention_everyone and message.author.id in ACTIVE_BOT_PAIR:
                # 잼미니/지피티가 @everyone → 나머지 active bot(상대방)만 응답, Claude 제외
                if not discordClient.user or discordClient.user.id not in ACTIVE_BOT_PAIR:
                    logger.info(
                        f"Skipping @everyone from active pair in channel {message.channel.id}: this bot is not in the active pair."
                    )
                    return
                # 나는 active pair 소속이고 발신자가 아님 → 응답
            elif not discordClient.should_be_initial_responder(message):
                logger.info(
                    f"Skipping collaborator response in channel {message.channel.id} because another bot should answer first."
                )
                return

            user_message = discordClient.extract_message_payload(message)
            if discordClient.should_ignore_bot_message(user_message):
                logger.info(
                    f"Ignoring collaborator bot error/status message in channel {message.channel.id}."
                )
                return

            if not await discordClient.can_reply_to_bot_message(message):
                logger.info(
                    f"Bot-to-bot turn limit reached in channel {message.channel.id}; ignoring message."
                )
                return
        else:
            human_everyone = message.mention_everyone
            if not human_everyone and not discordClient.should_be_initial_responder(message):
                logger.info(
                    f"Skipping initial response in channel {message.channel.id} because another bot should answer first."
                )
                return

            discordClient.reset_channel_turn_counter(message.channel.id)
            user_message = discordClient.extract_message_payload(message)

        if not user_message:
            return

        username = str(message.author)
        discordClient.current_channel = message.channel

        is_guest = (
            not getattr(message.author, "bot", False)
            and message.author.id != OWNER_ID
        )

        logger.info(f"\x1b[31m{username}\x1b[0m : {user_message} in ({message.channel})"
                    + (" [GUEST]" if is_guest else ""))
        await discordClient.enqueue_message(message, user_message, is_guest=is_guest)

    # Run the bot
    discordClient.run(os.getenv("DISCORD_BOT_TOKEN"))