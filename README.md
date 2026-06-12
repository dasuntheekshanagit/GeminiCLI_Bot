# Antigravity Telegram Gateway

> Control your local **Google Antigravity (`agy`) AI coding agent** remotely via Telegram — from any device, anywhere.

A daemon-based gateway that connects the **Google Antigravity Agent** to Telegram by invoking your local **`agy` CLI binary** directly as a background subprocess, streaming live results back to your chat.

📄 **[About This Project](ABOUT.md)** · ✨ **[Full Feature List](FEATURES.md)**

---

## 🌟 Highlights

- **No API Keys Required** — Runs `agy` using your local authenticated session. No costly personal API keys needed.
- **Continuous Conversation Context** — Automatically resumes your conversation thread using `agy --continue` with smart history deduplication.
- **Live Progress Streaming** — Agent output is streamed back to your Telegram chat in real-time as it runs.
- **Inline Permission Approvals** — When the agent needs approval (file writes, shell commands), you get **Approve ✅ / Deny ❌** buttons right in Telegram.
- **CLI Shortcuts** — Run Git and OpenSpec commands directly from Telegram (e.g. `/git_status`, `/openspec_list`).
- **Dynamic Command Menu** — The `/` autocomplete menu adapts to your workspace (shows OpenSpec commands only when OpenSpec is initialized).
- **Agent Slash Commands** — OpenSpec workflow commands like `/opsx-explore` and `/opsx-propose` pass through to the agent loop automatically.

---

## ⚙️ Setup and Installation

### 1. Create a Python Virtual Environment

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

### 3. Telegram Bot Setup

1. Message **@BotFather** on Telegram.
2. Send `/newbot` and follow the steps to get your **HTTP API Token**.
3. Message **@userinfobot** to retrieve your numeric **Telegram User ID**.

### 4. Configuration

Edit the `.env.local` file in the root of this repository:

```ini
# Replace with your actual bot token from @BotFather
TELEGRAM_TOKEN=your_telegram_bot_token_here

# Comma-separated list of allowed Telegram user IDs (whitelist)
ALLOWED_USER_IDS=123456789

# Absolute path to the workspace the agent should operate in
WORKSPACE_PATH=/path/to/your/actual/project
```

### 5. Running the Gateway

```bash
python3 gateway.py
```

To run persistently in the background using `tmux`:

```bash
tmux new -s agy-gateway "source .venv/bin/activate && python3 gateway.py"
```

---

## 💬 Usage

| Action | How To |
|---|---|
| Run an agent task | Just type a message (e.g. *"add a login endpoint"*) |
| Run a git command | `/git status`, `/git diff`, `/git log` |
| Run an OpenSpec command | `/openspec list`, `/openspec status` |
| Use shortcuts | `/git_status`, `/git_diff`, `/git_log`, `/openspec_list` |
| Use OpenSpec workflows | `/opsx-explore`, `/opsx-propose`, `/opsx-apply` |
| Cancel running task | `/stop` or type `stop` |
| Get help | `/start` |

---

## 📂 Multi-Workspace Support

Set `WORKSPACE_PATH` in `.env.local` to any directory on your machine:

```ini
WORKSPACE_PATH=/home/dasun/Projects/my-microservice
```

Restart the gateway after changing this. Each workspace maintains its own independent conversation history cache.

---

## 📁 Project Structure

```
gateway.py          # Main bot daemon
requirements.txt    # Python dependencies
.env.local          # Configuration (not committed)
ABOUT.md            # Project overview and architecture
FEATURES.md         # Complete feature reference
openspec/           # OpenSpec specs and archived changes
```

---

## 🤝 Contributing

Contributions, issues, and pull requests are welcome!

---

## 📜 License

MIT License — free to use and modify.

**Developed by:** mrdfox  
**Contact:** [dasun.theekshana.git@gmail.com](mailto:dasun.theekshana.git@gmail.com)
