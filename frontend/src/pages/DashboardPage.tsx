import React, { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  Activity,
  Brain,
  CheckCircle2,
  Clock,
  Cpu,
  MessageSquare,
  Mic,
  Plug,
  ShieldAlert,
  Sparkles,
  XCircle,
  Zap,
} from 'lucide-react'
import { apiRequest } from '../services/api'
import type { PendingApproval } from '../types'

interface DashboardData {
  user: { username: string; email: string; role: string }
  ai: { provider: string; base_url: string; model: string; configured: boolean }
  agents_summary: {
    total: number
    online: number
    offline: number
    list: Array<{
      code: string
      name: string
      role_title: string
      status: string
      is_enabled: boolean
      accent_color: string
      tasks_completed: number
      tasks_failed: number
      current_task?: string | null
    }>
  }
  mcp_summary: { total: number; connected: number; unconfigured: number }
  stats: {
    tokens_prompt: number
    tokens_completion: number
    tokens_total: number
    memories_count: number
    automations_active: number
    pending_approvals: number
    unread_notifications: number
  }
  system_health: { status: string; cpu_percent: number; memory_percent: number; uptime_seconds: number }
  recent_tasks: Array<{
    id: string
    title: string
    status: string
    progress: number
    delegated_by: string
    latency_ms: number
    created_at: string
  }>
  recent_activity: Array<{
    id: string
    actor: string
    action: string
    level: string
    status: string
    created_at: string
  }>
  pending_approvals: PendingApproval[]
}

function getGreeting(): string {
  const h = new Date().getHours()
  if (h < 12) return 'Good morning'
  if (h < 18) return 'Good afternoon'
  return 'Good evening'
}

