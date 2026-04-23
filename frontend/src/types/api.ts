export type UserRole = 'admin' | 'teacher' | 'student'

export interface User {
  id: number
  username: string
  role: UserRole
}

export interface LoginResponse {
  access_token: string
  token_type: string
  user: User
}

export interface Course {
  id?: number
  course_code?: string
  course_id?: string
  course_name: string
  description: string
  thumbnail_path: string
  class_time: string
  semester: string
  department: string
  document_count?: number
  status?: string
  status_flags?: string[]
  teacher_id?: number | null
}

export interface SessionItem {
  id: number
  session_code: string
  course_id: number
  user_id: number
  title: string
  is_default: number
  last_message_at: string | null
  created_at: string
  updated_at: string
}

export interface ChatMessage {
  role: 'user' | 'assistant' | 'system'
  content: string
  message_index?: number
  created_at?: string
  sources?: string[]
}

export interface AskResponse {
  answer: string
  sources: string[]
  course_id: string
  session_id: string
}
