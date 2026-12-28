from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, EmailStr, Field


# --- Auth ---
class RegisterRequest(BaseModel):
    email: EmailStr
    username: str = Field(..., min_length=2, max_length=80)
    password: str = Field(..., min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    email: str
    username: str
    role: str
    is_active: bool
    avatar_url: Optional[str] = None
    preferences: Dict[str, Any] = {}
    created_at: datetime


class UserUpdateRequest(BaseModel):
    username: Optional[str] = Field(None, min_length=2, max_length=80)
    preferences: Optional[Dict[str, Any]] = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


# --- Conversations & Messages ---
class ConversationCreate(BaseModel):
    title: Optional[str] = "New Conversation"
    active_agent: Optional[str] = "AUTO"


class ConversationUpdate(BaseModel):
    title: Optional[str] = None
    active_agent: Optional[str] = None
    is_archived: Optional[bool] = None


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    conversation_id: str
    role: str
    agent_name: Optional[str] = "MANU"
    delegated_agents: List[str] = []
    content: str
    tool_calls: List[Dict[str, Any]] = []
    attachments: List[Dict[str, Any]] = []
    tokens_prompt: int = 0
    tokens_completion: int = 0
    latency_ms: float = 0.0
    model_used: Optional[str] = None
    status: str = "completed"
    error_message: Optional[str] = None
    created_at: datetime


class ConversationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    title: str
    active_agent: str
    is_archived: bool
    created_at: datetime
    updated_at: datetime


class ChatRequest(BaseModel):
    conversation_id: Optional[str] = None
    message: str = Field(..., min_length=1, max_length=12000)
    agent: Optional[str] = "AUTO"
    model: Optional[str] = None
    voice_mode: bool = False
    attachments: List[Dict[str, Any]] = []


# --- Agents ---
class AgentUpdateRequest(BaseModel):
    is_enabled: Optional[bool] = None
    config: Optional[Dict[str, Any]] = None


class AgentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    code: str
    name: str
    role_title: str
    description: str
    capabilities: List[str] = []
    accent_color: str
    is_orchestrator: bool
    is_enabled: bool
    status: str
    current_task: Optional[str] = None
    tasks_completed: int
    tasks_failed: int
    avg_latency_ms: float
    config: Dict[str, Any] = {}
    updated_at: datetime


class AgentTaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    agent_id: str
    conversation_id: Optional[str] = None
    delegated_by: str
    title: str
    result_summary: Optional[str] = None
    status: str
    progress: int
    error_message: Optional[str] = None
    latency_ms: float
    tokens_used: int
    created_at: datetime
    completed_at: Optional[datetime] = None


# --- MCP ---
class MCPServerCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    slug: str = Field(..., min_length=2, max_length=64, pattern=r"^[a-z0-9_-]+$")
    category: str = "custom"
    description: str = ""
    transport: str = "http"
    endpoint_url: Optional[str] = ""
    permission_level: str = "ask"
    available_tools: List[Dict[str, Any]] = []


class MCPServerUpdate(BaseModel):
    endpoint_url: Optional[str] = None
    permission_level: Optional[str] = None
    description: Optional[str] = None
    config: Optional[Dict[str, Any]] = None


class MCPExecuteRequest(BaseModel):
    tool_name: str
    args: Dict[str, Any] = {}
    agent_code: str = "MANU"


class MCPServerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    slug: str
    category: str
    description: str
    transport: str
    endpoint_url: Optional[str] = None
    is_builtin: bool
    requires_credentials: bool
    required_env_vars: List[str] = []
    status: str
    health_message: Optional[str] = None
    permission_level: str
    available_tools: List[Dict[str, Any]] = []
    last_checked_at: Optional[datetime] = None
    updated_at: datetime


class ToolExecutionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    server_id: str
    agent_code: str
    tool_name: str
    input_args: Dict[str, Any] = {}
    output_result: Optional[Dict[str, Any]] = None
    status: str
    error_message: Optional[str] = None
    requires_approval: bool
    duration_ms: float
    created_at: datetime


# --- Memories ---
class MemoryCreate(BaseModel):
    memory_type: str = "long_term"
    title: str = Field(..., min_length=1, max_length=200)
    content: str = Field(..., min_length=1, max_length=8000)
    tags: List[str] = []
    importance: int = Field(3, ge=1, le=5)
    is_pinned: bool = False


class MemoryUpdate(BaseModel):
    memory_type: Optional[str] = None
    title: Optional[str] = Field(None, min_length=1, max_length=200)
    content: Optional[str] = Field(None, min_length=1, max_length=8000)
    tags: Optional[List[str]] = None
    importance: Optional[int] = Field(None, ge=1, le=5)
    is_pinned: Optional[bool] = None


class MemoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    memory_type: str
    title: str
    content: str
    tags: List[str] = []
    source_agent: str
    importance: int
    access_count: int
    is_pinned: bool
    created_at: datetime
    updated_at: datetime


# --- Automations ---
class AutomationCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    description: str = ""
    automation_type: str = "task"  # task, reminder, recurring
    target_agent: str = "PULSE"
    action_prompt: str = Field(..., min_length=2, max_length=4000)
    schedule_cron: Optional[str] = None
    run_at: Optional[datetime] = None
    is_enabled: bool = True
    notify_on_complete: bool = True


class AutomationUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    action_prompt: Optional[str] = None
    schedule_cron: Optional[str] = None
    run_at: Optional[datetime] = None
    is_enabled: Optional[bool] = None
    notify_on_complete: Optional[bool] = None


class AutomationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    description: str
    automation_type: str
    target_agent: str
    action_prompt: str
    schedule_cron: Optional[str] = None
    run_at: Optional[datetime] = None
    is_enabled: bool
    last_run_at: Optional[datetime] = None
    next_run_at: Optional[datetime] = None
    last_status: Optional[str] = None
    last_output: Optional[str] = None
    run_count: int
    run_history: List[Dict[str, Any]] = []
    notify_on_complete: bool
    created_at: datetime


# --- Notifications & Approvals ---
class NotificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    title: str
    message: str
    level: str
    source: str
    is_read: bool
    created_at: datetime


class ApprovalDecisionRequest(BaseModel):
    decision: str = Field(..., pattern=r"^(approved|rejected)$")
    note: Optional[str] = ""


class ApprovalResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    agent_code: str
    action_type: str
    title: str
    description: str
    payload: Dict[str, Any] = {}
    risk_level: str
    status: str
    decision_note: Optional[str] = None
    created_at: datetime
    decided_at: Optional[datetime] = None


class AuditLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    actor: str
    action: str
    resource_type: Optional[str] = None
    resource_id: Optional[str] = None
    level: str
    status: str
    details: Dict[str, Any] = {}
    created_at: datetime


class SettingUpdateRequest(BaseModel):
    category: str = "general"
    value: Any
