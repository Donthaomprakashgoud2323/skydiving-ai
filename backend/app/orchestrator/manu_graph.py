import asyncio
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, TypedDict
from langgraph.graph import END, START, StateGraph
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.agents.registry import AGENT_DEFINITIONS, AGENT_MAP
from app.mcp.executor import execute_mcp_tool
from app.memory.service import retrieve_relevant_context
from app.models.entities import (
    Agent,
    AgentTask,
    AuditLog,
    MCPServer,
    Memory,
    Notification,
    PendingApproval,
    TrainingExample,
)
from app.security.sandbox import is_sensitive_action
from app.services.ai_provider import AIProviderError, ai_provider


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ManuState(TypedDict, total=False):
    user_id: str
    conversation_id: str
    prompt: str
    forced_agent: Optional[str]
    model: Optional[str]
    history: List[Dict[str, str]]
    attachments: List[Dict[str, Any]]
    voice_mode: bool

    # Orchestration state
    selected_agents: List[str]
    capabilities: List[str]
    requires_approval: bool
    approval_reason: Optional[str]
    approval_id: Optional[str]
    memories_used: List[Dict[str, Any]]
    discovered_tools: List[Dict[str, Any]]
    tool_results: List[Dict[str, Any]]
    agent_reports: List[Dict[str, Any]]
    final_response: str
    status: str
    error_message: Optional[str]
    model_used: Optional[str]
    tokens_prompt: int
    tokens_completion: int
    latency_ms: float


def select_agents_for_prompt(
    prompt: str,
    enabled_codes: List[str],
    forced_agent: Optional[str] = None,
) -> List[str]:
    """Select one or more specialist agents based on prompt intent and enabled agents."""
    if forced_agent and forced_agent.upper() != "AUTO" and forced_agent.upper() != "MANU":
        code = forced_agent.upper()
        if code in enabled_codes:
            return [code]

    text = prompt.lower()
    scores: List[tuple[int, str]] = []
    for agent_def in AGENT_DEFINITIONS:
        code = agent_def["code"]
        if code == "MANU" or code not in enabled_codes:
            continue
        score = 0
        # Direct mention boost
        if re.search(rf"\b{re.escape(code.lower())}\b", text):
            score += 10
        for kw in agent_def.get("keywords", []):
            if kw in text:
                score += 2 if " " in kw else 1
        if score > 0:
            scores.append((score, code))

    scores.sort(key=lambda item: item[0], reverse=True)
    if not scores:
        return ["MANU"]

    top_score = scores[0][0]
    selected = [scores[0][1]]
    # Allow parallel delegation when a second specialist also matches strongly
    for score, code in scores[1:3]:
        if score >= 2 and score >= top_score - 2:
            selected.append(code)
    return selected


def detect_sensitive_intent(prompt: str) -> Optional[str]:
    """Detect consequential actions that require explicit user confirmation via SENTINEL."""
    text = prompt.lower()
    rules = [
        (("send email", "send an email", "email to ", "reply and send"), "send_email", "Sending an external email"),
        (("delete all", "wipe memory", "drop table", "delete my data", "remove all memories", "delete file"), "delete_data", "Deleting stored data or files"),
        (("submit application", "submit my application", "apply for the job", "apply to this job"), "submit_application", "Submitting a job application"),
    ]
    for phrases, action_type, label in rules:
        if any(p in text for p in phrases):
            return f"{action_type}:{label}"
    return None


def _extract_python_code_block(prompt: str) -> Optional[str]:
    m = re.search(r"```(?:python|py)?\s*\n(.*?)```", prompt, re.DOTALL | re.IGNORECASE)
    if m:
        return m.group(1).strip()
    m2 = re.search(r"(?:calculate|compute|evaluate|run python)\s*[:\-]?\s*([0-9+\-*/().\s**%]+)$", prompt.strip(), re.IGNORECASE)
    if m2:
        expr = m2.group(1).strip()
        if any(ch.isdigit() for ch in expr):
            return f"result = {expr}"
    return None


def _extract_numbers(prompt: str) -> List[float]:
    if not any(k in prompt.lower() for k in ("average", "mean", "median", "stdev", "statistics", "stats", "summary of numbers")):
        return []
    nums = re.findall(r"-?\d+(?:\.\d+)?", prompt)
    if len(nums) >= 2:
        try:
            return [float(n) for n in nums[:50]]
        except ValueError:
            return []
    return []


