import React from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AuthProvider, useAuth } from './context/AuthContext'
import { AppLayout } from './layouts/AppLayout'
import { AuthPage } from './pages/AuthPage'
import { DashboardPage } from './pages/DashboardPage'
import { ChatPage } from './pages/ChatPage'
import { VoicePage } from './pages/VoicePage'
import { AgentsPage } from './pages/AgentsPage'
import { MCPPage } from './pages/MCPPage'
import { MemoryPage } from './pages/MemoryPage'
import { AutomationsPage } from './pages/AutomationsPage'
import { DeveloperPage } from './pages/DeveloperPage'
import { SettingsPage, applyTheme } from './pages/SettingsPage'

function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const { user, loading } = useAuth()
  if (loading) {
    return (
      <div className="os-backdrop flex h-screen flex-col items-center justify-center gap-4 text-sm text-cyan-300">
        <img
          src="/manu-ai-avatar.jpg"
          alt="MANU AI"
          className="h-24 w-24 rounded-3xl object-cover ring-2 ring-cyan-400/50 shadow-[0_0_32px_rgba(0,212,255,0.35)]"
        />
        <span className="font-display tracking-wide">Booting MANU AI...</span>
      </div>
    )
  }
  if (!user) return <Navigate to="/login" replace />
  return <>{children}</>
}

export default function App() {
  React.useEffect(() => {
    const saved = localStorage.getItem('manu_ai_theme')
    if (saved) applyTheme(saved)
  }, [])
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<AuthPage />} />
          <Route
            path="/"
            element={
              <ProtectedRoute>
                <AppLayout />
              </ProtectedRoute>
            }
          >
            <Route index element={<DashboardPage />} />
            <Route path="chat" element={<ChatPage />} />
            <Route path="voice" element={<VoicePage />} />
            <Route path="agents" element={<AgentsPage />} />
            <Route path="mcp" element={<MCPPage />} />
            <Route path="memory" element={<MemoryPage />} />
            <Route path="automations" element={<AutomationsPage />} />
            <Route path="developer" element={<DeveloperPage />} />
            <Route path="settings" element={<SettingsPage />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  )
}
