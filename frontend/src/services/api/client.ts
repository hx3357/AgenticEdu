const DEFAULT_BASE_URL = 'http://localhost:34567/api/v1'
const DEFAULT_WS_BASE_URL = 'ws://localhost:34567/ws'

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? DEFAULT_BASE_URL
const WS_BASE_URL = import.meta.env.VITE_WS_BASE_URL ?? DEFAULT_WS_BASE_URL

function buildHeaders(token?: string, isJson = true): HeadersInit {
  const headers: HeadersInit = {}
  if (isJson) {
    headers['Content-Type'] = 'application/json'
  }
  if (token) {
    headers.Authorization = `Bearer ${token}`
  }
  return headers
}

export async function apiRequest<T>(
  path: string,
  options: {
    method?: string
    token?: string
    body?: unknown
    formData?: FormData
  } = {},
): Promise<T> {
  const { method = 'GET', token, body, formData } = options
  const isJson = !formData
  const response = await fetch(`${API_BASE_URL}${path}`, {
    method,
    headers: buildHeaders(token, isJson),
    body: formData ?? (body ? JSON.stringify(body) : undefined),
  })

  if (!response.ok) {
    let detail = `HTTP ${response.status}`
    try {
      const data = (await response.json()) as { detail?: string }
      if (data.detail) {
        detail = data.detail
      }
    } catch {
      // ignore parse errors
    }
    throw new Error(detail)
  }

  return response.json() as Promise<T>
}

/**
 * GET JSON；当响应为 404 时返回 null，不抛错（用于「资源尚未建立」的语义，如空题库）。
 * 其他非 2xx 仍按 apiRequest 行为抛错。
 */
export async function apiGetOr404<T>(path: string, token?: string): Promise<T | null> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    method: 'GET',
    headers: buildHeaders(token, true),
  })
  if (response.status === 404) {
    return null
  }
  if (!response.ok) {
    let detail = `HTTP ${response.status}`
    try {
      const data = (await response.json()) as { detail?: string }
      if (data.detail) {
        detail = data.detail
      }
    } catch {
      // ignore parse errors
    }
    throw new Error(detail)
  }
  return response.json() as Promise<T>
}

export function getApiBaseUrl(): string {
  return API_BASE_URL
}

export function getWsBaseUrl(): string {
  return WS_BASE_URL
}
