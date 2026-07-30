/**
 * API key resolution for SPA auth (`X-API-Key`).
 * Sources (never hardcoded): explicit option → local UI setting → `VITE_PIS_API_KEY`.
 */

/** localStorage key for the optional UI-local API key setting. */
export const LOCAL_API_KEY_STORAGE_KEY = 'pis.localApiKey'

export type StorageLike = Pick<Storage, 'getItem' | 'setItem' | 'removeItem'>

function safeStorage(): StorageLike | null {
  try {
    if (typeof localStorage === 'undefined') return null
    return localStorage
  } catch {
    return null
  }
}

/** Read API key saved from the local UI setting (empty if unset). */
export function getLocalApiKey(storage: StorageLike | null = safeStorage()): string {
  if (!storage) return ''
  try {
    return (storage.getItem(LOCAL_API_KEY_STORAGE_KEY) ?? '').trim()
  } catch {
    return ''
  }
}

/** Persist or clear the local UI API key setting. Empty string clears. */
export function setLocalApiKey(
  key: string,
  storage: StorageLike | null = safeStorage(),
): void {
  if (!storage) return
  const trimmed = key.trim()
  try {
    if (!trimmed) {
      storage.removeItem(LOCAL_API_KEY_STORAGE_KEY)
      return
    }
    storage.setItem(LOCAL_API_KEY_STORAGE_KEY, trimmed)
  } catch {
    // Quota / private mode — ignore; env key may still apply.
  }
}

export function clearLocalApiKey(storage: StorageLike | null = safeStorage()): void {
  setLocalApiKey('', storage)
}

/** Vite env key (`VITE_PIS_API_KEY`); never a hardcoded secret. */
export function envApiKey(): string {
  const fromEnv = import.meta.env.VITE_PIS_API_KEY
  return typeof fromEnv === 'string' ? fromEnv.trim() : ''
}

/**
 * Resolve the key to send as `X-API-Key`.
 * - If `explicit` is passed (including `''`), use it only — tests can force empty.
 * - Otherwise: local UI setting, then Vite env.
 */
export function resolveApiKey(explicit?: string | null): string {
  if (explicit !== undefined && explicit !== null) {
    return String(explicit).trim()
  }
  return getLocalApiKey() || envApiKey()
}

/** True when `error` is an `ApiError` with HTTP 401 (avoids circular import). */
export function isUnauthorized(error: unknown): boolean {
  return (
    typeof error === 'object' &&
    error !== null &&
    (error as { name?: string }).name === 'ApiError' &&
    (error as { status?: number }).status === 401
  )
}

/** User-facing copy when a protected route returns 401. */
export const UNAUTHORIZED_USER_MESSAGE =
  'API key required or invalid. Set VITE_PIS_API_KEY or save a key in local settings.'
