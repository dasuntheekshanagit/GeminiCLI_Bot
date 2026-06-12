# About This Project

## What Is Antigravity Telegram Gateway?

**Antigravity Telegram Gateway** is an open-source bridge that lets you remotely control your local **[Google Antigravity (`agy`) AI coding agent](https://developers.google.com/code/antigravity)** through a **Telegram bot** — from anywhere, on any device.

Instead of sitting at your computer terminal, you can send natural language prompts to your Telegram bot, and the bot will forward them to the `agy` agent running on your local machine. The agent then executes the task (writing code, running commands, browsing files) and streams the results back to your Telegram chat in real time.

---

## How It Works

```
You (Telegram) ──► Bot Gateway ──► agy CLI ──► Your Local Workspace
                      │                              │
                      └──────────────────────────────┘
                        (results streamed back live)
```

1. You send a message to your Telegram bot (e.g. *"fix the bug in auth.py"*).
2. The **gateway daemon** receives the message and invokes `agy --continue --prompt "fix the bug in auth.py"` inside your configured workspace directory.
3. The agent's live output is streamed back to your Telegram chat as a progress log.
4. When the agent needs a permission approval (e.g. to write a file), you get **Approve / Deny** buttons inline in the chat.
5. When the task completes, the final response is sent back to you.

You can also run Git and OpenSpec CLI commands directly from Telegram using slash command shortcuts like `/git_status` or `/openspec_list`.

---

## Who Is It For?

- **Developers** who want to use an AI coding agent remotely without SSH.
- **Teams** who want to delegate repetitive tasks to an agent and monitor progress on the go.
- **Power users** of the Google Antigravity (`agy`) agent who want mobile/remote access.

---

## Why We Built This

The `agy` CLI is a powerful local AI coding agent, but it requires a terminal session on the machine where the code lives. This project removes that constraint — giving you a Telegram-native interface to the same agent, with full conversation continuity, live streaming, and interactive approvals.

---

## Tech Stack

| Component | Technology |
|---|---|
| Bot Framework | [python-telegram-bot](https://python-telegram-bot.org/) v21+ |
| Agent | Google Antigravity `agy` CLI |
| I/O | Unix PTY (`pty` module) for interactive subprocess communication |
| Async Runtime | Python `asyncio` |
| Config | `.env.local` via `python-dotenv` |

---

## Open Source

This project is **open source** and free to use under the MIT License.

**Developed by:** mrdfox  
**Contact:** [dasun.theekshana.git@gmail.com](mailto:dasun.theekshana.git@gmail.com)

Contributions, issues, and pull requests are welcome!
