# Antigravity Telegram Gateway

A daemon-based gateway that connects the **Google Antigravity Agent** to Telegram by invoking your local **`agy` CLI binary** directly as a background subprocess.

### 🌟 Key Benefits:
- **No API Keys Required:** It runs `agy` using your local Google/Antigravity account login session. No costly personal API keys are needed!
- **Continuous Conversation Context:** Automatically tracks your conversation thread using `agy --continue`.
- **Auto-Approve Permissions:** Command execution and file edits are automatically approved using `agy --dangerously-skip-permissions`, avoiding terminal prompts.
- **Direct Chat Input:** Send prompts to the agent simply by texting the bot like a colleague (no `/prompt` prefix needed).

---

## ⚙️ Setup and Installation

### 1. Create a Python Virtual Environment
It is recommended to run the gateway inside a dedicated Python virtual environment to avoid package conflicts:

```bash
# Create virtual environment
python3 -m venv .venv

# Activate virtual environment
source .venv/bin/activate
```

### 2. Install Dependencies
Install the required dependencies inside the active virtual environment:

```bash
pip install -r requirements.txt
```

### 3. Telegram Bot Setup
1. Message **@BotFather** on Telegram.
2. Send `/newbot` and follow the steps to create a bot and get your **HTTP API Token**.
3. Message **@userinfobot** to retrieve your unique numeric **Telegram User ID**.

### 4. Configuration
Edit the `.env.local` file in the root of this repository:

```ini
# Replace with your actual bot token from @BotFather
TELEGRAM_TOKEN=your_telegram_bot_token_here

# Comma-separated list of allowed Telegram user IDs
ALLOWED_USER_IDS=123456789

# Path to the workspace codebase you want the agent to operate in
WORKSPACE_PATH=/path/to/your/actual/project
```

### 5. Running the Gateway
Start the daemon service:

```bash
python3 gateway.py
```

To run the gateway persistently in the background, you can launch it inside a terminal multiplexer like `tmux` or `screen`:
```bash
tmux new -s agy-gateway "source .venv/bin/activate && python3 gateway.py"
```

---

## 📂 Multi-Workspace/Different Project Directory Support

If you want the agent to operate on a project directory located outside this repository (e.g. a microservice project in `/home/dasun/Projects/my-microservice`):

1. Set `WORKSPACE_PATH=/home/dasun/Projects/my-microservice` in your `.env.local`.
2. Restart the gateway daemon.
3. The underlying agent loop will execute relative to that directory.
