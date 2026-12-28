import React from 'react'
import type { SpeechHighlight } from '../hooks/useVoiceEngine'

export function HighlightedSpeechText({ highlight }: { highlight: SpeechHighlight }) {
  const { text, charIndex, charLength } = highlight
  if (!text) return null
  if (charLength <= 0 || charIndex < 0 || charIndex >= text.length) {
    return <p className="text-sm leading-relaxed text-slate-200">{text}</p>
  }
  const before = text.slice(0, charIndex)
  const active = text.slice(charIndex, charIndex + charLength)
  const after = text.slice(charIndex + charLength)
  return (
    <p className="text-sm leading-relaxed text-slate-300">
      <span>{before}</span>
      <mark className="rounded bg-cyan-400/25 px-1 py-0.5 text-cyan-200 ring-1 ring-cyan-400/40">
        {active}
      </mark>
      <span>{after}</span>
    </p>
  )
}
