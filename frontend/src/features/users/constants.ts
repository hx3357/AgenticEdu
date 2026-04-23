import type { UserRole } from '../../types/api'

/** 默认每页条数 */
export const USER_PAGE_SIZE_DEFAULT = 10

/** 每页条数选项 */
export const USER_PAGE_SIZE_OPTIONS = [10, 20, 50] as const

/** 角色选项（用于下拉框与筛选器） */
export const USER_ROLE_OPTIONS: { value: UserRole; label: string }[] = [
  { value: 'admin', label: '管理员' },
  { value: 'teacher', label: '教师' },
  { value: 'student', label: '学生' },
]

/** 角色显示文本快查表 */
export const USER_ROLE_LABEL: Record<UserRole, string> = {
  admin: '管理员',
  teacher: '教师',
  student: '学生',
}

/** 搜索框防抖延迟（ms） */
export const USER_SEARCH_DEBOUNCE_MS = 300

/** 用户管理对话框最大宽度（px） */
export const USER_MODAL_MAX_WIDTH = 860
