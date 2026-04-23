import type { PropsWithChildren } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../features/auth/AuthContext'

export function AppShell({ children }: PropsWithChildren) {
  const { user, logout } = useAuth()
  const navigate = useNavigate()

  return (
    <div className="shell">
      <header className="topbar">
        <div className="topbar-title">智能教育系统</div>
        <div className="topbar-right">
          <span>{user?.username} ({user?.role})</span>
          <button
            className="btn btn-outline"
            onClick={() => {
              logout()
              navigate('/login')
            }}
          >
            退出登录
          </button>
        </div>
      </header>
      <main className="page-main">{children}</main>
    </div>
  )
}
