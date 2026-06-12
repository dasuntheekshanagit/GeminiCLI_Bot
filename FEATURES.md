# Features

A complete list of features implemented in the **Antigravity Telegram Gateway**.

---

## 🤖 Agent Execution

- **Direct Chat Prompts** — Type any message to the bot and it is forwarded directly to the local `agy` CLI agent. No `/prompt` prefix needed.
- **Session Continuity** — The bot uses `agy --continue` to resume the existing conversation thread, maintaining context across messages.
- **Live Progress Streaming** — While the agent runs, its stdout is streamed back to the Telegram status message in real-time (throttled to every 2 seconds to avoid API flood limits).
- **Inline Permission Approvals** — When the agent requires tool permission (e.g. file writes, shell commands), the bot pauses and sends an **Approve ✅ / Deny ❌** inline keyboard message. Execution resumes only after the user taps a button.
- **History Prefix Filtering** — On session resume, the gateway correctly skips the replayed history output from `agy --continue`, only sending genuinely new output to Telegram.

---

## 🛠 CLI Subcommand Routing

- **Git Commands** — Send `/git <args>` to run any `git` command in the configured workspace (e.g. `/git status`, `/git log -n 10`).
- **OpenSpec Commands** — Send `/openspec <args>` to run any `openspec` CLI command directly (e.g. `/openspec list`, `/openspec status`).
- **Agy Commands** — Send `/agy <args>` to invoke the `agy` CLI directly as a routed subcommand.
- **Whitelisted Routing Only** — Only commands starting with `/git`, `/openspec`, or `/agy` are intercepted as subcommands. All other slash-prefixed messages (e.g. `/opsx-explore`) are passed through to the agent loop as regular prompts.

---

## ⌨️ Slash Command Shortcuts & Autocomplete

- **Autocomplete Menu** — The Telegram `/` command menu is dynamically registered with ergonomic shortcuts for frequently used commands.
- **Workspace-Aware Menu** — The autocomplete set changes based on workspace state:
  - If OpenSpec **is** initialized: shows `git_status`, `git_diff`, `git_log`, `openspec_list`, `openspec_status`.
  - If OpenSpec **is not** initialized: shows `git_status`, `git_diff`, `git_log`, `openspec_init`.
- **Shortcut Mapping** — Convenience commands are automatically expanded:
  - `/git_status` → `/git status`
  - `/git_diff` → `/git diff`
  - `/git_log` → `/git log -n 5`
  - `/openspec_list` → `/openspec list`
  - `/openspec_status` → `/openspec status`
- **Dynamic Refresh** — The autocomplete menu is refreshed automatically after every command execution to reflect workspace state changes.

---

## 🔒 Security & Authorization

- **User ID Whitelist** — Only Telegram users whose numeric IDs are listed in `ALLOWED_USER_IDS` can interact with the bot. All others receive an access-denied response.
- **Multi-User Safety** — Unauthorized users receive a rejection message; their prompts are never forwarded to the agent.

---

## 🔄 Task Management

- **Single-Task Queue** — Only one agent task or subcommand can run at a time. If a task is already running, new requests are politely rejected with a "bot is busy" message.
- **Task Cancellation** — Send `/stop` or `stop` at any time to immediately cancel the currently running agent task and terminate the child subprocess.

---

## 🔧 Reliability & Resilience

- **Drop Pending Updates on Startup** — Stale messages that accumulated while the bot was offline are dropped on startup to avoid executing outdated commands.
- **ANSI Escape Code Stripping** — All terminal color/formatting codes are stripped from subprocess output before sending to Telegram.
- **Long Output Chunking** — Responses exceeding Telegram's 4096-character limit are automatically split into sequential messages.
- **PTY-based Execution** — The `agy` subprocess runs inside a pseudo-terminal (PTY), enabling interactive I/O (required for permission prompts).
- **Auto-retry on Network Errors** — Telegram API calls automatically retry up to 3 times on timeout or network failures.
- **Workspace Path Isolation** — All agent and subcommand execution is scoped to the configured `WORKSPACE_PATH` directory.

---

## 🗂 Multi-Workspace Support

- **Configurable Workspace** — Set `WORKSPACE_PATH` in `.env.local` to point the agent at any project directory on your machine.
- **Per-Workspace History Cache** — Conversation history cache files are keyed by a hash of the workspace path, so different workspace paths maintain independent histories.
