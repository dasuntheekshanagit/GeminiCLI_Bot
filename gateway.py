#!/usr/bin/env python3
import os
import sys
import logging
import asyncio
from dotenv import load_dotenv
from telegram import Update, BotCommand
import telegram.error
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes

# Setup Logger
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Load configurations from .env.local
load_dotenv(dotenv_path=".env.local")

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
ALLOWED_USER_IDS_RAW = os.getenv("ALLOWED_USER_IDS", "")
WORKSPACE_PATH = os.getenv("WORKSPACE_PATH", ".")

# Parse whitelist
ALLOWED_USER_IDS = []
if ALLOWED_USER_IDS_RAW:
    try:
        ALLOWED_USER_IDS = [int(uid.strip()) for uid in ALLOWED_USER_IDS_RAW.split(",") if uid.strip()]
    except ValueError:
        logger.error("Error: ALLOWED_USER_IDS contains non-integer values. Please check your .env.local file.")

# Check for token
if not TELEGRAM_TOKEN or TELEGRAM_TOKEN == "your_telegram_bot_token_here":
    logger.critical("Error: TELEGRAM_TOKEN is missing or not configured. Exiting.")
    sys.exit(1)

if not ALLOWED_USER_IDS:
    logger.warning("Warning: ALLOWED_USER_IDS is empty. Nobody will be authorized to access the bot!")

# Expand the workspace path to an absolute path for safety
WORKSPACE_PATH = os.path.abspath(WORKSPACE_PATH)
logger.info(f"Target Agent Workspace Path: {WORKSPACE_PATH}")

def is_authorized(user_id: int) -> bool:
    """Check if the given Telegram user ID is whitelisted."""
    return user_id in ALLOWED_USER_IDS

def chunk_text(text: str, limit: int = 4000) -> list[str]:
    """Safely split text into chunks within Telegram's character limits, splitting at newlines where possible."""
    chunks = []
    while len(text) > limit:
        # Attempt to split at the last newline within the limit
        split_idx = text.rfind("\n", 0, limit)
        if split_idx == -1 or split_idx == 0:
            # No clean newline found, split directly at the limit
            split_idx = limit
        chunks.append(text[:split_idx])
        text = text[split_idx:]
    if text:
        chunks.append(text)
    return chunks

async def safe_reply(message_or_update, text: str, **kwargs):
    """Safely send a reply to a Telegram chat with automatic retries on timeouts/network issues."""
    for attempt in range(3):
        try:
            if hasattr(message_or_update, "reply_text"):
                return await message_or_update.reply_text(text, **kwargs)
            else:
                return await message_or_update.message.reply_text(text, **kwargs)
        except telegram.error.BadRequest as e:
            # Check if this is a Markdown parsing error
            if "Can't parse entities" in str(e) or "can't parse entities" in str(e):
                logger.warning("Markdown parsing failed. Falling back to plain text for this reply.")
                kwargs.pop("parse_mode", None)
                if hasattr(message_or_update, "reply_text"):
                    return await message_or_update.reply_text(text, **kwargs)
                else:
                    return await message_or_update.message.reply_text(text, **kwargs)
            raise e
        except (telegram.error.TimedOut, telegram.error.NetworkError) as e:
            if attempt == 2:
                logger.error("Failed to send reply message after 3 attempts due to network timeout.")
                raise e
            logger.warning(f"Timeout/NetworkError on attempt {attempt + 1}. Retrying in 1.5 seconds...")
            await asyncio.sleep(1.5)

