import statistics
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
import httpx
from sqlalchemy.orm import Session

from app.config.settings import get_settings
from app.models.entities import AuditLog, MCPServer, PendingApproval, ToolExecution
from app.security.sandbox import execute_sandboxed_python, is_sensitive_action, resolve_sandbox_path

settings = get_settings()


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


async def probe_mcp_server(server: MCPServer) -> Tuple[str, str, List[Dict[str, Any]]]:
    """Really verify connectivity to an MCP server. Never fake connected status."""
    slug = server.slug

    # 1. Local built-in sandbox filesystem
    if slug == "filesystem":
        try:
            root = settings.sandbox_path
            exists = root.exists() and root.is_dir()
            if exists:
                count = sum(1 for _ in root.iterdir())
                return "connected", f"Sandbox mounted ({count} entries) at {root}", server.available_tools or []
            return "error", "Sandbox directory could not be initialized.", server.available_tools or []
        except Exception as exc:
            return "error", f"Filesystem check failed: {exc}", server.available_tools or []

    # 2. Local AST Python sandbox
    if slug == "python_tools":
        try:
            res = execute_sandboxed_python("result = 2 + 2")
            if res.get("result") == "4":
                return "connected", "AST Python sandbox verified (smoke check 2+2=4).", server.available_tools or []
            return "error", "Sandbox smoke check returned unexpected result.", server.available_tools or []
        except Exception as exc:
            return "error", f"Python sandbox check failed: {exc}", server.available_tools or []

    # 3. Web search (DuckDuckGo instant answer API reachability)
    if slug == "web_search":
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                r = await client.get(
                    "https://api.duckduckgo.com/",
                    params={"q": "python", "format": "json", "no_html": "1"},
                )
            if r.status_code == 200:
                return "connected", "DuckDuckGo Instant Answer API reachable (HTTP 200).", server.available_tools or []
            return "error", f"Web search endpoint returned HTTP {r.status_code}.", server.available_tools or []
        except Exception as exc:
            return "error", f"Outbound web search unreachable: {exc}", server.available_tools or []

    # 4. GitHub API
    if slug == "github":
        token = settings.GITHUB_TOKEN.strip()
        if not token:
            return (
                "unconfigured",
                "GITHUB_TOKEN is not set in backend/.env. Add a personal access token and restart.",
                server.available_tools or [],
            )
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                r = await client.get(
                    "https://api.github.com/user",
                    headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
                )
            if r.status_code == 200:
                login = r.json().get("login", "authenticated")
                return "connected", f"Verified GitHub connection as @{login}.", server.available_tools or []
            return "error", f"GitHub API returned HTTP {r.status_code}: check GITHUB_TOKEN.", server.available_tools or []
        except Exception as exc:
            return "error", f"GitHub API request failed: {exc}", server.available_tools or []

    # 5. Gmail
    if slug == "gmail":
        if not (settings.GMAIL_CLIENT_ID and settings.GMAIL_CLIENT_SECRET and settings.GMAIL_REFRESH_TOKEN):
            return (
                "unconfigured",
                "Missing Gmail OAuth env vars (GMAIL_CLIENT_ID, GMAIL_CLIENT_SECRET, GMAIL_REFRESH_TOKEN).",
                server.available_tools or [],
            )
        return (
            "disconnected",
            "Gmail credentials present; run OAuth token refresh to validate inbox access.",
            server.available_tools or [],
        )

    # 6. Google Calendar
    if slug == "google_calendar":
        if not settings.GOOGLE_CALENDAR_CREDENTIALS_PATH:
            return (
                "unconfigured",
                "Missing GOOGLE_CALENDAR_CREDENTIALS_PATH in backend/.env.",
                server.available_tools or [],
            )
        return "disconnected", "Credentials path configured; Calendar API verification pending.", server.available_tools or []

    # 7. PostgreSQL
    if slug == "postgresql":
        if not settings.POSTGRES_MCP_URL:
            return (
                "unconfigured",
                "Missing POSTGRES_MCP_URL in backend/.env.",
                server.available_tools or [],
            )
        return "disconnected", "POSTGRES_MCP_URL configured; driver connectivity check required.", server.available_tools or []

    # 8. Custom / external HTTP/SSE MCP server
    url = (server.endpoint_url or "").strip()
    if not url:
        return "unconfigured", "No endpoint URL configured for this MCP server.", server.available_tools or []

    if not (url.startswith("http://") or url.startswith("https://")):
        return "error", f"Unsupported endpoint scheme for probe: {url}", server.available_tools or []

    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            r = await client.get(url)
        if r.status_code < 400:
            tools = server.available_tools or []
            try:
                body = r.json()
                if isinstance(body, dict) and isinstance(body.get("tools"), list):
                    tools = body["tools"]
            except Exception:
                pass
            return "connected", f"Endpoint reachable (HTTP {r.status_code}).", tools
        return "error", f"Endpoint returned HTTP {r.status_code}.", server.available_tools or []
    except Exception as exc:
        return "error", f"Failed to reach {url}: {exc}", server.available_tools or []


