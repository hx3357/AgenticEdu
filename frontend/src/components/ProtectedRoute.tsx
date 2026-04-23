import type { PropsWithChildren } from 'react'
import { Navigate } from 'react-router-dom'
import { useAuth } from '../features/auth/AuthContext'
import type { UserRole } from '../types/api'

interface ProtectedRouteProps extends PropsWithChildren {
  roles?: UserRole[]
}

export function ProtectedRoute({ children, roles }: ProtectedRouteProps) {
  const { user, loading } = useAuth()
  if (loading) {
    return <div className="center">加载中...</div>
  }
  if (!user) {
    return <Navigate to="/login" replace />
  }
  if (roles && !roles.includes(user.role)) {
    return <Navigate to={getRoleHome(user.role)} replace />
  }
  return <>{children}</>
}

export function getRoleHome(role: UserRole) {
  if (role === 'admin') return '/admin'
  if (role === 'teacher') return '/teacher/courses'
  return '/student/courses'
}
