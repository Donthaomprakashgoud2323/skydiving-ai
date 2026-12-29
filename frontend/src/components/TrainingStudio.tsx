import React, { useEffect, useState } from 'react'
import {
  CalendarClock,
  Download,
  Play,
  Plus,
  Power,
  Sparkles,
  Trash2,
  DatabaseZap,
} from 'lucide-react'
import { apiRequest, getStoredToken } from '../services/api'

interface TrainingExample {
  id: string
  agent_code: string
  user_prompt: string
  ideal_response: string
  category: string
  rating: number
  is_active: boolean
  source: string
  updated_at: string
}

interface PresentContext {
  date_label: string
  ist: string
  ai: {
    provider: string
    configured: boolean
    active_keys_count: number
    primary_key_label?: string | null
  }
  agents_online: number
  mcp_connected: number
  memories_count: number
  training_examples_active: number
  training_note: string
}

export function TrainingStudio({ onMemoryChanged }: { onMemoryChanged?: () => void }) {
  const [ctx, setCtx] = useState<PresentContext | null>(null)
  const [examples, setExamples] = useState<TrainingExample[]>([])
  const [ingestForm, setIngestForm] = useState({ title: '', content: '', tags: '' })
  const [ingestMsg, setIngestMsg] = useState('')
  const [exForm, setExForm] = useState({ user_prompt: '', ideal_response: '', agent_code: 'MANU' })
  const [runPrompt, setRunPrompt] = useState("What is today's date, and what updated facts do you have stored?")
  const [runResult, setRunResult] = useState<any>(null)
  const [running, setRunning] = useState(false)
  const [runError, setRunError] = useState('')
  const [exporting, setExporting] = useState(false)

  const load = async () => {
    const [p, e] = await Promise.all([
      apiRequest<PresentContext>('/training/present-context'),
      apiRequest<TrainingExample[]>('/training/examples'),
    ])
    setCtx(p)
    setExamples(e)
  }

  useEffect(() => {
    load().catch(() => {})
  }, [])

  const handleIngest = async (e: React.FormEvent) => {
    e.preventDefault()
    setIngestMsg('')
    await apiRequest('/training/ingest', {
      method: 'POST',
      body: JSON.stringify({
        title: ingestForm.title,
        content: ingestForm.content,
        tags: ingestForm.tags.split(',').map((t) => t.trim()).filter(Boolean),
        pin: true,
        also_create_training_pair: true,
      }),
    })
    setIngestForm({ title: '', content: '', tags: '' })
    setIngestMsg('Present data ingested into CORTEX and added as a live training pair.')
    await load()
    onMemoryChanged?.()
    setTimeout(() => setIngestMsg(''), 3500)
  }

  const handleAddExample = async (e: React.FormEvent) => {
    e.preventDefault()
    await apiRequest('/training/examples', {
      method: 'POST',
      body: JSON.stringify({ ...exForm, category: 'custom', rating: 5, is_active: true }),
    })
    setExForm({ user_prompt: '', ideal_response: '', agent_code: 'MANU' })
    await load()
  }

  const toggleExample = async (ex: TrainingExample) => {
    await apiRequest(`/training/examples/${ex.id}`, {
      method: 'PATCH',
      body: JSON.stringify({ is_active: !ex.is_active }),
    })
    await load()
  }

  const deleteExample = async (id: string) => {
    await apiRequest(`/training/examples/${id}`, { method: 'DELETE' })
    await load()
  }

  const handleExportJsonl = async () => {
    setExporting(true)
    try {
      const token = getStoredToken()
      const resp = await fetch('/api/training/export-jsonl', {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      })
      if (!resp.ok) throw new Error(`Export failed (HTTP ${resp.status})`)
      const blob = await resp.blob()
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = 'manu-training-dataset.jsonl'
      document.body.appendChild(a)
      a.click()
      a.remove()
      URL.revokeObjectURL(url)
    } finally {
      setExporting(false)
    }
  }

  const handleRunModel = async (e: React.FormEvent) => {
    e.preventDefault()
    setRunning(true)
    setRunError('')
    setRunResult(null)
    try {
      const res = await apiRequest('/training/run-model', {
        method: 'POST',
        body: JSON.stringify({
          prompt: runPrompt,
          agent_code: 'MANU',
          include_present_data: true,
          include_memories: true,
          include_training_examples: true,
        }),
      })
      setRunResult(res)
    } catch (err: any) {
      setRunError(err?.message || 'Model execution failed.')
    } finally {
      setRunning(false)
    }
  }

  return (
    <div className="space-y-6">
      {/* Live Present Data Snapshot */}
      {ctx && (
        <div className="os-panel rounded-2xl p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <CalendarClock className="h-5 w-5 text-cyan-400" />
              <div>
                <h2 className="font-display text-sm font-semibold text-white">
                  Live Present Context — {ctx.date_label}
                </h2>
                <p className="font-mono text-[11px] text-slate-400">
                  {ctx.ist} · {ctx.ai.active_keys_count} active API key(s) ({ctx.ai.primary_key_label || 'none'}) ·{' '}
                  {ctx.training_examples_active} active training pair(s)
                </p>
              </div>
            </div>
            <button
              type="button"
              disabled={exporting}
              onClick={handleExportJsonl}
              className="os-btn-ghost flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs text-cyan-300"
            >
              <Download className="h-3.5 w-3.5" />
              {exporting ? 'Exporting...' : 'Export Dataset (.jsonl)'}
            </button>
          </div>
          <p className="mt-3 rounded-xl border border-sky-500/15 bg-sky-500/6 px-3.5 py-2 text-xs text-slate-300">
            {ctx.training_note}
          </p>
        </div>
      )}

      {/* Ingest Present Knowledge + Direct API Key Model Runner */}
      <div className="grid gap-5 lg:grid-cols-2">
        <form onSubmit={handleIngest} className="os-panel space-y-3 rounded-2xl p-5">
          <div className="flex items-center gap-2">
            <DatabaseZap className="h-4 w-4 text-teal-400" />
            <h3 className="font-display text-sm font-semibold text-white">Update Present Data (RAG Ingest)</h3>
          </div>
          <input
            required
            placeholder="Title (e.g. Project Launch Status Dec 2026)"
            value={ingestForm.title}
            onChange={(e) => setIngestForm({ ...ingestForm, title: e.target.value })}
            className="os-input w-full rounded-xl px-3 py-2 text-xs"
          />
          <textarea
            required
            rows={4}
            placeholder="Paste updated facts, policies, prices, or current project notes..."
            value={ingestForm.content}
            onChange={(e) => setIngestForm({ ...ingestForm, content: e.target.value })}
            className="os-input w-full rounded-xl px-3 py-2 text-xs"
          />
          <input
            placeholder="Tags (comma separated, optional)"
            value={ingestForm.tags}
            onChange={(e) => setIngestForm({ ...ingestForm, tags: e.target.value })}
            className="os-input w-full rounded-xl px-3 py-2 text-xs"
          />
          <button type="submit" className="os-btn-primary w-full rounded-xl py-2 text-xs">
            Ingest Present Data into MANU
          </button>
          {ingestMsg && <p className="text-xs text-emerald-400">{ingestMsg}</p>}
        </form>

        <form onSubmit={handleRunModel} className="os-panel space-y-3 rounded-2xl p-5">
          <div className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-cyan-400" />
            <h3 className="font-display text-sm font-semibold text-white">
              Run Model with Live Data &amp; API Key Pool
            </h3>
          </div>
          <textarea
            required
            rows={3}
            value={runPrompt}
            onChange={(e) => setRunPrompt(e.target.value)}
            className="os-input w-full rounded-xl px-3 py-2 text-xs"
          />
          <button
            id="training-run-model-btn"
            type="submit"
            disabled={running}
            className="os-btn-primary flex w-full items-center justify-center gap-1.5 rounded-xl py-2 text-xs"
          >
            <Play className="h-3.5 w-3.5" />
            {running ? 'Running via API Key Pool...' : 'Run Model Now'}
          </button>
          {runError && <p className="text-xs text-rose-400">{runError}</p>}
          {runResult && (
            <div className="space-y-2 rounded-xl border border-slate-800 bg-[#050a14] p-3 text-xs">
              <div className="flex flex-wrap gap-2 font-mono text-[10px] text-cyan-300">
                <span>Model: {runResult.meta?.model}</span>
                <span>Key: {runResult.meta?.key_label}</span>
                <span>{runResult.meta?.latency_ms} ms</span>
                <span>Examples: {runResult.context_used?.training_examples_used}</span>
              </div>
              <p className="whitespace-pre-wrap leading-relaxed text-slate-200">{runResult.output}</p>
            </div>
          )}
        </form>
      </div>

      {/* Curated Training Pairs */}
      <div className="os-panel space-y-4 rounded-2xl p-5">
        <h3 className="font-display text-sm font-semibold text-white">
          Curated Training Examples ({examples.length})
        </h3>

        <form onSubmit={handleAddExample} className="grid gap-2.5 sm:grid-cols-3">
          <input
            required
            placeholder="User question / prompt"
            value={exForm.user_prompt}
            onChange={(e) => setExForm({ ...exForm, user_prompt: e.target.value })}
            className="os-input rounded-xl px-3 py-2 text-xs"
          />
          <input
            required
            placeholder="Ideal MANU response"
            value={exForm.ideal_response}
            onChange={(e) => setExForm({ ...exForm, ideal_response: e.target.value })}
            className="os-input rounded-xl px-3 py-2 text-xs"
          />
          <button type="submit" className="os-btn-ghost flex items-center justify-center gap-1.5 rounded-xl py-2 text-xs text-cyan-300">
            <Plus className="h-3.5 w-3.5" />
            Add Training Pair
          </button>
        </form>

        <div className="space-y-2">
          {examples.length === 0 ? (
            <p className="py-4 text-center text-xs text-slate-500">
              No training examples yet. Ingest present data or add a Q&amp;A pair above.
            </p>
          ) : (
            examples.map((ex) => (
              <div
                key={ex.id}
                className="flex flex-wrap items-start justify-between gap-3 rounded-xl border border-slate-800/80 bg-slate-900/45 p-3 text-xs"
              >
                <div className="min-w-0 flex-1 space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="rounded bg-sky-500/15 px-1.5 py-0.5 font-mono text-[10px] text-sky-300">
                      {ex.agent_code}
                    </span>
                    <span className="font-medium text-white">{ex.user_prompt}</span>
                  </div>
                  <p className="line-clamp-2 text-[11px] text-slate-400">{ex.ideal_response}</p>
                </div>
                <div className="flex shrink-0 items-center gap-1.5">
                  <button
                    type="button"
                    onClick={() => toggleExample(ex)}
                    className={`rounded-lg p-1.5 ${
                      ex.is_active ? 'bg-emerald-500/15 text-emerald-400' : 'bg-slate-800 text-slate-500'
                    }`}
                  >
                    <Power className="h-3.5 w-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => deleteExample(ex.id)}
                    className="rounded-lg p-1.5 text-slate-400 hover:bg-rose-500/15 hover:text-rose-300"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  )
}
