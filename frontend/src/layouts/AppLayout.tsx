import React, { useState } from 'react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import {
  LayoutDashboard,
  MessageSquare,
  Mic,
  Cpu,
  Plug,
  Brain,
  Clock,
  Terminal,
  Settings,
  LogOut,
  Menu,
  X,
  Bell,
  ShieldCheck,
} from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { apiRequest } from '../services/api'
import type { NotificationItem } from '../types'

const NAV_ITEMS = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard, end: true },
  { to: '/chat', label: 'MANU Chat', icon: MessageSquare },
  { to: '/voice', label: 'Voice Assistant', icon: Mic },
  { to: '/agents', label: 'AI Agents', icon: Cpu },
  { to: '/mcp', label: 'MCP Integrations', icon: Plug },
  { to: '/memory', label: 'Memory Center', icon: Brain },
  { to: '/automations', label: 'Automations', icon: Clock },
  { to: '/developer', label: 'Developer Center', icon: Terminal },
  { to: '/settings', label: 'Settings', icon: Settings },
]

export function AppLayout() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [notifOpen, setNotifOpen] = useState(false)
  const [notifications, setNotifications] = useState<NotificationItem[]>([])

  const loadNotifications = async () => {
    try {
      const items = await apiRequest<NotificationItem[]>('/notifications?limit=15')
      setNotifications(items)
    } catch {
      // ignore
    }
  }

  const toggleNotifications = () => {
    const next = !notifOpen
    setNotifOpen(next)
    if (next) loadNotifications()
  }

  const markAllRead = async () => {
    await apiRequest('/notifications/read-all', { method: 'POST' })
    setNotifications((prev) => prev.map((n) => ({ ...n, is_read: true })))
  }

  const handleLogout = async () => {
    await logout()
    navigate('/login')
  }

  const unreadCount = notifications.filter((n) => !n.is_read).length

  return (
    <div className="os-backdrop flex h-screen w-full overflow-hidden">
      {/* Mobile overlay */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-30 bg-black/65 backdrop-blur-xs lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-64 flex-col border-r border-sky-500/12 bg-[#060a14]/95 backdrop-blur-xl transition-transform duration-200 lg:static lg:translate-x-0 ${
          sidebarOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div className="flex h-16 items-center justify-between border-b border-sky-500/12 px-5">
          <div className="flex items-center gap-3">
            <div className="relative flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-cyan-400 to-sky-600 shadow-lg shadow-cyan-500/25">
              <span className="font-display text-sm font-bold text-[#03101d]">M</span>
            </div>
            <div className="leading-tight">
              <div className="font-display text-sm font-bold tracking-wide text-slate-100">
                SKYDIVING AI
              </div>
              <div className="text-[10px] font-medium uppercase tracking-[0.16em] text-cyan-400/90">
                MANU OS v1.0
              </div>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setSidebarOpen(false)}
            className="rounded-lg p-1 text-slate-400 hover:bg-slate-800 hover:text-white lg:hidden"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
          {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              onClick={() => setSidebarOpen(false)}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-medium transition ${
                  isActive
                    ? 'border border-cyan-400/25 bg-cyan-500/12 text-cyan-300 shadow-sm'
                    : 'border border-transparent text-slate-400 hover:bg-slate-800/50 hover:text-slate-100'
                }`
              }
            >
              <Icon className="h-4 w-4 shrink-0" />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="border-t border-sky-500/12 p-3">
          <div className="mb-2 flex items-center gap-2.5 rounded-xl bg-slate-900/60 px-3 py-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-cyan-500/15 text-xs font-bold text-cyan-300">
              {(user?.username || 'C').charAt(0).toUpperCase()}
            </div>
            <div className="min-w-0 flex-1">
              <div className="truncate text-xs font-semibold text-slate-100">{user?.username}</div>
              <div className="truncate text-[11px] text-slate-400">{user?.email}</div>
            </div>
            <span title="Protected by SENTINEL">
              <ShieldCheck className="h-4 w-4 text-teal-400" />
            </span>
          </div>
          <button
            type="button"
            onClick={handleLogout}
            className="flex w-full items-center justify-center gap-2 rounded-xl border border-slate-800 bg-slate-900/40 px-3 py-2 text-xs font-medium text-slate-300 transition hover:border-rose-500/30 hover:bg-rose-500/10 hover:text-rose-300"
          >
            <LogOut className="h-3.5 w-3.5" />
            <span>Sign out</span>
          </button>
        </div>
      </aside>

      {/* Main area */}
      <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
        <header className="flex h-16 shrink-0 items-center justify-between border-b border-sky-500/12 bg-[#060a14]/75 px-4 backdrop-blur-xl sm:px-6">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setSidebarOpen(true)}
              className="rounded-lg border border-slate-800 p-2 text-slate-300 hover:bg-slate-800 lg:hidden"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div className="flex items-center gap-2">
              <span className="h-2 w-2 rounded-full bg-cyan-400 shadow-[0_0_8px_#00d4ff]" />
              <span className="text-xs font-medium text-slate-300">
                MANU Orchestrator <span className="text-cyan-400">Active</span>
              </span>
            </div>
          </div>

          <div className="relative flex items-center gap-2">
            <button
              type="button"
              onClick={toggleNotifications}
              className="os-btn-ghost relative flex h-9 w-9 items-center justify-center rounded-xl"
              aria-label="Notifications"
            >
              <Bell className="h-4 w-4" />
              {unreadCount > 0 && (
                <span className="absolute -right-1 -top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-cyan-400 px-1 text-[10px] font-bold text-[#03101d]">
                  {unreadCount}
                </span>
              )}
            </button>

            {notifOpen && (
              <div className="os-panel absolute right-0 top-11 z-50 w-80 overflow-hidden rounded-2xl p-3">
                <div className="mb-2 flex items-center justify-between px-1">
                  <span className="font-display text-xs font-semibold uppercase tracking-wider text-slate-300">
                    Notifications
                  </span>
                  <button
                    type="button"
                    onClick={markAllRead}
                    className="text-[11px] text-cyan-400 hover:text-cyan-300"
                  >
                    Mark all read
                  </button>
                </div>
                <div className="max-h-72 space-y-2 overflow-y-auto">
                  {notifications.length === 0 ? (
                    <div className="py-6 text-center text-xs text-slate-500">No notifications yet.</div>
                  ) : (
                    notifications.map((n) => (
                      <div
                        key={n.id}
                        className={`rounded-xl border p-2.5 text-xs ${
                          n.is_read
                            ? 'border-slate-800/70 bg-slate-900/40 text-slate-400'
                            : 'border-cyan-500/25 bg-cyan-500/8 text-slate-200'
                        }`}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-slate-100">{n.title}</span>
                          <span className="font-mono text-[10px] text-cyan-400">{n.source}</span>
                        </div>
                        <p className="mt-1 leading-relaxed">{n.message}</p>
                      </div>
                    ))
                  )}
                </div>
              </div>
            )}
          </div>
        </header>

        <main className="min-h-0 flex-1 overflow-y-auto p-4 sm:p-6">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
