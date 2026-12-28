import React, { useEffect, useState } from 'react'
import {
  CheckCircle2,
  KeyRound,
  Plus,
  Power,
  RefreshCw,
  Shield,
  Star,
  Trash2,
  X,
  AlertTriangle,
} from 'lucide-react'
import { apiRequest } from '../services/api'

interface ProviderPreset {
  id: string
  label: string
  base_url: string
  key_hint: string
}

interface AIKeyItem {
  id: string
  label: string
  provider: string
  base_url: string
  default_model?: string | null
  key_masked: string
  priority: number
  is_active: boolean
  is_default: boolean
  last_status: string
  last_error?: string | null
  last_tested_at?: string | null
  usage_count: number
  last_used_at?: string | null
}

interface KeysResponse {
  keys: AIKeyItem[]
  env_fallback: {
    configured: boolean
    provider: string
    base_url: string
    key_masked?: string | null
  }
  total_active: number
}

const STATUS_STYLE: Record<string, string> = {
  healthy: 'border-emerald-500/30 bg-emerald-500/15 text-emerald-300',
  rate_limited: 'border-amber-500/30 bg-amber-500/15 text-amber-300',
  error: 'border-rose-500/30 bg-rose-500/15 text-rose-300',
  untested: 'border-slate-700 bg-slate-800/60 text-slate-300',
}

