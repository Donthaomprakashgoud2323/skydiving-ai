import React, { useEffect, useRef } from 'react'

interface AudioWaveformProps {
  mode: 'idle' | 'listening' | 'thinking' | 'speaking'
  freqDataRef: React.MutableRefObject<Uint8Array<ArrayBuffer>>
  height?: number
}

export function AudioWaveform({ mode, freqDataRef, height = 84 }: AudioWaveformProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null)

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return
    const ctx = canvas.getContext('2d')
    if (!ctx) return

    let rafId = 0
    let phase = 0

    const render = () => {
      const dpr = window.devicePixelRatio || 1
      const rect = canvas.getBoundingClientRect()
      const w = Math.max(240, Math.floor(rect.width))
      const h = height
      if (canvas.width !== w * dpr || canvas.height !== h * dpr) {
        canvas.width = w * dpr
        canvas.height = h * dpr
      }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
      ctx.clearRect(0, 0, w, h)

      const midY = h / 2
      phase += mode === 'thinking' ? 0.14 : mode === 'speaking' ? 0.11 : 0.045

      if (mode === 'listening') {
        const data = freqDataRef.current
        const barCount = 44
        const gap = 4
        const barWidth = Math.max(2, (w - gap * (barCount - 1)) / barCount)
        const grad = ctx.createLinearGradient(0, 0, w, 0)
        grad.addColorStop(0, '#0ea5e9')
        grad.addColorStop(0.5, '#00d4ff')
        grad.addColorStop(1, '#2dd4bf')
        ctx.fillStyle = grad

        for (let i = 0; i < barCount; i++) {
          const dataIdx = Math.floor((i / barCount) * Math.max(1, data.length - 1))
          const amp = (data[dataIdx] || 0) / 255
          const fallbackWave = 0.12 + 0.1 * Math.abs(Math.sin(phase + i * 0.35))
          const level = Math.max(amp, fallbackWave)
          const barH = Math.max(4, level * (h - 14))
          const x = i * (barWidth + gap)
          ctx.beginPath()
          ctx.roundRect(x, midY - barH / 2, barWidth, barH, 3)
          ctx.fill()
        }
      } else {
        const layers =
          mode === 'speaking'
            ? [
                { amp: h * 0.34, freq: 0.024, color: 'rgba(0, 212, 255, 0.9)', offset: 0 },
                { amp: h * 0.22, freq: 0.036, color: 'rgba(20, 184, 166, 0.7)', offset: 1.4 },
                { amp: h * 0.14, freq: 0.05, color: 'rgba(56, 189, 248, 0.5)', offset: 2.7 },
              ]
            : mode === 'thinking'
            ? [
                { amp: h * 0.24, freq: 0.03, color: 'rgba(56, 189, 248, 0.85)', offset: 0 },
                { amp: h * 0.16, freq: 0.045, color: 'rgba(0, 212, 255, 0.5)', offset: 1.8 },
              ]
            : [
                { amp: h * 0.08, freq: 0.018, color: 'rgba(56, 189, 248, 0.38)', offset: 0 },
                { amp: h * 0.05, freq: 0.026, color: 'rgba(0, 212, 255, 0.2)', offset: 1.2 },
              ]

        for (const layer of layers) {
          ctx.beginPath()
          ctx.lineWidth = mode === 'idle' ? 1.5 : 2.2
          ctx.strokeStyle = layer.color
          for (let x = 0; x <= w; x += 2) {
            const norm = x / w
            const envelope = Math.sin(norm * Math.PI)
            const y = midY + Math.sin(x * layer.freq + phase + layer.offset) * layer.amp * envelope
            if (x === 0) ctx.moveTo(x, y)
            else ctx.lineTo(x, y)
          }
          ctx.stroke()
        }
      }

      rafId = requestAnimationFrame(render)
    }

    render()
    return () => cancelAnimationFrame(rafId)
  }, [mode, freqDataRef, height])

  return <canvas ref={canvasRef} style={{ height }} className="w-full rounded-xl" />
}
