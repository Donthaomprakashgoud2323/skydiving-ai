import React, { useEffect, useState } from 'react'
import { CheckCircle2, LogOut, Palette, Save, Shield, Sparkles, XCircle } from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { apiRequest } from '../services/api'
import { AIKeysManager } from '../components/AIKeysManager'
import type { PendingApproval } from '../types'

const THEMES = [
  { id: 'dark-cyan', label: 'Cyber Cyan', accent: '#00d4ff', blue: '#0ea5e9', bg: '#05080f' },
  { id: 'deep-ocean', label: 'Deep Ocean', accent: '#38bdf8', blue: '#0284c7', bg: '#040a14' },
  { id: 'teal-matrix', label: 'Teal Matrix', accent: '#2dd4bf', blue: '#14b8a6', bg: '#040d0f' },
]

export function applyTheme(themeId: string) {
  const t = THEMES.find((x) => x.id === themeId) || THEMES[0]
  document.documentElement.style.setProperty('--accent-cyan', t.accent)
  document.documentElement.style.setProperty('--accent-blue', t.blue)
  document.documentElement.style.setProperty('--bg-void', t.bg)
  localStorage.setItem('skydiving_theme', t.id)
}

export function SettingsPage() {
  const { user, refreshUser, logout } = useAuth()
  const [username, setUsername] = useState(user?.username || '')
  const [theme, setTheme] = useState(
    () => user?.preferences?.theme || localStorage.getItem('skydiving_theme') || 'dark-cyan'
  )
  const [voiceRate, setVoiceRate] = useState(Number(user?.preferences?.voice_rate ?? 1.0))
  const [autoMemory, setAutoMemory] = useState(Boolean(user?.preferences?.auto_save_memory ?? true))
  const [requireApproval, setRequireApproval] = useState(
    Boolean(user?.preferences?.require_approval_sensitive ?? true)
  )
  const [models, setModels] = useState<string[]>([])
  const [selectedModel, setSelectedModel] = useState<string>('')
  const [activeModel, setActiveModel] = useState<string>('')
  const [envStatus, setEnvStatus] = useState<Record<string, any>>({})
  const [approvals, setApprovals] = useState<PendingApproval[]>([])
  const [savedMsg, setSavedMsg] = useState('')

  const loadSettings = async () => {
    const [s, a, mod] = await Promise.all([
      apiRequest('/settings'),
      apiRequest<PendingApproval[]>('/approvals'),
      apiRequest('/models').catch(() => ({ models: [], active_model: '' })),
    ])
    setEnvStatus(s.env_status || {})
    setApprovals(a)
    setModels(mod.models || [])
    setActiveModel(mod.active_model || '')
    const savedModel = s.ai_config?.value?.model || localStorage.getItem('skydiving_ai_model') || ''
    setSelectedModel(savedModel)
  }

  useEffect(() => {
    loadSettings()
  }, [])

  const saveProfile = async (e: React.FormEvent) => {
    e.preventDefault()
    applyTheme(theme)
    if (selectedModel) {
      localStorage.setItem('skydiving_ai_model', selectedModel)
    } else {
      localStorage.removeItem('skydiving_ai_model')
    }
    await Promise.all([
      apiRequest('/auth/me', {
        method: 'PATCH',
        body: JSON.stringify({
          username,
          preferences: {
            theme,
            voice_rate: voiceRate,
            auto_save_memory: autoMemory,
            require_approval_sensitive: requireApproval,
          },
        }),
      }),
      apiRequest('/settings/ai_config', {
        method: 'PUT',
        body: JSON.stringify({
          category: 'ai',
          value: {
            provider: envStatus.ai_provider || 'groq',
            base_url: envStatus.ai_base_url || 'https://api.groq.com/openai/v1',
            model: selectedModel,
            stream: true,
          },
        }),
      }),
    ])
    await refreshUser()
    setSavedMsg('Settings saved.')
    setTimeout(() => setSavedMsg(''), 2500)
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div>
        <h1 className="font-display text-2xl font-bold text-white">Settings</h1>
        <p className="text-sm text-slate-400">
          Manage your profile, theme, AI model, voice, memory, security policy, and integration status.
        </p>
      </div>

      <form onSubmit={saveProfile} className="os-panel space-y-5 rounded-2xl p-6">
        <h2 className="font-display text-base font-semibold text-white">Profile &amp; Preferences</h2>
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs text-slate-300">Display Name</label>
            <input
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="os-input w-full rounded-xl px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs text-slate-300">Email (read-only)</label>
            <input
              disabled
              value={user?.email || ''}
              className="os-input w-full cursor-not-allowed rounded-xl px-3 py-2 text-sm opacity-60"
            />
          </div>
        </div>

        {/* Theme Selection */}
        <div className="border-t border-slate-800 pt-4">
          <div className="mb-2 flex items-center gap-2 text-xs font-medium text-slate-300">
            <Palette className="h-4 w-4 text-cyan-400" />
            <span>Interface Theme</span>
          </div>
          <div className="grid grid-cols-3 gap-2.5">
            {THEMES.map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => {
                  setTheme(t.id)
                  applyTheme(t.id)
                }}
                className={`flex items-center gap-2.5 rounded-xl border p-3 text-xs transition ${
                  theme === t.id
                    ? 'border-cyan-400/50 bg-cyan-500/12 text-white'
                    : 'border-slate-800 bg-slate-900/50 text-slate-400 hover:text-white'
                }`}
              >
                <span
                  className="h-4 w-4 shrink-0 rounded-full ring-2 ring-white/15"
                  style={{ background: t.accent }}
                />
                <span>{t.label}</span>
              </button>
            ))}
          </div>
        </div>

        {/* Dynamic AI Model Selection */}
        <div className="border-t border-slate-800 pt-4">
          <div className="mb-2 flex items-center gap-2 text-xs font-medium text-slate-300">
            <Sparkles className="h-4 w-4 text-cyan-400" />
            <span>AI Model Selection ({envStatus.ai_provider || 'groq'})</span>
          </div>
          <select
            value={selectedModel}
            onChange={(e) => setSelectedModel(e.target.value)}
            className="os-input w-full rounded-xl px-3 py-2 font-mono text-xs text-cyan-200"
          >
            <option value="">
              Auto-discover best active model {activeModel ? `(currently: ${activeModel})` : ''}
            </option>
            {models.map((m) => (
              <option key={m} value={m}>
                {m}
              </option>
            ))}
          </select>
        </div>

        <div className="space-y-3 border-t border-slate-800 pt-4 text-xs text-slate-300">
          <div className="flex items-center justify-between">
            <span>Voice Speech Rate</span>
            <div className="flex items-center gap-2">
              <input
                type="range"
                min="0.7"
                max="1.5"
                step="0.1"
                value={voiceRate}
                onChange={(e) => setVoiceRate(Number(e.target.value))}
                className="accent-cyan-400"
              />
              <span className="font-mono text-cyan-300">{voiceRate.toFixed(1)}x</span>
            </div>
          </div>

          <label className="flex cursor-pointer items-center justify-between">
            <span>Allow CORTEX automatic context memory retrieval</span>
            <input
              type="checkbox"
              checked={autoMemory}
              onChange={(e) => setAutoMemory(e.target.checked)}
              className="h-4 w-4 accent-cyan-400"
            />
          </label>

          <label className="flex cursor-pointer items-center justify-between">
            <span>Require SENTINEL approval before sensitive actions</span>
            <input
              type="checkbox"
              checked={requireApproval}
              onChange={(e) => setRequireApproval(e.target.checked)}
              className="h-4 w-4 accent-cyan-400"
            />
          </label>
        </div>

        <div className="flex items-center gap-3">
          <button type="submit" className="os-btn-primary flex items-center gap-2 rounded-xl px-5 py-2 text-xs">
            <Save className="h-4 w-4" />
            Save Settings
          </button>
          {savedMsg && <span className="text-xs text-emerald-400">{savedMsg}</span>}
        </div>
      </form>

      {/* Multi-API Key Pool */}
      <AIKeysManager onChanged={loadSettings} />

      {/* Server-side Env Checklist (Never reveals secrets!) */}
      <div className="os-panel rounded-2xl p-6">
        <div className="mb-3 flex items-center gap-2">
          <Shield className="h-4 w-4 text-teal-400" />
          <h2 className="font-display text-base font-semibold text-white">
            Environment &amp; Integration Status
          </h2>
        </div>
        <p className="mb-4 text-xs text-slate-400">
          API keys are stored exclusively on the backend in <code className="font-mono">backend/.env</code> and never exposed to the browser.
        </p>
        <div className="grid gap-2.5 text-xs sm:grid-cols-2">
          {[
            ['AI Provider Key (GROQ_API_KEY)', envStatus.ai_key_configured],
            ['GitHub Token (GITHUB_TOKEN)', envStatus.github_configured],
            ['Gmail OAuth Credentials', envStatus.gmail_configured],
            ['Google Calendar Credentials', envStatus.gcal_configured],
            ['PostgreSQL MCP URL', envStatus.postgres_configured],
          ].map(([label, ok]) => (
            <div
              key={String(label)}
              className="flex items-center justify-between rounded-xl border border-slate-800 bg-slate-900/50 px-3.5 py-2.5"
            >
              <span className="text-slate-300">{label}</span>
              {ok ? (
                <span className="flex items-center gap-1 text-emerald-400">
                  <CheckCircle2 className="h-3.5 w-3.5" /> Set
                </span>
              ) : (
                <span className="flex items-center gap-1 text-slate-500">
                  <XCircle className="h-3.5 w-3.5" /> Missing
                </span>
              )}
            </div>
          ))}
        </div>
      </div>

      {/* Approval History */}
      <div className="os-panel rounded-2xl p-6">
        <h2 className="font-display mb-3 text-base font-semibold text-white">SENTINEL Approval History</h2>
        {approvals.length === 0 ? (
          <p className="text-xs text-slate-500">No approval requests recorded yet.</p>
        ) : (
          <div className="space-y-2 text-xs">
            {approvals.map((a) => (
              <div
                key={a.id}
                className="flex items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-900/40 px-3.5 py-2.5"
              >
                <div className="min-w-0">
                  <div className="font-medium text-slate-200">{a.title}</div>
                  <div className="text-[11px] text-slate-500">
                    {a.agent_code} · {new Date(a.created_at).toLocaleString()}
                  </div>
                </div>
                <span
                  className={`shrink-0 rounded px-2 py-0.5 text-[10px] font-semibold uppercase ${
                    a.status === 'approved'
                      ? 'bg-emerald-500/15 text-emerald-300'
                      : a.status === 'rejected'
                      ? 'bg-rose-500/15 text-rose-300'
                      : 'bg-amber-500/15 text-amber-300'
                  }`}
                >
                  {a.status}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>

      <button
        type="button"
        onClick={logout}
        className="flex items-center gap-2 rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-2 text-xs font-medium text-rose-300 hover:bg-rose-500/20"
      >
        <LogOut className="h-4 w-4" />
        Sign out of SKYDIVING AI
      </button>
    </div>
  )
}
