import type { QuestionBank, QuestionBankMeta, UpsertQuestionBankResponse } from '../../types/api'
import { apiGetOr404, apiRequest } from './client'

export function getQuestionBankMeta(token: string, courseId: string) {
  return apiRequest<QuestionBankMeta>(`/courses/${courseId}/question-bank/meta`, { token })
}

/**
 * 获取完整题库；课程尚未建立题库时返回 null（404 不抛错）。
 */
export function getQuestionBank(token: string, courseId: string) {
  return apiGetOr404<{ bank: QuestionBank }>(`/courses/${courseId}/question-bank`, token)
}

export function upsertQuestionBank(
  token: string,
  courseId: string,
  payload: { sets: unknown[] },
) {
  return apiRequest<UpsertQuestionBankResponse>(`/courses/${courseId}/question-bank`, {
    method: 'PUT',
    token,
    body: payload,
  })
}

export function deleteQuestionBank(token: string, courseId: string) {
  return apiRequest<{ message: string }>(`/courses/${courseId}/question-bank`, {
    method: 'DELETE',
    token,
  })
}
