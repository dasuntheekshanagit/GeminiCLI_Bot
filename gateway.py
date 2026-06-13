#!/usr/bin/env python3
import os
import sys
import logging
import asyncio
import re
import shlex
import pty
from dotenv import load_dotenv
from telegram import Update, BotCommand, InlineKeyboardButton, InlineKeyboardMarkup
import telegram.error
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, filters, ContextTypes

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

# Global variable to track the active future for permission approval
active_approval_future = None
# Global variable to track the active running agent task
active_agent_task = None

def is_openspec_initialized() -> bool:
    """Checks if OpenSpec is initialized in the active workspace path."""
    return (
        os.path.exists(os.path.join(WORKSPACE_PATH, "openspec")) or
        os.path.exists(os.path.join(WORKSPACE_PATH, ".openspec.yaml"))
    )

async def update_bot_commands(bot) -> None:
    """Dynamically updates the bot command autocomplete menu based on workspace configuration."""
    from telegram import BotCommand
    commands = [
        BotCommand("start", "Displays welcome instructions and status"),
        BotCommand("stop", "Cancels the currently running agent task"),
        BotCommand("git_status", "Runs 'git status' in the workspace"),
        BotCommand("git_diff", "Runs 'git diff' in the workspace"),
        BotCommand("git_log", "Runs 'git log -n 5' in the workspace"),
    ]
    
    if is_openspec_initialized():
        commands.extend([
            BotCommand("openspec_list", "Runs 'openspec list' in the workspace"),
            BotCommand("openspec_status", "Runs 'openspec status' in the workspace"),
        ])
        logger.info("OpenSpec is initialized. Registered openspec_list and openspec_status autocomplete commands.")
    else:
        commands.extend([
            BotCommand("openspec_init", "Runs 'openspec init' to initialize the workspace"),
        ])
        logger.info("OpenSpec is NOT initialized. Registered openspec_init autocomplete command.")
        
    try:
        await bot.set_my_commands(commands)
    except Exception as e:
        logger.error(f"Failed to update command autocompletes: {e}")

def is_authorized(user_id: int) -> bool:
    """Check if the given Telegram user ID is whitelisted."""
    return user_id in ALLOWED_USER_IDS

def clean_terminal_output(text: str) -> str:
    """Strips ANSI escape characters and control sequences from terminal output."""
    # Matches ANSI escape sequences (like colors and styles)
    ansi_escape = re.compile(r'\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])')
    cleaned = ansi_escape.sub('', text)
    # Replace carriage returns for better markdown styling
    cleaned = cleaned.replace('\r\n', '\n').replace('\r', '\n')
    return cleaned.strip()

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
        "🤖 *Usage:*\n"
        "• *Direct Chat (Recommended)*: Simply type your task directly as a normal chat message (e.g., `create a simple web page`) to run the agent.\n"
        "• *Menu Autocomplete*: Tap the `/` button to view available shortcuts for common Git and OpenSpec commands (like `/git_status` or `/openspec_list`).\n"
        "• *Subcommands with Args*: You can type manual subcommands, for example `/git checkout -b develop` or `/openspec explore my-change`.\n\n"
        "📋 *Tap-to-Copy Shortcuts*:\n"
        "Tap any monospace command below to copy it, then paste and edit it:\n"
        "• `/openspec show change-name`\n"
        "• `/openspec explore change-name`\n"
        "• `/openspec new change change-name --description \"desc\"`\n\n"
        "🛑 *Cancellation*:\n"
        "• Send `/stop` or `stop` at any time to immediately cancel the running agent task."
    )
    await safe_reply(update, welcome_text, parse_mode="Markdown")

