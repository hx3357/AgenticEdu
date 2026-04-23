import type { LoginResponse, User } from '../../types/api'
import { apiRequest } from './client'

export function login(username: string, password: string) {
  return apiRequest<LoginResponse>('/auth/login', {
    method: 'POST',
    body: { username, password },
  })
}

export function getMe(token: string) {
  return apiRequest<{ user: User }>('/auth/me', {
    token,
  })
}
