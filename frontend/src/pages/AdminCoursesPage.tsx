import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../features/auth/AuthContext'
import { deleteCourse, listCourses } from '../services/api/courses'
import { CourseCard } from '../components/CourseCard'
import { CourseFormDialog } from '../features/courses/CourseFormDialog'
import { RagTestDialog } from '../features/admin/RagTestDialog'
import { QuestionBankJsonDialog } from '../features/admin/QuestionBankJsonDialog'
import { FAB_OFFSET } from '../features/courses/constants'
import { displayNotification } from '../features/notifications/NotificationContext'
import type { Course } from '../types/api'

// course_<id> 前缀，与后端 VECTOR_COLLECTION_COURSE_PREFIX 保持一致
const COLLECTION_COURSE_PREFIX = 'course_'

export function AdminCoursesPage() {
  const { token } = useAuth()
  const navigate = useNavigate()
  const queryClient = useQueryClient()

  const { data: courses = [], isLoading, error } = useQuery({
    queryKey: ['courses'],
    queryFn: () => listCourses(token!),
    enabled: !!token,
  })

  const [createOpen, setCreateOpen] = useState(false)
  const [editCourse, setEditCourse] = useState<Course | null>(null)
  const [ragCourse, setRagCourse] = useState<Course | null>(null)
  const [qbCourse, setQbCourse] = useState<Course | null>(null)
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

  function renderContent() {
    if (isLoading) return <div className="panel">加载课程中...</div>
    if (error) return <div className="panel error">{(error as Error).message}</div>
    if (courses.length === 0)
      return <div className="panel">暂无课程，点击右下角按钮新建课程。</div>

    return (
      <div className="course-card-grid">
        {courses.map((course) => (
          <CourseCard
            key={course.course_id}
            course={course}
            mode="admin"
            canModify
            onEnterChat={() => navigate(`/student/chat/${course.course_id}`)}
            onEdit={() => setEditCourse(course)}
            onDelete={() => deleteCourseMutation.mutate(course.course_id!)}
            onTestRag={() => setRagCourse(course)}
            onManageQuestionBank={() => setQbCourse(course)}
          />
        ))}
      </div>
    )
  }

  return (
    <div className="page-grid">
      <h2>课程管理（全部）</h2>

      {renderContent()}

      {/* 新建课程 FAB */}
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

      {/* 教师结构化题库编辑（从 CourseFormDialog 跳过来） */}
      {questionBankCourse && (
        <QuestionBankJsonDialog
          open
          courseId={questionBankCourse.course_id!}
          courseName={questionBankCourse.course_name}
          onClose={() => setQuestionBankCourse(null)}
        />
      )}

      {/* RAG 测试对话框 */}
      {ragCourse && (
        <RagTestDialog
          open
          onClose={() => setRagCourse(null)}
          defaultCollection={`${COLLECTION_COURSE_PREFIX}${ragCourse.course_id}`}
        />
      )}

      {/* Admin JSON 题库编辑器 */}
      {qbCourse && (
        <QuestionBankJsonDialog
          open
          courseId={qbCourse.course_id!}
          courseName={qbCourse.course_name}
          onClose={() => setQbCourse(null)}
        />
      )}
    </div>
  )
}