async def ask_telegram_user_for_approval(update: Update, context: ContextTypes.DEFAULT_TYPE, question: str) -> str:
    """Sends a Telegram message with Approve/Deny inline buttons and blocks until clicked."""
    global active_approval_future
    
    # Set up the future
    active_approval_future = asyncio.Future()
    
    # Configure inline buttons
    keyboard = [
        [
            InlineKeyboardButton("Approve ✅", callback_data="allow"),
            InlineKeyboardButton("Deny ❌", callback_data="deny")
        ]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    msg_text = (
        "⚠️ *Permission Requested by Agent:*\n\n"
        f"`{question.strip()}`\n\n"
        "Do you approve this action?"
    )
    
    chat_id = update.effective_chat.id
    sent_msg = await context.bot.send_message(
        chat_id=chat_id,
        text=msg_text,
        reply_markup=reply_markup,
        parse_mode="Markdown"
    )
    
    # Block waiting on the callback query response (timeout after 5 minutes)
    try:
        decision = await asyncio.wait_for(active_approval_future, timeout=300)
    except asyncio.TimeoutError:
        logger.warning("Permission approval timed out.")
        decision = "deny"
        try:
            await sent_msg.edit_text(
                f"{msg_text}\n\n*Selection:* Time out (Auto-Denied ❌)",
                parse_mode="Markdown"
            )
        except Exception:
            pass
            
    active_approval_future = None
    return decision

async def execute_agy_command(user_prompt: str, use_continue: bool, status_message, update: Update, context: ContextTypes.DEFAULT_TYPE) -> tuple[int, str]:
    """Runs agy command inside a PTY and reads stdout stream line by line, intercepting approvals and filtering history."""
    import time
    import hashlib
    
    # Calculate workspace hash and cache filename
    workspace_hash = hashlib.md5(WORKSPACE_PATH.encode("utf-8")).hexdigest()
    history_file = f".gateway_history_{workspace_hash}.txt"
    
    history_prefix = ""
    if use_continue:
        if os.path.exists(history_file):
            try:
                with open(history_file, "r", encoding="utf-8") as f:
                    history_prefix = f.read()
                logger.info(f"Loaded workspace history cache from {history_file} ({len(history_prefix)} chars).")
            except Exception as e:
                logger.error(f"Failed to read history cache file: {e}")
    else:
        # Fresh session: clear previous history cache
        if os.path.exists(history_file):
            try:
                os.remove(history_file)
                logger.info(f"Cleared history cache file {history_file} for new session.")
            except Exception as e:
                logger.error(f"Failed to delete history cache file: {e}")

    master_fd, slave_fd = pty.openpty()
    
    cmd = ["agy"]
    if use_continue:
        cmd.append("--continue")
    cmd.extend(["--prompt", user_prompt])
    
    process = await asyncio.create_subprocess_exec(
        *cmd,
        cwd=WORKSPACE_PATH,
        stdin=slave_fd,
        stdout=slave_fd,
        stderr=asyncio.subprocess.PIPE,
        close_fds=True
    )
    os.close(slave_fd)
    
    loop = asyncio.get_event_loop()
    reader = asyncio.StreamReader()
    protocol = asyncio.StreamReaderProtocol(reader)
    read_transport, _ = await loop.connect_read_pipe(lambda: protocol, os.fdopen(master_fd, 'rb'))
    
    new_output_buffer = []
    cleaned_buffer = ""
    # Tracks how many characters of history_prefix we have consumed so far.
    # While history_pos < len(history_prefix) we are still in the "skip" phase.
    history_pos = 0
    
    last_update_time = 0.0
    update_interval = 2.0  # seconds
    
    async def update_status_msg(text_to_send, force=False):
        nonlocal last_update_time
        now = time.time()
        if force or (now - last_update_time >= update_interval):
            last_update_time = now
            log_preview = clean_terminal_output(text_to_send)
            if log_preview:
                if len(log_preview) > 3000:
                    log_preview = "..." + log_preview[-3000:]
                try:
                    await safe_edit(status_message, f"🏃 *Agent Progress Logs:*\n```\n{log_preview}\n```", parse_mode="Markdown")
                except Exception as e:
                    logger.debug(f"Failed to edit status message: {e}")
    
    try:
        while True:
            # Read stdout line by line (timeout if command freezes with no output)
            line_bytes = await asyncio.wait_for(reader.readline(), timeout=300)
            if not line_bytes:
                break
                
            line = line_bytes.decode('utf-8', errors='ignore')
            
            cleaned_line = clean_terminal_output(line)
            logger.info(f"[Agent Log] {cleaned_line}")
            
            # ---------------------------------------------------------------
            # History prefix filtering: skip lines that are a replay of the
            # previous session's output saved in history_prefix.
            #
            # Strategy: maintain history_pos as a cursor into history_prefix.
            # For each cleaned line we check whether the slice of history_prefix
            # starting at history_pos begins with that line (+ newline).
            # If it matches, advance the cursor and skip the line.
            # If it doesn't match, stop filtering — everything from here is new.
            # ---------------------------------------------------------------
            if use_continue and history_pos < len(history_prefix):
                # The segment we expect to see next in the history
                expected_segment = cleaned_line + "\n"
                remaining_history = history_prefix[history_pos:]
                if remaining_history.startswith(expected_segment):
                    history_pos += len(expected_segment)
                    logger.debug(f"[History Skip] Skipped replayed line ({history_pos}/{len(history_prefix)} chars consumed).")
                    cleaned_buffer += expected_segment
                    continue
                else:
                    # This line diverges from saved history — stop skipping.
                    logger.info(f"[History Skip] Mismatch at pos {history_pos}. Treating remainder as new output.")
                    history_pos = len(history_prefix)  # disable further skipping
            
            cleaned_buffer += cleaned_line + "\n"
            
            # This is new output
            new_output_buffer.append(line)
            
            # Detect permission request: e.g. "? Approve command... (Y/n)"
            if "?" in cleaned_line and ("(Y/n)" in cleaned_line or "(y/N)" in cleaned_line or "Y/n" in cleaned_line or "Proceed with" in cleaned_line):
                logger.info(f"Permission prompt intercepted: {cleaned_line}")
                
                # Show live progress logs immediately before posting inline keyboard
                await update_status_msg("".join(new_output_buffer[:-1]), force=True)
                
                # Ask Telegram user
                decision = await ask_telegram_user_for_approval(update, context, cleaned_line)
                
                # Write approval to master PTY stdin
                response_bytes = b"Y\n" if decision == "allow" else b"N\n"
                os.write(master_fd, response_bytes)
            else:
                # Stream the latest logs to Telegram (throttled)
                await update_status_msg("".join(new_output_buffer))
                
    except asyncio.TimeoutError:
        logger.warning("Stream reader read timeout — PTY produced no output for 300 seconds.")
        # Signal a timeout back to the caller with a distinct return code
        return -2, "⏱ *Agent Timed Out.* The agent subprocess produced no output for 5 minutes and was terminated. This usually means the task finished silently or the process froze.\n\nYou can send a new message to start a fresh task."
    except OSError as e:
        # Errno 5 (Input/output error) is expected when the PTY closes normally
        if e.errno == 5:
            logger.info("PTY stream EOF reached (normal termination).")
        else:
            logger.error(f"PTY stream OSError: {e}")
    except Exception as e:
        logger.error(f"Stream reader exception: {e}")
    finally:
        global active_approval_future
        if active_approval_future and not active_approval_future.done():
            active_approval_future.cancel()
        read_transport.close()
        if process.returncode is None:
            logger.warning("Terminating active agy subprocess...")
            try:
                process.terminate()
                await asyncio.wait_for(process.wait(), timeout=5)
            except Exception as e:
                logger.error(f"Error terminating subprocess: {e}")
                try:
                    process.kill()
                    await process.wait()
                except Exception:
                    pass
        
    await process.wait()
    
    # Collect stderr
    stderr_bytes = await process.stderr.read()
    stderr_str = stderr_bytes.decode("utf-8", errors="ignore")
    
    # Save the updated history cache file on successful execution
    if process.returncode == 0:
        try:
            with open(history_file, "w", encoding="utf-8") as f:
                f.write(cleaned_buffer)
            logger.info(f"Updated workspace history cache in {history_file} ({len(cleaned_buffer)} chars).")
        except Exception as e:
            logger.error(f"Failed to write history cache file: {e}")

    new_output = "".join(new_output_buffer) + "\n" + stderr_str
    return process.returncode, new_output

async def run_agent_task_wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE, user_prompt: str):
    """Executes the agent task or routed subcommand in the background."""
    global active_agent_task
    status_message = None
    try:
        # --- 1. Subcommand Routing (/git, /openspec, /models, etc.) ---
        if user_prompt.startswith("/") and any(user_prompt.startswith(f"/{bin_name}") for bin_name in ["git", "openspec", "agy"]):
            raw_cmd = user_prompt[1:].strip()
            try:
                tokens = shlex.split(raw_cmd)
            except Exception as e:
                await safe_reply(update, f"❌ *Command Parse Error:* {e}", parse_mode="Markdown")
                return
                
            if not tokens:
                return
                
            allowed_binaries = ["git", "openspec", "agy"]
            if tokens[0] not in allowed_binaries:
                await safe_reply(update, f"⛔ *Command Blocked.* You can only execute: {', '.join(allowed_binaries)}", parse_mode="Markdown")
                return
                
            status_message = await safe_reply(update, f"⏳ Running `{raw_cmd}`...", parse_mode="Markdown")
            process = None
            try:
                logger.info(f"Executing routed subcommand: {raw_cmd}")
                process = await asyncio.create_subprocess_exec(
                    *tokens,
                    cwd=WORKSPACE_PATH,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE
                )
                stdout, stderr = await process.communicate()
                
                output = stdout.decode("utf-8") + stderr.decode("utf-8")
                cleaned_output = clean_terminal_output(output)
                
                if not cleaned_output:
                    cleaned_output = "[Command completed with no output]"
                    
                chunks = chunk_text(cleaned_output)
                await safe_edit(status_message, f"✅ *Execution Complete*\n\n{chunks[0]}", parse_mode="Markdown")
                for chunk in chunks[1:]:
                    await safe_reply(update, chunk, parse_mode="Markdown")
            except Exception as e:
                logger.exception("Error running subprocess command:")
                await safe_edit(status_message, f"❌ *Execution Error:*\n```\n{e}\n```", parse_mode="Markdown")
            finally:
                if process and process.returncode is None:
                    logger.warning(f"Terminating routed subcommand: {raw_cmd}")
                    try:
                        process.terminate()
                        await process.wait()
                    except Exception:
                        pass
            return

        # --- 2. Interactive Agent Execution (agy) ---
        status_message = await safe_reply(
            update,
            "🤖 *Task Received.* Launching local Antigravity CLI subprocess...",
            parse_mode="Markdown"
        )

        # First attempt: Resume session
        returncode, result_text = await execute_agy_command(user_prompt, True, status_message, update, context)
        
        # Fallback attempt: Start new session
        if returncode != 0:
            logger.info("Resuming session failed (possibly first run in folder). Starting new session...")
            await safe_edit(status_message, "🤖 Resuming session failed. Starting a new session...")
            returncode, result_text = await execute_agy_command(user_prompt, False, status_message, update, context)

        cleaned_result = clean_terminal_output(result_text)
        logger.info(f"Task execution finished with return code: {returncode}")

        # Handle explicit timeout sentinel from execute_agy_command
        if returncode == -2:
            # result_text already contains a user-friendly timeout message
            timeout_msg = result_text if result_text.strip() else "⏱ *Agent timed out.* No output received for 5 minutes."
            await safe_edit(status_message, timeout_msg, parse_mode="Markdown")
            return
        
        if returncode != 0:
            cleaned_result = (
                f"❌ *CLI Command Execution Failed (Exit Code: {returncode})*\n\n"
                f"*Output:*\n\n{cleaned_result}"
            )

        # Guard against empty output (e.g. agent produced no new output, all was history)
        if not cleaned_result.strip():
            cleaned_result = "✅ *Task completed.* (No output was produced.)"

        # Send response, chunked if necessary to bypass Telegram limits
        chunks = chunk_text(cleaned_result)
        
        # Edit the status message with the first chunk
        await safe_edit(status_message, f"✅ *Task Completed!*\n\n{chunks[0]}", parse_mode="Markdown")
        
        # Send remaining chunks as new messages
        for chunk in chunks[1:]:
            await safe_reply(update, chunk, parse_mode="Markdown")

    except asyncio.CancelledError:
        logger.info("Task was cancelled by the user.")
        if status_message:
            try:
                await safe_edit(status_message, "🛑 *Task Cancelled.* The running agent process was successfully stopped.", parse_mode="Markdown")
            except Exception:
                pass
        else:
            try:
                await safe_reply(update, "🛑 *Task Cancelled.* The running agent process was successfully stopped.", parse_mode="Markdown")
            except Exception:
                pass
        raise
    except Exception as e:
        logger.exception("Error occurred during agent subprocess execution:")
        error_msg = f"❌ *Agent Subprocess Error:*\n```\n{str(e)}\n```"
        if status_message:
            try:
                await safe_edit(status_message, error_msg, parse_mode="Markdown")
            except Exception:
                pass
        else:
            try:
                await safe_reply(update, error_msg, parse_mode="Markdown")
            except Exception:
                pass
    finally:
        active_agent_task = None
        # Dynamically refresh the slash command autocompletes based on current workspace state
        try:
            await update_bot_commands(context.bot)
        except Exception as e:
            logger.error(f"Failed to refresh autocomplete commands: {e}")

