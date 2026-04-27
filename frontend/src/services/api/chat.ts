import type { AskResponse, ContextBlock, SessionDetail, SessionItem } from '../../types/api'
import { apiRequest } from './client'

export function listSessions(token: string, courseId: string) {
  return apiRequest<{ default_session_id: string; sessions: SessionItem[] }>(
    `/courses/${courseId}/sessions`,
    { token },
  )
}

export function createSession(token: string, courseId: string, title?: string) {
  return apiRequest<{ session: SessionItem }>(`/courses/${courseId}/sessions`, {
    method: 'POST',
    token,
    body: { title },
  })
}

export function getSessionDetail(token: string, sessionId: string) {
  return apiRequest<{ session: SessionDetail; blocks: ContextBlock[]; warnings: string[] }>(
    `/sessions/${sessionId}`,
    { token },
  )
}

export function resetSession(token: string, sessionId: string) {
  return apiRequest<{ message: string; session_id: string }>(`/sessions/${sessionId}/reset`, {
    method: 'POST',
    token,
  })
}

export function askQuestion(
  token: string,
  payload: { course_id: string; session_id: string; question: string },
) {
  return apiRequest<AskResponse>('/ask', {
    method: 'POST',
    token,
    body: payload,
  })
}
