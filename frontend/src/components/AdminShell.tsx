import type { PropsWithChildren } from 'react'
import { NavLink, useNavigate } from 'react-router-dom'
import { useAuth } from '../features/auth/AuthContext'
import { ADMIN_NAV_ITEMS } from '../features/admin/constants'

export function AdminShell({ children }: PropsWithChildren) {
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
      <div className="admin-body">
        <nav className="admin-sidebar">
          {ADMIN_NAV_ITEMS.map((item) => (
            <NavLink
              key={item.path}
              to={item.path}
              end={item.end}
              className={({ isActive }) =>
                `admin-nav-item${isActive ? ' active' : ''}`
              }
            >
              {item.label}
            </NavLink>
          ))}
        </nav>
        <main className="page-main admin-page-main">{children}</main>
      </div>
    </div>
  )
}
