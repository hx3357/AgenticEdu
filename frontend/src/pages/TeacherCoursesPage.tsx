import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../features/auth/AuthContext'
import { deleteCourse, listCourses } from '../services/api/courses'
import { CourseCard } from '../components/CourseCard'
import { CourseFormDialog } from '../features/courses/CourseFormDialog'
import { QuestionBankDialog } from '../features/questionBank/QuestionBankDialog'
import { FAB_OFFSET } from '../features/courses/constants'
import { displayNotification } from '../features/notifications/NotificationContext'
import type { Course } from '../types/api'

export function TeacherCoursesPage() {
  const { token, user } = useAuth()
  const navigate = useNavigate()
  const queryClient = useQueryClient()

  const { data: courses = [], isLoading, error } = useQuery({
    queryKey: ['courses'],
    queryFn: () => listCourses(token!),
    enabled: !!token,
  })

  const [createOpen, setCreateOpen] = useState(false)
  const [editCourse, setEditCourse] = useState<Course | null>(null)
  const [questionBankCourse, setQuestionBankCourse] = useState<Course | null>(null)

  const deleteCourseMutation = useMutation({
    mutationFn: (courseId: string) => deleteCourse(token!, courseId),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['courses'] })
      displayNotification({ type: 'info', title: '操作成功', content: '课程已删除' })
    },
    onError: (err: Error) => {
      displayNotification({ type: 'error', title: '删除失败', content: err.message })
    },
  })

  function canModifyCourse(course: Course): boolean {
    if (!user) return false
    if (user.role === 'admin') return true
    return course.teacher_id === user.id
  }

  function renderContent() {
    if (isLoading) return <div className="panel">加载课程中...</div>
    if (error) return <div className="panel error">{(error as Error).message}</div>
    if (courses.length === 0) return <div className="panel">暂无课程，点击右下角按钮新建课程。</div>
    return (
      <div className="course-card-grid">
        {courses.map((course) => {
          const modifiable = canModifyCourse(course)
          return (
            <CourseCard
              key={course.course_id}
              course={course}
              mode="teacher"
              canModify={modifiable}
              onEnterChat={() => navigate(`/student/chat/${course.course_id}`)}
              onEdit={modifiable ? () => setEditCourse(course) : undefined}
              onDelete={modifiable ? () => deleteCourseMutation.mutate(course.course_id!) : undefined}
            />
          )
        })}
      </div>
    )
  }

  return (
    <div className="page-grid">
      <h2>课程管理</h2>

      {renderContent()}

      {/* 新建课程 FAB — 始终可见 */}
      <button
        className="fab"
        style={{ bottom: FAB_OFFSET, right: FAB_OFFSET }}
        onClick={() => setCreateOpen(true)}
        aria-label="新建课程"
        title="新建课程"
      >
        ＋
      </button>

      {/* 新建课程对话框 */}
      <CourseFormDialog
        open={createOpen}
        mode="create"
        onClose={() => setCreateOpen(false)}
        onSaved={() => setCreateOpen(false)}
      />

      {/* 修改课程对话框 */}
      {editCourse && (
        <CourseFormDialog
          open
          mode="edit"
          course={editCourse}
          onClose={() => setEditCourse(null)}
          onSaved={() => setEditCourse(null)}
          onOpenQuestionBank={() => {
            setQuestionBankCourse(editCourse)
            setEditCourse(null)
          }}
        />
      )}

      {/* 题库编辑对话框 */}
      {questionBankCourse && (
        <QuestionBankDialog
          open
          courseId={questionBankCourse.course_id!}
          courseName={questionBankCourse.course_name}
          onClose={() => setQuestionBankCourse(null)}
        />
      )}
    </div>
  )
}
