import { apiRequest } from './client'

export interface SystemInfo {
  total_courses: number
  total_users: number
  total_sessions: number
  total_messages: number
  llm_provider: string
  vector_db_type: string
  status: string
}

export function getSystemInfo(token: string) {
  return apiRequest<SystemInfo>('/system/info', { token })
}