async def prompt_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handles parsing prompts, check whitelist, manage task cancellation or active queue."""
    user = update.effective_user
    if not user:
        return

    if not is_authorized(user.id):
        logger.warning(f"Unauthorized access attempt blocked. User ID: {user.id}, Username: @{user.username or 'N/A'}")
        await safe_reply(update, "⛔ *Access Denied.* You are not whitelisted to use this agent bot.")
        return

    # Extract prompt
    if update.message and update.message.text:
        text = update.message.text.strip()
        if text.startswith("/prompt"):
            user_prompt = " ".join(context.args) if context.args else ""
        elif text.startswith("/start"):
            user_prompt = ""
        else:
            user_prompt = text
    else:
        user_prompt = ""

    # Map command shortcuts to their CLI equivalents
    shortcut_map = {
        "/git_status": "/git status",
        "/git_diff": "/git diff",
        "/git_log": "/git log -n 5",
        "/openspec_list": "/openspec list",
        "/openspec_status": "/openspec status",
        "/openspec_init": "/openspec init",
    }
    
    if user_prompt in shortcut_map:
        logger.info(f"Mapping shortcut command {user_prompt} to {shortcut_map[user_prompt]}")
        user_prompt = shortcut_map[user_prompt]

    if not user_prompt:
        await safe_reply(
            update,
            "⚠️ *Warning:* Please provide a valid prompt command.\n"
            "Format: `/prompt <your task description>` or simply type your request directly.",
            parse_mode="Markdown"
        )
        return

    # Check for cancellation request
    clean_text = user_prompt.strip().lower()
    if clean_text in ["/stop", "/cancel", "stop", "cancel"]:
        global active_agent_task
        if active_agent_task is not None and not active_agent_task.done():
            logger.info("Cancellation command received. Cancelling active agent task.")
            active_agent_task.cancel()
            await safe_reply(update, "🛑 *Cancellation request sent.* Stopping active task...", parse_mode="Markdown")
        else:
            await safe_reply(update, "ℹ️ No active task is running.", parse_mode="Markdown")
        return

    # Check if a task is already running
    # Also clear stale done tasks (edge case: task ended without clearing the global)
    if active_agent_task is not None:
        if active_agent_task.done():
            logger.warning("Stale active_agent_task detected (done but not cleared). Resetting.")
            active_agent_task = None
        else:
            await safe_reply(
                update,
                "⚠️ *Bot is busy.* A task is currently running in this workspace.\n"
                "Please wait for it to complete, or cancel it using `/stop` or `stop`.",
                parse_mode="Markdown"
            )
            return

    # Spawn the task in the background
    active_agent_task = asyncio.create_task(run_agent_task_wrapper(update, context, user_prompt))

async def button_click_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Callback query handler for inline Approve/Deny buttons."""
    global active_approval_future
    query = update.callback_query
    await query.answer()
    
    decision = query.data
    logger.info(f"Telegram user button clicked: {decision}")
    
    if active_approval_future and not active_approval_future.done():
        active_approval_future.set_result(decision)
        
        # Edit inline message to show selection status
        status_text = "Approved ✅" if decision == "allow" else "Denied ❌"
        try:
            await query.edit_message_text(
                f"{query.message.text}\n\n*Selection:* {status_text}",
                parse_mode="Markdown"
            )
        except Exception as e:
            logger.error(f"Error editing button callback message: {e}")

async def post_init(application: Application) -> None:
    """Register commands with Telegram to enable UI autocomplete suggestions."""
    await update_bot_commands(application.bot)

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
    
    # Handler for inline keyboards approval query
    app.add_handler(CallbackQueryHandler(button_click_callback))
    
    # Handlers for direct text and subcommands
    app.add_handler(MessageHandler(filters.TEXT, prompt_handler))
    
    app.add_error_handler(error_handler)

    logger.info("Antigravity Telegram Gateway daemon initializing. Using Long Polling...")
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
