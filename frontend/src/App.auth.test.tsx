import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import { clearLocalApiKey, setLocalApiKey } from './api/auth'

function jsonResponse(data: unknown, status = 200): Response {
  return new Response(JSON.stringify(data), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

function mockApiFetch(
  overrides: (url: string, init?: RequestInit) => Response | null = () => null,
) {
  return vi.fn().mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    const overridden = overrides(url, init)
    if (overridden) {
      return Promise.resolve(overridden)
    }
    if (url.includes('/portfolios') && !url.includes('/portfolios/')) {
      return Promise.resolve(
        jsonResponse([
          {
            id: 'default',
            name: 'Default',
            base_currency: 'EUR',
            cash_balance: 0,
            benchmark_ticker: null,
            created_at: '2026-01-01T00:00:00Z',
          },
        ]),
      )
    }
    if (url.includes('/holdings')) {
      return Promise.resolve(jsonResponse([]))
    }
    if (url.includes('/analytics/metrics/')) {
      return Promise.resolve(jsonResponse({ detail: 'metrics snapshot not found' }, 404))
    }
    return Promise.resolve(jsonResponse({ detail: 'not mocked' }, 500))
  })
}

function renderApp() {
  return render(
    <MemoryRouter initialEntries={['/']}>
      <App />
    </MemoryRouter>,
  )
}

describe('App auth UI (X-API-Key)', () => {
  beforeEach(() => {
    clearLocalApiKey()
  })

  afterEach(() => {
    clearLocalApiKey()
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('handles 401 on protected Advise without crashing', async () => {
    const fetchMock = mockApiFetch((url) => {
      if (url.includes('/advisor/advise')) {
        return jsonResponse({ detail: 'Invalid or missing API key' }, 401)
      }
      return null
    })
    vi.stubGlobal('fetch', fetchMock)

    renderApp()
    await waitFor(() => {
      expect(screen.getByTestId('portfolio-switcher')).toBeInTheDocument()
    })
    fireEvent.click(screen.getByRole('button', { name: /^advise$/i }))

    expect(await screen.findByTestId('auth-unauthorized')).toBeInTheDocument()
    expect(screen.getByRole('alert')).toHaveTextContent(/api key required/i)
    expect(screen.getByTestId('app-shell')).toBeInTheDocument()
    expect(
      screen.getByRole('heading', { name: /^overview$/i }),
    ).toBeInTheDocument()
  })

  it('with mock local key → Advise shows 200 success', async () => {
    setLocalApiKey('mock-ui-key')
    const fetchMock = mockApiFetch((url) => {
      if (url.includes('/advisor/advise')) {
        return jsonResponse({
          proposal: {
            proposal: 'Hold',
            rationale: 'Stable',
            metric_references: [],
            confidence: 0.6,
          },
          holdings_count: 2,
          journal_entry: null,
        })
      }
      return null
    })
    vi.stubGlobal('fetch', fetchMock)

    renderApp()
    await waitFor(() => {
      expect(screen.getByTestId('portfolio-switcher')).toBeInTheDocument()
    })
    fireEvent.click(screen.getByRole('button', { name: /^advise$/i }))

    expect(await screen.findByTestId('auth-ok')).toBeInTheDocument()
    expect(screen.getByTestId('auth-ok')).toHaveTextContent(/advise ok/i)
    expect(
      await screen.findByTestId('overview-advise-proposal-text'),
    ).toHaveTextContent('Hold')
    expect(screen.getByTestId('overview-advise-rationale')).toHaveTextContent(
      'Stable',
    )
  })
})