export function DashboardPage() {
  const navigate = useNavigate()
  const [data, setData] = useState<DashboardData | null>(null)
  const [loading, setLoading] = useState(true)
  const [decidingId, setDecidingId] = useState<string | null>(null)

  const fetchDashboard = async () => {
    try {
      const res = await apiRequest<DashboardData>('/dashboard')
      setData(res)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    fetchDashboard()
  }, [])

  const decideApproval = async (id: string, decision: 'approved' | 'rejected') => {
    setDecidingId(id)
    try {
      await apiRequest(`/approvals/${id}/decide`, {
        method: 'POST',
        body: JSON.stringify({ decision }),
      })
      await fetchDashboard()
    } finally {
      setDecidingId(null)
    }
  }

  if (loading) {
    return (
      <div className="flex h-64 items-center justify-center text-sm text-slate-400">
        Initializing MANU Command Deck...
      </div>
    )
  }

  if (!data) {
    return <div className="text-sm text-rose-400">Failed to load dashboard metrics.</div>
  }

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      {/* Greeting Header */}
      <div className="os-panel flex flex-col justify-between gap-4 rounded-2xl p-6 md:flex-row md:items-center">
        <div className="flex items-center gap-5">
          <img
            src="/manu-ai-avatar.jpg"
            alt="MANU AI"
            className="hidden h-24 w-24 shrink-0 rounded-2xl object-cover ring-2 ring-cyan-400/50 shadow-[0_0_28px_rgba(0,212,255,0.28)] sm:block"
          />
          <div>
            <p className="text-xs font-medium uppercase tracking-[0.16em] text-cyan-400">
              MANU AI Operating System
            </p>
            <h1 className="font-display mt-1 text-2xl font-bold text-white sm:text-3xl">
              {getGreeting()}, {data.user.username}
            </h1>
            <p className="mt-1 text-sm text-slate-400">
              MANU is online with{' '}
              <span className="font-semibold text-cyan-300">
                {data.agents_summary.online}/{data.agents_summary.total}
              </span>{' '}
              agents ready and{' '}
              <span className="font-semibold text-teal-300">
                {data.mcp_summary.connected}/{data.mcp_summary.total}
              </span>{' '}
              MCP integrations connected.
            </p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2.5">
          <button
            type="button"
            onClick={() => navigate('/chat')}
            className="os-btn-primary flex items-center gap-2 rounded-xl px-4 py-2.5 text-sm"
          >
            <MessageSquare className="h-4 w-4" />
            <span>Open MANU Chat</span>
          </button>
          <button
            type="button"
            onClick={() => navigate('/voice')}
            className="os-btn-ghost flex items-center gap-2 rounded-xl px-4 py-2.5 text-sm"
          >
            <Mic className="h-4 w-4 text-cyan-400" />
            <span>Voice Mode</span>
          </button>
        </div>
      </div>

      {/* AI Provider Warning Banner if unconfigured */}
      {!data.ai.configured && (
        <div className="flex flex-col justify-between gap-3 rounded-2xl border border-amber-500/30 bg-amber-500/8 px-5 py-3.5 text-sm text-amber-200 sm:flex-row sm:items-center">
          <div className="flex items-start gap-3">
            <Sparkles className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
            <span>
              <strong>Local orchestration mode active.</strong> Set{' '}
              <code className="rounded bg-black/40 px-1.5 py-0.5 font-mono text-xs text-amber-300">
                GROQ_API_KEY
              </code>{' '}
              in <code className="font-mono text-xs">backend/.env</code> to enable live streaming LLM synthesis.
              Built-in MCP tools, CORTEX memory, SENTINEL approvals, and routing are live now.
            </span>
          </div>
          <button
            type="button"
            onClick={() => navigate('/developer')}
            className="shrink-0 rounded-lg border border-amber-400/30 bg-amber-500/15 px-3 py-1.5 text-xs font-medium text-amber-100 hover:bg-amber-500/25"
          >
            Developer Center
          </button>
        </div>
      )}

      {/* Pending Approvals (SENTINEL Gate) */}
      {data.pending_approvals.length > 0 && (
        <div className="rounded-2xl border border-amber-400/30 bg-gradient-to-r from-amber-500/10 to-slate-900/80 p-5">
          <div className="mb-3 flex items-center gap-2 text-amber-300">
            <ShieldAlert className="h-5 w-5" />
            <h2 className="font-display text-sm font-semibold uppercase tracking-wider">
              Pending SENTINEL Approvals ({data.pending_approvals.length})
            </h2>
          </div>
          <div className="space-y-3">
            {data.pending_approvals.map((ap) => (
              <div
                key={ap.id}
                className="flex flex-col justify-between gap-3 rounded-xl border border-slate-800 bg-[#050a14]/90 p-4 sm:flex-row sm:items-center"
              >
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="rounded bg-amber-500/20 px-1.5 py-0.5 font-mono text-[10px] font-semibold uppercase text-amber-300">
                      {ap.risk_level}
                    </span>
                    <span className="text-sm font-semibold text-white">{ap.title}</span>
                  </div>
                  <p className="mt-1 text-xs text-slate-400">{ap.description}</p>
                </div>
                <div className="flex shrink-0 gap-2">
                  <button
                    type="button"
                    disabled={decidingId === ap.id}
                    onClick={() => decideApproval(ap.id, 'approved')}
                    className="flex items-center gap-1.5 rounded-lg bg-emerald-500/20 px-3 py-1.5 text-xs font-medium text-emerald-300 hover:bg-emerald-500/30"
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    Approve
                  </button>
                  <button
                    type="button"
                    disabled={decidingId === ap.id}
                    onClick={() => decideApproval(ap.id, 'rejected')}
                    className="flex items-center gap-1.5 rounded-lg bg-rose-500/20 px-3 py-1.5 text-xs font-medium text-rose-300 hover:bg-rose-500/30"
                  >
                    <XCircle className="h-3.5 w-3.5" />
                    Reject
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Key Metrics */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="os-panel rounded-2xl p-5">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>AI Provider</span>
            <Zap className="h-4 w-4 text-cyan-400" />
          </div>
          <div className="font-display mt-2 text-xl font-bold uppercase text-white">
            {data.ai.provider}
          </div>
          <div className="mt-1 truncate font-mono text-[11px] text-slate-400">
            {data.ai.configured ? data.ai.model || 'Auto-discovered' : 'Key not configured'}
          </div>
        </div>

        <div className="os-panel rounded-2xl p-5">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Token Usage</span>
            <Activity className="h-4 w-4 text-sky-400" />
          </div>
          <div className="font-display mt-2 text-xl font-bold text-white">
            {data.stats.tokens_total.toLocaleString()}
          </div>
          <div className="mt-1 text-[11px] text-slate-400">
            {data.stats.tokens_prompt.toLocaleString()} in · {data.stats.tokens_completion.toLocaleString()} out
          </div>
        </div>

        <div className="os-panel rounded-2xl p-5">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Memories &amp; Automations</span>
            <Brain className="h-4 w-4 text-teal-400" />
          </div>
          <div className="font-display mt-2 text-xl font-bold text-white">
            {data.stats.memories_count} <span className="text-sm font-normal text-slate-400">memories</span>
          </div>
          <div className="mt-1 text-[11px] text-slate-400">
            {data.stats.automations_active} active scheduled task(s)
          </div>
        </div>

        <div className="os-panel rounded-2xl p-5">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>System Health</span>
            <Cpu className="h-4 w-4 text-cyan-300" />
          </div>
          <div className="font-display mt-2 text-xl font-bold text-emerald-400">
            {data.system_health.status.toUpperCase()}
          </div>
          <div className="mt-1 text-[11px] text-slate-400">
            CPU {data.system_health.cpu_percent.toFixed(0)}% · RAM {data.system_health.memory_percent.toFixed(0)}%
          </div>
        </div>
      </div>

      {/* Main Grid: Active Agents + Quick Actions */}
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="os-panel rounded-2xl p-5 lg:col-span-2">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="font-display text-base font-semibold text-white">Specialist Agent Network</h2>
            <button
              type="button"
              onClick={() => navigate('/agents')}
              className="text-xs text-cyan-400 hover:text-cyan-300"
            >
              Manage all →
            </button>
          </div>
          <div className="grid gap-2.5 sm:grid-cols-2">
            {data.agents_summary.list.map((agent) => (
              <button
                key={agent.code}
                type="button"
                onClick={() => navigate(`/chat?agent=${agent.code}`)}
                className="os-panel-interactive flex items-center gap-3 rounded-xl p-3 text-left"
              >
                {agent.code === 'MANU' ? (
                  <img
                    src="/manu-ai-icon.jpg"
                    alt="MANU"
                    className="h-9 w-9 shrink-0 rounded-lg object-cover ring-1 ring-cyan-400/50"
                  />
                ) : (
                  <div
                    className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg font-display text-xs font-bold text-[#03101d]"
                    style={{ background: agent.accent_color }}
                  >
                    {agent.code.slice(0, 2)}
                  </div>
                )}
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <span className="font-display text-sm font-semibold text-white">{agent.code}</span>
                    <span
                      className={`h-1.5 w-1.5 rounded-full ${
                        agent.is_enabled ? 'bg-emerald-400' : 'bg-slate-600'
                      }`}
                    />
                  </div>
                  <div className="truncate text-[11px] text-slate-400">{agent.role_title}</div>
                </div>
                <span className="font-mono text-[11px] text-slate-400">
                  {agent.tasks_completed} done
                </span>
              </button>
            ))}
          </div>
        </div>

        <div className="space-y-4">
          <div className="os-panel rounded-2xl p-5">
            <h2 className="font-display mb-3 text-base font-semibold text-white">Quick Actions</h2>
            <div className="grid grid-cols-2 gap-2.5 text-xs">
              <button
                type="button"
                onClick={() => navigate('/mcp')}
                className="os-panel-interactive flex flex-col items-start gap-2 rounded-xl p-3"
              >
                <Plug className="h-4 w-4 text-cyan-400" />
                <span className="font-medium text-slate-200">MCP Tools</span>
              </button>
              <button
                type="button"
                onClick={() => navigate('/memory')}
                className="os-panel-interactive flex flex-col items-start gap-2 rounded-xl p-3"
              >
                <Brain className="h-4 w-4 text-teal-400" />
                <span className="font-medium text-slate-200">Memory</span>
              </button>
              <button
                type="button"
                onClick={() => navigate('/automations')}
                className="os-panel-interactive flex flex-col items-start gap-2 rounded-xl p-3"
              >
                <Clock className="h-4 w-4 text-sky-400" />
                <span className="font-medium text-slate-200">Automations</span>
              </button>
              <button
                type="button"
                onClick={() => navigate('/developer')}
                className="os-panel-interactive flex flex-col items-start gap-2 rounded-xl p-3"
              >
                <Activity className="h-4 w-4 text-cyan-300" />
                <span className="font-medium text-slate-200">Health &amp; Logs</span>
              </button>
            </div>
          </div>

          <div className="os-panel rounded-2xl p-5">
            <h2 className="font-display mb-3 text-base font-semibold text-white">Recent Activity</h2>
            <div className="max-h-56 space-y-2 overflow-y-auto text-xs">
              {data.recent_activity.map((log) => (
                <div
                  key={log.id}
                  className="flex items-center justify-between gap-2 rounded-lg border border-slate-800/70 bg-slate-900/40 px-3 py-2"
                >
                  <div className="min-w-0">
                    <span className="font-mono text-[10px] text-cyan-400">{log.actor}</span>
                    <div className="truncate text-slate-300">{log.action.replaceAll('_', ' ')}</div>
                  </div>
                  <span
                    className={`shrink-0 rounded px-1.5 py-0.5 text-[10px] uppercase ${
                      log.status === 'failed' || log.level === 'error'
                        ? 'bg-rose-500/15 text-rose-300'
                        : log.level === 'security'
                        ? 'bg-amber-500/15 text-amber-300'
                        : 'bg-emerald-500/15 text-emerald-300'
                    }`}
                  >
                    {log.status}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* Recent Tasks */}
      <div className="os-panel rounded-2xl p-5">
        <h2 className="font-display mb-3 text-base font-semibold text-white">Recent Delegated Tasks</h2>
        {data.recent_tasks.length === 0 ? (
          <div className="py-6 text-center text-xs text-slate-500">
            No delegated tasks yet. Send a command to MANU in Chat or Voice mode to begin.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 text-slate-400">
                  <th className="pb-2 font-medium">Task</th>
                  <th className="pb-2 font-medium">Delegated By</th>
                  <th className="pb-2 font-medium">Status</th>
                  <th className="pb-2 text-right font-medium">Latency</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {data.recent_tasks.map((t) => (
                  <tr key={t.id} className="text-slate-300">
                    <td className="py-2.5 pr-4">{t.title}</td>
                    <td className="py-2.5 font-mono text-cyan-400">{t.delegated_by}</td>
                    <td className="py-2.5">
                      <span
                        className={`rounded-md px-2 py-0.5 text-[10px] font-medium uppercase ${
                          t.status === 'completed'
                            ? 'bg-emerald-500/15 text-emerald-300'
                            : t.status === 'awaiting_approval'
                            ? 'bg-amber-500/15 text-amber-300'
                            : t.status === 'failed'
                            ? 'bg-rose-500/15 text-rose-300'
                            : 'bg-sky-500/15 text-sky-300'
                        }`}
                      >
                        {t.status.replace('_', ' ')}
                      </span>
                    </td>
                    <td className="py-2.5 text-right font-mono text-slate-400">
                      {t.latency_ms ? `${t.latency_ms.toFixed(0)} ms` : '—'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  )
}
