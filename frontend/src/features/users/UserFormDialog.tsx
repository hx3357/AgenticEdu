import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Modal } from '../../components/Modal'
import { useAuth } from '../auth/AuthContext'
import { createUser, updateUser, type UserItem } from '../../services/api/users'
import { USER_ROLE_OPTIONS, USER_MODAL_MAX_WIDTH } from './constants'
import { displayNotification } from '../notifications/NotificationContext'
import type { UserRole } from '../../types/api'

interface CreateMode {
  mode: 'create'
  user?: undefined
}

interface EditMode {
  mode: 'edit'
  user: UserItem
}

type UserFormDialogProps = (CreateMode | EditMode) & {
  open: boolean
  onClose: () => void
  onSaved: () => void
}

interface FormState {
  username: string
  password: string
  role: UserRole
}

const EMPTY_FORM: FormState = { username: '', password: '', role: 'student' }

export function UserFormDialog({ open, mode, user, onClose, onSaved }: UserFormDialogProps) {
  const { token, user: currentUser } = useAuth()
  const queryClient = useQueryClient()

  const [form, setForm] = useState<FormState>(() =>
    mode === 'edit' && user
      ? { username: user.username, password: '', role: user.role }
      : EMPTY_FORM,
  )

  const isCreate = mode === 'create'
  const isSelf = !isCreate && user != null && currentUser != null && user.id === currentUser.id

  function field(key: keyof FormState) {
    return {
      value: form[key],
      onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
        setForm((prev) => ({ ...prev, [key]: e.target.value })),
    }
  }

  const createMutation = useMutation({
    mutationFn: () =>
      createUser(token!, { username: form.username, password: form.password, role: form.role }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['users'] })
      await queryClient.invalidateQueries({ queryKey: ['system-info'] })
      displayNotification({ type: 'info', title: '操作成功', content: `用户 ${form.username} 已创建` })
      setForm(EMPTY_FORM)
      onSaved()
    },
    onError: (err: Error) => {
      displayNotification({ type: 'error', title: '创建失败', content: err.message })
    },
  })

  const editMutation = useMutation({
    mutationFn: () => {
      const payload: Record<string, string> = {}
      if (form.username !== user!.username) payload.username = form.username
      if (form.password) payload.password = form.password
      if (form.role !== user!.role) payload.role = form.role
      return updateUser(token!, user!.id, payload)
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['users'] })
      displayNotification({ type: 'info', title: '操作成功', content: '用户信息已更新' })
      onSaved()
    },
    onError: (err: Error) => {
      displayNotification({ type: 'error', title: '保存失败', content: err.message })
    },
  })

  const isPending = createMutation.isPending || editMutation.isPending

  function handleSubmit() {
    if (!form.username.trim()) {
      displayNotification({ type: 'error', title: '校验失败', content: '用户名不能为空' })
      return
    }
    if (isCreate && !form.password.trim()) {
      displayNotification({ type: 'error', title: '校验失败', content: '新建用户必须设置密码' })
      return
    }
    if (isCreate) {
      createMutation.mutate()
    } else {
      editMutation.mutate()
    }
  }

  return (
    <Modal
      open={open}
      title={isCreate ? '新建用户' : '修改用户'}
      onClose={onClose}
      maxWidth={USER_MODAL_MAX_WIDTH}
    >
      <div className="form-grid">
        <input placeholder="用户名" {...field('username')} />
        <input
          type="password"
          placeholder={isCreate ? '密码' : '新密码（留空则不修改）'}
          {...field('password')}
        />
        <select
          value={form.role}
          onChange={(e) => setForm((prev) => ({ ...prev, role: e.target.value as UserRole }))}
          disabled={isSelf}
          title={isSelf ? '不能修改自己的角色' : undefined}
        >
          {USER_ROLE_OPTIONS.map((opt) => (
            <option key={opt.value} value={opt.value}>
              {opt.label}
            </option>
          ))}
        </select>
        {isSelf && (
          <div className="muted" style={{ fontSize: 12 }}>
            不能修改自己的角色
          </div>
        )}
      </div>
      <button
        className="btn"
        style={{ marginTop: 16 }}
        onClick={handleSubmit}
        disabled={isPending}
      >
        {isPending ? '保存中...' : isCreate ? '创建用户' : '保存修改'}
      </button>
    </Modal>
  )
}
