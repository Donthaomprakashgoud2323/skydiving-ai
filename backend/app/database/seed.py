from datetime import datetime, timezone
from sqlalchemy.orm import Session

from app.agents.registry import AGENT_DEFINITIONS
from app.config.settings import get_settings
from app.database.session import Base, engine
from app.mcp.registry import get_default_mcp_servers
from app.models.entities import (
    Agent,
    AppSetting,
    AuditLog,
    MCPServer,
    Memory,
    Notification,
    User,
)
from app.security.auth import hash_password

settings = get_settings()


def init_database() -> None:
    """Create database tables if they do not exist."""
    Base.metadata.create_all(bind=engine)


def seed_database(db: Session) -> None:
    """Idempotently seed all 10 agents, MCP server catalog, default dev user, and starter settings."""
    # 1. Seed Agents
    for agent_def in AGENT_DEFINITIONS:
        existing = db.query(Agent).filter(Agent.code == agent_def["code"]).first()
        if not existing:
            db.add(
                Agent(
                    code=agent_def["code"],
                    name=agent_def["name"],
                    role_title=agent_def["role_title"],
                    description=agent_def["description"],
                    capabilities=agent_def["capabilities"],
                    system_prompt=agent_def["system_prompt"],
                    accent_color=agent_def["accent_color"],
                    is_orchestrator=agent_def["is_orchestrator"],
                    is_enabled=True,
                    status="online",
                    config={"temperature": 0.3 if agent_def["code"] in ("SENTINEL", "ORACLE", "NEXUS") else 0.5, "max_tokens": 1500},
                )
            )
    db.flush()

    # 2. Seed MCP Servers (honest status based on actual environment)
    for srv_def in get_default_mcp_servers(settings):
        existing = db.query(MCPServer).filter(MCPServer.slug == srv_def["slug"]).first()
        if not existing:
            db.add(
                MCPServer(
                    name=srv_def["name"],
                    slug=srv_def["slug"],
                    category=srv_def["category"],
                    description=srv_def["description"],
                    transport=srv_def["transport"],
                    endpoint_url=srv_def["endpoint_url"],
                    is_builtin=srv_def["is_builtin"],
                    requires_credentials=srv_def["requires_credentials"],
                    required_env_vars=srv_def["required_env_vars"],
                    status=srv_def["status"],
                    health_message=srv_def["health_message"],
                    permission_level=srv_def["permission_level"],
                    available_tools=srv_def["available_tools"],
                    last_checked_at=datetime.now(timezone.utc) if srv_def["is_builtin"] else None,
                )
            )
    db.flush()

    # 3. Seed welcome sandbox file so filesystem MCP tool works out of the box
    welcome_file = settings.sandbox_path / "README_SANDBOX.txt"
    if not welcome_file.exists():
        welcome_file.write_text(
            "SKYDIVING AI Sandbox Workspace\n"
            "==============================\n"
            "All filesystem MCP tool calls are strictly confined to this directory.\n"
            "Path traversal outside this folder is blocked by SENTINEL.\n",
            encoding="utf-8",
        )

    # 4. Seed Default Dev User
    if settings.SEED_DEFAULT_USER:
        default_user = db.query(User).filter(User.email == settings.DEFAULT_USER_EMAIL).first()
        if not default_user:
            default_user = User(
                email=settings.DEFAULT_USER_EMAIL,
                username=settings.DEFAULT_USER_NAME,
                hashed_password=hash_password(settings.DEFAULT_USER_PASSWORD),
                role="owner",
                is_active=True,
                preferences={
                    "theme": "dark-cyan",
                    "voice_enabled": True,
                    "voice_rate": 1.0,
                    "auto_save_memory": True,
                    "require_approval_sensitive": True,
                },
            )
            db.add(default_user)
            db.flush()

            # Initial real system memory entries for this user
            db.add(
                Memory(
                    user_id=default_user.id,
                    memory_type="preference",
                    title="Primary Assistant Identity",
                    content="MANU (Master Autonomous Neural Unit) is the sole user-facing orchestrator for SKYDIVING AI.",
                    tags=["system", "manu", "preference"],
                    source_agent="CORTEX",
                    importance=5,
                    is_pinned=True,
                )
            )
            db.add(
                Memory(
                    user_id=default_user.id,
                    memory_type="long_term",
                    title="Approval Safety Policy",
                    content="Require explicit user approval before sending emails, deleting data, or submitting job applications.",
                    tags=["security", "sentinel", "approval"],
                    source_agent="SENTINEL",
                    importance=5,
                    is_pinned=True,
                )
            )
            db.add(
                Notification(
                    user_id=default_user.id,
                    title="SKYDIVING AI OS Initialized",
                    message=(
                        "MANU and all 9 specialist agents are online. Local Sandbox Filesystem and "
                        "Custom Python Tools MCP servers are connected. Configure GROQ_API_KEY in "
                        "backend/.env to enable live LLM inference."
                        if not settings.effective_ai_api_key
                        else "MANU and all 9 specialist agents are online with live AI provider configured."
                    ),
                    level="info",
                    source="MANU",
                )
            )
            db.add(
                AppSetting(
                    user_id=default_user.id,
                    category="ai",
                    key="ai_config",
                    value={
                        "provider": settings.AI_PROVIDER,
                        "base_url": settings.AI_BASE_URL,
                        "model": settings.AI_MODEL,
                        "temperature": 0.4,
                        "stream": True,
                    },
                    is_secret=False,
                )
            )
            db.add(
                AuditLog(
                    user_id=default_user.id,
                    actor="SYSTEM",
                    action="database_seeded",
                    resource_type="system",
                    level="info",
                    status="success",
                    details={"agents_count": len(AGENT_DEFINITIONS)},
                )
            )

    db.commit()
