import React, { useEffect, useRef, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import {
  Mic,
  MicOff,
  Paperclip,
  Pause,
  Play,
  Plus,
  Radio,
  RotateCcw,
  Search,
  Send,
  ShieldAlert,
  Square,
  Trash2,
  Volume2,
  VolumeX,
  Wrench,
} from 'lucide-react'
import { apiRequest, streamChat } from '../services/api'
import { MarkdownRenderer } from '../components/MarkdownRenderer'
import { HighlightedSpeechText } from '../components/HighlightedSpeechText'
import { useVoiceEngine } from '../hooks/useVoiceEngine'
import type { Agent, ChatMessage, Conversation, ToolCallResult } from '../types'

const QUICK_PROMPTS = [
  'List files in sandbox',
  'Calculate statistics for 12, 18, 22, 29, 34, 41',
  'Run python: result = sum(i**2 for i in range(1, 11))',
  'Send an email to team@example.com about launch status',
]

export function ChatPage() {
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const [conversations, setConversations] = useState<Conversation[]>([])
  const [search, setSearch] = useState('')
  const [activeConvId, setActiveConvId] = useState<string | null>(null)
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [agents, setAgents] = useState<Agent[]>([])
  const [selectedAgent, setSelectedAgent] = useState<string>(searchParams.get('agent') || 'AUTO')
  const [input, setInput] = useState('')
  const [streaming, setStreaming] = useState(false)
  const [statusLabel, setStatusLabel] = useState('')
  const [streamingText, setStreamingText] = useState('')
  const [streamingAgents, setStreamingAgents] = useState<string[]>([])
  const [streamingTools, setStreamingTools] = useState<ToolCallResult[]>([])
  const [errorMsg, setErrorMsg] = useState<string | null>(null)
  const [attachments, setAttachments] = useState<Array<{ filename: string; sandbox_path: string }>>([])
  const [autoSendVoice, setAutoSendVoice] = useState(
    () => localStorage.getItem('manu_ai_auto_send_voice') === 'true'
  )
  const [autoSpeakReplies, setAutoSpeakReplies] = useState(
    () => localStorage.getItem('manu_ai_auto_speak_chat') === 'true'
  )

  const voice = useVoiceEngine()
  const abortRef = useRef<AbortController | null>(null)
  const fileRef = useRef<HTMLInputElement | null>(null)
  const bottomRef = useRef<HTMLDivElement | null>(null)
  const baseInputBeforeMicRef = useRef('')

  const toggleAutoSendVoice = (val: boolean) => {
    setAutoSendVoice(val)
    localStorage.setItem('manu_ai_auto_send_voice', String(val))
  }

  const toggleAutoSpeak = (val: boolean) => {
    setAutoSpeakReplies(val)
    localStorage.setItem('manu_ai_auto_speak_chat', String(val))
    if (!val) voice.stopSpeech()
  }

  const loadConversations = async (q = '') => {
    const query = q.trim() ? `?search=${encodeURIComponent(q.trim())}` : ''
    const list = await apiRequest<Conversation[]>(`/conversations${query}`)
    setConversations(list)
    return list
  }

  const loadMessages = async (convId: string) => {
    const list = await apiRequest<ChatMessage[]>(`/conversations/${convId}/messages`)
    setMessages(list)
  }

  useEffect(() => {
    apiRequest<Agent[]>('/agents').then(setAgents).catch(() => {})
    loadConversations().then((list) => {
      if (list.length > 0 && !activeConvId) {
        setActiveConvId(list[0].id)
        loadMessages(list[0].id)
      }
    })
  }, [])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, streamingText, statusLabel])

  const handleNewConversation = async () => {
    voice.stopSpeech()
    setActiveConvId(null)
    setMessages([])
    setErrorMsg(null)
    setStreamingText('')
    setStreamingAgents([])
    setStreamingTools([])
  }

  const handleSelectConversation = async (id: string) => {
    voice.stopSpeech()
    setActiveConvId(id)
    setErrorMsg(null)
    await loadMessages(id)
  }

  const handleDeleteConversation = async (id: string, e: React.MouseEvent) => {
    e.stopPropagation()
    await apiRequest(`/conversations/${id}`, { method: 'DELETE' })
    const updated = await loadConversations(search)
    if (activeConvId === id) {
      if (updated.length > 0) {
        setActiveConvId(updated[0].id)
        loadMessages(updated[0].id)
      } else {
        handleNewConversation()
      }
    }
  }

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (!file) return
    const fd = new FormData()
    fd.append('file', file)
    try {
      const res = await apiRequest<{ filename: string; sandbox_path: string }>('/chat/upload', {
        method: 'POST',
        body: fd,
      })
      setAttachments((prev) => [...prev, { filename: res.filename, sandbox_path: res.sandbox_path }])
    } catch (err: any) {
      setErrorMsg(err?.message || 'File upload failed.')
    } finally {
      if (fileRef.current) fileRef.current.value = ''
    }
  }

  const sendMessage = async (textOverride?: string) => {
    const text = (textOverride ?? input).trim()
    if (!text || streaming) return

    if (voice.isListening) voice.stopListening()
    setInput('')
    setErrorMsg(null)
    setStreaming(true)
    setStreamingText('')
    setStreamingAgents([])
    setStreamingTools([])
    setStatusLabel('MANU analyzing request...')

    const optimisticUser: ChatMessage = {
      id: `temp-${Date.now()}`,
      conversation_id: activeConvId || 'new',
      role: 'user',
      agent_name: 'USER',
      delegated_agents: [],
      content: text,
      tool_calls: [],
      attachments: [...attachments],
      tokens_prompt: 0,
      tokens_completion: 0,
      latency_ms: 0,
      status: 'completed',
      created_at: new Date().toISOString(),
    }
    setMessages((prev) => [...prev, optimisticUser])

    const controller = new AbortController()
    abortRef.current = controller
    const currentAttachments = [...attachments]
    setAttachments([])

    try {
      await streamChat(
        {
          conversation_id: activeConvId,
          message: text,
          agent: selectedAgent,
          model: localStorage.getItem('manu_ai_model') || null,
          attachments: currentAttachments,
        },
        {
          onMeta: (data) => {
            if (data.conversation_id) {
              setActiveConvId(data.conversation_id)
              loadConversations(search)
            }
          },
          onStatus: (data) => setStatusLabel(data.message || 'Processing...'),
          onRouting: (data) => {
            setStreamingAgents(data.agents || [])
            if (data.requires_approval) {
              setStatusLabel('SENTINEL flagged sensitive action — awaiting approval')
            } else {
              setStatusLabel(`Delegated to ${(data.agents || []).join(', ')}`)
            }
          },
          onTool: (tool) => setStreamingTools((prev) => [...prev, tool]),
          onToken: (delta) => setStreamingText((prev) => prev + delta),
          onDone: (data) => {
            if (data.message) {
              setMessages((prev) => [...prev, data.message])
              if (autoSpeakReplies && data.message.content) {
                voice.speak(data.message.content, data.message.id)
              }
            }
            setStreamingText('')
            setStatusLabel('')
            setStreamingAgents([])
            setStreamingTools([])
            loadConversations(search)
          },
          onError: (msg) => {
            setErrorMsg(msg)
            setStatusLabel('')
          },
        },
        controller.signal
      )
    } catch (err: any) {
      if (err?.name !== 'AbortError') {
        setErrorMsg(err?.message || 'Failed to communicate with MANU.')
      } else {
        setStatusLabel('Generation stopped.')
      }
    } finally {
      setStreaming(false)
      abortRef.current = null
    }
  }

  const handleMicToggle = () => {
    if (voice.isListening) {
      voice.stopListening()
      return
    }
    baseInputBeforeMicRef.current = input.trim()
    voice.startListening({
      onInterim: (spoken) => {
        const prefix = baseInputBeforeMicRef.current
        setInput(prefix ? `${prefix} ${spoken}` : spoken)
      },
      onFinal: (spoken) => {
        const prefix = baseInputBeforeMicRef.current
        const combined = prefix ? `${prefix} ${spoken}` : spoken
        setInput(combined)
        if (autoSendVoice && combined.trim()) {
          sendMessage(combined.trim())
        }
      },
    })
  }

  const handleStop = () => {
    abortRef.current?.abort()
    setStreaming(false)
    setStatusLabel('Generation stopped by user.')
  }

  const handleRegenerate = () => {
    const lastUser = [...messages].reverse().find((m) => m.role === 'user')
    if (lastUser) sendMessage(lastUser.content)
  }

  return (
    <div className="mx-auto flex h-[calc(100vh-7.5rem)] max-w-7xl gap-4 overflow-hidden">
      {/* Conversations sidebar */}
      <div className="os-panel hidden w-64 shrink-0 flex-col rounded-2xl p-3 md:flex">
        <button
          type="button"
          onClick={handleNewConversation}
          className="os-btn-primary mb-3 flex w-full items-center justify-center gap-2 rounded-xl py-2 text-xs"
        >
          <Plus className="h-4 w-4" />
          <span>New Conversation</span>
        </button>

        <div className="relative mb-3">
          <Search className="absolute left-3 top-2.5 h-3.5 w-3.5 text-slate-500" />
          <input
            type="text"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value)
              loadConversations(e.target.value)
            }}
            placeholder="Search chats..."
            className="os-input w-full rounded-lg py-1.5 pl-8 pr-2.5 text-xs"
          />
        </div>

        <div className="flex-1 space-y-1 overflow-y-auto">
          {conversations.length === 0 ? (
            <p className="py-6 text-center text-xs text-slate-500">No conversations yet.</p>
          ) : (
            conversations.map((c) => (
              <div
                key={c.id}
                onClick={() => handleSelectConversation(c.id)}
                className={`group flex cursor-pointer items-center justify-between gap-2 rounded-xl px-3 py-2 text-xs transition ${
                  c.id === activeConvId
                    ? 'border border-cyan-500/25 bg-cyan-500/12 text-cyan-200'
                    : 'border border-transparent text-slate-400 hover:bg-slate-800/50 hover:text-slate-100'
                }`}
              >
                <span className="truncate">{c.title}</span>
                <button
                  type="button"
                  onClick={(e) => handleDeleteConversation(c.id, e)}
                  className="opacity-0 transition hover:text-rose-400 group-hover:opacity-100"
                  title="Delete conversation"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ))
          )}
        </div>
      </div>

      {/* Main chat pane */}
      <div className="os-panel flex min-w-0 flex-1 flex-col overflow-hidden rounded-2xl">
        {/* Top bar */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-sky-500/12 px-4 py-3">
          <div className="flex items-center gap-2.5">
            <img
              src="/manu-ai-icon.jpg"
              alt="MANU AI"
              className="h-8 w-8 shrink-0 rounded-lg object-cover ring-1 ring-cyan-400/50"
            />
            <div>
              <div className="font-display text-sm font-semibold text-white">MANU Console</div>
              <div className="text-[11px] text-slate-400">
                Single-point orchestrator · {agents.filter((a) => a.is_enabled).length} active agents
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => toggleAutoSpeak(!autoSpeakReplies)}
              className={`flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-[11px] transition ${
                autoSpeakReplies
                  ? 'border-cyan-400/35 bg-cyan-500/15 text-cyan-300'
                  : 'border-slate-800 bg-slate-900/50 text-slate-400 hover:text-white'
              }`}
              title="Automatically read MANU replies aloud"
            >
              {autoSpeakReplies ? <Volume2 className="h-3.5 w-3.5" /> : <VolumeX className="h-3.5 w-3.5" />}
              <span className="hidden sm:inline">Auto-speak</span>
            </button>

            <button
              type="button"
              onClick={() => navigate('/voice')}
              className="os-btn-ghost flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-[11px] text-cyan-300"
              title="Open full-screen NOVA Voice Assistant"
            >
              <Radio className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Voice Mode</span>
            </button>

            <select
              value={selectedAgent}
              onChange={(e) => setSelectedAgent(e.target.value)}
              className="os-input rounded-lg px-2.5 py-1.5 font-mono text-xs text-cyan-300"
            >
              <option value="AUTO">AUTO (MANU chooses)</option>
              {agents.map((a) => (
                <option key={a.code} value={a.code}>
                  {a.code} — {a.role_title.split(' ')[0]}
                </option>
              ))}
            </select>
          </div>
        </div>

        {/* Message feed */}
        <div className="flex-1 space-y-4 overflow-y-auto p-4 sm:p-6">
          {messages.length === 0 && !streaming && (
            <div className="mx-auto flex max-w-xl flex-col items-center py-3 text-center">
              <img
                src="/manu-ai-avatar.jpg"
                alt="Hello! I'm Manu AI"
                className="mb-3 h-28 w-28 rounded-3xl object-cover ring-2 ring-cyan-400/50 shadow-[0_0_30px_rgba(0,212,255,0.28)]"
              />
              <h2 className="font-display text-xl font-bold text-white">
                How can MANU assist you today?
              </h2>
              <p className="mt-2 text-xs leading-relaxed text-slate-400">
                Type or tap the microphone button below to speak directly to MANU. Commands are
                routed to specialist agents, validated by SENTINEL, and executed on connected MCP tools.
              </p>
              <div className="mt-6 grid w-full gap-2 sm:grid-cols-2">
                {QUICK_PROMPTS.map((q) => (
                  <button
                    key={q}
                    type="button"
                    onClick={() => sendMessage(q)}
                    className="os-panel-interactive rounded-xl p-3 text-left text-xs text-slate-300"
                  >
                    {q}
                  </button>
                ))}
              </div>
            </div>
          )}

          {messages.map((msg) => {
            const isSpeakingThis = voice.activeSpeechId === msg.id && voice.playbackState !== 'idle'
            return (
              <div
                key={msg.id}
                className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}
              >
                <div
                  className={`max-w-[85%] rounded-2xl px-4 py-3 ${
                    msg.role === 'user'
                      ? 'border border-cyan-400/25 bg-gradient-to-br from-sky-600/40 to-cyan-600/30 text-slate-100'
                      : 'border border-slate-800/90 bg-[#060c18]/90 text-slate-200'
                  }`}
                >
                  {msg.role === 'assistant' && (
                    <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-[11px]">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="flex items-center gap-1.5 font-display font-semibold text-cyan-300">
                          <img
                            src="/manu-ai-icon.jpg"
                            alt="MANU"
                            className="h-5 w-5 rounded-md object-cover ring-1 ring-cyan-400/45"
                          />
                          MANU
                        </span>
                        {msg.delegated_agents?.map((code) => (
                          <span
                            key={code}
                            className="rounded-md border border-sky-500/25 bg-sky-500/10 px-1.5 py-0.5 font-mono text-[10px] text-sky-300"
                          >
                            {code}
                          </span>
                        ))}
                        {msg.latency_ms > 0 && (
                          <span className="font-mono text-[10px] text-slate-500">
                            {msg.latency_ms.toFixed(0)} ms
                          </span>
                        )}
                        {msg.model_used && (
                          <span className="font-mono text-[10px] text-slate-500">{msg.model_used}</span>
                        )}
                      </div>

                      {/* Per-message TTS Play / Pause / Resume / Stop controls */}
                      {voice.capabilities.hasSpeechSynthesis && msg.content && (
                        <div className="flex items-center gap-1">
                          {!isSpeakingThis ? (
                            <button
                              type="button"
                              onClick={() => voice.speak(msg.content, msg.id)}
                              className="flex items-center gap-1 rounded-md border border-slate-800 bg-slate-900/70 px-1.5 py-0.5 text-[10px] text-slate-300 hover:border-cyan-500/40 hover:text-cyan-300"
                              title="Play response aloud"
                            >
                              <Play className="h-3 w-3" />
                              Play
                            </button>
                          ) : (
                            <>
                              {voice.playbackState === 'speaking' ? (
                                <button
                                  type="button"
                                  onClick={voice.pauseSpeech}
                                  className="flex items-center gap-1 rounded-md border border-cyan-500/35 bg-cyan-500/15 px-1.5 py-0.5 text-[10px] text-cyan-200"
                                  title="Pause"
                                >
                                  <Pause className="h-3 w-3" />
                                  Pause
                                </button>
                              ) : (
                                <button
                                  type="button"
                                  onClick={voice.resumeSpeech}
                                  className="flex items-center gap-1 rounded-md border border-cyan-500/35 bg-cyan-500/15 px-1.5 py-0.5 text-[10px] text-cyan-200"
                                  title="Resume"
                                >
                                  <Play className="h-3 w-3" />
                                  Resume
                                </button>
                              )}
                              <button
                                type="button"
                                onClick={voice.stopSpeech}
                                className="flex items-center gap-1 rounded-md border border-rose-500/35 bg-rose-500/15 px-1.5 py-0.5 text-[10px] text-rose-300"
                                title="Stop speech"
                              >
                                <Square className="h-2.5 w-2.5 fill-current" />
                                Stop
                              </button>
                            </>
                          )}
                        </div>
                      )}
                    </div>
                  )}

                  {msg.role === 'user' ? (
                    <div className="whitespace-pre-wrap text-sm">{msg.content}</div>
                  ) : isSpeakingThis && voice.highlight?.id === msg.id ? (
                    <div className="rounded-xl border border-cyan-500/20 bg-cyan-500/5 p-3">
                      <HighlightedSpeechText highlight={voice.highlight} />
                    </div>
                  ) : (
                    <MarkdownRenderer content={msg.content} />
                  )}

                  {msg.tool_calls && msg.tool_calls.length > 0 && (
                    <div className="mt-3 space-y-1.5 border-t border-slate-800/80 pt-2.5">
                      {msg.tool_calls.map((t, idx) => (
                        <div
                          key={`${t.tool}-${idx}`}
                          className="flex items-center justify-between gap-2 rounded-lg bg-slate-900/70 px-2.5 py-1.5 text-[11px]"
                        >
                          <div className="flex items-center gap-2 text-slate-300">
                            <Wrench className="h-3.5 w-3.5 text-cyan-400" />
                            <span className="font-mono">{t.tool}</span>
                            <span className="text-slate-500">({t.server})</span>
                          </div>
                          <span
                            className={`font-mono text-[10px] uppercase ${
                              t.status === 'succeeded'
                                ? 'text-emerald-400'
                                : t.status === 'awaiting_approval'
                                ? 'text-amber-400'
                                : 'text-rose-400'
                            }`}
                          >
                            {t.status}
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            )
          })}

          {/* Live streaming bubble */}
          {streaming && (
            <div className="flex justify-start">
              <div className="max-w-[85%] rounded-2xl border border-cyan-500/25 bg-[#060c18]/95 px-4 py-3">
                <div className="mb-2 flex flex-wrap items-center gap-2 text-[11px]">
                  <span className="font-display font-semibold text-cyan-300">MANU</span>
                  {streamingAgents.map((a) => (
                    <span
                      key={a}
                      className="rounded-md bg-cyan-500/15 px-1.5 py-0.5 font-mono text-[10px] text-cyan-300"
                    >
                      {a}
                    </span>
                  ))}
                  {statusLabel && <span className="text-slate-400">{statusLabel}</span>}
                </div>
                {streamingTools.length > 0 && (
                  <div className="mb-2 space-y-1 text-[11px]">
                    {streamingTools.map((t, i) => (
                      <div key={i} className="flex items-center gap-2 text-teal-300">
                        <Wrench className="h-3 w-3" />
                        <span className="font-mono">
                          {t.tool} — {t.status}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
                {streamingText ? (
                  <MarkdownRenderer content={streamingText} />
                ) : (
                  <div className="flex items-center gap-1.5 py-1 text-xs text-slate-400">
                    <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-cyan-400" />
                    <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-cyan-400 [animation-delay:150ms]" />
                    <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-cyan-400 [animation-delay:300ms]" />
                  </div>
                )}
              </div>
            </div>
          )}

          {(errorMsg || voice.error) && (
            <div className="flex items-center justify-between gap-3 rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-300">
              <div className="flex items-center gap-2">
                <ShieldAlert className="h-4 w-4 shrink-0" />
                <span>{errorMsg || voice.error}</span>
              </div>
              {errorMsg ? (
                <button
                  type="button"
                  onClick={handleRegenerate}
                  className="rounded-lg bg-rose-500/20 px-2.5 py-1 font-medium hover:bg-rose-500/30"
                >
                  Retry
                </button>
              ) : (
                <button
                  type="button"
                  onClick={() => voice.setError('')}
                  className="rounded-lg bg-rose-500/20 px-2.5 py-1 font-medium hover:bg-rose-500/30"
                >
                  Dismiss
                </button>
              )}
            </div>
          )}
          <div ref={bottomRef} />
        </div>

        {/* Live listening / transcribing status strip */}
        {(voice.isListening || voice.isTranscribing) && (
          <div className="flex items-center justify-between gap-3 border-t border-cyan-500/25 bg-cyan-500/10 px-4 py-2 text-xs text-cyan-200">
            <div className="flex items-center gap-2.5">
              <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-cyan-400 shadow-[0_0_10px_#00d4ff]" />
              <span className="font-medium">
                {voice.isTranscribing
                  ? 'Transcribing audio with Groq Whisper...'
                  : 'Listening — speak English clearly (text appears below to edit before sending)'}
              </span>
            </div>
            <button
              type="button"
              onClick={voice.stopListening}
              className="rounded-lg border border-rose-400/40 bg-rose-500/20 px-2.5 py-1 text-[11px] font-semibold text-rose-200 hover:bg-rose-500/30"
            >
              Stop Mic
            </button>
          </div>
        )}

        {/* Attachments strip */}
        {attachments.length > 0 && (
          <div className="flex flex-wrap gap-2 border-t border-slate-800/70 px-4 py-2">
            {attachments.map((att, idx) => (
              <span
                key={idx}
                className="flex items-center gap-1.5 rounded-lg border border-cyan-500/25 bg-cyan-500/10 px-2.5 py-1 text-[11px] text-cyan-200"
              >
                <Paperclip className="h-3 w-3" />
                {att.filename}
              </span>
            ))}
          </div>
        )}

        {/* Composer */}
        <div className="border-t border-sky-500/12 p-3 sm:p-4">
          <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400">
            <label className="flex cursor-pointer items-center gap-1.5 hover:text-slate-200">
              <input
                type="checkbox"
                checked={autoSendVoice}
                onChange={(e) => toggleAutoSendVoice(e.target.checked)}
                className="accent-cyan-400"
              />
              <span>Auto-send voice command when speaking finishes</span>
            </label>
            <div className="flex items-center gap-2">
              <span className="font-mono text-[10px] text-slate-500">
                STT: {voice.sttEngine === 'whisper' ? 'Groq Whisper HD' : 'Browser Live'}
              </span>
            </div>
          </div>

          <div className="flex items-end gap-2">
            <input ref={fileRef} type="file" onChange={handleFileUpload} className="hidden" />
            <button
              type="button"
              onClick={() => fileRef.current?.click()}
              className="os-btn-ghost flex h-10 w-10 shrink-0 items-center justify-center rounded-xl"
              title="Upload file to sandbox"
            >
              <Paperclip className="h-4 w-4" />
            </button>

            {/* Prominent Animated Microphone Button */}
            <button
              id="manu-chat-mic"
              type="button"
              onClick={handleMicToggle}
              disabled={voice.isTranscribing}
              title={voice.isListening ? 'Stop microphone' : 'Speak to MANU'}
              className={`relative flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border transition ${
                voice.isListening
                  ? 'border-cyan-300 bg-cyan-500/25 text-cyan-200 shadow-[0_0_20px_rgba(0,212,255,0.5)]'
                  : 'border-sky-500/30 bg-slate-900/75 text-cyan-400 hover:border-cyan-400 hover:bg-cyan-500/15'
              }`}
            >
              {voice.isListening && (
                <span className="voice-ring pointer-events-none absolute inset-0 rounded-xl border-2 border-cyan-400/70" />
              )}
              {voice.isListening ? <MicOff className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
            </button>

            <textarea
              id="manu-chat-input"
              rows={1}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault()
                  sendMessage()
                }
              }}
              placeholder="Command MANU — type or tap mic to speak..."
              className="os-input max-h-36 min-h-10 flex-1 resize-none rounded-xl px-3.5 py-2.5 text-sm"
            />
            {messages.length > 0 && !streaming && (
              <button
                type="button"
                onClick={handleRegenerate}
                className="os-btn-ghost flex h-10 w-10 shrink-0 items-center justify-center rounded-xl"
                title="Regenerate last response"
              >
                <RotateCcw className="h-4 w-4" />
              </button>
            )}
            {streaming ? (
              <button
                type="button"
                onClick={handleStop}
                className="flex h-10 shrink-0 items-center gap-1.5 rounded-xl border border-rose-500/40 bg-rose-500/15 px-3.5 text-xs font-semibold text-rose-300 hover:bg-rose-500/25"
              >
                <Square className="h-3.5 w-3.5 fill-current" />
                <span>Stop</span>
              </button>
            ) : (
              <button
                id="manu-chat-send"
                type="button"
                disabled={!input.trim()}
                onClick={() => sendMessage()}
                className="os-btn-primary flex h-10 shrink-0 items-center gap-1.5 rounded-xl px-4 text-xs"
              >
                <Send className="h-3.5 w-3.5" />
                <span>Send</span>
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
