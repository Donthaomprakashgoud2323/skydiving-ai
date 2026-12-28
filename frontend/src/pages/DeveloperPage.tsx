import React, { useEffect, useState } from 'react'
import { Activity, Download, ExternalLink, RefreshCw, Server, Terminal } from 'lucide-react'
import { apiRequest, getStoredToken } from '../services/api'
import { AIKeysManager } from '../components/AIKeysManager'
import type { AuditLogItem } from '../types'

export function DeveloperPage() {
  const [health, setHealth] = useState<any>(null)
  const [metrics, setMetrics] = useState<any>(null)
  const [modelsInfo, setModelsInfo] = useState<any>(null)
  const [logs, setLogs] = useState<AuditLogItem[]>([])
  const [levelFilter, setLevelFilter] = useState('')
  const [refreshing, setRefreshing] = useState(false)
  const [downloading, setDownloading] = useState(false)

  const handleDownloadProject = async () => {
    setDownloading(true)
    try {
      const token = getStoredToken()
      const resp = await fetch('/api/export/project', {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      })
      if (!resp.ok) throw new Error(`Download failed (HTTP ${resp.status})`)
      const blob = await resp.blob()
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = 'skydiving-ai.zip'
      document.body.appendChild(a)
      a.click()
      a.remove()
      URL.revokeObjectURL(url)
    } catch (err) {
      console.error(err)
    } finally {
      setDownloading(false)
    }
  }

  const loadAll = async (level = levelFilter) => {
    setRefreshing(true)
    try {
      const [h, m, mod, l] = await Promise.all([
        apiRequest('/health'),
        apiRequest('/metrics'),
        apiRequest('/models'),
        apiRequest<AuditLogItem[]>(`/audit-logs?limit=60${level ? `&level=${level}` : ''}`),
      ])
      setHealth(h)
      setMetrics(m)
      setModelsInfo(mod)
      setLogs(l)
    } finally {
      setRefreshing(false)
    }
  }

  useEffect(() => {
    loadAll()
  }, [])

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-display text-2xl font-bold text-white">Developer Center</h1>
          <p className="text-sm text-slate-400">
            API health, dynamic AI model discovery, system telemetry, and live audit logs.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            disabled={downloading}
            onClick={handleDownloadProject}
            className="os-btn-ghost flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs text-cyan-300"
          >
            <Download className="h-3.5 w-3.5" />
            {downloading ? 'Packaging...' : 'Download Project (.zip)'}
          </button>
          <a
            href="/docs"
            target="_blank"
            rel="noreferrer"
            className="os-btn-ghost flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs"
          >
            <ExternalLink className="h-3.5 w-3.5" />
            FastAPI Swagger
          </a>
          <button
            type="button"
            onClick={() => loadAll()}
            className="os-btn-primary flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${refreshing ? 'animate-spin' : ''}`} />
            Refresh
          </button>
        </div>
      </div>

      {/* Health & System Telemetry */}
      <div className="grid gap-4 md:grid-cols-3">
        <div className="os-panel rounded-2xl p-5">
          <div className="mb-2 flex items-center gap-2 text-xs text-slate-400">
            <Server className="h-4 w-4 text-emerald-400" />
            Backend API Health
          </div>
          <div className="font-display text-xl font-bold uppercase text-emerald-400">
            {health?.status || '—'}
          </div>
          <div className="mt-2 space-y-1 font-mono text-[11px] text-slate-400">
            <div>Database: {health?.database}</div>
            <div>Version: {health?.version}</div>
            <div>Uptime: {health?.uptime_seconds}s</div>
          </div>
        </div>

        <div className="os-panel rounded-2xl p-5">
          <div className="mb-2 flex items-center gap-2 text-xs text-slate-400">
            <Activity className="h-4 w-4 text-cyan-400" />
            System Resources
          </div>
          <div className="space-y-1.5 font-mono text-xs text-slate-200">
            <div>CPU: {metrics?.system?.cpu_percent ?? 0}%</div>
            <div>
              RAM: {metrics?.system?.memory_used_mb ?? 0} / {metrics?.system?.memory_total_mb ?? 0} MB (
              {metrics?.system?.memory_percent ?? 0}%)
            </div>
            <div>Disk: {metrics?.system?.disk_percent ?? 0}%</div>
            <div className="text-slate-400">Python {metrics?.system?.python_version}</div>
          </div>
        </div>

        <div className="os-panel rounded-2xl p-5">
          <div className="mb-2 flex items-center gap-2 text-xs text-slate-400">
            <Terminal className="h-4 w-4 text-sky-400" />
            AI Provider Status
          </div>
          <div className="font-display text-lg font-bold uppercase text-white">
            {modelsInfo?.provider || health?.ai_provider || 'groq'}
          </div>
          <div className="mt-2 text-xs text-slate-400">
            {modelsInfo?.configured ? (
              <div className="space-y-1">
                <div className="text-emerald-300">API key configured</div>
                <div className="font-mono text-[11px]">
                  Active: {modelsInfo.active_model || 'auto'} ({modelsInfo.models?.length || 0} models available)
                </div>
              </div>
            ) : (
              <div className="text-amber-300">
                Not configured. Set <code className="font-mono">GROQ_API_KEY</code> in{' '}
                <code className="font-mono">backend/.env</code>.
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Multi-API Key Pool */}
      <AIKeysManager onChanged={() => loadAll()} />

      {/* Audit & Agent Logs */}
      <div className="os-panel rounded-2xl p-5">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-display text-base font-semibold text-white">Backend &amp; Agent Audit Logs</h2>
          <div className="flex gap-1.5">
            {['', 'info', 'security', 'warning', 'error'].map((lv) => (
              <button
                key={lv || 'all'}
                type="button"
                onClick={() => {
                  setLevelFilter(lv)
                  loadAll(lv)
                }}
                className={`rounded-lg px-2.5 py-1 text-[11px] capitalize ${
                  levelFilter === lv
                    ? 'bg-cyan-500/20 text-cyan-300'
                    : 'bg-slate-900/60 text-slate-400 hover:text-white'
                }`}
              >
                {lv || 'all'}
              </button>
            ))}
          </div>
        </div>
        <div className="max-h-96 overflow-y-auto overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-800 text-slate-400">
                <th className="pb-2 font-medium">Time</th>
                <th className="pb-2 font-medium">Actor</th>
                <th className="pb-2 font-medium">Action</th>
                <th className="pb-2 font-medium">Level</th>
                <th className="pb-2 font-medium">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60 font-mono text-[11px]">
              {logs.map((l) => (
                <tr key={l.id} className="text-slate-300">
                  <td className="py-2 pr-3 text-slate-500">
                    {new Date(l.created_at).toLocaleTimeString()}
                  </td>
                  <td className="py-2 pr-3 text-cyan-400">{l.actor}</td>
                  <td className="py-2 pr-3">{l.action}</td>
                  <td className="py-2 pr-3">
                    <span
                      className={`rounded px-1.5 py-0.5 text-[10px] uppercase ${
                        l.level === 'error'
                          ? 'bg-rose-500/15 text-rose-300'
                          : l.level === 'security'
                          ? 'bg-amber-500/15 text-amber-300'
                          : 'bg-slate-800 text-slate-300'
                      }`}
                    >
                      {l.level}
                    </span>
                  </td>
                  <td className="max-w-sm truncate py-2 text-slate-400">
                    {JSON.stringify(l.details)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
