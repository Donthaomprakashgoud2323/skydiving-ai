import { useCallback, useEffect, useRef, useState } from 'react'
import { apiRequest, getStoredToken } from '../services/api'

export type SttEngine = 'browser' | 'whisper'
export type VoicePlaybackState = 'idle' | 'speaking' | 'paused'

export interface VoiceCapabilities {
  hasMediaDevices: boolean
  hasSpeechRecognition: boolean
  hasSpeechSynthesis: boolean
  hasAudioContext: boolean
  hasMediaRecorder: boolean
  serverSttAvailable: boolean
  serverSttModel: string | null
}

export interface SpeechHighlight {
  id: string
  text: string
  charIndex: number
  charLength: number
}

export function cleanTextForSpeech(md: string): string {
  return md
    .replace(/```[\s\S]*?```/g, ' Code block omitted. ')
    .replace(/`([^`]+)`/g, '$1')
    .replace(/\[([^\]]+)\]\([^)]+\)/g, '$1')
    .replace(/[#>*_~]/g, '')
    .replace(/\s+/g, ' ')
    .trim()
}

function formatMicError(err: any): string {
  const code = String(err?.name || err?.error || err || '')
  if (code.includes('NotAllowed') || code.includes('not-allowed') || code.includes('Permission')) {
    return 'Microphone permission was denied. Allow microphone access in your browser site settings and try again.'
  }
  if (code.includes('NotFound') || code.includes('audio-capture')) {
    return 'No microphone device was detected. Connect a microphone or check your OS audio input settings.'
  }
  if (code.includes('no-speech')) {
    return 'No speech was detected. Tap the microphone and speak clearly.'
  }
  if (code.includes('network')) {
    return 'Browser speech recognition hit a network error. Try switching to Groq Whisper HD or retrying.'
  }
  if (code.includes('aborted')) {
    return ''
  }
  return `Microphone error: ${err?.message || code || 'Unable to access audio input.'}`
}

const PREF_RATE_KEY = 'skydiving_voice_rate'
const PREF_VOICE_KEY = 'skydiving_voice_uri'
const PREF_ENGINE_KEY = 'skydiving_stt_engine'

export function useVoiceEngine() {
  const [capabilities, setCapabilities] = useState<VoiceCapabilities>(() => {
    const hasWin = typeof window !== 'undefined'
    return {
      hasMediaDevices: hasWin && Boolean(navigator.mediaDevices?.getUserMedia),
      hasSpeechRecognition:
        hasWin && Boolean((window as any).SpeechRecognition || (window as any).webkitSpeechRecognition),
      hasSpeechSynthesis: hasWin && 'speechSynthesis' in window,
      hasAudioContext: hasWin && Boolean((window as any).AudioContext || (window as any).webkitAudioContext),
      hasMediaRecorder: hasWin && typeof MediaRecorder !== 'undefined',
      serverSttAvailable: false,
      serverSttModel: null,
    }
  })

  const [sttEngine, setSttEngineState] = useState<SttEngine>(() => {
    const saved = localStorage.getItem(PREF_ENGINE_KEY)
    if (saved === 'browser' || saved === 'whisper') return saved
    const hasRec =
      typeof window !== 'undefined' &&
      Boolean((window as any).SpeechRecognition || (window as any).webkitSpeechRecognition)
    return hasRec ? 'browser' : 'whisper'
  })

  const [isListening, setIsListening] = useState(false)
  const [isTranscribing, setIsTranscribing] = useState(false)
  const [liveTranscript, setLiveTranscript] = useState('')
  const [audioLevel, setAudioLevel] = useState(0)
  const [error, setError] = useState('')
  const [micPermissionState, setMicPermissionState] = useState<'unknown' | 'granted' | 'denied'>('unknown')

  // TTS state
  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>([])
  const [selectedVoiceURI, setSelectedVoiceURIState] = useState<string>(
    () => localStorage.getItem(PREF_VOICE_KEY) || ''
  )
  const [rate, setRateState] = useState<number>(() => {
    const v = Number(localStorage.getItem(PREF_RATE_KEY))
    return Number.isFinite(v) && v >= 0.7 && v <= 1.5 ? v : 1.0
  })
  const [playbackState, setPlaybackState] = useState<VoicePlaybackState>('idle')
  const [activeSpeechId, setActiveSpeechId] = useState<string | null>(null)
  const [highlight, setHighlight] = useState<SpeechHighlight | null>(null)

  const streamRef = useRef<MediaStream | null>(null)
  const audioCtxRef = useRef<AudioContext | null>(null)
  const analyserRef = useRef<AnalyserNode | null>(null)
  const freqDataRef = useRef<Uint8Array<ArrayBuffer>>(new Uint8Array(new ArrayBuffer(64)))
  const rafRef = useRef<number | null>(null)
  const recognitionRef = useRef<any>(null)
  const recorderRef = useRef<MediaRecorder | null>(null)
  const chunksRef = useRef<Blob[]>([])
  const finalCallbackRef = useRef<((text: string) => void) | null>(null)
  const speechEndCallbackRef = useRef<(() => void) | null>(null)
  const manualStopRef = useRef(false)
  const lastTranscriptRef = useRef('')

  const setSttEngine = (engine: SttEngine) => {
    setSttEngineState(engine)
    localStorage.setItem(PREF_ENGINE_KEY, engine)
  }

  const setSelectedVoiceURI = (uri: string) => {
    setSelectedVoiceURIState(uri)
    localStorage.setItem(PREF_VOICE_KEY, uri)
  }

  const setRate = (r: number) => {
    const clamped = Math.min(1.5, Math.max(0.7, r))
    setRateState(clamped)
    localStorage.setItem(PREF_RATE_KEY, String(clamped))
  }

  // Probe server Whisper STT availability (never exposes API keys)
  useEffect(() => {
    if (!getStoredToken()) return
    apiRequest<{ server_stt_available: boolean; stt_model: string | null }>('/voice/status')
      .then((res) => {
        setCapabilities((prev) => ({
          ...prev,
          serverSttAvailable: Boolean(res.server_stt_available),
          serverSttModel: res.stt_model || null,
        }))
        if (!prevHasSpeechRec() && res.server_stt_available) {
          setSttEngineState('whisper')
        }
      })
      .catch(() => {})
  }, [])

  function prevHasSpeechRec() {
    return Boolean((window as any).SpeechRecognition || (window as any).webkitSpeechRecognition)
  }

  // Load available browser TTS voices
  useEffect(() => {
    if (!('speechSynthesis' in window)) return
    const loadVoices = () => {
      const list = window.speechSynthesis.getVoices() || []
      setVoices(list)
      if (!localStorage.getItem(PREF_VOICE_KEY) && list.length > 0) {
        const preferred =
          list.find((v) => v.lang.startsWith('en') && /natural|neural|google|samantha|aria/i.test(v.name)) ||
          list.find((v) => v.lang.startsWith('en')) ||
          list[0]
        if (preferred) setSelectedVoiceURIState(preferred.voiceURI)
      }
    }
    loadVoices()
    window.speechSynthesis.onvoiceschanged = loadVoices
    return () => {
      window.speechSynthesis.onvoiceschanged = null
    }
  }, [])

  // Stop all audio tracks & analyser immediately (privacy safety)
  const releaseMediaResources = useCallback(() => {
    if (rafRef.current !== null) {
      cancelAnimationFrame(rafRef.current)
      rafRef.current = null
    }
    if (audioCtxRef.current) {
      audioCtxRef.current.close().catch(() => {})
      audioCtxRef.current = null
    }
    analyserRef.current = null
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop())
      streamRef.current = null
    }
    setAudioLevel(0)
  }, [])

  const startAudioMonitor = useCallback(async (stream: MediaStream) => {
    const AudioCtx = (window as any).AudioContext || (window as any).webkitAudioContext
    if (!AudioCtx) return
    try {
      const ctx = new AudioCtx()
      const src = ctx.createMediaStreamSource(stream)
      const analyser = ctx.createAnalyser()
      analyser.fftSize = 128
      analyser.smoothingTimeConstant = 0.78
      src.connect(analyser)
      audioCtxRef.current = ctx
      analyserRef.current = analyser
      const data = new Uint8Array(new ArrayBuffer(analyser.frequencyBinCount))
      freqDataRef.current = data

      const tick = () => {
        if (!analyserRef.current) return
        analyserRef.current.getByteFrequencyData(data)
        let sum = 0
        for (let i = 0; i < data.length; i++) sum += data[i]
        const avg = sum / (data.length * 255)
        setAudioLevel(Math.min(1, avg * 2.2))
        rafRef.current = requestAnimationFrame(tick)
      }
      tick()
    } catch {
      // Visualizer degrades gracefully if AudioContext fails
    }
  }, [])

  const stopSpeech = useCallback(() => {
    if ('speechSynthesis' in window) {
      try {
        window.speechSynthesis.cancel()
      } catch {
        // ignore
      }
    }
    setPlaybackState('idle')
    setActiveSpeechId(null)
    setHighlight(null)
  }, [])

  const pauseSpeech = useCallback(() => {
    if ('speechSynthesis' in window && window.speechSynthesis.speaking && !window.speechSynthesis.paused) {
      window.speechSynthesis.pause()
      setPlaybackState('paused')
    }
  }, [])

  const resumeSpeech = useCallback(() => {
    if ('speechSynthesis' in window && window.speechSynthesis.paused) {
      window.speechSynthesis.resume()
      setPlaybackState('speaking')
    }
  }, [])

  const speak = useCallback(
    (rawText: string, id = 'default', onEnd?: () => void) => {
      if (!('speechSynthesis' in window)) {
        setError('Text-to-speech (SpeechSynthesis) is not supported in this browser.')
        return
      }
      const clean = cleanTextForSpeech(rawText)
      if (!clean) return

      window.speechSynthesis.cancel()
      speechEndCallbackRef.current = onEnd || null

      const utt = new SpeechSynthesisUtterance(clean)
      utt.rate = rate
      utt.lang = 'en-US'
      const chosen = voices.find((v) => v.voiceURI === selectedVoiceURI)
      if (chosen) {
        utt.voice = chosen
        utt.lang = chosen.lang
      }

      setActiveSpeechId(id)
      setHighlight({ id, text: clean, charIndex: 0, charLength: 0 })
      setPlaybackState('speaking')

      utt.onboundary = (event: SpeechSynthesisEvent) => {
        if (typeof event.charIndex === 'number') {
          let len = event.charLength || 0
          if (!len) {
            const rest = clean.slice(event.charIndex)
            const match = rest.match(/^\S+/)
            len = match ? match[0].length : 0
          }
          setHighlight({ id, text: clean, charIndex: event.charIndex, charLength: len })
        }
      }

      utt.onend = () => {
        setPlaybackState('idle')
        setActiveSpeechId(null)
        setHighlight(null)
        const cb = speechEndCallbackRef.current
        speechEndCallbackRef.current = null
        cb?.()
      }

      utt.onerror = () => {
        setPlaybackState('idle')
        setActiveSpeechId(null)
        setHighlight(null)
        speechEndCallbackRef.current = null
      }

      window.speechSynthesis.speak(utt)
    },
    [rate, voices, selectedVoiceURI]
  )

  const stopListening = useCallback(() => {
    manualStopRef.current = true
    if (recognitionRef.current) {
      try {
        recognitionRef.current.stop()
      } catch {
        // ignore
      }
      recognitionRef.current = null
    }
    if (recorderRef.current && recorderRef.current.state !== 'inactive') {
      try {
        recorderRef.current.stop()
      } catch {
        // ignore
      }
    }
    setIsListening(false)
    releaseMediaResources()
  }, [releaseMediaResources])

  const startListening = useCallback(
    async (opts?: {
      onInterim?: (text: string) => void
      onFinal?: (text: string) => void
      engineOverride?: SttEngine
    }) => {
      setError('')
      stopSpeech()
      manualStopRef.current = false
      lastTranscriptRef.current = ''
      setLiveTranscript('')
      finalCallbackRef.current = opts?.onFinal || null

      const desiredEngine = opts?.engineOverride || sttEngine
      const useWhisper =
        desiredEngine === 'whisper' || (!capabilities.hasSpeechRecognition && capabilities.serverSttAvailable)

      if (!capabilities.hasMediaDevices && !capabilities.hasSpeechRecognition) {
        setError(
          'Your browser does not support microphone capture or Web Speech API. Try Chrome/Edge/Safari on HTTPS or localhost.'
        )
        return
      }

      // Request mic stream explicitly on user gesture (powers waveform + Whisper + permission check)
      let stream: MediaStream | null = null
      if (capabilities.hasMediaDevices) {
        try {
          stream = await navigator.mediaDevices.getUserMedia({ audio: true })
          streamRef.current = stream
          setMicPermissionState('granted')
          await startAudioMonitor(stream)
        } catch (err: any) {
          setMicPermissionState('denied')
          setError(formatMicError(err))
          return
        }
      }

      // Mode A: Groq Whisper HD backend transcription (never saved to disk)
      if (useWhisper) {
        if (!stream || !capabilities.hasMediaRecorder) {
          releaseMediaResources()
          setError('MediaRecorder is unavailable in this browser for Whisper transcription.')
          return
        }
        chunksRef.current = []
        const mimeType = MediaRecorder.isTypeSupported('audio/webm;codecs=opus')
          ? 'audio/webm;codecs=opus'
          : MediaRecorder.isTypeSupported('audio/webm')
          ? 'audio/webm'
          : ''
        const recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream)
        recorderRef.current = recorder

        recorder.ondataavailable = (ev) => {
          if (ev.data && ev.data.size > 0) chunksRef.current.push(ev.data)
        }

        recorder.onstop = async () => {
          const chunks = chunksRef.current
          chunksRef.current = []
          releaseMediaResources()
          setIsListening(false)
          if (chunks.length === 0) return

          const ext = mimeType.includes('webm') ? 'webm' : 'wav'
          const blob = new Blob(chunks, { type: mimeType || 'audio/webm' })
          const fd = new FormData()
          fd.append('file', blob, `voice_cmd.${ext}`)
          fd.append('language', 'en')

          setIsTranscribing(true)
          try {
            const res = await apiRequest<{ text: string }>('/voice/transcribe', {
              method: 'POST',
              body: fd,
            })
            const text = (res.text || '').trim()
            setLiveTranscript(text)
            if (text) {
              opts?.onInterim?.(text)
              finalCallbackRef.current?.(text)
            } else {
              setError('No speech detected in recording. Please try speaking again.')
            }
          } catch (err: any) {
            setError(err?.message || 'Whisper transcription failed.')
          } finally {
            setIsTranscribing(false)
            recorderRef.current = null
          }
        }

        recorder.start()
        setIsListening(true)
        return
      }

      // Mode B: Browser Web Speech API (live streaming interim transcript)
      const SpeechRec = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition
      if (!SpeechRec) {
        releaseMediaResources()
        setError(
          'Browser Speech Recognition is unavailable. Switch STT engine to Groq Whisper HD or use Chrome/Edge.'
        )
        return
      }

      const rec = new SpeechRec()
      rec.lang = 'en-US'
      rec.interimResults = true
      rec.continuous = false

      rec.onresult = (event: any) => {
        let interim = ''
        let finalText = ''
        for (let i = 0; i < event.results.length; i++) {
          const r = event.results[i]
          if (r.isFinal) finalText += r[0].transcript + ' '
          else interim += r[0].transcript
        }
        const combined = (finalText + interim).trim()
        lastTranscriptRef.current = combined
        setLiveTranscript(combined)
        opts?.onInterim?.(combined)
      }

      rec.onerror = (ev: any) => {
        const msg = formatMicError(ev)
        if (msg) setError(msg)
        setIsListening(false)
        releaseMediaResources()
      }

      rec.onend = () => {
        setIsListening(false)
        releaseMediaResources()
        recognitionRef.current = null
        const finalCaptured = lastTranscriptRef.current.trim()
        if (finalCaptured && !manualStopRef.current) {
          finalCallbackRef.current?.(finalCaptured)
        } else if (finalCaptured && manualStopRef.current && opts?.onInterim) {
          opts.onInterim(finalCaptured)
        }
      }

      recognitionRef.current = rec
      try {
        rec.start()
        setIsListening(true)
      } catch (err: any) {
        releaseMediaResources()
        setError(formatMicError(err))
      }
    },
    [capabilities, sttEngine, stopSpeech, startAudioMonitor, releaseMediaResources]
  )

  // Privacy guard: stop microphone automatically when tab moves to background
  useEffect(() => {
    const handleVisibility = () => {
      if (document.hidden && isListening) {
        stopListening()
        setError('Microphone stopped automatically because the tab went to the background.')
      }
    }
    document.addEventListener('visibilitychange', handleVisibility)
    return () => document.removeEventListener('visibilitychange', handleVisibility)
  }, [isListening, stopListening])

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      stopListening()
      stopSpeech()
    }
  }, [stopListening, stopSpeech])

  return {
    capabilities,
    sttEngine,
    setSttEngine,
    isListening,
    isTranscribing,
    liveTranscript,
    setLiveTranscript,
    audioLevel,
    freqDataRef,
    micPermissionState,
    error,
    setError,
    startListening,
    stopListening,
    // TTS
    voices,
    selectedVoiceURI,
    setSelectedVoiceURI,
    rate,
    setRate,
    playbackState,
    activeSpeechId,
    highlight,
    speak,
    pauseSpeech,
    resumeSpeech,
    stopSpeech,
  }
}