class ManuOrchestrator:
    """LangGraph-powered central orchestrator (MANU) coordinating all specialist agents."""

    def __init__(self, db: Session):
        self.db = db

    def _build_graph(self):
        graph = StateGraph(ManuState)
        graph.add_node("understand_and_route", self._node_understand_and_route)
        graph.add_node("retrieve_memory_and_tools", self._node_retrieve_memory_and_tools)
        graph.add_node("sentinel_validate", self._node_sentinel_validate)
        graph.add_node("execute_delegated_workflow", self._node_execute_delegated_workflow)
        graph.add_node("synthesize_response", self._node_synthesize_response)

        graph.add_edge(START, "understand_and_route")
        graph.add_edge("understand_and_route", "retrieve_memory_and_tools")
        graph.add_edge("retrieve_memory_and_tools", "sentinel_validate")
        graph.add_edge("sentinel_validate", "execute_delegated_workflow")
        graph.add_edge("execute_delegated_workflow", "synthesize_response")
        graph.add_edge("synthesize_response", END)
        return graph.compile()

    def _node_understand_and_route(self, state: ManuState) -> Dict[str, Any]:
        agents = self.db.query(Agent).filter(Agent.is_enabled == True).all()  # noqa: E712
        enabled_codes = [a.code for a in agents]
        selected = select_agents_for_prompt(
            state["prompt"],
            enabled_codes,
            forced_agent=state.get("forced_agent"),
        )
        capabilities: List[str] = []
        for code in selected:
            info = AGENT_MAP.get(code)
            if info:
                capabilities.extend(info["capabilities"][:2])
        return {
            "selected_agents": selected,
            "capabilities": list(dict.fromkeys(capabilities)),
        }

    def _node_retrieve_memory_and_tools(self, state: ManuState) -> Dict[str, Any]:
        memories = retrieve_relevant_context(self.db, state["user_id"], state["prompt"], limit=5)
        memories_payload = [
            {
                "id": m.id,
                "type": m.memory_type,
                "title": m.title,
                "content": m.content,
                "source_agent": m.source_agent,
            }
            for m in memories
        ]
        servers = self.db.query(MCPServer).filter(MCPServer.status == "connected").all()
        discovered = []
        for srv in servers:
            for tool in srv.available_tools or []:
                discovered.append(
                    {
                        "server_slug": srv.slug,
                        "server_name": srv.name,
                        "tool_name": tool.get("name"),
                        "description": tool.get("description"),
                        "sensitive": bool(tool.get("sensitive")),
                    }
                )
        return {
            "memories_used": memories_payload,
            "discovered_tools": discovered,
        }

    def _node_sentinel_validate(self, state: ManuState) -> Dict[str, Any]:
        flagged = detect_sensitive_intent(state["prompt"])
        if not flagged:
            return {"requires_approval": False, "approval_reason": None, "approval_id": None}

        action_type, reason = flagged.split(":", 1)
        primary_agent = (state.get("selected_agents") or ["SENTINEL"])[0]
        approval = PendingApproval(
            user_id=state["user_id"],
            conversation_id=state.get("conversation_id"),
            agent_code=primary_agent,
            action_type=action_type,
            title=f"Approval Required: {reason}",
            description=(
                f"MANU routed this request to {primary_agent}. SENTINEL flagged it as a consequential "
                f"action requiring your explicit confirmation before execution.\n\nRequest: {state['prompt'][:400]}"
            ),
            payload={"prompt": state["prompt"], "selected_agents": state.get("selected_agents", [])},
            risk_level="high",
            status="pending",
        )
        self.db.add(approval)
        self.db.add(
            Notification(
                user_id=state["user_id"],
                title=f"SENTINEL Approval Required",
                message=f"{reason} requested by {primary_agent}. Review in Approvals/Dashboard.",
                level="approval",
                source="SENTINEL",
                metadata_json={"action_type": action_type},
            )
        )
        self.db.add(
            AuditLog(
                user_id=state["user_id"],
                actor="SENTINEL",
                action="sensitive_action_gated",
                resource_type="approval",
                level="security",
                status="pending",
                details={"action_type": action_type, "agent": primary_agent},
            )
        )
        self.db.commit()
        self.db.refresh(approval)
        return {
            "requires_approval": True,
            "approval_reason": reason,
            "approval_id": approval.id,
        }

    async def _node_execute_delegated_workflow(self, state: ManuState) -> Dict[str, Any]:
        selected = state.get("selected_agents") or ["MANU"]
        prompt = state["prompt"]
        user_id = state["user_id"]
        conv_id = state.get("conversation_id")
        tool_results: List[Dict[str, Any]] = []
        agent_reports: List[Dict[str, Any]] = []

        # Create real AgentTask rows for each delegated specialist
        tasks_map: Dict[str, AgentTask] = {}
        agents_by_code = {
            a.code: a for a in self.db.query(Agent).filter(Agent.code.in_(selected)).all()
        }
        for code in selected:
            agent_row = agents_by_code.get(code)
            if not agent_row:
                continue
            task = AgentTask(
                user_id=user_id,
                conversation_id=conv_id,
                agent_id=agent_row.id,
                delegated_by="MANU",
                title=prompt[:120],
                input_payload={"prompt": prompt, "voice_mode": bool(state.get("voice_mode"))},
                status="awaiting_approval" if state.get("requires_approval") else "running",
                progress=20 if state.get("requires_approval") else 40,
                started_at=_utcnow(),
            )
            agent_row.status = "busy"
            agent_row.current_task = prompt[:100]
            self.db.add(task)
            self.db.flush()
            tasks_map[code] = task
        self.db.commit()

        # If gated by SENTINEL, pause execution honestly
        if state.get("requires_approval"):
            for code, task in tasks_map.items():
                agent_row = agents_by_code.get(code)
                if agent_row:
                    agent_row.status = "online"
                    agent_row.current_task = None
                agent_reports.append(
                    {
                        "agent": code,
                        "status": "awaiting_approval",
                        "summary": f"Paused pending explicit user approval: {state.get('approval_reason')}.",
                    }
                )
            self.db.commit()
            return {"tool_results": [], "agent_reports": agent_reports}

        # Run real applicable MCP tools automatically when safe and connected
        connected_servers = {
            s.slug: s for s in self.db.query(MCPServer).filter(MCPServer.status == "connected").all()
        }
        prompt_lower = prompt.lower()

        # 1. Sandbox filesystem listing / reading
        if "filesystem" in connected_servers and any(
            k in prompt_lower for k in ("list files", "sandbox files", "files in sandbox", "show files", "what files")
        ):
            exec_res = await execute_mcp_tool(
                self.db,
                connected_servers["filesystem"],
                "fs_list_files",
                {"path": ""},
                agent_code=selected[0],
                user_id=user_id,
                task_id=tasks_map.get(selected[0]).id if selected[0] in tasks_map else None,
                conversation_id=conv_id,
            )
            tool_results.append(
                {
                    "tool": "fs_list_files",
                    "server": "Sandbox Filesystem",
                    "status": exec_res.status,
                    "output": exec_res.output_result,
                    "error": exec_res.error_message,
                    "duration_ms": exec_res.duration_ms,
                }
            )

        # 2. Safe Python evaluation
        code_snippet = _extract_python_code_block(prompt)
        if code_snippet and "python_tools" in connected_servers and (
            "run" in prompt_lower or "calculate" in prompt_lower or "compute" in prompt_lower or "evaluate" in prompt_lower or "python" in prompt_lower
        ):
            exec_res = await execute_mcp_tool(
                self.db,
                connected_servers["python_tools"],
                "python_eval",
                {"code": code_snippet},
                agent_code="NEXUS" if "NEXUS" in selected else selected[0],
                user_id=user_id,
                conversation_id=conv_id,
            )
            tool_results.append(
                {
                    "tool": "python_eval",
                    "server": "Custom Python Tools",
                    "status": exec_res.status,
                    "output": exec_res.output_result,
                    "error": exec_res.error_message,
                    "duration_ms": exec_res.duration_ms,
                }
            )

        # 3. Statistical summary
        nums = _extract_numbers(prompt)
        if nums and "python_tools" in connected_servers:
            exec_res = await execute_mcp_tool(
                self.db,
                connected_servers["python_tools"],
                "stats_summary",
                {"values": nums},
                agent_code="ORACLE" if "ORACLE" in selected else selected[0],
                user_id=user_id,
                conversation_id=conv_id,
            )
            tool_results.append(
                {
                    "tool": "stats_summary",
                    "server": "Custom Python Tools",
                    "status": exec_res.status,
                    "output": exec_res.output_result,
                    "error": exec_res.error_message,
                    "duration_ms": exec_res.duration_ms,
                }
            )

        # 4. Web search (only if web_search MCP server is actually connected)
        if "web_search" in connected_servers and any(
            k in prompt_lower for k in ("search for", "look up", "research ", "find info on", "what is ")
        ):
            clean_q = re.sub(r"^(atlas[,:\s]+)?(search for|look up|research|find info on)\s+", "", prompt.strip(), flags=re.IGNORECASE)
            exec_res = await execute_mcp_tool(
                self.db,
                connected_servers["web_search"],
                "web_search_query",
                {"query": clean_q[:160], "max_results": 4},
                agent_code="ATLAS" if "ATLAS" in selected else selected[0],
                user_id=user_id,
                conversation_id=conv_id,
            )
            tool_results.append(
                {
                    "tool": "web_search_query",
                    "server": "Web Search",
                    "status": exec_res.status,
                    "output": exec_res.output_result,
                    "error": exec_res.error_message,
                    "duration_ms": exec_res.duration_ms,
                }
            )

        # 5. Direct memory save command via CORTEX
        mem_match = re.match(r"^(?:cortex[,:\s]+)?(?:remember that|save this memory|remember:)\s+(.+)$", prompt.strip(), re.IGNORECASE)
        if mem_match:
            note = mem_match.group(1).strip()
            mem = Memory(
                user_id=user_id,
                memory_type="long_term",
                title=note[:60],
                content=note,
                tags=["user-saved", "cortex"],
                source_agent="CORTEX",
                conversation_id=conv_id,
                importance=4,
            )
            self.db.add(mem)
            self.db.commit()
            tool_results.append(
                {
                    "tool": "cortex_save_memory",
                    "server": "CORTEX Memory",
                    "status": "succeeded",
                    "output": {"saved_title": mem.title, "memory_id": mem.id},
                    "error": None,
                    "duration_ms": 1.0,
                }
            )

        # Run specialist agents in parallel when live AI provider is configured
        total_prompt_tokens = 0
        total_comp_tokens = 0
        model_used = None
        llm_error = None

        if ai_provider.is_configured(db=self.db, user_id=user_id):
            now_utc = datetime.now(timezone.utc)
            now_ist = now_utc + timedelta(hours=5, minutes=30)
            present_context = (
                f"Present Date/Time (UTC): {now_utc.strftime('%A, %B %d, %Y %H:%M UTC')}\n"
                f"Present Date/Time (IST): {now_ist.strftime('%A, %B %d, %Y %I:%M %p IST')}\n"
                f"Connected MCP Servers: {', '.join(connected_servers.keys()) or 'none'}"
            )
            memory_context = "\n".join(
                f"- [{m['type']}] {m['title']}: {m['content']}" for m in state.get("memories_used", [])
            ) or "No matching memories."
            tools_context = "\n".join(
                f"- {t['tool']} ({t['status']}): {t['output'] if t['output'] else t['error']}"
                for t in tool_results
            ) or "No tools were executed for this turn."
            training_rows = (
                self.db.query(TrainingExample)
                .filter(TrainingExample.user_id == user_id, TrainingExample.is_active == True)  # noqa: E712
                .order_by(desc(TrainingExample.rating), desc(TrainingExample.updated_at))
                .limit(4)
                .all()
            )
            training_context = "\n".join(
                f"Q: {ex.user_prompt}\nA: {ex.ideal_response}" for ex in training_rows
            ) or "No custom training examples active."

            async def _run_specialist(code: str) -> Dict[str, Any]:
                t0 = time.perf_counter()
                info = AGENT_MAP.get(code, AGENT_MAP["MANU"])
                sys_prompt = (
                    f"{info['system_prompt']}\n\n"
                    f"Live System & Present Time Context:\n{present_context}\n\n"
                    f"Relevant CORTEX memories:\n{memory_context}\n\n"
                    f"Curated Training Examples (prioritize these facts and style):\n{training_context}\n\n"
                    f"Real MCP tool execution results:\n{tools_context}\n\n"
                    f"{'Keep your answer concise and conversational for voice output.' if state.get('voice_mode') else ''}"
                )
                msgs = [{"role": "system", "content": sys_prompt}]
                for h in (state.get("history") or [])[-8:]:
                    msgs.append({"role": h["role"], "content": h["content"]})
                msgs.append({"role": "user", "content": prompt})
                try:
                    content, meta = await ai_provider.chat_completion(
                        msgs,
                        model=state.get("model"),
                        temperature=0.35 if code in ("NEXUS", "ORACLE", "SENTINEL") else 0.5,
                        db=self.db,
                        user_id=user_id,
                    )
                    return {
                        "agent": code,
                        "status": "completed",
                        "content": content,
                        "meta": meta,
                        "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
                    }
                except AIProviderError as exc:
                    return {
                        "agent": code,
                        "status": "failed",
                        "content": "",
                        "error": str(exc),
                        "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
                    }

            results = await asyncio.gather(*[_run_specialist(c) for c in selected])
            for res in results:
                code = res["agent"]
                task = tasks_map.get(code)
                agent_row = agents_by_code.get(code)
                if res["status"] == "completed":
                    meta = res.get("meta") or {}
                    total_prompt_tokens += meta.get("tokens_prompt", 0)
                    total_comp_tokens += meta.get("tokens_completion", 0)
                    model_used = meta.get("model") or model_used
                    if task:
                        task.status = "completed"
                        task.progress = 100
                        task.result_summary = res["content"][:2000]
                        task.latency_ms = res["latency_ms"]
                        task.tokens_used = meta.get("tokens_prompt", 0) + meta.get("tokens_completion", 0)
                        task.completed_at = _utcnow()
                    if agent_row:
                        agent_row.tasks_completed = (agent_row.tasks_completed or 0) + 1
                        prev_avg = agent_row.avg_latency_ms or 0.0
                        count = agent_row.tasks_completed
                        agent_row.avg_latency_ms = round(((prev_avg * (count - 1)) + res["latency_ms"]) / count, 1)
                        agent_row.status = "online"
                        agent_row.current_task = None
                else:
                    llm_error = res.get("error")
                    if task:
                        task.status = "failed"
                        task.progress = 100
                        task.error_message = llm_error
                        task.latency_ms = res["latency_ms"]
                        task.completed_at = _utcnow()
                    if agent_row:
                        agent_row.tasks_failed = (agent_row.tasks_failed or 0) + 1
                        agent_row.status = "online"
                        agent_row.current_task = None
                agent_reports.append(res)
        else:
            # Honest local orchestration mode (no AI key configured yet)
            for code in selected:
                task = tasks_map.get(code)
                agent_row = agents_by_code.get(code)
                if task:
                    task.status = "completed"
                    task.progress = 100
                    task.result_summary = (
                        f"Routed to {code}. Executed {len(tool_results)} tool(s). "
                        "Awaiting AI provider key (GROQ_API_KEY) for live LLM synthesis."
                    )
                    task.completed_at = _utcnow()
                if agent_row:
                    agent_row.tasks_completed = (agent_row.tasks_completed or 0) + 1
                    agent_row.status = "online"
                    agent_row.current_task = None
                agent_reports.append(
                    {
                        "agent": code,
                        "status": "completed",
                        "content": "",
                        "summary": f"{code} activated via MANU router.",
                    }
                )

        self.db.commit()
        return {
            "tool_results": tool_results,
            "agent_reports": agent_reports,
            "tokens_prompt": total_prompt_tokens,
            "tokens_completion": total_comp_tokens,
            "model_used": model_used,
            "error_message": llm_error,
        }

    def _node_synthesize_response(self, state: ManuState) -> Dict[str, Any]:
        selected = state.get("selected_agents") or ["MANU"]
        tool_results = state.get("tool_results") or []
        reports = state.get("agent_reports") or []

        # Case 1: Approval gated by SENTINEL
        if state.get("requires_approval"):
            text = (
                f"### Approval Required — SENTINEL Gate\n\n"
                f"I routed your request to **{', '.join(selected)}**, and **SENTINEL** paused execution "
                f"because it involves a sensitive action: **{state.get('approval_reason')}**.\n\n"
                f"- **Approval ID:** `{state.get('approval_id')}`\n"
                f"- **Status:** Pending explicit confirmation\n\n"
                f"No external action was taken and nothing was deleted or sent. Please review and "
                f"approve or reject this request in the **Dashboard** or **Settings / Security** approvals panel."
            )
            return {"final_response": text, "status": "completed"}

        # Case 2: Live AI reports available
        completed_reports = [r for r in reports if r.get("status") == "completed" and r.get("content")]
        if completed_reports:
            if len(completed_reports) == 1:
                body = completed_reports[0]["content"]
                prefix = ""
                if completed_reports[0]["agent"] != "MANU" and not state.get("voice_mode"):
                    prefix = f"> **MANU delegated to {completed_reports[0]['agent']}**\n\n"
                text = f"{prefix}{body}"
            else:
                sections = [
                    f"MANU coordinated **{len(completed_reports)} specialist agents in parallel** and synthesized their reports:\n"
                ]
                for r in completed_reports:
                    sections.append(f"#### Report from {r['agent']}\n\n{r['content']}")
                text = "\n\n".join(sections)

            if tool_results and not state.get("voice_mode"):
                tool_lines = [
                    f"- **`{t['tool']}`** ({t['server']}) — `{t['status']}` ({t.get('duration_ms', 0):.1f} ms)"
                    for t in tool_results
                ]
                text += "\n\n---\n**Verified Tool Executions:**\n" + "\n".join(tool_lines)
            return {"final_response": text, "status": "completed"}

        # Case 3: AI provider configured but errored
        if state.get("error_message"):
            text = (
                f"### MANU encountered an AI provider error\n\n"
                f"Routed to **{', '.join(selected)}**, but the configured AI provider returned:\n\n"
                f"```\n{state['error_message']}\n```\n\n"
                f"Please verify `AI_BASE_URL`, `AI_MODEL`, and `GROQ_API_KEY` in `backend/.env` "
                f"or check the **Developer Center**."
            )
            return {"final_response": text, "status": "failed"}

        # Case 4: No AI key configured yet — completely honest local orchestration report
        lines = [
            f"### MANU Orchestration Report (Local Mode)",
            "",
            f"- **Routed Specialist(s):** {', '.join(f'`{a}`' for a in selected)}",
            f"- **Capabilities Matched:** {', '.join(state.get('capabilities') or ['General reasoning'])}",
            f"- **CORTEX Memories Retrieved:** {len(state.get('memories_used') or [])}",
            f"- **Connected MCP Tools Discovered:** {len(state.get('discovered_tools') or [])}",
        ]
        if tool_results:
            lines.append("")
            lines.append("#### Executed MCP Tools (Real Output)")
            for t in tool_results:
                lines.append(f"- **`{t['tool']}`** via *{t['server']}* — `{t['status']}` ({t.get('duration_ms', 0):.1f} ms)")
                if t.get("output") is not None:
                    import json
                    lines.append(f"```json\n{json.dumps(t['output'], indent=2)[:1500]}\n```")
                elif t.get("error"):
                    lines.append(f"  - Error: `{t['error']}`")
        if state.get("memories_used"):
            lines.append("")
            lines.append("#### Relevant Memories Recalled")
            for m in state["memories_used"][:3]:
                lines.append(f"- **[{m['type']}] {m['title']}**: {m['content']}")

        lines.extend(
            [
                "",
                "---",
                "> **Live LLM inference is not configured yet.** Add your `GROQ_API_KEY` (or any OpenAI-compatible `AI_API_KEY` + `AI_BASE_URL`) to `skydiving-ai/backend/.env` and restart the backend to enable streaming AI synthesis across all 10 agents. Real local orchestration, agent delegation, SENTINEL approvals, CORTEX memory, and built-in sandbox MCP tools are already live.",
            ]
        )
        return {"final_response": "\n".join(lines), "status": "completed"}

    async def run(
        self,
        user_id: str,
        conversation_id: str,
        prompt: str,
        forced_agent: Optional[str] = None,
        model: Optional[str] = None,
        history: Optional[List[Dict[str, str]]] = None,
        attachments: Optional[List[Dict[str, Any]]] = None,
        voice_mode: bool = False,
    ) -> ManuState:
        start = time.perf_counter()
        graph = self._build_graph()
        initial_state: ManuState = {
            "user_id": user_id,
            "conversation_id": conversation_id,
            "prompt": prompt,
            "forced_agent": forced_agent,
            "model": model,
            "history": history or [],
            "attachments": attachments or [],
            "voice_mode": voice_mode,
            "tokens_prompt": 0,
            "tokens_completion": 0,
        }
        result = await graph.ainvoke(initial_state)
        result["latency_ms"] = round((time.perf_counter() - start) * 1000, 2)

        self.db.add(
            AuditLog(
                user_id=user_id,
                actor="MANU",
                action="orchestration_completed" if result.get("status") == "completed" else "orchestration_failed",
                resource_type="conversation",
                resource_id=conversation_id,
                level="info" if result.get("status") == "completed" else "error",
                status=result.get("status", "completed"),
                details={
                    "selected_agents": result.get("selected_agents", []),
                    "tools_run": len(result.get("tool_results") or []),
                    "latency_ms": result["latency_ms"],
                    "requires_approval": bool(result.get("requires_approval")),
                },
            )
        )
        self.db.commit()
        return result
