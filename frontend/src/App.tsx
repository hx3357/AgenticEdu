import { Navigate, Route, Routes } from 'react-router-dom'
import { AppShell } from './components/AppShell'
import { AdminShell } from './components/AdminShell'
import { ProtectedRoute } from './components/ProtectedRoute'
import { LoginPage } from './pages/LoginPage'
import { AdminPage } from './pages/AdminPage'
import { AdminCoursesPage } from './pages/AdminCoursesPage'
import { TeacherCoursesPage } from './pages/TeacherCoursesPage'
import { StudentCoursesPage } from './pages/StudentCoursesPage'
import { ChatPage } from './pages/ChatPage'
import { DebugPanel } from './features/debug/DebugPanel'
import { NotificationContainer } from './features/notifications/NotificationContainer'

function App() {
  return (
    <>
    <DebugPanel />
    <NotificationContainer />
    <Routes>
      <Route path="/login" element={<LoginPage />} />

      <Route
        path="/admin"
        element={
          <ProtectedRoute roles={['admin']}>
            <AdminShell>
              <AdminPage />
            </AdminShell>
          </ProtectedRoute>
        }
      />

      <Route
        path="/admin/courses"
        element={
          <ProtectedRoute roles={['admin']}>
            <AdminShell>
              <AdminCoursesPage />
            </AdminShell>
          </ProtectedRoute>
        }
      />

      <Route
        path="/teacher/courses"
        element={
          <ProtectedRoute roles={['teacher', 'admin']}>
            <AppShell>
              <TeacherCoursesPage />
            </AppShell>
          </ProtectedRoute>
        }
      />

      <Route
        path="/student/courses"
        element={
          <ProtectedRoute roles={['student', 'teacher', 'admin']}>
            <AppShell>
              <StudentCoursesPage />
            </AppShell>
          </ProtectedRoute>
        }
      />

      <Route
        path="/student/chat/:courseId"
        element={
          <ProtectedRoute roles={['student', 'teacher', 'admin']}>
            <AppShell>
              <ChatPage />
            </AppShell>
          </ProtectedRoute>
        }
      />

      <Route path="/" element={<Navigate to="/login" replace />} />
    </Routes>
    </>
  )
}

export default App
