import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { readFileSync, readdirSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../App'
import { emptyCopy } from './emptyCopy'

const viewsDir = dirname(fileURLToPath(import.meta.url))

function jsonResponse(data: unknown, status = 200): Response {
  return new Response(JSON.stringify(data), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

const sampleRules = [
  {
    id: 1,
    portfolio_id: 'default',
    metric: 'drawdown',
    operator: 'lt',
    threshold: -0.15,
    active: true,
    created_at: '2026-01-01T00:00:00Z',
  },
  {
    id: 2,
    portfolio_id: 'default',
    metric: 'cash_min',
    operator: 'lt',
    threshold: 1000,
    active: false,
    created_at: '2026-01-02T00:00:00Z',
  },
]

const sampleEvents = [
  {
    id: 10,
    rule_id: 1,
    portfolio_id: 'default',
    triggered_at: '2026-01-03T12:00:00Z',
    metric_value: -0.2,
    message: 'Drawdown breached',
    details_json: null,
  },
]

function mockAlertsApi(options?: {
  rules?: unknown[]
  events?: unknown[]
  alphaRules?: unknown[]
  alphaEvents?: unknown[]
}) {
  const rules = options?.rules ?? sampleRules
  const events = options?.events ?? sampleEvents
  const alphaRules = options?.alphaRules ?? []
  const alphaEvents = options?.alphaEvents ?? []

  return vi.fn().mockImplementation((input: RequestInfo | URL) => {
    const url = String(input)
    if (url.includes('/portfolios') && !url.match(/\/portfolios\/[^/?]+/)) {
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
          {
            id: 'alpha',
            name: 'Alpha',
            base_currency: 'USD',
            cash_balance: 100,
            benchmark_ticker: 'SPY',
            created_at: '2026-01-02T00:00:00Z',
          },
        ]),
      )
    }
    if (url.includes('/alerts/rules')) {
      const portfolioId =
        new URL(url).searchParams.get('portfolio_id') ?? 'default'
      return Promise.resolve(
        jsonResponse(portfolioId === 'alpha' ? alphaRules : rules),
      )
    }
    if (url.includes('/alerts/events')) {
      const portfolioId =
        new URL(url).searchParams.get('portfolio_id') ?? 'default'
      return Promise.resolve(
        jsonResponse(portfolioId === 'alpha' ? alphaEvents : events),
      )
    }
    return Promise.resolve(jsonResponse({ detail: 'not mocked' }, 500))
  })
}

function renderAlerts(): ReturnType<typeof render> {
  return render(
    <MemoryRouter initialEntries={['/alerts']}>
      <App />
    </MemoryRouter>,
  )
}

describe('AlertsPage (§17.7 read-only)', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', mockAlertsApi())
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('lists rules and events from API; no auto-rebalance/trade CTA', async () => {
    const fetchMock = mockAlertsApi()
    vi.stubGlobal('fetch', fetchMock)
    renderAlerts()

    expect(
      screen.getByRole('heading', { name: /^alerts$/i }),
    ).toBeInTheDocument()

    await waitFor(() => {
      expect(screen.getByTestId('alerts-rules-list')).toBeInTheDocument()
    })
    expect(screen.getByTestId('alerts-rule-1-metric')).toHaveTextContent(
      'drawdown',
    )
    expect(screen.getByTestId('alerts-rule-1-threshold')).toHaveTextContent(
      'lt -0.1500',
    )
    expect(screen.getByTestId('alerts-rule-1-active')).toHaveTextContent(
      'active',
    )
    expect(screen.getByTestId('alerts-rule-2-active')).toHaveTextContent(
      'inactive',
    )

    expect(screen.getByTestId('alerts-events-list')).toBeInTheDocument()
    expect(screen.getByTestId('alerts-event-10-value')).toHaveTextContent(
      'value -0.2000',
    )
    expect(screen.getByTestId('alerts-event-10-message')).toHaveTextContent(
      'Drawdown breached',
    )

    const urls = fetchMock.mock.calls.map((c) => String(c[0]))
    expect(urls.some((u) => u.includes('/alerts/rules?portfolio_id=default'))).toBe(
      true,
    )
    expect(
      urls.some((u) => u.includes('/alerts/events?portfolio_id=default')),
    ).toBe(true)

    expect(screen.queryByText(/execute trade/i)).not.toBeInTheDocument()
    expect(screen.queryByText(/place order/i)).not.toBeInTheDocument()
    expect(
      screen.queryByRole('button', {
        name: /auto-rebalance|execute trade|place order|rebalance|trade/i,
      }),
    ).not.toBeInTheDocument()
    expect(
      screen.queryByRole('link', {
        name: /auto-rebalance|execute trade|place order/i,
      }),
    ).not.toBeInTheDocument()
  })

  it('empty rules/events show EmptyState copy', async () => {
    vi.stubGlobal('fetch', mockAlertsApi({ rules: [], events: [] }))
    renderAlerts()

    await waitFor(() => {
      expect(screen.getByTestId('alerts-rules-empty')).toBeInTheDocument()
    })
    expect(screen.getByTestId('alerts-rules-empty')).toHaveTextContent(
      emptyCopy.alerts.rulesEmptyTitle,
    )
    expect(screen.getByTestId('alerts-events-empty')).toHaveTextContent(
      emptyCopy.alerts.eventsEmptyTitle,
    )
    expect(screen.getByTestId('alerts-rules-empty')).toHaveTextContent(
      /no auto-rebalance or trade/i,
    )
  })

  it('portfolio switcher scopes alerts fetch', async () => {
    const fetchMock = mockAlertsApi({
      alphaRules: [
        {
          id: 99,
          portfolio_id: 'alpha',
          metric: 'sharpe',
          operator: 'lt',
          threshold: 0.5,
          active: true,
          created_at: '2026-02-01T00:00:00Z',
        },
      ],
      alphaEvents: [],
    })
    vi.stubGlobal('fetch', fetchMock)
    renderAlerts()

    await waitFor(() => {
      expect(screen.getByTestId('alerts-rule-1')).toBeInTheDocument()
    })

    fireEvent.change(screen.getByTestId('portfolio-switcher'), {
      target: { value: 'alpha' },
    })

    await waitFor(() => {
      expect(screen.getByTestId('alerts-rule-99-metric')).toHaveTextContent(
        'sharpe',
      )
    })
    expect(screen.queryByTestId('alerts-rule-1')).not.toBeInTheDocument()
    expect(screen.getByTestId('alerts-events-empty')).toBeInTheDocument()

    const urls = fetchMock.mock.calls.map((c) => String(c[0]))
    expect(urls.some((u) => u.includes('/alerts/rules?portfolio_id=alpha'))).toBe(
      true,
    )
  })

  it('source has no execute_trade / place_order CTA paths', () => {
    const forbidden = /execute_trade|place_order|execute trade|esegui ordine/i
    const files = readdirSync(viewsDir)
      .filter((name) => name.startsWith('AlertsPage') && !name.includes('.test.'))
      .map((name) => join(viewsDir, name))

    for (const file of files) {
      expect(readFileSync(file, 'utf8')).not.toMatch(forbidden)
    }
  })
})
