import React, { useEffect, useState } from 'react'
import { Play, Plug, Plus, RefreshCw, Shield, Unplug, X } from 'lucide-react'
import { apiRequest } from '../services/api'
import type { MCPServer, ToolExecution } from '../types'

const STATUS_BADGE: Record<string, string> = {
  connected: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  disconnected: 'bg-slate-700/40 text-slate-300 border-slate-600/40',
  unconfigured: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
  error: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
}

export function MCPPage() {
  const [servers, setServers] = useState<MCPServer[]>([])
  const [executions, setExecutions] = useState<ToolExecution[]>([])
  const [probingId, setProbingId] = useState<string | null>(null)
  const [showAdd, setShowAdd] = useState(false)
  const [newName, setNewName] = useState('')
  const [newSlug, setNewSlug] = useState('')
  const [newUrl, setNewUrl] = useState('')
  const [newDesc, setNewDesc] = useState('')
  const [runnerTarget, setRunnerTarget] = useState<{ server: MCPServer; tool: any } | null>(null)
  const [runnerArgs, setRunnerArgs] = useState('{}')
  const [runnerResult, setRunnerResult] = useState<any>(null)
  const [running, setRunning] = useState(false)
  const [errorMsg, setErrorMsg] = useState('')

  const loadData = async () => {
    const [s, e] = await Promise.all([
      apiRequest<MCPServer[]>('/mcp/servers'),
      apiRequest<ToolExecution[]>('/mcp/executions?limit=30'),
    ])
    setServers(s)
    setExecutions(e)
  }

  useEffect(() => {
    loadData()
  }, [])

  const connectServer = async (id: string) => {
    setProbingId(id)
    try {
      await apiRequest(`/mcp/servers/${id}/connect`, { method: 'POST' })
      await loadData()
    } finally {
      setProbingId(null)
    }
  }

  const disconnectServer = async (id: string) => {
    await apiRequest(`/mcp/servers/${id}/disconnect`, { method: 'POST' })
    await loadData()
  }

  const updatePermission = async (id: string, level: string) => {
    await apiRequest(`/mcp/servers/${id}`, {
      method: 'PATCH',
      body: JSON.stringify({ permission_level: level }),
    })
    await loadData()
  }

  const addServer = async (e: React.FormEvent) => {
    e.preventDefault()
    setErrorMsg('')
    try {
      await apiRequest('/mcp/servers', {
        method: 'POST',
        body: JSON.stringify({
          name: newName,
          slug: newSlug.toLowerCase().replace(/[^a-z0-9_-]/g, '_'),
          endpoint_url: newUrl,
          description: newDesc,
          transport: 'http',
          permission_level: 'ask',
        }),
      })
      setShowAdd(false)
      setNewName('')
      setNewSlug('')
      setNewUrl('')
      setNewDesc('')
      await loadData()
    } catch (err: any) {
      setErrorMsg(err?.message || 'Failed to add MCP server.')
    }
  }

  const runTool = async () => {
    if (!runnerTarget) return
    setRunning(true)
    setRunnerResult(null)
    try {
      const parsedArgs = JSON.parse(runnerArgs || '{}')
      const res = await apiRequest<ToolExecution>(`/mcp/servers/${runnerTarget.server.id}/execute`, {
        method: 'POST',
        body: JSON.stringify({
          tool_name: runnerTarget.tool.name,
          args: parsedArgs,
          agent_code: 'MANU',
        }),
      })
      setRunnerResult(res)
      await loadData()
    } catch (err: any) {
      setRunnerResult({ status: 'failed', error_message: err?.message || 'Invalid JSON arguments.' })
    } finally {
      setRunning(false)
    }
  }

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-display text-2xl font-bold text-white">MCP Integrations</h1>
          <p className="text-sm text-slate-400">
            Manage MCP servers, verify live connections, inspect JSON tool schemas, and enforce permissions.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setShowAdd(true)}
          className="os-btn-primary flex items-center gap-2 rounded-xl px-4 py-2 text-xs"
        >
          <Plus className="h-4 w-4" />
          Add MCP Server
        </button>
      </div>

      {/* Servers grid */}
      <div className="grid gap-4 lg:grid-cols-2">
        {servers.map((srv) => (
          <div key={srv.id} className="os-panel flex flex-col rounded-2xl p-5">
            <div className="flex items-start justify-between gap-3">
              <div>
                <div className="flex items-center gap-2">
                  <Plug className="h-4 w-4 text-cyan-400" />
                  <h2 className="font-display text-base font-semibold text-white">{srv.name}</h2>
                  <span
                    className={`rounded-md border px-2 py-0.5 text-[10px] font-semibold uppercase ${
                      STATUS_BADGE[srv.status] || STATUS_BADGE.disconnected
                    }`}
                  >
                    {srv.status}
                  </span>
                </div>
                <p className="mt-1 text-xs leading-relaxed text-slate-400">{srv.description}</p>
              </div>
              <select
                value={srv.permission_level}
                onChange={(e) => updatePermission(srv.id, e.target.value)}
                className="os-input rounded-lg px-2 py-1 text-[11px] font-medium"
                title="Permission Policy"
              >
                <option value="allow">Allow</option>
                <option value="ask">Ask</option>
                <option value="deny">Deny</option>
              </select>
            </div>

            <div className="mt-3 rounded-xl border border-slate-800/80 bg-[#050a14]/80 px-3 py-2 text-[11px] text-slate-300">
              <div className="flex items-center gap-1.5 text-slate-400">
                <Shield className="h-3 w-3 text-cyan-400" />
                <span>{srv.health_message || 'Not probed yet.'}</span>
              </div>
              {srv.required_env_vars.length > 0 && srv.status === 'unconfigured' && (
                <div className="mt-1 font-mono text-[10px] text-amber-300">
                  Requires: {srv.required_env_vars.join(', ')}
                </div>
              )}
            </div>

            {/* Available tools */}
            <div className="mt-3 space-y-1.5">
              <div className="text-[11px] font-semibold text-slate-400">
                Tools ({srv.available_tools.length})
              </div>
              {srv.available_tools.map((tool) => (
                <div
                  key={tool.name}
                  className="flex items-center justify-between gap-2 rounded-lg border border-slate-800/60 bg-slate-900/40 px-3 py-2 text-xs"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-cyan-300">{tool.name}</span>
                      {tool.sensitive && (
                        <span className="rounded bg-amber-500/20 px-1.5 py-0.5 text-[9px] font-semibold uppercase text-amber-300">
                          Approval
                        </span>
                      )}
                    </div>
                    <p className="truncate text-[11px] text-slate-400">{tool.description}</p>
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      setRunnerTarget({ server: srv, tool })
                      const props = tool.input_schema?.properties || {}
                      const sample: Record<string, any> = {}
                      Object.keys(props).forEach((k) => {
                        sample[k] = props[k].default ?? (props[k].type === 'array' ? [10, 20, 30] : '')
                      })
                      setRunnerArgs(JSON.stringify(sample, null, 2))
                      setRunnerResult(null)
                    }}
                    className="os-btn-ghost flex shrink-0 items-center gap-1 rounded-md px-2 py-1 text-[11px]"
                  >
                    <Play className="h-3 w-3" />
                    Test
                  </button>
                </div>
              ))}
            </div>

            <div className="mt-4 flex gap-2 border-t border-slate-800/80 pt-3">
              <button
                type="button"
                disabled={probingId === srv.id}
                onClick={() => connectServer(srv.id)}
                className="os-btn-ghost flex flex-1 items-center justify-center gap-1.5 rounded-lg py-1.5 text-xs text-cyan-300"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${probingId === srv.id ? 'animate-spin' : ''}`} />
                {probingId === srv.id ? 'Verifying...' : 'Test & Connect'}
              </button>
              {srv.status === 'connected' && (
                <button
                  type="button"
                  onClick={() => disconnectServer(srv.id)}
                  className="os-btn-ghost flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs text-slate-400 hover:text-rose-300"
                >
                  <Unplug className="h-3.5 w-3.5" />
                  Disconnect
                </button>
              )}
            </div>
          </div>
        ))}
      </div>

      {/* Execution History */}
      <div className="os-panel rounded-2xl p-5">
        <h2 className="font-display mb-3 text-base font-semibold text-white">Tool Execution History</h2>
        {executions.length === 0 ? (
          <p className="py-6 text-center text-xs text-slate-500">No tool executions recorded yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 text-slate-400">
                  <th className="pb-2 font-medium">Tool</th>
                  <th className="pb-2 font-medium">Agent</th>
                  <th className="pb-2 font-medium">Status</th>
                  <th className="pb-2 font-medium">Duration</th>
                  <th className="pb-2 font-medium">Result / Error</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {executions.map((ex) => (
                  <tr key={ex.id} className="text-slate-300">
                    <td className="py-2 pr-3 font-mono text-cyan-300">{ex.tool_name}</td>
                    <td className="py-2 pr-3 font-mono">{ex.agent_code}</td>
                    <td className="py-2 pr-3">
                      <span
                        className={`rounded px-1.5 py-0.5 text-[10px] uppercase ${
                          ex.status === 'succeeded'
                            ? 'bg-emerald-500/15 text-emerald-300'
                            : ex.status === 'awaiting_approval'
                            ? 'bg-amber-500/15 text-amber-300'
                            : 'bg-rose-500/15 text-rose-300'
                        }`}
                      >
                        {ex.status.replace('_', ' ')}
                      </span>
                    </td>
                    <td className="py-2 pr-3 font-mono text-slate-400">{ex.duration_ms.toFixed(1)} ms</td>
                    <td className="max-w-xs truncate py-2 text-[11px] text-slate-400">
                      {ex.error_message || JSON.stringify(ex.output_result)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Add Server Modal */}
      {showAdd && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-xs">
          <form onSubmit={addServer} className="os-panel w-full max-w-md space-y-4 rounded-2xl p-6">
            <div className="flex items-center justify-between">
              <h2 className="font-display text-lg font-bold text-white">Add MCP Server</h2>
              <button type="button" onClick={() => setShowAdd(false)} className="text-slate-400 hover:text-white">
                <X className="h-5 w-5" />
              </button>
            </div>
            <input
              required
              placeholder="Server Name (e.g. Notion MCP)"
              value={newName}
              onChange={(e) => {
                setNewName(e.target.value)
                if (!newSlug) setNewSlug(e.target.value.toLowerCase().replace(/[^a-z0-9]+/g, '_'))
              }}
              className="os-input w-full rounded-xl px-3 py-2 text-xs"
            />
            <input
              required
              placeholder="Slug (e.g. notion_mcp)"
              value={newSlug}
              onChange={(e) => setNewSlug(e.target.value)}
              className="os-input w-full rounded-xl px-3 py-2 font-mono text-xs"
            />
            <input
              placeholder="Endpoint URL (https://...)"
              value={newUrl}
              onChange={(e) => setNewUrl(e.target.value)}
              className="os-input w-full rounded-xl px-3 py-2 text-xs"
            />
            <textarea
              rows={2}
              placeholder="Description"
              value={newDesc}
              onChange={(e) => setNewDesc(e.target.value)}
              className="os-input w-full rounded-xl px-3 py-2 text-xs"
            />
            {errorMsg && <p className="text-xs text-rose-400">{errorMsg}</p>}
            <button type="submit" className="os-btn-primary w-full rounded-xl py-2 text-xs">
              Register MCP Server
            </button>
          </form>
        </div>
      )}

      {/* Tool Runner Modal */}
      {runnerTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-xs">
          <div className="os-panel w-full max-w-lg space-y-4 rounded-2xl p-6">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="font-display text-base font-bold text-white">
                  Run <span className="font-mono text-cyan-300">{runnerTarget.tool.name}</span>
                </h2>
                <p className="text-xs text-slate-400">{runnerTarget.tool.description}</p>
              </div>
              <button type="button" onClick={() => setRunnerTarget(null)} className="text-slate-400 hover:text-white">
                <X className="h-5 w-5" />
              </button>
            </div>
            <div>
              <label className="mb-1 block text-xs text-slate-300">JSON Arguments</label>
              <textarea
                rows={5}
                value={runnerArgs}
                onChange={(e) => setRunnerArgs(e.target.value)}
                className="os-input w-full rounded-xl p-3 font-mono text-xs"
              />
            </div>
            <button
              type="button"
              disabled={running}
              onClick={runTool}
              className="os-btn-primary w-full rounded-xl py-2 text-xs"
            >
              {running ? 'Executing...' : 'Execute Tool'}
            </button>
            {runnerResult && (
              <pre className="max-h-56 overflow-auto rounded-xl border border-slate-800 bg-[#04070d] p-3 font-mono text-[11px] text-slate-200">
                {JSON.stringify(runnerResult, null, 2)}
              </pre>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
