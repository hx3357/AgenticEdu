import { useQuery } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../features/auth/AuthContext'
import { listCourses } from '../services/api/courses'
import { CourseCard } from '../components/CourseCard'

export function StudentCoursesPage() {
  const { token } = useAuth()
  const navigate = useNavigate()
  const { data: courses = [], isLoading, error } = useQuery({
    queryKey: ['courses'],
    queryFn: () => listCourses(token!),
    enabled: !!token,
  })

  if (isLoading) return <div className="panel">加载课程中...</div>
  if (error) return <div className="panel error">{(error as Error).message}</div>

  return (
    <div className="page-grid">
      <h2>课程浏览</h2>
      <div className="course-card-grid">
        {courses.map((course) => (
          <CourseCard
            key={course.course_id}
            course={course}
            mode="student"
            onEnterChat={() => navigate(`/student/chat/${course.course_id}`)}
          />
        ))}
      </div>
    </div>
  )
}
