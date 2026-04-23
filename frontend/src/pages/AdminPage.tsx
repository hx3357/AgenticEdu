import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useAuth } from '../features/auth/AuthContext'
import { getSystemInfo } from '../services/api/system'
import { UserManagementDialog } from '../features/users/UserManagementDialog'

export function AdminPage() {
  const { token } = useAuth()
  const { data, isLoading, error } = useQuery({
    queryKey: ['system-info'],
    queryFn: () => getSystemInfo(token!),
    enabled: !!token,
  })

  const [userMgmtOpen, setUserMgmtOpen] = useState(false)

  if (isLoading) return <div className="panel">加载系统信息中...</div>
  if (error) return <div className="panel error">{(error as Error).message}</div>

  return (
    <div className="page-grid">
      <h2>系统管理</h2>
      <div className="stats-grid">
        <StatCard label="课程总数" value={String(data?.total_courses ?? 0)} />
        <StatCard
          label="用户总数"
          value={String(data?.total_users ?? 0)}
          onClick={() => setUserMgmtOpen(true)}
        />
        <StatCard label="会话总数" value={String(data?.total_sessions ?? 0)} />
        <StatCard label="消息总数" value={String(data?.total_messages ?? 0)} />
        <StatCard label="LLM 提供商" value={data?.llm_provider ?? '-'} />
        <StatCard label="向量库" value={data?.vector_db_type ?? '-'} />
      </div>

      <UserManagementDialog
        open={userMgmtOpen}
        onClose={() => setUserMgmtOpen(false)}
      />
    </div>
  )
}

interface StatCardProps {
  label: string
  value: string
  onClick?: () => void
}

function StatCard({ label, value, onClick }: StatCardProps) {
  return (
    <div
      className={`stat-card${onClick ? ' clickable' : ''}`}
      onClick={onClick}
      title={onClick ? `点击管理${label}` : undefined}
      role={onClick ? 'button' : undefined}
      tabIndex={onClick ? 0 : undefined}
      onKeyDown={
        onClick
          ? (e) => {
              if (e.key === 'Enter' || e.key === ' ') onClick()
            }
          : undefined
      }
    >
      <div className="muted">{label}</div>
      <div className="stat-value">{value}</div>
    </div>
  )
}