def validate_tool_args(tool_def: Dict[str, Any], args: Dict[str, Any]) -> None:
    schema = tool_def.get("input_schema") or {}
    required = schema.get("required") or []
    missing = [k for k in required if k not in args or args[k] is None or args[k] == ""]
    if missing:
        raise ValueError(f"Missing required argument(s): {', '.join(missing)}")


async def execute_mcp_tool(
    db: Session,
    server: MCPServer,
    tool_name: str,
    args: Dict[str, Any],
    agent_code: str = "MANU",
    user_id: Optional[str] = None,
    task_id: Optional[str] = None,
    conversation_id: Optional[str] = None,
    bypass_approval: bool = False,
) -> ToolExecution:
    """Validate, permission-check, execute, and log an MCP tool invocation."""
    start = time.perf_counter()
    tools = server.available_tools or []
    tool_def = next((t for t in tools if t.get("name") == tool_name), None)

    execution = ToolExecution(
        server_id=server.id,
        task_id=task_id,
        agent_code=agent_code,
        user_id=user_id,
        tool_name=tool_name,
        input_args=args,
        status="pending",
    )
    db.add(execution)
    db.flush()

    if not tool_def:
        execution.status = "failed"
        execution.error_message = f"Tool '{tool_name}' not found on MCP server '{server.name}'."
        execution.duration_ms = (time.perf_counter() - start) * 1000
        db.commit()
        return execution

    if server.permission_level == "deny":
        execution.status = "denied"
        execution.error_message = f"Execution denied by permission policy for '{server.name}'."
        execution.duration_ms = (time.perf_counter() - start) * 1000
        db.add(
            AuditLog(
                user_id=user_id,
                actor="SENTINEL",
                action="tool_execution_denied",
                resource_type="mcp_tool",
                resource_id=execution.id,
                level="security",
                status="denied",
                details={"server": server.slug, "tool": tool_name},
            )
        )
        db.commit()
        return execution

    try:
        validate_tool_args(tool_def, args)
    except ValueError as exc:
        execution.status = "failed"
        execution.error_message = str(exc)
        execution.duration_ms = (time.perf_counter() - start) * 1000
        db.commit()
        return execution

    needs_approval = bool(tool_def.get("sensitive")) or is_sensitive_action(tool_name)
    if needs_approval and not bypass_approval:
        execution.status = "awaiting_approval"
        execution.requires_approval = True
        execution.duration_ms = (time.perf_counter() - start) * 1000
        approval = PendingApproval(
            user_id=user_id,
            conversation_id=conversation_id,
            agent_code=agent_code,
            action_type="tool_call",
            title=f"Approve tool: {tool_name}",
            description=f"Agent {agent_code} requested sensitive tool '{tool_name}' on '{server.name}'.",
            payload={
                "server_id": server.id,
                "server_slug": server.slug,
                "tool_name": tool_name,
                "args": args,
                "execution_id": execution.id,
            },
            risk_level="high",
            status="pending",
        )
        db.add(approval)
        db.add(
            AuditLog(
                user_id=user_id,
                actor="SENTINEL",
                action="approval_requested",
                resource_type="mcp_tool",
                resource_id=execution.id,
                level="security",
                status="pending",
                details={"server": server.slug, "tool": tool_name, "agent": agent_code},
            )
        )
        db.commit()
        return execution

    try:
        result = await _run_tool_impl(server, tool_name, args)
        execution.output_result = result
        execution.status = "succeeded"
    except Exception as exc:
        execution.status = "failed"
        execution.error_message = str(exc)
        db.add(
            AuditLog(
                user_id=user_id,
                actor=agent_code,
                action="tool_execution_failed",
                resource_type="mcp_tool",
                resource_id=execution.id,
                level="error",
                status="failed",
                details={"server": server.slug, "tool": tool_name, "error": str(exc)},
            )
        )
    else:
        db.add(
            AuditLog(
                user_id=user_id,
                actor=agent_code,
                action="tool_execution_succeeded",
                resource_type="mcp_tool",
                resource_id=execution.id,
                level="info",
                status="success",
                details={"server": server.slug, "tool": tool_name},
            )
        )

    execution.duration_ms = round((time.perf_counter() - start) * 1000, 2)
    db.commit()
    db.refresh(execution)
    return execution


