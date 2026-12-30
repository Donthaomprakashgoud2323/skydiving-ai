import React, { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Activity, CheckCircle2, MessageSquare, Power, SlidersHorizontal, X } from 'lucide-react'
import { apiRequest } from '../services/api'
import type { Agent, AgentTask } from '../types'

export function AgentsPage() {
  const navigate = useNavigate()
  const [agents, setAgents] = useState<Agent[]>([])
  const [selected, setSelected] = useState<Agent | null>(null)
  const [tasks, setTasks] = useState<AgentTask[]>([])
  const [tempVal, setTempVal] = useState(0.4)
  const [maxTokens, setMaxTokens] = useState(1500)
  const [saving, setSaving] = useState(false)

  const loadAgents = async () => {
    const list = await apiRequest<Agent[]>('/agents')
    setAgents(list)
  }

  useEffect(() => {
    loadAgents()
  }, [])

  const openAgentDrawer = async (agent: Agent) => {
    setSelected(agent)
    setTempVal(Number(agent.config?.temperature ?? 0.4))
    setMaxTokens(Number(agent.config?.max_tokens ?? 1500))
    const t = await apiRequest<AgentTask[]>(`/agents/${agent.code}/tasks?limit=20`)
    setTasks(t)
  }

  const toggleAgent = async (agent: Agent) => {
    if (agent.is_orchestrator) return
    await apiRequest(`/agents/${agent.code}`, {
      method: 'PATCH',
      body: JSON.stringify({ is_enabled: !agent.is_enabled }),
    })
    await loadAgents()
  }

  const saveConfig = async () => {
    if (!selected) return
    setSaving(true)
    try {
      const updated = await apiRequest<Agent>(`/agents/${selected.code}`, {
        method: 'PATCH',
        body: JSON.stringify({ config: { temperature: tempVal, max_tokens: maxTokens } }),
      })
      setSelected(updated)
      await loadAgents()
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <div>
        <h1 className="font-display text-2xl font-bold text-white">AI Agents</h1>
        <p className="text-sm text-slate-400">
          MANU orchestrates all specialist agents. Enable/disable specialists, inspect tasks, and tune parameters.
        </p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {agents.map((agent) => (
          <div
            key={agent.code}
            className="os-panel flex flex-col justify-between rounded-2xl p-5"
          >
            <div>
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-center gap-3">
                  {agent.is_orchestrator ? (
                    <img
                      src="/manu-ai-icon.jpg"
                      alt="MANU AI"
                      className="h-11 w-11 shrink-0 rounded-xl object-cover ring-2 ring-cyan-400/50 shadow-md shadow-cyan-500/25"
                    />
                  ) : (
                    <div
                      className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl font-display text-sm font-bold text-[#03101d]"
                      style={{ background: agent.accent_color }}
                    >
                      {agent.code.slice(0, 2)}
                    </div>
                  )}
                  <div>
                    <div className="flex items-center gap-2">
                      <h2 className="font-display text-base font-bold text-white">{agent.code}</h2>
                      {agent.is_orchestrator && (
                        <span className="rounded bg-cyan-500/20 px-1.5 py-0.5 text-[10px] font-semibold text-cyan-300">
                          CORE
                        </span>
                      )}
                    </div>
                    <p className="text-xs text-slate-400">{agent.role_title}</p>
                  </div>
                </div>
                <button
                  type="button"
                  disabled={agent.is_orchestrator}
                  onClick={() => toggleAgent(agent)}
                  title={agent.is_orchestrator ? 'MANU cannot be disabled' : 'Toggle enabled'}
                  className={`rounded-lg p-1.5 transition ${
                    agent.is_enabled
                      ? 'bg-emerald-500/15 text-emerald-400 hover:bg-emerald-500/25'
                      : 'bg-slate-800 text-slate-500 hover:text-slate-300'
                  } ${agent.is_orchestrator ? 'cursor-not-allowed opacity-70' : ''}`}
                >
                  <Power className="h-4 w-4" />
                </button>
              </div>

              <p className="mt-3 text-xs leading-relaxed text-slate-300">{agent.description}</p>

              <div className="mt-3 flex flex-wrap gap-1.5">
                {agent.capabilities.slice(0, 4).map((cap) => (
                  <span
                    key={cap}
                    className="rounded-md border border-slate-800 bg-slate-900/70 px-2 py-0.5 text-[10px] text-slate-300"
                  >
                    {cap}
                  </span>
                ))}
              </div>
            </div>

            <div className="mt-5 border-t border-slate-800/80 pt-3">
              <div className="mb-3 flex items-center justify-between text-[11px] text-slate-400">
                <span className="flex items-center gap-1.5">
                  <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
                  {agent.tasks_completed} completed · {agent.tasks_failed} failed
                </span>
                <span className="font-mono">
                  {agent.avg_latency_ms ? `${agent.avg_latency_ms.toFixed(0)} ms` : 'idle'}
                </span>
              </div>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => navigate(`/chat?agent=${agent.code}`)}
                  className="os-btn-ghost flex flex-1 items-center justify-center gap-1.5 rounded-lg py-1.5 text-xs"
                >
                  <MessageSquare className="h-3.5 w-3.5" />
                  Route
                </button>
                <button
                  type="button"
                  onClick={() => openAgentDrawer(agent)}
                  className="os-btn-ghost flex flex-1 items-center justify-center gap-1.5 rounded-lg py-1.5 text-xs"
                >
                  <SlidersHorizontal className="h-3.5 w-3.5" />
                  Config &amp; Logs
                </button>
              </div>
            </div>
          </div>
        ))}
      </div>

      {/* Config & Logs Modal */}
      {selected && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-xs">
          <div className="os-panel max-h-[85vh] w-full max-w-xl overflow-y-auto rounded-2xl p-6">
            <div className="mb-4 flex items-center justify-between">
              <div>
                <h2 className="font-display text-lg font-bold text-white">{selected.code} Configuration</h2>
                <p className="text-xs text-slate-400">{selected.role_title}</p>
              </div>
              <button
                type="button"
                onClick={() => setSelected(null)}
                className="rounded-lg p-1 text-slate-400 hover:bg-slate-800 hover:text-white"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="space-y-4 border-b border-slate-800 pb-5">
              <div>
                <label className="mb-1 flex justify-between text-xs text-slate-300">
                  <span>Temperature</span>
                  <span className="font-mono text-cyan-300">{tempVal.toFixed(2)}</span>
                </label>
                <input
                  type="range"
                  min="0"
                  max="1"
                  step="0.05"
                  value={tempVal}
                  onChange={(e) => setTempVal(Number(e.target.value))}
                  className="w-full accent-cyan-400"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-300">Max Tokens</label>
                <input
                  type="number"
                  min={256}
                  max={8192}
                  value={maxTokens}
                  onChange={(e) => setMaxTokens(Number(e.target.value))}
                  className="os-input w-full rounded-xl px-3 py-2 text-xs"
                />
              </div>
              <button
                type="button"
                disabled={saving}
                onClick={saveConfig}
                className="os-btn-primary rounded-xl px-4 py-2 text-xs"
              >
                {saving ? 'Saving...' : 'Save Agent Configuration'}
              </button>
            </div>

            <div className="mt-5">
              <div className="mb-2 flex items-center gap-2 text-xs font-semibold text-slate-300">
                <Activity className="h-4 w-4 text-cyan-400" />
                Recent Task Activity ({tasks.length})
              </div>
              {tasks.length === 0 ? (
                <p className="py-4 text-xs text-slate-500">No tasks delegated to {selected.code} yet.</p>
              ) : (
                <div className="space-y-2">
                  {tasks.map((t) => (
                    <div
                      key={t.id}
                      className="rounded-xl border border-slate-800 bg-slate-900/50 p-3 text-xs"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-medium text-slate-200">{t.title}</span>
                        <span className="font-mono text-[10px] uppercase text-cyan-400">{t.status}</span>
                      </div>
                      {t.result_summary && (
                        <p className="mt-1 line-clamp-2 text-[11px] text-slate-400">{t.result_summary}</p>
                      )}
                      {t.error_message && (
                        <p className="mt-1 text-[11px] text-rose-400">{t.error_message}</p>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
