#!/usr/bin/env python3
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

from dotenv import load_dotenv
from src.bot import run_discord_bot
from shared.log import logger
from shared.single_instance import SingleInstanceLock

load_dotenv()

def validate_environment():
    """Validate required environment variables"""
    required_vars = ["DISCORD_BOT_TOKEN"]
    missing_vars = []
    
    for var in required_vars:
        if not os.getenv(var):
            missing_vars.append(var)
    
    if missing_vars:
        logger.error(f"Missing required environment variables: {', '.join(missing_vars)}")
        logger.error("Please check your .env file")
        return False
    
    providers = []
    if os.getenv("OPENAI_KEY"):
        providers.append("OpenAI")
    if os.getenv("CLAUDE_KEY"):
        providers.append("Claude")
    if os.getenv("GEMINI_KEY"):
        providers.append("Gemini")
    if os.getenv("GROK_KEY"):
        providers.append("Grok")
    
    providers.append("Free (always available)")
    
    logger.info(f"Available providers: {', '.join(providers)}")
    
    return True

def main():
    """Main entry point"""
    logger.info("Starting Discord AI Bot...")

    bot_dir = os.path.abspath(os.path.dirname(__file__))
    instance_lock = SingleInstanceLock(os.path.join(bot_dir, "memory", "instance.lock"))
    if not instance_lock.acquire():
        logger.error("Another Gemini bot instance is already running. Exiting duplicate process.")
        return
    
    if not validate_environment():
        return
    
    logger.info("Free provider configured - no authentication required")
    
    try:
        run_discord_bot()
    except Exception as e:
        logger.error(f"Bot crashed: {e}")
        raise

if __name__ == "__main__":
    main()