async def _run_tool_impl(server: MCPServer, tool_name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    # --- Sandbox Filesystem ---
    if tool_name == "fs_list_files":
        target = resolve_sandbox_path(args.get("path", ""))
        if not target.exists():
            raise FileNotFoundError(f"Sandbox path not found: {args.get('path', '')}")
        entries = []
        for item in sorted(target.iterdir()):
            entries.append(
                {
                    "name": item.name,
                    "type": "directory" if item.is_dir() else "file",
                    "size_bytes": item.stat().st_size if item.is_file() else None,
                }
            )
        return {"path": str(target.relative_to(settings.sandbox_path)) or ".", "entries": entries}

    if tool_name == "fs_read_file":
        target = resolve_sandbox_path(args["path"])
        if not target.exists() or not target.is_file():
            raise FileNotFoundError(f"File not found in sandbox: {args['path']}")
        return {"path": args["path"], "content": target.read_text(encoding="utf-8", errors="replace")[:20000]}

    if tool_name == "fs_write_file":
        target = resolve_sandbox_path(args["path"])
        target.parent.mkdir(parents=True, exist_ok=True)
        content = str(args["content"])
        if len(content.encode("utf-8")) > 2 * 1024 * 1024:
            raise ValueError("File exceeds 2 MB sandbox write limit.")
        target.write_text(content, encoding="utf-8")
        return {"path": args["path"], "bytes_written": len(content.encode("utf-8"))}

    if tool_name == "fs_delete_file":
        target = resolve_sandbox_path(args["path"])
        if target == settings.sandbox_path:
            raise ValueError("Cannot delete sandbox root directory.")
        if not target.exists():
            raise FileNotFoundError(f"File not found in sandbox: {args['path']}")
        target.unlink()
        return {"deleted": args["path"]}

    # --- Custom Python Sandbox ---
    if tool_name == "python_eval":
        return execute_sandboxed_python(str(args["code"]))

    if tool_name == "stats_summary":
        vals = [float(x) for x in args["values"]]
        if not vals:
            raise ValueError("values list cannot be empty.")
        return {
            "count": len(vals),
            "sum": round(sum(vals), 4),
            "mean": round(statistics.mean(vals), 4),
            "median": round(statistics.median(vals), 4),
            "min": min(vals),
            "max": max(vals),
            "stdev": round(statistics.stdev(vals), 4) if len(vals) > 1 else 0.0,
        }

    # --- Live Web Search ---
    if tool_name == "web_search_query":
        query = str(args["query"]).strip()
        max_results = min(max(int(args.get("max_results", 5)), 1), 10)
        async with httpx.AsyncClient(timeout=10.0) as client:
            r = await client.get(
                "https://api.duckduckgo.com/",
                params={"q": query, "format": "json", "no_html": "1", "skip_disambig": "1"},
            )
            r.raise_for_status()
            data = r.json()
        results = []
        if data.get("AbstractText"):
            results.append(
                {
                    "title": data.get("Heading") or query,
                    "snippet": data["AbstractText"],
                    "url": data.get("AbstractURL") or "",
                }
            )
        for topic in data.get("RelatedTopics", []):
            if len(results) >= max_results:
                break
            if isinstance(topic, dict) and topic.get("Text"):
                results.append(
                    {
                        "title": topic["Text"][:80],
                        "snippet": topic["Text"],
                        "url": topic.get("FirstURL") or "",
                    }
                )
        return {"query": query, "source": "DuckDuckGo Instant Answer API", "results": results}

    # --- GitHub (only if token configured) ---
    if tool_name == "github_list_repos":
        token = settings.GITHUB_TOKEN.strip()
        if not token:
            raise RuntimeError("GITHUB_TOKEN is not configured in backend/.env.")
        per_page = min(max(int(args.get("per_page", 10)), 1), 30)
        async with httpx.AsyncClient(timeout=10.0) as client:
            r = await client.get(
                f"https://api.github.com/user/repos?per_page={per_page}&sort=updated",
                headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
            )
            r.raise_for_status()
            repos = r.json()
        return {
            "repositories": [
                {
                    "full_name": repo["full_name"],
                    "private": repo["private"],
                    "language": repo.get("language"),
                    "stars": repo.get("stargazers_count", 0),
                    "url": repo["html_url"],
                }
                for repo in repos
            ]
        }

    if tool_name == "github_repo_info":
        repo = str(args["repository"]).strip()
        headers = {"Accept": "application/vnd.github+json"}
        if settings.GITHUB_TOKEN.strip():
            headers["Authorization"] = f"Bearer {settings.GITHUB_TOKEN.strip()}"
        async with httpx.AsyncClient(timeout=10.0) as client:
            r = await client.get(f"https://api.github.com/repos/{repo}", headers=headers)
            r.raise_for_status()
            data = r.json()
        return {
            "full_name": data.get("full_name"),
            "description": data.get("description"),
            "stars": data.get("stargazers_count"),
            "forks": data.get("forks_count"),
            "language": data.get("language"),
            "url": data.get("html_url"),
        }

    # --- Browser fetch title (safe read-only HTTP) ---
    if tool_name == "browser_fetch_title":
        url = str(args["url"]).strip()
        if not (url.startswith("http://") or url.startswith("https://")):
            raise ValueError("Only http:// and https:// URLs are permitted.")
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as client:
            r = await client.get(url)
            r.raise_for_status()
            text = r.text[:20000]
        import re
        match = re.search(r"<title[^>]*>(.*?)</title>", text, re.IGNORECASE | re.DOTALL)
        title = match.group(1).strip() if match else "Untitled"
        return {"url": str(r.url), "status_code": r.status_code, "title": title}

    raise RuntimeError(
        f"Integration '{server.name}' tool '{tool_name}' requires live credentials or an external MCP endpoint."
    )
