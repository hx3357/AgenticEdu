import { useAuth } from '../features/auth/AuthContext'
import { resolveStatuses, runStatusHook } from '../features/courseStatus'
import { displayNotification } from '../features/notifications/NotificationContext'
import { getApiBaseUrl } from '../services/api/client'
import { BTN_TEST_RAG } from '../features/admin/constants'
import type { Course } from '../types/api'

interface CourseCardProps {
  course: Course
  mode: 'student' | 'teacher' | 'admin'
  /** 当前用户是否有权修改/删除该课程（由父组件计算） */
  canModify?: boolean
  onEnterChat: () => void
  onEdit?: () => void
  onDelete?: () => void
  /** admin 模式下点击「测试 RAG」的回调 */
  onTestRag?: () => void
  onManageQuestionBank?: () => void
}

function normalizePath(path: string): string {
  return path.replaceAll('\\', '/').replace(/^(\.\/|data\/)/, '')
}

export function CourseCard({ course, mode, canModify = false, onEnterChat, onEdit, onDelete, onTestRag, onManageQuestionBank }: CourseCardProps) {
  const { user } = useAuth()
  const statuses = mode === 'teacher' ? resolveStatuses(course.status_flags) : []

  function handleEnterChat() {
    if (mode === 'teacher' && user) {
      runStatusHook(course.status_flags, 'beforeEnterChat', {
        course,
        role: user.role,
        userId: user.id,
        notify: displayNotification,
      })
    }
    onEnterChat()
  }

  function handleEdit() {
    if (user && onEdit) {
      runStatusHook(course.status_flags, 'beforeEdit', {
        course,
        role: user.role,
        userId: user.id,
        notify: displayNotification,
      })
      onEdit()
    }
  }

  function handleDelete() {
    if (onDelete && window.confirm(`确认删除课程「${course.course_name}」？此操作不可撤销。`)) {
      onDelete()
    }
  }

  return (
    <div className="course-card">
      {course.thumbnail_path ? (
        <img
          src={`${getApiBaseUrl().replace('/api/v1', '')}/static/${normalizePath(course.thumbnail_path)}`}
          alt={course.course_name}
        />
      ) : (
        <div className="thumb-placeholder">No Image</div>
      )}

      <h3 className="course-card-title">{course.course_name}</h3>

      {/* 教师端状态图标行（仅课程所有者可见） */}
      {canModify && statuses.length > 0 && (
        <div className="course-status-row">
          {statuses.map((s) => (
            <span key={s.key} className="status-icon" title={s.label} aria-label={s.label}>
              <s.Icon size={16} />
              <span className="status-icon-label">{s.label}</span>
            </span>
          ))}
        </div>
      )}

      <p className="muted">{course.department} · {course.semester}</p>
      <p className="muted">{course.class_time}</p>

      <div className="course-card-actions">
        <button className="btn" onClick={handleEnterChat}>
          进入问答
        </button>
        {canModify && (
          <>
            <button
              className="btn btn-outline btn-icon"
              onClick={handleEdit}
              title="修改课程"
              aria-label="修改课程"
            >
              {/* 铅笔图标 */}
              <svg width="15" height="15" viewBox="0 0 15 15" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
                <path d="M11.07 1.43a1.5 1.5 0 0 1 2.12 2.12L4.5 12.24l-2.83.71.71-2.83L11.07 1.43Z" stroke="currentColor" strokeWidth="1.2" strokeLinejoin="round"/>
                <line x1="9.5" y1="3" x2="12" y2="5.5" stroke="currentColor" strokeWidth="1.2"/>
              </svg>
            </button>
            <button
              className="btn btn-danger btn-icon"
              onClick={handleDelete}
              title="删除课程"
              aria-label="删除课程"
            >
              {/* 垃圾桶图标 */}
              <svg width="15" height="15" viewBox="0 0 15 15" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
                <path d="M2.5 4.5h10M6 4.5V3a.5.5 0 0 1 .5-.5h2a.5.5 0 0 1 .5.5v1.5M5.5 4.5l.5 7h3l.5-7" stroke="currentColor" strokeWidth="1.2" strokeLinecap="round" strokeLinejoin="round"/>
                <path d="M3.5 4.5l.8 8a.5.5 0 0 0 .5.5h5.4a.5.5 0 0 0 .5-.5l.8-8" stroke="currentColor" strokeWidth="1.2" strokeLinecap="round"/>
              </svg>
            </button>
          </>
        )}
        {onTestRag && (
          <button className="btn btn-outline" onClick={onTestRag}>
            {BTN_TEST_RAG}
          </button>
        )}
        {mode === 'admin' && onManageQuestionBank && (
          <button className="btn btn-outline" onClick={onManageQuestionBank}>
            题库管理
          </button>
        )}
      </div>
    </div>
  )
}