export function AIKeysManager({ onChanged }: { onChanged?: () => void }) {
  const [data, setData] = useState<KeysResponse | null>(null)
  const [presets, setPresets] = useState<ProviderPreset[]>([])
  const [showAdd, setShowAdd] = useState(false)
  const [testingId, setTestingId] = useState<string | null>(null)
  const [testMessage, setTestMessage] = useState<{ id: string; text: string; ok: boolean } | null>(null)
  const [formError, setFormError] = useState('')
  const [saving, setSaving] = useState(false)

  const [form, setForm] = useState({
    label: '',
    provider: 'groq',
    base_url: 'https://api.groq.com/openai/v1',
    api_key: '',
    default_model: '',
    priority: 10,
    is_default: false,
  })

  const load = async () => {
    const [res, prov] = await Promise.all([
      apiRequest<KeysResponse>('/ai-keys'),
      apiRequest<{ providers: ProviderPreset[] }>('/ai-keys/providers'),
    ])
    setData(res)
    setPresets(prov.providers || [])
  }

  useEffect(() => {
    load().catch(() => {})
  }, [])

  const handleProviderChange = (providerId: string) => {
    const preset = presets.find((p) => p.id === providerId)
    setForm((prev) => ({
      ...prev,
      provider: providerId,
      base_url: preset?.base_url ?? prev.base_url,
    }))
  }

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault()
    setFormError('')
    setSaving(true)
    try {
      await apiRequest('/ai-keys', {
        method: 'POST',
        body: JSON.stringify({
          label: form.label,
          provider: form.provider,
          base_url: form.base_url,
          api_key: form.api_key,
          default_model: form.default_model || null,
          priority: Number(form.priority),
          is_active: true,
          is_default: form.is_default,
        }),
      })
      setShowAdd(false)
      setForm({
        label: '',
        provider: 'groq',
        base_url: 'https://api.groq.com/openai/v1',
        api_key: '',
        default_model: '',
        priority: 10,
        is_default: false,
      })
      await load()
      onChanged?.()
    } catch (err: any) {
      setFormError(err?.message || 'Failed to save API key.')
    } finally {
      setSaving(false)
    }
  }

  const handleTest = async (id: string) => {
    setTestingId(id)
    setTestMessage(null)
    try {
      const res = await apiRequest<any>(`/ai-keys/${id}/test`, { method: 'POST' })
      setTestMessage({
        id,
        ok: Boolean(res.ok),
        text: res.ok
          ? `Healthy (${res.models?.length || 0} models, ${res.latency_ms} ms)`
          : res.error || 'Key check failed.',
      })
      await load()
      onChanged?.()
    } catch (err: any) {
      setTestMessage({ id, ok: false, text: err?.message || 'Test request failed.' })
    } finally {
      setTestingId(null)
    }
  }

  const handleSetDefault = async (id: string) => {
    await apiRequest(`/ai-keys/${id}/set-default`, { method: 'POST' })
    await load()
    onChanged?.()
  }

  const handleToggle = async (k: AIKeyItem) => {
    await apiRequest(`/ai-keys/${k.id}`, {
      method: 'PATCH',
      body: JSON.stringify({ is_active: !k.is_active }),
    })
    await load()
    onChanged?.()
  }

  const handleDelete = async (id: string) => {
    await apiRequest(`/ai-keys/${id}`, { method: 'DELETE' })
    await load()
    onChanged?.()
  }

  return (
    <div className="os-panel space-y-4 rounded-2xl p-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <KeyRound className="h-4 w-4 text-cyan-400" />
            <h2 className="font-display text-base font-semibold text-white">
              Multi-API Key Pool &amp; Automatic Failover
            </h2>
            {data && (
              <span className="rounded-full border border-cyan-500/30 bg-cyan-500/12 px-2 py-0.5 font-mono text-[10px] font-semibold text-cyan-300">
                {data.total_active} active
              </span>
            )}
          </div>
          <p className="mt-1 text-xs text-slate-400">
            Keys are Fernet-encrypted at rest on the backend and never returned in plaintext. If a key hits HTTP 429,
            401, or 5xx, MANU automatically fails over to the next priority key (then <code className="font-mono">.env</code>).
          </p>
        </div>
        <button
          id="add-ai-key-btn"
          type="button"
          onClick={() => {
            setFormError('')
            setShowAdd(true)
          }}
          className="os-btn-primary flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs"
        >
          <Plus className="h-3.5 w-3.5" />
          Add API Key
        </button>
      </div>

      {/* Stored Encrypted Keys */}
      <div className="space-y-2.5">
        {data?.keys.map((k) => (
          <div
            key={k.id}
            className="rounded-xl border border-slate-800/90 bg-[#050a14]/85 p-3.5 text-xs"
          >
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-display text-sm font-semibold text-white">{k.label}</span>
                  <span className="rounded bg-sky-500/15 px-1.5 py-0.5 font-mono text-[10px] uppercase text-sky-300">
                    {k.provider}
                  </span>
                  {k.is_default && (
                    <span className="flex items-center gap-1 rounded bg-cyan-500/20 px-1.5 py-0.5 text-[10px] font-semibold text-cyan-200">
                      <Star className="h-2.5 w-2.5 fill-current" /> Primary
                    </span>
                  )}
                  <span
                    className={`rounded border px-1.5 py-0.5 font-mono text-[10px] uppercase ${
                      STATUS_STYLE[k.last_status] || STATUS_STYLE.untested
                    }`}
                  >
                    {k.last_status.replace('_', ' ')}
                  </span>
                </div>
                <div className="mt-1 flex flex-wrap items-center gap-3 font-mono text-[11px] text-slate-400">
                  <span>{k.key_masked}</span>
                  <span>Priority #{k.priority}</span>
                  <span>Uses: {k.usage_count}</span>
                  {k.default_model && <span className="text-cyan-300/90">{k.default_model}</span>}
                </div>
                {k.last_error && (
                  <div className="mt-1 flex items-center gap-1 text-[11px] text-rose-300">
                    <AlertTriangle className="h-3 w-3 shrink-0" />
                    <span className="truncate">{k.last_error}</span>
                  </div>
                )}
                {testMessage?.id === k.id && (
                  <div
                    className={`mt-1 text-[11px] ${
                      testMessage.ok ? 'text-emerald-300' : 'text-rose-300'
                    }`}
                  >
                    {testMessage.text}
                  </div>
                )}
              </div>

              <div className="flex shrink-0 items-center gap-1.5">
                <button
                  type="button"
                  disabled={testingId === k.id}
                  onClick={() => handleTest(k.id)}
                  className="os-btn-ghost flex items-center gap-1 rounded-lg px-2.5 py-1.5 text-[11px] text-cyan-300"
                >
                  <RefreshCw className={`h-3 w-3 ${testingId === k.id ? 'animate-spin' : ''}`} />
                  Test
                </button>
                {!k.is_default && (
                  <button
                    type="button"
                    onClick={() => handleSetDefault(k.id)}
                    className="os-btn-ghost rounded-lg p-1.5 text-slate-400 hover:text-cyan-300"
                    title="Set as primary key"
                  >
                    <Star className="h-3.5 w-3.5" />
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => handleToggle(k)}
                  className={`rounded-lg p-1.5 ${
                    k.is_active
                      ? 'bg-emerald-500/15 text-emerald-400'
                      : 'bg-slate-800 text-slate-500'
                  }`}
                  title={k.is_active ? 'Disable key' : 'Enable key'}
                >
                  <Power className="h-3.5 w-3.5" />
                </button>
                <button
                  type="button"
                  onClick={() => handleDelete(k.id)}
                  className="rounded-lg p-1.5 text-slate-400 hover:bg-rose-500/15 hover:text-rose-300"
                  title="Delete key"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          </div>
        ))}

        {/* .env fallback card */}
        {data?.env_fallback && (
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-dashed border-slate-700/90 bg-slate-900/40 px-3.5 py-3 text-xs">
            <div className="flex items-center gap-2.5">
              <Shield className="h-4 w-4 text-teal-400" />
              <div>
                <div className="font-medium text-slate-200">
                  Environment Fallback ({data.env_fallback.provider.toUpperCase()} — <code className="font-mono">backend/.env</code>)
                </div>
                <div className="font-mono text-[11px] text-slate-400">
                  {data.env_fallback.configured ? data.env_fallback.key_masked : 'Not set in .env'}
                </div>
              </div>
            </div>
            <span className="flex items-center gap-1 text-[11px] text-emerald-400">
              {data.env_fallback.configured ? (
                <>
                  <CheckCircle2 className="h-3.5 w-3.5" /> Active Fallback
                </>
              ) : (
                <span className="text-slate-500">Empty</span>
              )}
            </span>
          </div>
        )}
      </div>

      {/* Add Key Modal */}
      {showAdd && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-xs">
          <form onSubmit={handleAdd} className="os-panel w-full max-w-md space-y-3.5 rounded-2xl p-6">
            <div className="flex items-center justify-between">
              <h3 className="font-display text-lg font-bold text-white">Add AI API Key</h3>
              <button type="button" onClick={() => setShowAdd(false)} className="text-slate-400 hover:text-white">
                <X className="h-5 w-5" />
              </button>
            </div>

            <div>
              <label className="mb-1 block text-xs text-slate-300">Label</label>
              <input
                required
                placeholder="e.g. Groq Backup Key"
                value={form.label}
                onChange={(e) => setForm({ ...form, label: e.target.value })}
                className="os-input w-full rounded-xl px-3 py-2 text-xs"
              />
            </div>

            <div className="grid grid-cols-2 gap-2.5">
              <div>
                <label className="mb-1 block text-xs text-slate-300">Provider</label>
                <select
                  value={form.provider}
                  onChange={(e) => handleProviderChange(e.target.value)}
                  className="os-input w-full rounded-xl px-3 py-2 text-xs"
                >
                  {presets.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.label}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-300">Priority (lower = first)</label>
                <input
                  type="number"
                  min={1}
                  max={999}
                  value={form.priority}
                  onChange={(e) => setForm({ ...form, priority: Number(e.target.value) })}
                  className="os-input w-full rounded-xl px-3 py-2 text-xs"
                />
              </div>
            </div>

            <div>
              <label className="mb-1 block text-xs text-slate-300">Base URL (OpenAI-compatible)</label>
              <input
                required
                placeholder="https://api.groq.com/openai/v1"
                value={form.base_url}
                onChange={(e) => setForm({ ...form, base_url: e.target.value })}
                className="os-input w-full rounded-xl px-3 py-2 font-mono text-xs"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs text-slate-300">API Key (encrypted on server)</label>
              <input
                required
                type="password"
                autoComplete="off"
                placeholder={presets.find((p) => p.id === form.provider)?.key_hint || 'Enter API key'}
                value={form.api_key}
                onChange={(e) => setForm({ ...form, api_key: e.target.value })}
                className="os-input w-full rounded-xl px-3 py-2 font-mono text-xs"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs text-slate-300">Default Model (optional — auto-discovered if blank)</label>
              <input
                placeholder="Leave blank for automatic model discovery"
                value={form.default_model}
                onChange={(e) => setForm({ ...form, default_model: e.target.value })}
                className="os-input w-full rounded-xl px-3 py-2 font-mono text-xs"
              />
            </div>

            <label className="flex cursor-pointer items-center gap-2 text-xs text-slate-300">
              <input
                type="checkbox"
                checked={form.is_default}
                onChange={(e) => setForm({ ...form, is_default: e.target.checked })}
                className="accent-cyan-400"
              />
              Set as Primary key (tried first)
            </label>

            {formError && <p className="text-xs text-rose-400">{formError}</p>}

            <button type="submit" disabled={saving} className="os-btn-primary w-full rounded-xl py-2.5 text-xs">
              {saving ? 'Encrypting & Saving...' : 'Save Encrypted API Key'}
            </button>
          </form>
        </div>
      )}
    </div>
  )
}
