import React, { useEffect, useState } from 'react'
import { Brain, Edit3, Pin, Plus, Search, Trash2, X } from 'lucide-react'
import { apiRequest } from '../services/api'
import { TrainingStudio } from '../components/TrainingStudio'
import type { MemoryItem } from '../types'

const MEMORY_TYPES = ['all', 'long_term', 'short_term', 'preference', 'conversation']

export function MemoryPage() {
  const [tab, setTab] = useState<'vault' | 'training'>('vault')
  const [memories, setMemories] = useState<MemoryItem[]>([])
  const [stats, setStats] = useState<Record<string, number>>({})
  const [typeFilter, setTypeFilter] = useState('all')
  const [search, setSearch] = useState('')
  const [modalOpen, setModalOpen] = useState(false)
  const [editing, setEditing] = useState<MemoryItem | null>(null)
  const [form, setForm] = useState({
    memory_type: 'long_term',
    title: '',
    content: '',
    tags: '',
    importance: 3,
    is_pinned: false,
  })

  const loadMemories = async (q = search, t = typeFilter) => {
    const params = new URLSearchParams()
    if (q.trim()) params.set('search', q.trim())
    if (t !== 'all') params.set('type', t)
    const [list, st] = await Promise.all([
      apiRequest<MemoryItem[]>(`/memories?${params.toString()}`),
      apiRequest<Record<string, number>>('/memories/stats'),
    ])
    setMemories(list)
    setStats(st)
  }

  useEffect(() => {
    loadMemories()
  }, [])

  const openCreate = () => {
    setEditing(null)
    setForm({ memory_type: 'long_term', title: '', content: '', tags: '', importance: 3, is_pinned: false })
    setModalOpen(true)
  }

  const openEdit = (m: MemoryItem) => {
    setEditing(m)
    setForm({
      memory_type: m.memory_type,
      title: m.title,
      content: m.content,
      tags: m.tags.join(', '),
      importance: m.importance,
      is_pinned: m.is_pinned,
    })
    setModalOpen(true)
  }

  const saveMemory = async (e: React.FormEvent) => {
    e.preventDefault()
    const payload = {
      memory_type: form.memory_type,
      title: form.title,
      content: form.content,
      tags: form.tags.split(',').map((t) => t.trim()).filter(Boolean),
      importance: Number(form.importance),
      is_pinned: form.is_pinned,
    }
    if (editing) {
      await apiRequest(`/memories/${editing.id}`, { method: 'PATCH', body: JSON.stringify(payload) })
    } else {
      await apiRequest('/memories', { method: 'POST', body: JSON.stringify(payload) })
    }
    setModalOpen(false)
    await loadMemories()
  }

  const removeMemory = async (id: string) => {
    await apiRequest(`/memories/${id}`, { method: 'DELETE' })
    await loadMemories()
  }

  const togglePin = async (m: MemoryItem) => {
    await apiRequest(`/memories/${m.id}`, {
      method: 'PATCH',
      body: JSON.stringify({ is_pinned: !m.is_pinned }),
    })
    await loadMemories()
  }

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-display text-2xl font-bold text-white">CORTEX Memory Center</h1>
          <p className="text-sm text-slate-400">
            Persistent short-term, long-term, preference, and conversation memories retrieved by MANU.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <div className="flex rounded-xl border border-slate-800 bg-slate-900/60 p-1 text-xs">
            <button
              type="button"
              onClick={() => setTab('vault')}
              className={`rounded-lg px-3 py-1.5 font-medium transition ${
                tab === 'vault' ? 'bg-cyan-500/20 text-cyan-300' : 'text-slate-400 hover:text-white'
              }`}
            >
              Memory Vault
            </button>
            <button
              type="button"
              onClick={() => setTab('training')}
              className={`rounded-lg px-3 py-1.5 font-medium transition ${
                tab === 'training' ? 'bg-cyan-500/20 text-cyan-300' : 'text-slate-400 hover:text-white'
              }`}
            >
              Training &amp; Live Data
            </button>
          </div>
          {tab === 'vault' && (
            <button
              type="button"
              onClick={openCreate}
              className="os-btn-primary flex items-center gap-2 rounded-xl px-4 py-2 text-xs"
            >
              <Plus className="h-4 w-4" />
              Add Memory
            </button>
          )}
        </div>
      </div>

      {tab === 'training' ? (
        <TrainingStudio onMemoryChanged={() => loadMemories()} />
      ) : (
        <>

      {/* Stats */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div className="os-panel rounded-xl p-4">
          <div className="text-xs text-slate-400">Total Memories</div>
          <div className="font-display mt-1 text-2xl font-bold text-white">{stats.total ?? 0}</div>
        </div>
        <div className="os-panel rounded-xl p-4">
          <div className="text-xs text-slate-400">Pinned Context</div>
          <div className="font-display mt-1 text-2xl font-bold text-cyan-300">{stats.pinned ?? 0}</div>
        </div>
        <div className="os-panel rounded-xl p-4">
          <div className="text-xs text-slate-400">Long-Term</div>
          <div className="font-display mt-1 text-2xl font-bold text-sky-300">{stats.long_term ?? 0}</div>
        </div>
        <div className="os-panel rounded-xl p-4">
          <div className="text-xs text-slate-400">Stored Size</div>
          <div className="font-display mt-1 text-2xl font-bold text-teal-300">
            {((stats.total_chars ?? 0) / 1024).toFixed(1)} KB
          </div>
        </div>
      </div>

      {/* Filters & Search */}
      <div className="flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
          <input
            type="text"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value)
              loadMemories(e.target.value, typeFilter)
            }}
            placeholder="Search memories..."
            className="os-input w-full rounded-xl py-2 pl-9 pr-3 text-xs"
          />
        </div>
        <div className="flex flex-wrap gap-1.5">
          {MEMORY_TYPES.map((t) => (
            <button
              key={t}
              type="button"
              onClick={() => {
                setTypeFilter(t)
                loadMemories(search, t)
              }}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium capitalize transition ${
                typeFilter === t
                  ? 'border border-cyan-400/30 bg-cyan-500/15 text-cyan-300'
                  : 'border border-slate-800 bg-slate-900/50 text-slate-400 hover:text-white'
              }`}
            >
              {t.replace('_', ' ')}
            </button>
          ))}
        </div>
      </div>

      {/* Memory Cards */}
      <div className="grid gap-4 md:grid-cols-2">
        {memories.map((m) => (
          <div key={m.id} className="os-panel flex flex-col justify-between rounded-2xl p-5">
            <div>
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Brain className="h-4 w-4 text-cyan-400" />
                  <h2 className="font-display text-sm font-semibold text-white">{m.title}</h2>
                </div>
                <span className="rounded bg-slate-800 px-2 py-0.5 text-[10px] uppercase text-cyan-300">
                  {m.memory_type.replace('_', ' ')}
                </span>
              </div>
              <p className="mt-2 text-xs leading-relaxed text-slate-300">{m.content}</p>
              {m.tags.length > 0 && (
                <div className="mt-3 flex flex-wrap gap-1.5">
                  {m.tags.map((tag) => (
                    <span key={tag} className="rounded bg-sky-500/10 px-2 py-0.5 font-mono text-[10px] text-sky-300">
                      #{tag}
                    </span>
                  ))}
                </div>
              )}
            </div>

            <div className="mt-4 flex items-center justify-between border-t border-slate-800/80 pt-3 text-[11px] text-slate-400">
              <span>
                Importance {m.importance}/5 · recalled {m.access_count}×
              </span>
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => togglePin(m)}
                  className={`rounded p-1.5 transition ${
                    m.is_pinned ? 'text-cyan-400' : 'text-slate-500 hover:text-slate-200'
                  }`}
                  title="Pin to MANU context"
                >
                  <Pin className="h-3.5 w-3.5" />
                </button>
                <button
                  type="button"
                  onClick={() => openEdit(m)}
                  className="rounded p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
                  title="Edit"
                >
                  <Edit3 className="h-3.5 w-3.5" />
                </button>
                <button
                  type="button"
                  onClick={() => removeMemory(m.id)}
                  className="rounded p-1.5 text-slate-400 hover:bg-rose-500/15 hover:text-rose-300"
                  title="Delete"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          </div>
        ))}
      </div>

      {/* Create/Edit Modal */}
      {modalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-xs">
          <form onSubmit={saveMemory} className="os-panel w-full max-w-md space-y-3.5 rounded-2xl p-6">
            <div className="flex items-center justify-between">
              <h2 className="font-display text-lg font-bold text-white">
                {editing ? 'Edit Memory' : 'New Memory'}
              </h2>
              <button type="button" onClick={() => setModalOpen(false)} className="text-slate-400 hover:text-white">
                <X className="h-5 w-5" />
              </button>
            </div>
            <select
              value={form.memory_type}
              onChange={(e) => setForm({ ...form, memory_type: e.target.value })}
              className="os-input w-full rounded-xl px-3 py-2 text-xs"
            >
              <option value="long_term">Long-Term Memory</option>
              <option value="short_term">Short-Term Memory</option>
              <option value="preference">Preference</option>
              <option value="conversation">Conversation Summary</option>
            </select>
            <input
              required
              placeholder="Title"
              value={form.title}
              onChange={(e) => setForm({ ...form, title: e.target.value })}
              className="os-input w-full rounded-xl px-3 py-2 text-xs"
            />
            <textarea
              required
              rows={4}
              placeholder="What should CORTEX remember?"
              value={form.content}
              onChange={(e) => setForm({ ...form, content: e.target.value })}
              className="os-input w-full rounded-xl px-3 py-2 text-xs"
            />
            <input
              placeholder="Tags (comma separated)"
              value={form.tags}
              onChange={(e) => setForm({ ...form, tags: e.target.value })}
              className="os-input w-full rounded-xl px-3 py-2 text-xs"
            />
            <div className="flex items-center justify-between gap-4 text-xs text-slate-300">
              <label className="flex items-center gap-2">
                <span>Importance:</span>
                <input
                  type="number"
                  min={1}
                  max={5}
                  value={form.importance}
                  onChange={(e) => setForm({ ...form, importance: Number(e.target.value) })}
                  className="os-input w-14 rounded-lg px-2 py-1 text-center"
                />
              </label>
              <label className="flex cursor-pointer items-center gap-2">
                <input
                  type="checkbox"
                  checked={form.is_pinned}
                  onChange={(e) => setForm({ ...form, is_pinned: e.target.checked })}
                  className="accent-cyan-400"
                />
                Pin to context
              </label>
            </div>
            <button type="submit" className="os-btn-primary w-full rounded-xl py-2.5 text-xs">
              {editing ? 'Update Memory' : 'Save Memory'}
            </button>
          </form>
        </div>
      )}
        </>
      )}
    </div>
  )
}
