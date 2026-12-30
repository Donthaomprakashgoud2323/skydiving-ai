import React, { useEffect, useRef, useState } from 'react'
import {
  CheckCircle2,
  Mic,
  MicOff,
  Pause,
  Play,
  Send,
  ShieldCheck,
  Square,
  Volume2,
  VolumeX,
  Wifi,
  WifiOff,
  XCircle,
} from 'lucide-react'
import { apiRequest, getStoredToken } from '../services/api'
import { AudioWaveform } from '../components/AudioWaveform'
import { HighlightedSpeechText } from '../components/HighlightedSpeechText'
import { useVoiceEngine } from '../hooks/useVoiceEngine'

interface VoiceTurn {
  id: string
  role: 'user' | 'assistant'
  text: string
  agents?: string[]
  model?: string | null
  latencyMs?: number
  timestamp: string
}

export function VoicePage() {
  const voice = useVoiceEngine()
  const [continuous, setContinuous] = useState(false)
  const [ttsEnabled, setTtsEnabled] = useState(true)
  const [processing, setProcessing] = useState(false)
  const [statusNote, setStatusNote] = useState('')
  const [editableDraft, setEditableDraft] = useState('')
  const [conversationId, setConversationId] = useState<string | null>(null)
  const [turns, setTurns] = useState<VoiceTurn[]>([])
  const [wsConnected, setWsConnected] = useState(false)

  const wsRef = useRef<WebSocket | null>(null)
  const continuousRef = useRef(continuous)
  const ttsEnabledRef = useRef(ttsEnabled)
  const sendCommandRef = useRef<(text: string) => void>(() => {})

  useEffect(() => {
    continuousRef.current = continuous
  }, [continuous])

  useEffect(() => {
    ttsEnabledRef.current = ttsEnabled
  }, [ttsEnabled])

  // Real-time WebSocket connection to /api/voice/ws (with clean REST fallback)
  useEffect(() => {
    const token = getStoredToken()
    if (!token) return
    const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    const wsUrl = `${proto}//${window.location.host}/api/voice/ws?token=${encodeURIComponent(token)}`

    let ws: WebSocket | null = null
    let closed = false

    try {
      ws = new WebSocket(wsUrl)
      wsRef.current = ws

      ws.onopen = () => {
        if (!closed) setWsConnected(true)
      }

      ws.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data)
          if (data.type === 'state') {
            if (data.state === 'thinking') {
              setProcessing(true)
              setStatusNote(data.message || 'MANU thinking...')
            } else if (data.state === 'idle') {
              setProcessing(false)
              setStatusNote('')
            }
          } else if (data.type === 'routing') {
            setStatusNote(`MANU delegated to ${(data.agents || []).join(', ')}...`)
          } else if (data.type === 'response') {
            setProcessing(false)
            setStatusNote('')
            if (data.conversation_id) setConversationId(data.conversation_id)
            const msg = data.message || {}
            const turnId = msg.id || `a-${Date.now()}`
            const display = msg.content || ''
            const speakText = data.speech_text || display
            setTurns((prev) => [
              ...prev,
              {
                id: turnId,
                role: 'assistant',
                text: display,
                agents: msg.delegated_agents || ['MANU'],
                model: msg.model_used,
                latencyMs: msg.latency_ms,
                timestamp: new Date().toLocaleTimeString(),
              },
            ])
            if (ttsEnabledRef.current) {
              voice.speak(speakText, turnId, () => {
                if (continuousRef.current) {
                  beginListening()
                }
              })
            } else if (continuousRef.current) {
              setTimeout(() => {
                if (continuousRef.current) beginListening()
              }, 350)
            }
          } else if (data.type === 'error') {
            setProcessing(false)
            setStatusNote('')
            voice.setError(data.message || 'Voice WebSocket error.')
          }
        } catch {
          // ignore malformed payload
        }
      }

      ws.onclose = () => {
        if (!closed) setWsConnected(false)
      }

      ws.onerror = () => {
        if (!closed) setWsConnected(false)
      }
    } catch {
      setWsConnected(false)
    }

    return () => {
      closed = true
      try {
        ws?.close()
      } catch {
        // ignore
      }
      wsRef.current = null
    }
  }, [])

  const beginListening = () => {
    setEditableDraft('')
    voice.startListening({
      onInterim: (spoken) => setEditableDraft(spoken),
      onFinal: (spoken) => {
        setEditableDraft(spoken)
        if (spoken.trim()) {
          sendCommandRef.current(spoken.trim())
        }
      },
    })
  }

  const sendCommand = async (rawText: string) => {
    const clean = rawText.trim()
    if (!clean) return
    voice.setError('')
    setEditableDraft('')
    setProcessing(true)
    setStatusNote('MANU understanding command...')

    setTurns((prev) => [
      ...prev,
      { id: `u-${Date.now()}`, role: 'user', text: clean, timestamp: new Date().toLocaleTimeString() },
    ])

    // Prefer real-time WebSocket when connected
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(
        JSON.stringify({
          type: 'command',
          text: clean,
          conversation_id: conversationId,
          agent: 'AUTO',
        })
      )
      return
    }

    // REST fallback if WebSocket isn't open
    try {
      const res = await apiRequest<any>('/chat', {
        method: 'POST',
        body: JSON.stringify({
          conversation_id: conversationId,
          message: clean,
          agent: 'AUTO',
          voice_mode: true,
        }),
      })
      if (res.conversation?.id) setConversationId(res.conversation.id)
      const msg = res.assistant_message || {}
      const turnId = msg.id || `a-${Date.now()}`
      const reply = msg.content || 'No response returned.'
      setTurns((prev) => [
        ...prev,
        {
          id: turnId,
          role: 'assistant',
          text: reply,
          agents: msg.delegated_agents || ['MANU'],
          model: msg.model_used,
          latencyMs: msg.latency_ms,
          timestamp: new Date().toLocaleTimeString(),
        },
      ])
      setProcessing(false)
      setStatusNote('')
      if (ttsEnabledRef.current) {
        voice.speak(reply, turnId, () => {
          if (continuousRef.current) beginListening()
        })
      } else if (continuousRef.current) {
        beginListening()
      }
    } catch (err: any) {
      setProcessing(false)
      setStatusNote('')
      voice.setError(err?.message || 'Voice command failed.')
    }
  }

  sendCommandRef.current = sendCommand

  const stopEverything = () => {
    setContinuous(false)
    voice.stopListening()
    voice.stopSpeech()
    setStatusNote('')
  }

  const mode: 'idle' | 'listening' | 'thinking' | 'speaking' = voice.isListening
    ? 'listening'
    : processing || voice.isTranscribing
    ? 'thinking'
    : voice.playbackState === 'speaking'
    ? 'speaking'
    : 'idle'

  const stateBadge = {
    idle: { label: 'IDLE · READY', color: 'border-slate-700 bg-slate-900/70 text-slate-300' },
    listening: { label: 'LISTENING LIVE', color: 'border-cyan-400/50 bg-cyan-500/15 text-cyan-300' },
    thinking: { label: 'THINKING · ROUTING', color: 'border-sky-400/50 bg-sky-500/15 text-sky-300' },
    speaking: { label: 'MANU SPEAKING', color: 'border-teal-400/50 bg-teal-500/15 text-teal-300' },
  }[mode]

  const orbScale = mode === 'listening' ? 1 + voice.audioLevel * 0.22 : 1

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="font-display text-2xl font-bold text-white">NOVA Voice Assistant</h1>
            <span className={`rounded-full border px-2.5 py-0.5 font-mono text-[10px] font-semibold ${stateBadge.color}`}>
              {stateBadge.label}
            </span>
          </div>
          <p className="mt-1 text-sm text-slate-400">
            Hands-free real-time voice interface routed directly through MANU to all 9 specialist agents.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <span
            className={`flex items-center gap-1.5 rounded-xl border px-2.5 py-1.5 font-mono text-[11px] ${
              wsConnected
                ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
                : 'border-slate-700 bg-slate-900/60 text-slate-400'
            }`}
          >
            {wsConnected ? <Wifi className="h-3.5 w-3.5" /> : <WifiOff className="h-3.5 w-3.5" />}
            {wsConnected ? 'WS Live' : 'REST Mode'}
          </span>

          <button
            type="button"
            onClick={() => {
              const next = !ttsEnabled
              setTtsEnabled(next)
              if (!next) voice.stopSpeech()
            }}
            className="os-btn-ghost flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs"
          >
            {ttsEnabled ? <Volume2 className="h-4 w-4 text-cyan-400" /> : <VolumeX className="h-4 w-4 text-slate-500" />}
            {ttsEnabled ? 'Voice On' : 'Muted'}
          </button>

          <label className="os-btn-ghost flex cursor-pointer items-center gap-2 rounded-xl px-3 py-1.5 text-xs">
            <input
              type="checkbox"
              checked={continuous}
              onChange={(e) => setContinuous(e.target.checked)}
              className="accent-cyan-400"
            />
            <span>Continuous Mode</span>
          </label>
        </div>
      </div>

      {/* Main Futuristic Voice Console */}
      <div className="os-panel flex flex-col items-center rounded-3xl px-5 py-8 text-center sm:px-8">
        {/* Reactive Circular Mic Orb */}
        <div className="relative flex h-44 w-44 items-center justify-center">
          {(mode === 'listening' || mode === 'speaking' || mode === 'thinking') && (
            <>
              <div className="voice-ring absolute inset-0 rounded-full border-2 border-cyan-400/45" />
              <div
                className="voice-ring absolute inset-4 rounded-full border border-sky-400/40"
                style={{ animationDelay: '0.6s' }}
              />
            </>
          )}
          <div
            className="pointer-events-none absolute inset-6 rounded-full bg-cyan-500/10 transition-transform duration-75"
            style={{ transform: `scale(${orbScale})` }}
          />
          <button
            id="nova-mic-orb"
            type="button"
            onClick={() => (voice.isListening ? voice.stopListening() : beginListening())}
            className={`relative z-10 flex h-32 w-32 items-center justify-center overflow-hidden rounded-full border-2 transition ${
              mode === 'listening'
                ? 'border-cyan-300 bg-cyan-500/25 shadow-[0_0_54px_rgba(0,212,255,0.6)]'
                : mode === 'speaking'
                ? 'border-teal-300 bg-teal-500/25 shadow-[0_0_54px_rgba(20,184,166,0.5)]'
                : mode === 'thinking'
                ? 'border-sky-300 bg-sky-500/20 shadow-[0_0_44px_rgba(14,165,233,0.45)]'
                : 'border-cyan-400/55 bg-slate-900/90 hover:border-cyan-300 hover:shadow-[0_0_36px_rgba(0,212,255,0.38)]'
            }`}
          >
            <img
              src="/manu-ai-icon.jpg"
              alt="MANU AI Voice"
              className={`h-full w-full object-cover transition ${
                voice.isListening ? 'scale-105 brightness-110' : 'brightness-95'
              }`}
            />
            <span className="absolute bottom-1.5 right-1.5 flex h-8 w-8 items-center justify-center rounded-full border border-cyan-300/60 bg-[#050a14]/90 shadow-lg">
              {voice.isListening ? (
                <MicOff className="h-4 w-4 text-cyan-200" />
              ) : (
                <Mic className="h-4 w-4 text-cyan-400" />
              )}
            </span>
          </button>
        </div>

        {/* Live Canvas Audio Waveform */}
        <div className="mt-4 w-full max-w-xl rounded-2xl border border-sky-500/15 bg-[#040914]/80 px-4 py-2">
          <AudioWaveform mode={mode} freqDataRef={voice.freqDataRef} height={74} />
        </div>

        <p className="mt-3 text-sm font-medium text-slate-200">
          {voice.isListening
            ? 'Listening... speak your command clearly'
            : voice.isTranscribing
            ? 'Transcribing speech with Groq Whisper HD...'
            : processing
            ? statusNote || 'MANU is processing and routing to specialist agent...'
            : voice.playbackState === 'speaking'
            ? 'MANU is speaking...'
            : voice.playbackState === 'paused'
            ? 'Playback paused'
            : 'Tap the microphone to talk to MANU'}
        </p>

        {/* Active Playback Highlight */}
        {voice.highlight && voice.playbackState !== 'idle' && (
          <div className="mt-4 w-full max-w-xl rounded-2xl border border-teal-400/25 bg-teal-500/6 p-4 text-left">
            <div className="mb-1.5 font-mono text-[10px] uppercase tracking-wider text-teal-300">
              Live Spoken Output
            </div>
            <HighlightedSpeechText highlight={voice.highlight} />
          </div>
        )}

        {/* Primary On-Screen Controls */}
        <div className="mt-5 flex flex-wrap items-center justify-center gap-2.5">
          <button
            type="button"
            onClick={() => (voice.isListening ? voice.stopListening() : beginListening())}
            className="os-btn-primary flex items-center gap-1.5 rounded-xl px-5 py-2.5 text-xs"
          >
            {voice.isListening ? <MicOff className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
            {voice.isListening ? 'Stop Listening' : 'Start Listening'}
          </button>

          {voice.playbackState === 'speaking' && (
            <button
              type="button"
              onClick={voice.pauseSpeech}
              className="os-btn-ghost flex items-center gap-1.5 rounded-xl px-4 py-2.5 text-xs text-cyan-300"
            >
              <Pause className="h-3.5 w-3.5" />
              Pause
            </button>
          )}
          {voice.playbackState === 'paused' && (
            <button
              type="button"
              onClick={voice.resumeSpeech}
              className="os-btn-ghost flex items-center gap-1.5 rounded-xl px-4 py-2.5 text-xs text-cyan-300"
            >
              <Play className="h-3.5 w-3.5" />
              Resume
            </button>
          )}
          {(voice.playbackState !== 'idle' || voice.isListening || continuous) && (
            <button
              type="button"
              onClick={stopEverything}
              className="flex items-center gap-1.5 rounded-xl border border-rose-500/45 bg-rose-500/15 px-4 py-2.5 text-xs font-semibold text-rose-300 hover:bg-rose-500/25"
            >
              <Square className="h-3.5 w-3.5 fill-current" />
              {continuous ? 'Stop Continuous Mode' : 'Stop'}
            </button>
          )}
        </div>

        {/* Voice Engine, Voice Picker & Speed */}
        <div className="mt-6 grid w-full max-w-2xl gap-3 rounded-2xl border border-slate-800/80 bg-[#050a14]/80 p-4 text-left text-xs sm:grid-cols-3">
          <div>
            <label className="mb-1 block text-[11px] text-slate-400">STT Engine</label>
            <select
              value={voice.sttEngine}
              onChange={(e) => voice.setSttEngine(e.target.value as 'browser' | 'whisper')}
              className="os-input w-full rounded-lg px-2.5 py-1.5 text-xs"
            >
              <option value="browser" disabled={!voice.capabilities.hasSpeechRecognition}>
                Browser Live {voice.capabilities.hasSpeechRecognition ? '' : '(Unavailable)'}
              </option>
              <option value="whisper" disabled={!voice.capabilities.serverSttAvailable}>
                Groq Whisper HD {voice.capabilities.serverSttAvailable ? '' : '(Not configured)'}
              </option>
            </select>
          </div>

          <div>
            <label className="mb-1 block text-[11px] text-slate-400">MANU Voice</label>
            <select
              value={voice.selectedVoiceURI}
              onChange={(e) => voice.setSelectedVoiceURI(e.target.value)}
              className="os-input w-full rounded-lg px-2.5 py-1.5 text-xs"
            >
              {voice.voices.length === 0 ? (
                <option value="">System Default</option>
              ) : (
                voice.voices.map((v) => (
                  <option key={v.voiceURI} value={v.voiceURI}>
                    {v.name} ({v.lang})
                  </option>
                ))
              )}
            </select>
          </div>

          <div>
            <label className="mb-1 flex justify-between text-[11px] text-slate-400">
              <span>Speed</span>
              <span className="font-mono text-cyan-300">{voice.rate.toFixed(1)}x</span>
            </label>
            <input
              type="range"
              min="0.7"
              max="1.5"
              step="0.1"
              value={voice.rate}
              onChange={(e) => voice.setRate(Number(e.target.value))}
              className="mt-1.5 w-full accent-cyan-400"
            />
          </div>
        </div>

        {/* Editable Live Transcript / Text Command Input */}
        <form
          onSubmit={(e) => {
            e.preventDefault()
            if (!editableDraft.trim()) return
            sendCommand(editableDraft)
          }}
          className="mt-4 flex w-full max-w-2xl gap-2"
        >
          <input
            type="text"
            value={editableDraft}
            onChange={(e) => setEditableDraft(e.target.value)}
            placeholder="Recognized speech appears here (edit anytime or type a command)..."
            className="os-input flex-1 rounded-xl px-4 py-2.5 text-xs"
          />
          <button
            type="submit"
            disabled={processing || !editableDraft.trim()}
            className="os-btn-primary flex items-center gap-1.5 rounded-xl px-4 py-2.5 text-xs"
          >
            <Send className="h-3.5 w-3.5" />
            Send
          </button>
        </form>

        {voice.error && (
          <div className="mt-4 max-w-2xl rounded-xl border border-rose-500/35 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-300">
            {voice.error}
          </div>
        )}
      </div>

      {/* Voice Conversation History */}
      <div className="os-panel rounded-2xl p-5">
        <h2 className="font-display mb-3 text-base font-semibold text-white">Voice Conversation History</h2>
        {turns.length === 0 ? (
          <p className="py-6 text-center text-xs text-slate-500">
            Speak or type a command above to start a hands-free conversation with MANU.
          </p>
        ) : (
          <div className="space-y-3">
            {turns.map((t) => {
              const active = voice.activeSpeechId === t.id && voice.playbackState !== 'idle'
              return (
                <div
                  key={t.id}
                  className={`rounded-xl border p-3.5 text-xs ${
                    t.role === 'user'
                      ? 'border-cyan-500/20 bg-cyan-500/8 text-slate-100'
                      : 'border-slate-800 bg-slate-900/60 text-slate-300'
                  }`}
                >
                  <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="font-display font-semibold text-cyan-300">
                        {t.role === 'user' ? 'You' : 'MANU'}
                      </span>
                      {t.agents?.map((a) => (
                        <span key={a} className="rounded bg-sky-500/15 px-1.5 py-0.5 font-mono text-[10px] text-sky-300">
                          {a}
                        </span>
                      ))}
                      {t.latencyMs ? (
                        <span className="font-mono text-[10px] text-slate-500">{t.latencyMs.toFixed(0)} ms</span>
                      ) : null}
                    </div>
                    <div className="flex items-center gap-2">
                      {t.role === 'assistant' && voice.capabilities.hasSpeechSynthesis && (
                        <button
                          type="button"
                          onClick={() => (active ? voice.stopSpeech() : voice.speak(t.text, t.id))}
                          className="rounded border border-slate-700 px-2 py-0.5 text-[10px] text-slate-300 hover:border-cyan-400 hover:text-cyan-300"
                        >
                          {active ? 'Stop' : 'Play'}
                        </button>
                      )}
                      <span className="font-mono text-[10px] text-slate-500">{t.timestamp}</span>
                    </div>
                  </div>
                  <p className="whitespace-pre-wrap leading-relaxed">{t.text}</p>
                </div>
              )
            })}
          </div>
        )}
      </div>

      {/* Browser Compatibility & Privacy Card */}
      <div className="grid gap-4 md:grid-cols-2">
        <div className="os-panel rounded-2xl p-5">
          <h3 className="font-display mb-3 text-sm font-semibold text-white">Browser &amp; Server Compatibility</h3>
          <div className="space-y-2 text-xs">
            {[
              ['Microphone Access (MediaDevices)', voice.capabilities.hasMediaDevices],
              ['Live Audio Visualizer (AudioContext)', voice.capabilities.hasAudioContext],
              ['Browser Speech Recognition (Web Speech API)', voice.capabilities.hasSpeechRecognition],
              ['Browser Text-to-Speech (SpeechSynthesis)', voice.capabilities.hasSpeechSynthesis],
              [
                `Server Whisper STT (${voice.capabilities.serverSttModel || 'Groq'})`,
                voice.capabilities.serverSttAvailable,
              ],
            ].map(([label, ok]) => (
              <div key={String(label)} className="flex items-center justify-between text-slate-300">
                <span>{label}</span>
                {ok ? (
                  <span className="flex items-center gap-1 text-emerald-400">
                    <CheckCircle2 className="h-3.5 w-3.5" /> Supported
                  </span>
                ) : (
                  <span className="flex items-center gap-1 text-amber-400">
                    <XCircle className="h-3.5 w-3.5" /> Unavailable
                  </span>
                )}
              </div>
            ))}
          </div>
        </div>

        <div className="os-panel rounded-2xl p-5">
          <div className="mb-2 flex items-center gap-2 text-teal-300">
            <ShieldCheck className="h-4 w-4" />
            <h3 className="font-display text-sm font-semibold text-white">Privacy &amp; Security Guarantees</h3>
          </div>
          <ul className="space-y-1.5 text-xs leading-relaxed text-slate-400">
            <li>• Microphone permission is requested strictly when you click the mic button.</li>
            <li>• Never records secretly; stops automatically if the browser tab moves to background.</li>
            <li>• Visible on-screen Stop button always cuts microphone tracks and speech immediately.</li>
            <li>• Whisper audio uploads are transcribed in memory only and never stored on disk.</li>
            <li>• Groq API keys stay strictly on the backend server.</li>
          </ul>
        </div>
      </div>
    </div>
  )
}
