import type { UserRole } from '../../types/api'
import { apiRequest } from './client'

export interface UserItem {
  id: number
  username: string
  role: UserRole
  created_at: string
}

export interface UserListResponse {
  items: UserItem[]
  total: number
  page: number
  page_size: number
}

export interface UserListParams {
  page?: number
  page_size?: number
  search?: string
  role?: string
}

export interface UserCreatePayload {
  username: string
  password: string
  role: UserRole
}

export interface UserUpdatePayload {
  username?: string
  password?: string
  role?: UserRole
}

export function listUsers(token: string, params: UserListParams = {}) {
  const query = new URLSearchParams()
  if (params.page !== undefined) query.set('page', String(params.page))
  if (params.page_size !== undefined) query.set('page_size', String(params.page_size))
  if (params.search) query.set('search', params.search)
  if (params.role) query.set('role', params.role)
  const qs = query.toString()
  return apiRequest<UserListResponse>(`/users${qs ? `?${qs}` : ''}`, { token })
}

export function createUser(token: string, payload: UserCreatePayload) {
  return apiRequest<{ user: UserItem }>('/users', {
    method: 'POST',
    token,
    body: payload,
  })
}

export function updateUser(token: string, userId: number, payload: UserUpdatePayload) {
  return apiRequest<{ user: UserItem }>(`/users/${userId}`, {
    method: 'PUT',
    token,
    body: payload,
  })
}

export function deleteUser(token: string, userId: number) {
  return apiRequest<{ message: string }>(`/users/${userId}`, {
    method: 'DELETE',
    token,
  })
}