async def safe_edit(message, text: str, **kwargs):
    """Safely edit a message with automatic retries on timeouts/network issues."""
    for attempt in range(3):
        try:
            return await message.edit_text(text, **kwargs)
        except telegram.error.BadRequest as e:
            # Check if this is a Markdown parsing error
            if "Can't parse entities" in str(e) or "can't parse entities" in str(e):
                logger.warning("Markdown parsing failed. Falling back to plain text for this edit.")
                kwargs.pop("parse_mode", None)
                return await message.edit_text(text, **kwargs)
            raise e
        except (telegram.error.TimedOut, telegram.error.NetworkError) as e:
            if attempt == 2:
                logger.error("Failed to edit status message after 3 attempts due to network timeout.")
                raise e
            logger.warning(f"Timeout/NetworkError during message edit on attempt {attempt + 1}. Retrying in 1.5 seconds...")
            await asyncio.sleep(1.5)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Start command handler with authorization checks."""
    user = update.effective_user
    if not user:
        return

    if not is_authorized(user.id):
        logger.warning(f"Unauthorized start attempt blocked. User ID: {user.id}, Username: @{user.username or 'N/A'}")
        await safe_reply(update, "⛔ *Access Denied.* You are not whitelisted to use this agent bot.")
        return

    welcome_text = (
        "👋 *Welcome to the Antigravity Telegram Gateway!*\n\n"
        f"Target Workspace: `{WORKSPACE_PATH}`\n\n"
        "You are authorized to execute tasks in this workspace using your local `agy` authenticated context.\n\n"
        "*Usage:*\n"
        "Simply type your prompt task directly as a chat message and send it! You don't need any special command prefixes.\n\n"
        "*Example:*\n"
        "`Analyze this workspace and list all files`\n\n"
        "*Commands (Optional):*\n"
        "• `/start` - Displays this welcome instructions message.\n"
        "• `/prompt <your prompt>` - Explicitly triggers the agent via command syntax."
    )
    await safe_reply(update, welcome_text, parse_mode="Markdown")

async def prompt_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handles parsing and executing prompts via the local agy CLI binary as a subprocess."""
    user = update.effective_user
    if not user:
        return

    if not is_authorized(user.id):
        logger.warning(f"Unauthorized prompt attempt blocked. User ID: {user.id}, Username: @{user.username or 'N/A'}")
        await safe_reply(update, "⛔ *Access Denied.* You are not whitelisted to use this agent bot.")
        return

    # Extract prompt: can come from /prompt args or direct message text
    if context.args:
        user_prompt = " ".join(context.args)
    elif update.message.text and not update.message.text.startswith("/"):
        user_prompt = update.message.text
    else:
        user_prompt = ""

    if not user_prompt:
        await safe_reply(
            update,
            "⚠️ *Warning:* Please provide a valid prompt command.\n"
            "Format: `/prompt <your task description>` or simply type your request directly.",
            parse_mode="Markdown"
        )
        return

    status_message = await safe_reply(
        update,
        "🤖 *Task Received.* Launching local Antigravity CLI subprocess...",
        parse_mode="Markdown"
    )

    try:
        logger.info(f"Executing local agy command for user {user.id}: {user_prompt}")
        await safe_edit(status_message, "🏃 *Running...* The local agy agent is processing your task on the codebase.")

        # Attempt to run using the --continue (-c) flag to maintain conversation history context
        cmd = ["agy", "--continue", "--prompt", user_prompt, "--dangerously-skip-permissions"]
        
        process = await asyncio.create_subprocess_exec(
            *cmd,
            cwd=WORKSPACE_PATH,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await process.communicate()
        
        # If continuing fails (e.g., first prompt in a fresh folder with no history), fall back to starting a new conversation
        if process.returncode != 0:
            logger.info("Resuming session failed (no active session). Falling back to starting a new session...")
            cmd = ["agy", "--prompt", user_prompt, "--dangerously-skip-permissions"]
            process = await asyncio.create_subprocess_exec(
                *cmd,
                cwd=WORKSPACE_PATH,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            stdout, stderr = await process.communicate()

        # Check final output results
        if process.returncode == 0:
            result_text = stdout.decode("utf-8")
        else:
            result_text = (
                f"❌ *CLI Command Execution Failed (Exit Code: {process.returncode})*\n\n"
                f"*Errors:*\n```\n{stderr.decode('utf-8')}\n```"
            )

        # Send response, chunked if necessary to bypass Telegram limits
        chunks = chunk_text(result_text)
        
        # Edit the status message with the first chunk
        await safe_edit(status_message, f"✅ *Task Completed!*\n\n{chunks[0]}", parse_mode="Markdown")
        
        # Send remaining chunks as new messages
        for chunk in chunks[1:]:
            await safe_reply(update, chunk, parse_mode="Markdown")

    except Exception as e:
        logger.exception("Error occurred during agent subprocess execution:")
        error_msg = f"❌ *Agent Subprocess Error:*\n```\n{str(e)}\n```"
        try:
            await safe_edit(status_message, error_msg, parse_mode="Markdown")
        except Exception:
            pass

async def post_init(application: Application) -> None:
    """Register commands with Telegram to enable UI autocomplete suggestions."""
    commands = [
        BotCommand("start", "Displays welcome instructions and status"),
        BotCommand("prompt", "Runs the Antigravity agent loop on the codebase (optional command)"),
    ]
    try:
        await application.bot.set_my_commands(commands)
        logger.info("Successfully registered slash commands autocomplete with Telegram.")
    except Exception as e:
        logger.error(f"Failed to register slash commands with Telegram: {e}")

async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Global error handler logging exceptions and informing the user."""
    logger.error("Exception while handling update:", exc_info=context.error)
    if isinstance(update, Update) and update.effective_message:
        try:
            await update.effective_message.reply_text(
                "⚠️ *Communication Issue:* A connection timeout or network issue occurred. Please check logs or try again.",
                parse_mode="Markdown"
            )
        except Exception:
            pass

def main():
    """Initializes and runs the Telegram gateway daemon."""
    app = Application.builder().token(TELEGRAM_TOKEN).post_init(post_init).build()

    # Register handlers
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("prompt", prompt_handler))
    
    # Handlers for direct text (no commands needed)
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, prompt_handler))
    
    app.add_error_handler(error_handler)

    logger.info("Antigravity Telegram Gateway daemon initializing. Using Long Polling...")
    app.run_polling()

if __name__ == "__main__":
    main()
