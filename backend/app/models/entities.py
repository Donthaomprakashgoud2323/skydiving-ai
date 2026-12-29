import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship
from app.database.session import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_uuid() -> str:
    return str(uuid.uuid4())


class User(Base):
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=new_uuid)
    email = Column(String(255), unique=True, nullable=False, index=True)
    username = Column(String(100), nullable=False)
    hashed_password = Column(String(255), nullable=False)
    role = Column(String(32), nullable=False, default="owner")  # owner, admin, member
    is_active = Column(Boolean, nullable=False, default=True)
    avatar_url = Column(String(512), nullable=True)
    preferences = Column(JSON, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    conversations = relationship("Conversation", back_populates="user", cascade="all, delete-orphan")
    memories = relationship("Memory", back_populates="user", cascade="all, delete-orphan")
    automations = relationship("Automation", back_populates="user", cascade="all, delete-orphan")
    notifications = relationship("Notification", back_populates="user", cascade="all, delete-orphan")


class Conversation(Base):
    __tablename__ = "conversations"

    id = Column(String(36), primary_key=True, default=new_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(255), nullable=False, default="New Conversation")
    active_agent = Column(String(64), nullable=False, default="MANU")
    is_archived = Column(Boolean, nullable=False, default=False)
    metadata_json = Column("metadata", JSON, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    user = relationship("User", back_populates="conversations")
    messages = relationship(
        "Message",
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="Message.created_at",
    )


class Message(Base):
    __tablename__ = "messages"

    id = Column(String(36), primary_key=True, default=new_uuid)
    conversation_id = Column(
        String(36), ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role = Column(String(32), nullable=False)  # user, assistant, system, tool
    agent_name = Column(String(64), nullable=True, default="MANU")
    delegated_agents = Column(JSON, nullable=False, default=list)
    content = Column(Text, nullable=False)
    tool_calls = Column(JSON, nullable=False, default=list)
    attachments = Column(JSON, nullable=False, default=list)
    tokens_prompt = Column(Integer, nullable=False, default=0)
    tokens_completion = Column(Integer, nullable=False, default=0)
    latency_ms = Column(Float, nullable=False, default=0.0)
    model_used = Column(String(128), nullable=True)
    status = Column(String(32), nullable=False, default="completed")  # streaming, completed, failed, cancelled
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    conversation = relationship("Conversation", back_populates="messages")


class Agent(Base):
    __tablename__ = "agents"

    id = Column(String(36), primary_key=True, default=new_uuid)
    code = Column(String(32), unique=True, nullable=False, index=True)  # MANU, ATLAS, NEXUS, ...
    name = Column(String(100), nullable=False)
    role_title = Column(String(150), nullable=False)
    description = Column(Text, nullable=False)
    capabilities = Column(JSON, nullable=False, default=list)
    system_prompt = Column(Text, nullable=False)
    accent_color = Column(String(32), nullable=False, default="#00d4ff")
    is_orchestrator = Column(Boolean, nullable=False, default=False)
    is_enabled = Column(Boolean, nullable=False, default=True)
    status = Column(String(32), nullable=False, default="online")  # online, busy, offline, error
    current_task = Column(String(255), nullable=True)
    tasks_completed = Column(Integer, nullable=False, default=0)
    tasks_failed = Column(Integer, nullable=False, default=0)
    avg_latency_ms = Column(Float, nullable=False, default=0.0)
    config = Column(JSON, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    tasks = relationship("AgentTask", back_populates="agent", cascade="all, delete-orphan")


class AgentTask(Base):
    __tablename__ = "agent_tasks"

    id = Column(String(36), primary_key=True, default=new_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    conversation_id = Column(
        String(36), ForeignKey("conversations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    agent_id = Column(String(36), ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, index=True)
    delegated_by = Column(String(64), nullable=False, default="MANU")
    title = Column(String(255), nullable=False)
    input_payload = Column(JSON, nullable=False, default=dict)
    result_summary = Column(Text, nullable=True)
    status = Column(String(32), nullable=False, default="pending")  # pending, running, awaiting_approval, completed, failed, cancelled
    progress = Column(Integer, nullable=False, default=0)
    error_message = Column(Text, nullable=True)
    latency_ms = Column(Float, nullable=False, default=0.0)
    tokens_used = Column(Integer, nullable=False, default=0)
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    agent = relationship("Agent", back_populates="tasks")


class MCPServer(Base):
    __tablename__ = "mcp_servers"

    id = Column(String(36), primary_key=True, default=new_uuid)
    name = Column(String(120), unique=True, nullable=False, index=True)
    slug = Column(String(64), unique=True, nullable=False, index=True)
    category = Column(String(64), nullable=False, default="custom")
    description = Column(Text, nullable=False, default="")
    transport = Column(String(32), nullable=False, default="builtin")  # builtin, stdio, sse, http
    endpoint_url = Column(String(512), nullable=True)
    config = Column(JSON, nullable=False, default=dict)
    is_builtin = Column(Boolean, nullable=False, default=False)
    requires_credentials = Column(Boolean, nullable=False, default=False)
    required_env_vars = Column(JSON, nullable=False, default=list)
    status = Column(String(32), nullable=False, default="disconnected")  # connected, disconnected, error, unconfigured
    health_message = Column(Text, nullable=True)
    permission_level = Column(String(32), nullable=False, default="ask")  # allow, ask, deny
    available_tools = Column(JSON, nullable=False, default=list)
    last_checked_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    executions = relationship("ToolExecution", back_populates="server", cascade="all, delete-orphan")


class ToolExecution(Base):
    __tablename__ = "tool_executions"

    id = Column(String(36), primary_key=True, default=new_uuid)
    server_id = Column(String(36), ForeignKey("mcp_servers.id", ondelete="CASCADE"), nullable=False, index=True)
    task_id = Column(String(36), ForeignKey("agent_tasks.id", ondelete="SET NULL"), nullable=True)
    agent_code = Column(String(32), nullable=False, default="MANU")
    user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    tool_name = Column(String(120), nullable=False, index=True)
    input_args = Column(JSON, nullable=False, default=dict)
    output_result = Column(JSON, nullable=True)
    status = Column(String(32), nullable=False, default="pending")  # pending, awaiting_approval, succeeded, failed, denied
    error_message = Column(Text, nullable=True)
    requires_approval = Column(Boolean, nullable=False, default=False)
    duration_ms = Column(Float, nullable=False, default=0.0)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    server = relationship("MCPServer", back_populates="executions")


class Memory(Base):
    __tablename__ = "memories"

    id = Column(String(36), primary_key=True, default=new_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    memory_type = Column(String(32), nullable=False, default="long_term")  # short_term, long_term, conversation, preference
    title = Column(String(200), nullable=False)
    content = Column(Text, nullable=False)
    tags = Column(JSON, nullable=False, default=list)
    source_agent = Column(String(32), nullable=False, default="CORTEX")
    conversation_id = Column(String(36), ForeignKey("conversations.id", ondelete="SET NULL"), nullable=True)
    importance = Column(Integer, nullable=False, default=3)  # 1-5
    access_count = Column(Integer, nullable=False, default=0)
    is_pinned = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    user = relationship("User", back_populates="memories")


class Automation(Base):
    __tablename__ = "automations"

    id = Column(String(36), primary_key=True, default=new_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(200), nullable=False)
    description = Column(Text, nullable=False, default="")
    automation_type = Column(String(32), nullable=False, default="task")  # task, reminder, recurring
    target_agent = Column(String(32), nullable=False, default="PULSE")
    action_prompt = Column(Text, nullable=False)
    schedule_cron = Column(String(100), nullable=True)  # e.g., "0 9 * * *"
    run_at = Column(DateTime(timezone=True), nullable=True)
    is_enabled = Column(Boolean, nullable=False, default=True)
    last_run_at = Column(DateTime(timezone=True), nullable=True)
    next_run_at = Column(DateTime(timezone=True), nullable=True)
    last_status = Column(String(32), nullable=True)  # success, failed, pending
    last_output = Column(Text, nullable=True)
    run_count = Column(Integer, nullable=False, default=0)
    run_history = Column(JSON, nullable=False, default=list)
    notify_on_complete = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    user = relationship("User", back_populates="automations")


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(String(36), primary_key=True, default=new_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(200), nullable=False)
    message = Column(Text, nullable=False)
    level = Column(String(24), nullable=False, default="info")  # info, success, warning, error, approval
    source = Column(String(64), nullable=False, default="MANU")
    is_read = Column(Boolean, nullable=False, default=False)
    metadata_json = Column("metadata", JSON, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    user = relationship("User", back_populates="notifications")


class PendingApproval(Base):
    __tablename__ = "pending_approvals"

    id = Column(String(36), primary_key=True, default=new_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    conversation_id = Column(String(36), ForeignKey("conversations.id", ondelete="SET NULL"), nullable=True)
    agent_code = Column(String(32), nullable=False, default="SENTINEL")
    action_type = Column(String(64), nullable=False)  # send_email, delete_data, submit_application, tool_call
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=False)
    payload = Column(JSON, nullable=False, default=dict)
    risk_level = Column(String(24), nullable=False, default="high")  # low, medium, high, critical
    status = Column(String(24), nullable=False, default="pending")  # pending, approved, rejected
    decision_note = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    decided_at = Column(DateTime(timezone=True), nullable=True)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(String(36), primary_key=True, default=new_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    actor = Column(String(64), nullable=False, default="SYSTEM")
    action = Column(String(120), nullable=False, index=True)
    resource_type = Column(String(64), nullable=True)
    resource_id = Column(String(64), nullable=True)
    level = Column(String(24), nullable=False, default="info")  # info, warning, error, security
    status = Column(String(32), nullable=False, default="success")
    details = Column(JSON, nullable=False, default=dict)
    ip_address = Column(String(64), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class AppSetting(Base):
    __tablename__ = "app_settings"
    __table_args__ = (UniqueConstraint("user_id", "key", name="uq_user_setting_key"),)

    id = Column(String(36), primary_key=True, default=new_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    category = Column(String(64), nullable=False, default="general")
    key = Column(String(120), nullable=False, index=True)
    value = Column(JSON, nullable=True)
    is_secret = Column(Boolean, nullable=False, default=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class AIKey(Base):
    __tablename__ = "ai_keys"

    id = Column(String(36), primary_key=True, default=new_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    label = Column(String(120), nullable=False)
    provider = Column(String(48), nullable=False, default="groq")  # groq, openai, openrouter, mistral, together, gemini, custom
    base_url = Column(String(512), nullable=False, default="https://api.groq.com/openai/v1")
    default_model = Column(String(160), nullable=True)
    encrypted_key = Column(Text, nullable=False)
    key_masked = Column(String(64), nullable=False)
    priority = Column(Integer, nullable=False, default=10)
    is_active = Column(Boolean, nullable=False, default=True)
    is_default = Column(Boolean, nullable=False, default=False)
    last_status = Column(String(32), nullable=False, default="untested")  # untested, healthy, rate_limited, error
    last_error = Column(Text, nullable=True)
    last_tested_at = Column(DateTime(timezone=True), nullable=True)
    usage_count = Column(Integer, nullable=False, default=0)
    last_used_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class TrainingExample(Base):
    __tablename__ = "training_examples"

    id = Column(String(36), primary_key=True, default=new_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    agent_code = Column(String(32), nullable=False, default="MANU")
    user_prompt = Column(Text, nullable=False)
    ideal_response = Column(Text, nullable=False)
    category = Column(String(64), nullable=False, default="knowledge")
    rating = Column(Integer, nullable=False, default=5)  # 1-5
    is_active = Column(Boolean, nullable=False, default=True)
    source = Column(String(32), nullable=False, default="manual")  # manual, chat_feedback, ingest
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


