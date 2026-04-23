import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../features/auth/AuthContext'
import { getRoleHome } from '../components/ProtectedRoute'

export function LoginPage() {
  const { login } = useAuth()
  const navigate = useNavigate()
  const [username, setUsername] = useState('student')
  const [password, setPassword] = useState('student123')
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  return (
    <div className="login-page">
      <div className="login-card">
        <h1>智能教育系统登录</h1>
        <p className="muted">默认测试账号：admin/teacher/student</p>
        <form
          onSubmit={async (e) => {
            e.preventDefault()
            setError('')
            setSubmitting(true)
            try {
              const user = await login(username, password)
              navigate(getRoleHome(user.role), { replace: true })
            } catch (err) {
              setError(err instanceof Error ? err.message : '登录失败')
            } finally {
              setSubmitting(false)
            }
          }}
        >
          <label>
            用户名
            <input value={username} onChange={(e) => setUsername(e.target.value)} />
          </label>
          <label>
            密码
            <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} />
          </label>
          {error ? <div className="error">{error}</div> : null}
          <button className="btn" disabled={submitting} type="submit">
            {submitting ? '登录中...' : '登录'}
          </button>
        </form>
      </div>
    </div>
  )
}
