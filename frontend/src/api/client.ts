/**
 * Typed fetch wrapper for the PIS FastAPI backend.
 * Optional `X-API-Key` from local UI setting or `VITE_PIS_API_KEY` (never hardcode).
 */

import { resolveApiKey } from './auth'

export class ApiError extends Error {
  readonly status: number
  readonly body: unknown

  constructor(status: number, message: string, body: unknown = null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.body = body
  }
}

export type QueryValue = string | number | boolean | null | undefined

export type ApiClientOptions = {
  baseUrl?: string
  /**
   * When provided (including empty string), used as `X-API-Key` and local/env
   * resolution is skipped. Omit to resolve from UI setting then Vite env.
   */
  apiKey?: string | null
  fetch?: typeof fetch
}

function trimTrailingSlash(url: string): string {
  return url.replace(/\/+$/, '')
}

function buildQuery(params?: Record<string, QueryValue>): string {
  if (!params) return ''
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null) continue
    search.set(key, String(value))
  }
  const qs = search.toString()
  return qs ? `?${qs}` : ''
}

function defaultBaseUrl(): string {
  const fromEnv = import.meta.env.VITE_API_BASE_URL
  if (typeof fromEnv === 'string' && fromEnv.trim()) {
    return trimTrailingSlash(fromEnv.trim())
  }
  // Empty / unset = same-origin (Docker SPA at /app, or relative fetch).
  // Vite-dev: set VITE_API_BASE_URL=http://127.0.0.1:8000 in frontend/.env.
  return ''
}

export type ApiClient = ReturnType<typeof createApiClient>

export function createApiClient(options: ApiClientOptions = {}) {
  const baseUrl = trimTrailingSlash(options.baseUrl ?? defaultBaseUrl())
  const hasExplicitKey = Object.prototype.hasOwnProperty.call(options, 'apiKey')
  const fetchFn = options.fetch ?? globalThis.fetch.bind(globalThis)

  function currentApiKey(): string {
    if (hasExplicitKey) {
      return resolveApiKey(options.apiKey)
    }
    // Re-read localStorage each request so UI settings apply immediately.
    return resolveApiKey()
  }

  async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
    const headers = new Headers(init.headers)
    if (!headers.has('Accept')) {
      headers.set('Accept', 'application/json')
    }
    // FormData must keep browser multipart boundary — never force JSON CT.
    if (
      init.body != null &&
      !headers.has('Content-Type') &&
      !(init.body instanceof FormData)
    ) {
      headers.set('Content-Type', 'application/json')
    }
    const apiKey = currentApiKey()
    if (apiKey && !headers.has('X-API-Key')) {
      headers.set('X-API-Key', apiKey)
    }

    const normalizedPath = path.startsWith('/') ? path : `/${path}`
    const response = await fetchFn(`${baseUrl}${normalizedPath}`, {
      ...init,
      headers,
    })

    if (!response.ok) {
      let body: unknown = null
      const text = await response.text()
      if (text) {
        try {
          body = JSON.parse(text) as unknown
        } catch {
          body = text
        }
      }
      throw new ApiError(
        response.status,
        `API ${response.status} ${init.method ?? 'GET'} ${normalizedPath}`,
        body,
      )
    }

    if (response.status === 204) {
      return undefined as T
    }

    return (await response.json()) as T
  }

  return {
    baseUrl,
    get apiKeyConfigured(): boolean {
      return Boolean(currentApiKey())
    },

    request,

    get<T>(path: string, query?: Record<string, QueryValue>): Promise<T> {
      return request<T>(`${path}${buildQuery(query)}`, { method: 'GET' })
    },

    post<T>(path: string, body?: unknown): Promise<T> {
      return request<T>(path, {
        method: 'POST',
        body: body === undefined ? undefined : JSON.stringify(body),
      })
    },

    /** Multipart POST (e.g. CSV upload). Does not set Content-Type. */
    postForm<T>(
      path: string,
      formData: FormData,
      query?: Record<string, QueryValue>,
    ): Promise<T> {
      return request<T>(`${path}${buildQuery(query)}`, {
        method: 'POST',
        body: formData,
      })
    },

    patch<T>(path: string, body?: unknown): Promise<T> {
      return request<T>(path, {
        method: 'PATCH',
        body: body === undefined ? undefined : JSON.stringify(body),
      })
    },

    delete(path: string): Promise<void> {
      return request<void>(path, { method: 'DELETE' })
    },
  }
}

/** Default shared client (env / local UI setting). Prefer `createApiClient` in tests. */
export const apiClient = createApiClient()
