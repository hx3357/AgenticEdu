import { useEffect, useRef, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Modal } from '../../components/Modal'
import { useAuth } from '../auth/AuthContext'
import { listUsers, deleteUser, type UserItem } from '../../services/api/users'
import { displayNotification } from '../notifications/NotificationContext'
import { UserFormDialog } from './UserFormDialog'
import {
  USER_PAGE_SIZE_DEFAULT,
  USER_PAGE_SIZE_OPTIONS,
  USER_ROLE_LABEL,
  USER_ROLE_OPTIONS,
  USER_SEARCH_DEBOUNCE_MS,
  USER_MODAL_MAX_WIDTH,
} from './constants'

interface Props {
  open: boolean
  onClose: () => void
}

export function UserManagementDialog({ open, onClose }: Props) {
  const { token, user: currentUser } = useAuth()
  const queryClient = useQueryClient()

  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(USER_PAGE_SIZE_DEFAULT)
  const [searchInput, setSearchInput] = useState('')
  const [search, setSearch] = useState('')
  const [roleFilter, setRoleFilter] = useState('')
  const debounceTimer = useRef<ReturnType<typeof setTimeout> | null>(null)

  const [formTarget, setFormTarget] = useState<UserItem | null>(null)
  const [createOpen, setCreateOpen] = useState(false)

  // 重置到第 1 页（搜索/筛选变化时调用）
  function resetPage() {
    setPage(1)
  }

  function handleSearchChange(e: React.ChangeEvent<HTMLInputElement>) {
    const val = e.target.value
    setSearchInput(val)
    if (debounceTimer.current) clearTimeout(debounceTimer.current)
    debounceTimer.current = setTimeout(() => {
      setSearch(val)
      resetPage()
    }, USER_SEARCH_DEBOUNCE_MS)
  }

  function handleRoleChange(e: React.ChangeEvent<HTMLSelectElement>) {
    setRoleFilter(e.target.value)
    resetPage()
  }

  // 关闭时重置状态
  useEffect(() => {
    if (!open) {
      setSearchInput('')
      setSearch('')
      setRoleFilter('')
      setPage(1)
    }
  }, [open])

  const { data, isLoading, error } = useQuery({
    queryKey: ['users', page, pageSize, search, roleFilter],
    queryFn: () =>
      listUsers(token!, {
        page,
        page_size: pageSize,
        search: search || undefined,
        role: roleFilter || undefined,
      }),
    enabled: open && !!token,
  })

  const totalPages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1

  const deleteMutation = useMutation({
    mutationFn: (userId: number) => deleteUser(token!, userId),
    onSuccess: async (_res, userId) => {
      await queryClient.invalidateQueries({ queryKey: ['users'] })
      await queryClient.invalidateQueries({ queryKey: ['system-info'] })
      displayNotification({ type: 'info', title: '操作成功', content: '用户已删除' })
      // 若当页最后一条被删则翻回上一页
      if (data && data.items.length === 1 && page > 1) {
        setPage((p) => p - 1)
      }
    },
    onError: (err: Error) => {
      displayNotification({ type: 'error', title: '删除失败', content: err.message })
    },
  })

  function handleDelete(user: UserItem) {
    if (!window.confirm(`确定删除用户「${user.username}」吗？此操作不可撤销。`)) return
    deleteMutation.mutate(user.id)
  }

  function renderTableBody() {
    if (isLoading) {
      return (
        <tr>
          <td colSpan={5} style={{ textAlign: 'center', padding: 24 }}>
            加载中...
          </td>
        </tr>
      )
    }
    if (error) {
      return (
        <tr>
          <td colSpan={5} style={{ textAlign: 'center', color: '#d00', padding: 24 }}>
            {(error as Error).message}
          </td>
        </tr>
      )
    }
    if (!data || data.items.length === 0) {
      return (
        <tr>
          <td colSpan={5} style={{ textAlign: 'center', padding: 24, color: '#888' }}>
            暂无用户数据
          </td>
        </tr>
      )
    }
    return data.items.map((u) => {
      const isSelf = currentUser?.id === u.id
      return (
        <tr key={u.id}>
          <td>{u.id}</td>
          <td>{u.username}{isSelf && <span className="muted" style={{ marginLeft: 6, fontSize: 11 }}>(我)</span>}</td>
          <td>{USER_ROLE_LABEL[u.role] ?? u.role}</td>
          <td style={{ fontSize: 12, color: '#888' }}>{u.created_at?.slice(0, 19).replace('T', ' ')}</td>
          <td>
            <div style={{ display: 'flex', gap: 6 }}>
              <button
                className="btn btn-outline"
                style={{ padding: '4px 10px', fontSize: 12 }}
                onClick={() => setFormTarget(u)}
              >
                改
              </button>
              <button
                className="btn btn-outline"
                style={{ padding: '4px 10px', fontSize: 12 }}
                disabled={isSelf || deleteMutation.isPending}
                title={isSelf ? '不能删除当前登录账号' : '删除用户'}
                onClick={() => handleDelete(u)}
              >
                删
              </button>
            </div>
          </td>
        </tr>
      )
    })
  }

  return (
    <>
      <Modal open={open} title="用户管理" onClose={onClose} maxWidth={USER_MODAL_MAX_WIDTH}>
        {/* 工具栏 */}
        <div className="um-toolbar">
          <input
            className="um-search"
            placeholder="搜索用户名..."
            value={searchInput}
            onChange={handleSearchChange}
          />
          <select className="um-role-filter" value={roleFilter} onChange={handleRoleChange}>
            <option value="">全部角色</option>
            {USER_ROLE_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
          <button
            className="btn"
            style={{ marginLeft: 'auto' }}
            onClick={() => setCreateOpen(true)}
          >
            ＋ 新建用户
          </button>
        </div>

        {/* 数据表格 */}
        <div className="um-table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th style={{ width: 50 }}>ID</th>
                <th>用户名</th>
                <th style={{ width: 90 }}>角色</th>
                <th style={{ width: 160 }}>创建时间</th>
                <th style={{ width: 100 }}>操作</th>
              </tr>
            </thead>
            <tbody>{renderTableBody()}</tbody>
          </table>
        </div>

        {/* 分页栏 */}
        <div className="um-pagination">
          <span className="muted">共 {data?.total ?? 0} 条</span>
          <div className="pagination">
            <button
              className="btn btn-outline pagination-btn"
              disabled={page <= 1}
              onClick={() => setPage((p) => p - 1)}
            >
              ‹
            </button>
            <span className="pagination-info">
              第 {page} / {totalPages} 页
            </span>
            <button
              className="btn btn-outline pagination-btn"
              disabled={page >= totalPages}
              onClick={() => setPage((p) => p + 1)}
            >
              ›
            </button>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginLeft: 'auto' }}>
            <span className="muted">每页</span>
            <select
              value={pageSize}
              onChange={(e) => {
                setPageSize(Number(e.target.value))
                setPage(1)
              }}
            >
              {USER_PAGE_SIZE_OPTIONS.map((n) => (
                <option key={n} value={n}>
                  {n}
                </option>
              ))}
            </select>
            <span className="muted">条</span>
          </div>
        </div>
      </Modal>

      {/* 新建用户弹窗 */}
      <UserFormDialog
        open={createOpen}
        mode="create"
        onClose={() => setCreateOpen(false)}
        onSaved={() => setCreateOpen(false)}
      />

      {/* 编辑用户弹窗 */}
      {formTarget && (
        <UserFormDialog
          open
          mode="edit"
          user={formTarget}
          onClose={() => setFormTarget(null)}
          onSaved={() => setFormTarget(null)}
        />
      )}
    </>
  )
}
