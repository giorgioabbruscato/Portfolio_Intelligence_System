import { afterEach, describe, expect, it, vi } from 'vitest'
import {
  LOCAL_API_KEY_STORAGE_KEY,
  clearLocalApiKey,
  getLocalApiKey,
  isUnauthorized,
  resolveApiKey,
  setLocalApiKey,
} from './auth'
import { ApiError, createApiClient } from './client'
import { advise } from './advise'

function memoryStorage(initial: Record<string, string> = {}) {
  const map = new Map<string, string>(Object.entries(initial))
  return {
    getItem: (key: string) => map.get(key) ?? null,
    setItem: (key: string, value: string) => {
      map.set(key, value)
    },
    removeItem: (key: string) => {
      map.delete(key)
    },
  }
}

describe('api auth key resolution', () => {
  afterEach(() => {
    localStorage.clear()
    vi.unstubAllEnvs()
    vi.restoreAllMocks()
  })

  it('reads and writes local UI setting without hardcoding secrets', () => {
    const storage = memoryStorage()
    expect(getLocalApiKey(storage)).toBe('')
    setLocalApiKey('  local-dev-key  ', storage)
    expect(storage.getItem(LOCAL_API_KEY_STORAGE_KEY)).toBe('local-dev-key')
    expect(getLocalApiKey(storage)).toBe('local-dev-key')
    clearLocalApiKey(storage)
    expect(getLocalApiKey(storage)).toBe('')
  })

  it('resolveApiKey prefers explicit, then local, then env', () => {
    vi.stubEnv('VITE_PIS_API_KEY', 'from-env')
    setLocalApiKey('from-local')
    expect(resolveApiKey('explicit')).toBe('explicit')
    expect(resolveApiKey('')).toBe('')
    expect(resolveApiKey()).toBe('from-local')
    clearLocalApiKey()
    expect(resolveApiKey()).toBe('from-env')
  })

  it('createApiClient sends X-API-Key from local UI setting', async () => {
    setLocalApiKey('ui-stored-key')
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ results: [] }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      }),
    )
    const client = createApiClient({
      baseUrl: 'http://api.test',
      fetch: fetchMock as unknown as typeof fetch,
    })

    await client.get('/holdings')

    const headers = new Headers(
      (fetchMock.mock.calls[0] as [string, RequestInit])[1].headers,
    )
    expect(headers.get('X-API-Key')).toBe('ui-stored-key')
  })

  it('isUnauthorized detects ApiError 401', () => {
    expect(isUnauthorized(new ApiError(401, 'nope', { detail: 'x' }))).toBe(true)
    expect(isUnauthorized(new ApiError(403, 'nope'))).toBe(false)
    expect(isUnauthorized(new Error('x'))).toBe(false)
  })
})

describe('protected route auth Verifica', () => {
  afterEach(() => {
    localStorage.clear()
    vi.restoreAllMocks()
  })

  it('without key on protected route → ApiError 401 (UI can catch)', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ detail: 'Invalid or missing API key' }), {
        status: 401,
        headers: { 'Content-Type': 'application/json' },
      }),
    )
    const client = createApiClient({
      baseUrl: 'http://api.test',
      apiKey: '',
      fetch: fetchMock as unknown as typeof fetch,
    })

    let caught: unknown
    try {
      await advise({ query_text: 'review' }, client)
    } catch (error) {
      caught = error
    }

    expect(isUnauthorized(caught)).toBe(true)
    expect(caught).toMatchObject({ status: 401 })
    const headers = new Headers(
      (fetchMock.mock.calls[0] as [string, RequestInit])[1].headers,
    )
    expect(headers.get('X-API-Key')).toBeNull()
  })

  it('with mock key → protected route returns 200 and sends header', async () => {
    const body = {
      proposal: {
        proposal: 'Hold',
        rationale: 'ok',
        metric_references: [],
        confidence: 0.5,
      },
      holdings_count: 1,
      journal_entry: null,
    }
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify(body), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      }),
    )
    const client = createApiClient({
      baseUrl: 'http://api.test',
      apiKey: 'mock-key',
      fetch: fetchMock as unknown as typeof fetch,
    })

    const result = await advise({ query_text: 'review' }, client)

    expect(result.holdings_count).toBe(1)
    const headers = new Headers(
      (fetchMock.mock.calls[0] as [string, RequestInit])[1].headers,
    )
    expect(headers.get('X-API-Key')).toBe('mock-key')
  })
})
