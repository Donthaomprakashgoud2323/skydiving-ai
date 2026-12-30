import React, { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ArrowRight, Lock, Mail, Shield, User } from 'lucide-react'
import { useAuth } from '../context/AuthContext'

export function AuthPage() {
  const { login, register } = useAuth()
  const navigate = useNavigate()
  const [mode, setMode] = useState<'login' | 'register'>('login')
  const [email, setEmail] = useState('pilot@manu.ai')
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('ManuAIOS!2026')
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    setSubmitting(true)
    try {
      if (mode === 'login') {
        await login(email, password)
      } else {
        await register(email, username, password)
      }
      navigate('/')
    } catch (err: any) {
      setError(err?.message || 'Authentication failed.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="os-backdrop flex min-h-screen items-center justify-center p-4">
      <div className="grid w-full max-w-4xl overflow-hidden rounded-3xl border border-sky-500/20 bg-[#070d1a]/90 shadow-2xl shadow-black/70 md:grid-cols-2">
        {/* Left brand panel */}
        <div className="flex flex-col justify-between bg-gradient-to-br from-[#071528] via-[#06101e] to-[#040912] p-8 sm:p-10">
          <div>
            <div className="mb-6 flex items-center gap-3">
              <img
                src="/manu-ai-icon.jpg"
                alt="MANU AI"
                className="h-11 w-11 shrink-0 rounded-2xl object-cover ring-2 ring-cyan-400/50 shadow-lg shadow-cyan-500/30"
              />
              <div>
                <h1 className="font-display text-xl font-bold tracking-tight text-white">MANU AI</h1>
                <p className="text-[11px] uppercase tracking-[0.2em] text-cyan-400">Personal AI OS</p>
              </div>
            </div>

            <div className="mb-5 overflow-hidden rounded-2xl border border-cyan-400/30 bg-[#040914] shadow-[0_0_32px_rgba(0,212,255,0.18)]">
              <img
                src="/manu-ai-avatar.jpg"
                alt="Hello! I'm Manu AI"
                className="h-56 w-full object-cover object-top"
              />
            </div>

            <h2 className="font-display text-2xl font-bold leading-tight text-white">
              Meet MANU.
              <br />
              <span className="text-cyan-400">Your central intelligence.</span>
            </h2>
            <p className="mt-2.5 text-xs leading-relaxed text-slate-400">
              Master Autonomous Neural Unit orchestrating 9 specialist agents, MCP tool servers,
              persistent memory, voice commands, and SENTINEL approval security.
            </p>
          </div>

          <div className="mt-8 space-y-2.5 border-t border-sky-500/15 pt-6 text-xs text-slate-400">
            <div className="flex items-center gap-2.5">
              <Shield className="h-4 w-4 text-teal-400" />
              <span>Bcrypt-hashed auth, JWT sessions, sandboxed tools &amp; audit logs.</span>
            </div>
            <div className="rounded-xl border border-cyan-500/20 bg-cyan-500/6 p-3 font-mono text-[11px] text-cyan-200/90">
              Dev seed: <span className="text-white">pilot@manu.ai</span> /{' '}
              <span className="text-white">ManuAIOS!2026</span>
            </div>
          </div>
        </div>

        {/* Right form panel */}
        <div className="flex flex-col justify-center p-8 sm:p-10">
          <div className="mb-6 flex rounded-xl border border-slate-800 bg-slate-900/60 p-1 text-xs font-medium">
            <button
              type="button"
              onClick={() => {
                setMode('login')
                setError('')
              }}
              className={`flex-1 rounded-lg py-2 transition ${
                mode === 'login' ? 'bg-cyan-500/20 text-cyan-300' : 'text-slate-400 hover:text-white'
              }`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => {
                setMode('register')
                setError('')
              }}
              className={`flex-1 rounded-lg py-2 transition ${
                mode === 'register' ? 'bg-cyan-500/20 text-cyan-300' : 'text-slate-400 hover:text-white'
              }`}
            >
              Create Account
            </button>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            {mode === 'register' && (
              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-300">Display Name</label>
                <div className="relative">
                  <User className="absolute left-3.5 top-3 h-4 w-4 text-slate-500" />
                  <input
                    id="auth-username"
                    type="text"
                    required
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    placeholder="Alex"
                    className="os-input w-full rounded-xl py-2.5 pl-10 pr-3.5 text-sm"
                  />
                </div>
              </div>
            )}

            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">Email</label>
              <div className="relative">
                <Mail className="absolute left-3.5 top-3 h-4 w-4 text-slate-500" />
                <input
                  id="auth-email"
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="pilot@manu.ai"
                  className="os-input w-full rounded-xl py-2.5 pl-10 pr-3.5 text-sm"
                />
              </div>
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">Password</label>
              <div className="relative">
                <Lock className="absolute left-3.5 top-3 h-4 w-4 text-slate-500" />
                <input
                  id="auth-password"
                  type="password"
                  required
                  minLength={8}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Minimum 8 characters"
                  className="os-input w-full rounded-xl py-2.5 pl-10 pr-3.5 text-sm"
                />
              </div>
            </div>

            {error && (
              <div className="rounded-xl border border-rose-500/35 bg-rose-500/10 px-3.5 py-2.5 text-xs text-rose-300">
                {error}
              </div>
            )}

            <button
              id="auth-submit"
              type="submit"
              disabled={submitting}
              className="os-btn-primary flex w-full items-center justify-center gap-2 rounded-xl py-2.5 text-sm"
            >
              <span>{submitting ? 'Authenticating...' : mode === 'login' ? 'Enter Command Center' : 'Create Account'}</span>
              <ArrowRight className="h-4 w-4" />
            </button>
          </form>
        </div>
      </div>
    </div>
  )
}
