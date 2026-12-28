from typing import Any, Dict, List
from app.config.settings import Settings

# Built-in MCP server definitions + external integrations.
# Connection status is strictly verified against actual credentials/reachability —
# never faked as connected.
def get_default_mcp_servers(settings: Settings) -> List[Dict[str, Any]]:
    has_github = bool(settings.GITHUB_TOKEN.strip())
    has_gmail = bool(
        settings.GMAIL_CLIENT_ID.strip()
        and settings.GMAIL_CLIENT_SECRET.strip()
        and settings.GMAIL_REFRESH_TOKEN.strip()
    )
    has_gcal = bool(settings.GOOGLE_CALENDAR_CREDENTIALS_PATH.strip())
    has_pg = bool(settings.POSTGRES_MCP_URL.strip())

    return [
        {
            "name": "Sandbox Filesystem",
            "slug": "filesystem",
            "category": "local",
            "description": (
                "Restricted read/write access confined strictly to the SKYDIVING AI sandbox directory "
                "(no path traversal, no host filesystem exposure)."
            ),
            "transport": "builtin",
            "endpoint_url": "local://sandbox",
            "is_builtin": True,
            "requires_credentials": False,
            "required_env_vars": [],
            "status": "connected",
            "health_message": f"Mounted strictly at {settings.sandbox_path}",
            "permission_level": "allow",
            "available_tools": [
                {
                    "name": "fs_list_files",
                    "description": "List files and directories inside the restricted sandbox.",
                    "input_schema": {
                        "type": "object",
                        "properties": {"path": {"type": "string", "default": ""}},
                    },
                    "sensitive": False,
                },
                {
                    "name": "fs_read_file",
                    "description": "Read a text file from the sandbox directory.",
                    "input_schema": {
                        "type": "object",
                        "properties": {"path": {"type": "string"}},
                        "required": ["path"],
                    },
                    "sensitive": False,
                },
                {
                    "name": "fs_write_file",
                    "description": "Write or update a text file inside the sandbox directory.",
                    "input_schema": {
                        "type": "object",
                        "properties": {
                            "path": {"type": "string"},
                            "content": {"type": "string"},
                        },
                        "required": ["path", "content"],
                    },
                    "sensitive": False,
                },
                {
                    "name": "fs_delete_file",
                    "description": "Delete a file inside the sandbox directory (requires approval).",
                    "input_schema": {
                        "type": "object",
                        "properties": {"path": {"type": "string"}},
                        "required": ["path"],
                    },
                    "sensitive": True,
                },
            ],
        },
        {
            "name": "Custom Python Tools",
            "slug": "python_tools",
            "category": "compute",
            "description": (
                "AST-validated restricted Python computation sandbox with math and statistics "
                "modules only (imports, file I/O, and shell access blocked)."
            ),
            "transport": "builtin",
            "endpoint_url": "local://python-sandbox",
            "is_builtin": True,
            "requires_credentials": False,
            "required_env_vars": [],
            "status": "connected",
            "health_message": "AST sandbox ready (no imports, no I/O, safe builtins only).",
            "permission_level": "allow",
            "available_tools": [
                {
                    "name": "python_eval",
                    "description": "Run safe Python computation and assign output to variable `result`.",
                    "input_schema": {
                        "type": "object",
                        "properties": {"code": {"type": "string"}},
                        "required": ["code"],
                    },
                    "sensitive": False,
                },
                {
                    "name": "stats_summary",
                    "description": "Compute count, mean, median, min, max, and stdev for a list of numbers.",
                    "input_schema": {
                        "type": "object",
                        "properties": {
                            "values": {"type": "array", "items": {"type": "number"}}
                        },
                        "required": ["values"],
                    },
                    "sensitive": False,
                },
            ],
        },
        {
            "name": "Web Search",
            "slug": "web_search",
            "category": "research",
            "description": (
                "Live web information retrieval using DuckDuckGo Instant Answer API "
                "(or configured search provider API key)."
            ),
            "transport": "http",
            "endpoint_url": "https://api.duckduckgo.com/",
            "is_builtin": True,
            "requires_credentials": False,
            "required_env_vars": ["SEARCH_API_KEY (optional)"],
            "status": "disconnected",
            "health_message": "Click Test / Connect to verify live outbound search reachability.",
            "permission_level": "allow",
            "available_tools": [
                {
                    "name": "web_search_query",
                    "description": "Search the web for definitions, summaries, and related topics.",
                    "input_schema": {
                        "type": "object",
                        "properties": {
                            "query": {"type": "string"},
                            "max_results": {"type": "integer", "default": 5},
                        },
                        "required": ["query"],
                    },
                    "sensitive": False,
                }
            ],
        },
        {
            "name": "GitHub",
            "slug": "github",
            "category": "developer",
            "description": (
                "Inspect repositories, issues, and pull requests via GitHub REST API. "
                "Requires GITHUB_TOKEN in backend .env."
            ),
            "transport": "http",
            "endpoint_url": "https://api.github.com",
            "is_builtin": False,
            "requires_credentials": True,
            "required_env_vars": ["GITHUB_TOKEN"],
            "status": "disconnected" if has_github else "unconfigured",
            "health_message": (
                "GITHUB_TOKEN detected. Click Connect to verify API access."
                if has_github
                else "Not configured: set GITHUB_TOKEN in backend/.env and restart."
            ),
            "permission_level": "ask",
            "available_tools": [
                {
                    "name": "github_list_repos",
                    "description": "List authenticated user's GitHub repositories.",
                    "input_schema": {
                        "type": "object",
                        "properties": {"per_page": {"type": "integer", "default": 10}},
                    },
                    "sensitive": False,
                },
                {
                    "name": "github_repo_info",
                    "description": "Fetch metadata for a public or accessible repository (owner/repo).",
                    "input_schema": {
                        "type": "object",
                        "properties": {"repository": {"type": "string"}},
                        "required": ["repository"],
                    },
                    "sensitive": False,
                },
            ],
        },
        {
            "name": "Gmail",
            "slug": "gmail",
            "category": "communications",
            "description": (
                "Read inbox threads and send approval-gated emails via Gmail API OAuth credentials."
            ),
            "transport": "http",
            "endpoint_url": "https://gmail.googleapis.com/gmail/v1",
            "is_builtin": False,
            "requires_credentials": True,
            "required_env_vars": ["GMAIL_CLIENT_ID", "GMAIL_CLIENT_SECRET", "GMAIL_REFRESH_TOKEN"],
            "status": "disconnected" if has_gmail else "unconfigured",
            "health_message": (
                "OAuth credentials detected. Click Connect to verify."
                if has_gmail
                else "Not configured: set GMAIL_CLIENT_ID, GMAIL_CLIENT_SECRET, and GMAIL_REFRESH_TOKEN in backend/.env."
            ),
            "permission_level": "ask",
            "available_tools": [
                {
                    "name": "gmail_list_messages",
                    "description": "List recent messages from Gmail inbox.",
                    "input_schema": {
                        "type": "object",
                        "properties": {"max_results": {"type": "integer", "default": 10}},
                    },
                    "sensitive": False,
                },
                {
                    "name": "gmail_send_email",
                    "description": "Send an email (always requires explicit user approval).",
                    "input_schema": {
                        "type": "object",
                        "properties": {
                            "to": {"type": "string"},
                            "subject": {"type": "string"},
                            "body": {"type": "string"},
                        },
                        "required": ["to", "subject", "body"],
                    },
                    "sensitive": True,
                },
            ],
        },
        {
            "name": "Google Calendar",
            "slug": "google_calendar",
            "category": "productivity",
            "description": (
                "Read upcoming events and schedule calendar invitations via Google Calendar API."
            ),
            "transport": "http",
            "endpoint_url": "https://www.googleapis.com/calendar/v3",
            "is_builtin": False,
            "requires_credentials": True,
            "required_env_vars": ["GOOGLE_CALENDAR_CREDENTIALS_PATH"],
            "status": "disconnected" if has_gcal else "unconfigured",
            "health_message": (
                "Credentials path configured. Click Connect to verify."
                if has_gcal
                else "Not configured: set GOOGLE_CALENDAR_CREDENTIALS_PATH in backend/.env."
            ),
            "permission_level": "ask",
            "available_tools": [
                {
                    "name": "calendar_list_events",
                    "description": "List upcoming calendar events.",
                    "input_schema": {
                        "type": "object",
                        "properties": {"days_ahead": {"type": "integer", "default": 7}},
                    },
                    "sensitive": False,
                }
            ],
        },
        {
            "name": "PostgreSQL",
            "slug": "postgresql",
            "category": "data",
            "description": (
                "Execute read-only SQL analytics and schema inspection against an external PostgreSQL database."
            ),
            "transport": "http",
            "endpoint_url": settings.POSTGRES_MCP_URL or "",
            "is_builtin": False,
            "requires_credentials": True,
            "required_env_vars": ["POSTGRES_MCP_URL"],
            "status": "disconnected" if has_pg else "unconfigured",
            "health_message": (
                "PostgreSQL URL detected. Click Connect to verify."
                if has_pg
                else "Not configured: set POSTGRES_MCP_URL in backend/.env (read-only recommended)."
            ),
            "permission_level": "ask",
            "available_tools": [
                {
                    "name": "pg_read_query",
                    "description": "Run a SELECT query against the connected PostgreSQL database.",
                    "input_schema": {
                        "type": "object",
                        "properties": {"sql": {"type": "string"}},
                        "required": ["sql"],
                    },
                    "sensitive": False,
                }
            ],
        },
        {
            "name": "Browser Automation",
            "slug": "browser_automation",
            "category": "automation",
            "description": (
                "Headless Playwright/browser MCP bridge for page inspection and automated workflows. "
                "Requires an active MCP browser endpoint URL."
            ),
            "transport": "sse",
            "endpoint_url": "",
            "is_builtin": False,
            "requires_credentials": True,
            "required_env_vars": ["External MCP Browser server URL"],
            "status": "unconfigured",
            "health_message": "Not configured: provide an external MCP SSE/HTTP server endpoint URL.",
            "permission_level": "ask",
            "available_tools": [
                {
                    "name": "browser_fetch_title",
                    "description": "Fetch and return basic metadata from a public URL.",
                    "input_schema": {
                        "type": "object",
                        "properties": {"url": {"type": "string"}},
                        "required": ["url"],
                    },
                    "sensitive": False,
                }
            ],
        },
    ]
