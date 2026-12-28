# SKYDIVING AI — System Architecture

## 1. Central Orchestrator: MANU
**MANU (Master Autonomous Neural Unit)** is the sole user-facing controller of SKYDIVING AI. Specialist agents never speak directly to the user; every agent reports back to MANU, which verifies outputs, recovers from recoverable errors, and synthesizes a unified response.

```
User (Text / Voice)
       │
       ▼
  ┌─────────┐   WS / SSE / REST
  │  MANU   │◄───────────────────────┐
  └────┬────┘                        │
       │  LangGraph StateGraph       │
       ▼                             │
  1. Understand & Route              │
  2. CORTEX Memory + MCP Discovery   │
  3. SENTINEL Policy & Approval Gate │
  4. Parallel Specialist Execution   │
  5. Verify Results & Synthesize     │
       │                             │
  ┌────┴────────────────────────┐    │
  │ ATLAS  NEXUS  ORACLE  ECHO  │────┘
  │ HUNTER CORTEX PULSE SENTINEL│
  │ NOVA                        │
  └─────────────────────────────┘
```

## 2. Specialist Agents (10 Total)

| Code | Domain | Key Capabilities |
|---|---|---|
| `MANU` | Central Orchestrator | Command understanding, routing, parallel workflows, verification |
| `ATLAS` | Web Research | DuckDuckGo search, topic synthesis, source briefings |
| `NEXUS` | Software Engineering | Code generation, debugging, AST-sandboxed Python, GitHub inspection |
| `ORACLE` | Data Analytics | SQL queries, Excel formulas, Power BI DAX, stats computation |
| `ECHO` | Email Communications | Thread triage, drafting, approval-gated sending |
| `HUNTER` | Career & Job Search | Vacancy analysis, resume tailoring, interview prep |
| `CORTEX` | Memory System | Short-term, long-term, preference & conversation recall |
| `PULSE` | Scheduling & Automation | Reminders, cron workflows via APScheduler, notifications |
| `SENTINEL` | Security & Governance | Permission policy, approval gates, sandboxing, audit logs |
| `NOVA` | Voice & Speech | Dual STT (Web Speech + Groq Whisper HD), TTS playback & word highlight |

## 3. Database Schema (13 Tables)

- `users`, `conversations`, `messages`
- `agents`, `agent_tasks`
- `mcp_servers`, `tool_executions`
- `memories`, `automations`, `notifications`
- `pending_approvals`, `audit_logs`, `app_settings`

## 4. Security Architecture

- **Auth:** `bcrypt` password hashing (cost 12) + `HS256` JWT sessions + RBAC (`owner`, `admin`, `member`).
- **Approvals:** Consequential actions (`send_email`, `delete_data`, `submit_application`, sensitive MCP tools like `fs_delete_file`) pause into `pending_approvals` until explicitly approved or rejected.
- **Sandboxing:** Filesystem MCP tools are locked inside `SANDBOX_DIR` (path traversal blocked). Python tool uses AST validation (blocks `import`, `open`, `exec`, `eval`, private `_` attrs). No unrestricted shell execution exists anywhere.
- **Secret Handling:** All API keys live strictly in `backend/.env` and are never exposed in frontend code or project ZIP exports.
- **Voice Privacy:** Mic permission is requested only on user click; tracks stop automatically on tab hide; Whisper audio is transcribed strictly in memory and never stored on disk.
