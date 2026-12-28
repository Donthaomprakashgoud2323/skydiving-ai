import React, { useEffect, useState } from 'react'
import { Clock, Play, Plus, Power, Trash2, X } from 'lucide-react'
import { apiRequest } from '../services/api'
import type { AutomationItem } from '../types'

const AGENTS = ['PULSE', 'MANU', 'ATLAS', 'NEXUS', 'ORACLE', 'ECHO', 'HUNTER', 'CORTEX', 'SENTINEL']

export function AutomationsPage() {
  const [items, setItems] = useState<AutomationItem[]>([])
  const [showCreate, setShowCreate] = useState(false)
  const [form, setForm] = useState({
    name: '',
    description: '',
    automation_type: 'recurring',
    target_agent: 'PULSE',
    action_prompt: '',
    schedule_cron: '0 9 * * *',
    notify_on_complete: true,
  })
  const [runningId, setRunningId] = useState<string | null>(null)

  const load = async () => {
    const res = await apiRequest<AutomationItem[]>('/automations')
    setItems(res)
  }

  useEffect(() => {
    load()
  }, [])

  const create = async (e: React.FormEvent) => {
    e.preventDefault()
    await apiRequest('/automations', {
      method: 'POST',
      body: JSON.stringify({
        ...form,
        schedule_cron: form.automation_type === 'recurring' ? form.schedule_cron : null,
      }),
    })
    setShowCreate(false)
    setForm({
      name: '',
      description: '',
      automation_type: 'recurring',
      target_agent: 'PULSE',
      action_prompt: '',
      schedule_cron: '0 9 * * *',
      notify_on_complete: true,
    })
    await load()
  }

  const toggle = async (item: AutomationItem) => {
    await apiRequest(`/automations/${item.id}`, {
      method: 'PATCH',
      body: JSON.stringify({ is_enabled: !item.is_enabled }),
    })
    await load()
  }

  const runNow = async (id: string) => {
    setRunningId(id)
    try {
      await apiRequest(`/automations/${id}/run`, { method: 'POST' })
      await load()
    } finally {
      setRunningId(null)
    }
  }

  const remove = async (id: string) => {
    await apiRequest(`/automations/${id}`, { method: 'DELETE' })
    await load()
  }

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-display text-2xl font-bold text-white">PULSE Automation Center</h1>
          <p className="text-sm text-slate-400">
            Schedule reminders, recurring cron workflows, and background tasks via APScheduler.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setShowCreate(true)}
          className="os-btn-primary flex items-center gap-2 rounded-xl px-4 py-2 text-xs"
        >
          <Plus className="h-4 w-4" />
          New Automation
        </button>
      </div>

      {items.length === 0 ? (
        <div className="os-panel rounded-2xl p-10 text-center">
          <Clock className="mx-auto h-8 w-8 text-cyan-400/70" />
          <p className="mt-3 text-sm font-medium text-slate-200">No automations configured yet.</p>
          <p className="mt-1 text-xs text-slate-400">
            Create a daily briefing, reminder, or recurring check powered by PULSE.
          </p>
        </div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {items.map((item) => (
            <div key={item.id} className="os-panel flex flex-col justify-between rounded-2xl p-5">
              <div>
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <h2 className="font-display text-base font-semibold text-white">{item.name}</h2>
                      <span className="rounded bg-cyan-500/15 px-1.5 py-0.5 font-mono text-[10px] uppercase text-cyan-300">
                        {item.automation_type}
                      </span>
                    </div>
                    <p className="mt-1 text-xs text-slate-400">{item.description || item.action_prompt}</p>
                  </div>
                  <button
                    type="button"
                    onClick={() => toggle(item)}
                    className={`rounded-lg p-1.5 ${
                      item.is_enabled
                        ? 'bg-emerald-500/15 text-emerald-400'
                        : 'bg-slate-800 text-slate-500'
                    }`}
                  >
                    <Power className="h-4 w-4" />
                  </button>
                </div>

                <div className="mt-3 flex flex-wrap gap-3 font-mono text-[11px] text-slate-400">
                  <span>Agent: {item.target_agent}</span>
                  {item.schedule_cron && <span>Cron: {item.schedule_cron}</span>}
                  <span>Runs: {item.run_count}</span>
                </div>

                {item.last_output && (
                  <div className="mt-3 rounded-xl border border-slate-800 bg-[#050a14] p-2.5 text-[11px] text-slate-300">
                    <span className="font-mono text-[10px] uppercase text-emerald-400">
                      {item.last_status || 'ok'}:
                    </span>{' '}
                    {item.last_output}
                  </div>
                )}
              </div>

              <div className="mt-4 flex items-center gap-2 border-t border-slate-800/80 pt-3">
                <button
                  type="button"
                  disabled={runningId === item.id}
                  onClick={() => runNow(item.id)}
                  className="os-btn-ghost flex flex-1 items-center justify-center gap-1.5 rounded-lg py-1.5 text-xs text-cyan-300"
                >
                  <Play className="h-3.5 w-3.5" />
                  {runningId === item.id ? 'Running...' : 'Run Now'}
                </button>
                <button
                  type="button"
                  onClick={() => remove(item.id)}
                  className="os-btn-ghost rounded-lg p-1.5 text-slate-400 hover:text-rose-300"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {showCreate && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-xs">
          <form onSubmit={create} className="os-panel w-full max-w-md space-y-3.5 rounded-2xl p-6">
            <div className="flex items-center justify-between">
              <h2 className="font-display text-lg font-bold text-white">Create Automation</h2>
              <button type="button" onClick={() => setShowCreate(false)} className="text-slate-400 hover:text-white">
                <X className="h-5 w-5" />
              </button>
            </div>
            <input
              required
              placeholder="Name (e.g. Morning Brief)"
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              className="os-input w-full rounded-xl px-3 py-2 text-xs"
            />
            <div className="grid grid-cols-2 gap-2">
              <select
                value={form.automation_type}
                onChange={(e) => setForm({ ...form, automation_type: e.target.value })}
                className="os-input rounded-xl px-3 py-2 text-xs"
              >
                <option value="recurring">Recurring (Cron)</option>
                <option value="reminder">One-Time Reminder</option>
                <option value="task">Manual / Task</option>
              </select>
              <select
                value={form.target_agent}
                onChange={(e) => setForm({ ...form, target_agent: e.target.value })}
                className="os-input rounded-xl px-3 py-2 font-mono text-xs"
              >
                {AGENTS.map((a) => (
                  <option key={a} value={a}>{a}</option>
                ))}
              </select>
            </div>
            {form.automation_type === 'recurring' && (
              <input
                placeholder="Cron expression (UTC, e.g. 0 9 * * *)"
                value={form.schedule_cron}
                onChange={(e) => setForm({ ...form, schedule_cron: e.target.value })}
                className="os-input w-full rounded-xl px-3 py-2 font-mono text-xs"
              />
            )}
            <textarea
              required
              rows={3}
              placeholder="Instruction / prompt to execute..."
              value={form.action_prompt}
              onChange={(e) => setForm({ ...form, action_prompt: e.target.value })}
              className="os-input w-full rounded-xl px-3 py-2 text-xs"
            />
            <label className="flex cursor-pointer items-center gap-2 text-xs text-slate-300">
              <input
                type="checkbox"
                checked={form.notify_on_complete}
                onChange={(e) => setForm({ ...form, notify_on_complete: e.target.checked })}
                className="accent-cyan-400"
              />
              Send notification when executed
            </label>
            <button type="submit" className="os-btn-primary w-full rounded-xl py-2.5 text-xs">
              Save Automation
            </button>
          </form>
        </div>
      )}
    </div>
  )
}
