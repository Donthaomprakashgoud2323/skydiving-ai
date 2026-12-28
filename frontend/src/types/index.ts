export interface User {
  id: string
  email: string
  username: string
  role: string
  is_active: boolean
  avatar_url?: string | null
  preferences: Record<string, any>
  created_at: string
}

export interface Agent {
  id: string
  code: string
  name: string
  role_title: string
  description: string
  capabilities: string[]
  accent_color: string
  is_orchestrator: boolean
  is_enabled: boolean
  status: string
  current_task?: string | null
  tasks_completed: number
  tasks_failed: number
  avg_latency_ms: number
  config: Record<string, any>
  updated_at: string
}

export interface AgentTask {
  id: string
  agent_id: string
  conversation_id?: string | null
  delegated_by: string
  title: string
  result_summary?: string | null
  status: string
  progress: number
  error_message?: string | null
  latency_ms: number
  tokens_used: number
  created_at: string
  completed_at?: string | null
}

export interface Conversation {
  id: string
  title: string
  active_agent: string
  is_archived: boolean
  created_at: string
  updated_at: string
}

export interface ToolCallResult {
  tool: string
  server: string
  status: string
  output?: any
  error?: string | null
  duration_ms?: number
}

export interface ChatMessage {
  id: string
  conversation_id: string
  role: 'user' | 'assistant' | 'system' | 'tool'
  agent_name?: string
  delegated_agents: string[]
  content: string
  tool_calls: ToolCallResult[]
  attachments: any[]
  tokens_prompt: number
  tokens_completion: number
  latency_ms: number
  model_used?: string | null
  status: string
  error_message?: string | null
  created_at: string
}

export interface MCPToolSchema {
  name: string
  description: string
  input_schema: Record<string, any>
  sensitive?: boolean
}

export interface MCPServer {
  id: string
  name: string
  slug: string
  category: string
  description: string
  transport: string
  endpoint_url?: string | null
  is_builtin: boolean
  requires_credentials: boolean
  required_env_vars: string[]
  status: 'connected' | 'disconnected' | 'error' | 'unconfigured'
  health_message?: string | null
  permission_level: 'allow' | 'ask' | 'deny'
  available_tools: MCPToolSchema[]
  last_checked_at?: string | null
  updated_at: string
}

export interface ToolExecution {
  id: string
  server_id: string
  agent_code: string
  tool_name: string
  input_args: Record<string, any>
  output_result?: Record<string, any> | null
  status: string
  error_message?: string | null
  requires_approval: boolean
  duration_ms: number
  created_at: string
}

export interface MemoryItem {
  id: string
  memory_type: 'short_term' | 'long_term' | 'conversation' | 'preference'
  title: string
  content: string
  tags: string[]
  source_agent: string
  importance: number
  access_count: number
  is_pinned: boolean
  created_at: string
  updated_at: string
}

export interface AutomationItem {
  id: string
  name: string
  description: string
  automation_type: 'task' | 'reminder' | 'recurring'
  target_agent: string
  action_prompt: string
  schedule_cron?: string | null
  run_at?: string | null
  is_enabled: boolean
  last_run_at?: string | null
  next_run_at?: string | null
  last_status?: string | null
  last_output?: string | null
  run_count: number
  run_history: Array<{ timestamp: string; status: string; agent: string; output: string }>
  notify_on_complete: boolean
  created_at: string
}

export interface PendingApproval {
  id: string
  agent_code: string
  action_type: string
  title: string
  description: string
  payload: Record<string, any>
  risk_level: string
  status: string
  decision_note?: string | null
  created_at: string
  decided_at?: string | null
}

export interface AuditLogItem {
  id: string
  actor: string
  action: string
  resource_type?: string | null
  resource_id?: string | null
  level: string
  status: string
  details: Record<string, any>
  created_at: string
}

export interface NotificationItem {
  id: string
  title: string
  message: string
  level: string
  source: string
  is_read: boolean
  created_at: string
}
