import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../App'
import { clearLocalApiKey, setLocalApiKey } from '../api/auth'

function jsonResponse(data: unknown, status = 200): Response {
  return new Response(JSON.stringify(data), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

function mockOverviewApi() {
  return vi.fn().mockImplementation((input: RequestInfo | URL) => {
    const url = String(input)
    if (url.includes('/portfolios') && !url.match(/\/portfolios\/[^/?]+/)) {
      return Promise.resolve(
        jsonResponse([
          {
            id: 'default',
            name: 'Default',
            base_currency: 'EUR',
            cash_balance: 250,
            benchmark_ticker: 'SPY',
            created_at: '2026-01-01T00:00:00Z',
          },
        ]),
      )
    }
    if (url.includes('/holdings')) {
      return Promise.resolve(
        jsonResponse([
          {
            id: 11,
            portfolio_id: 'default',
            asset_id: 7,
            quantity: 3.5,
            avg_cost: 42.1,
            updated_at: '2026-01-01T00:00:00Z',
          },
          {
            id: 12,
            portfolio_id: 'default',
            asset_id: 9,
            quantity: 1,
            avg_cost: 100,
            updated_at: '2026-01-02T00:00:00Z',
          },
        ]),
      )
    }
    if (url.includes('/analytics/metrics/')) {
      return Promise.resolve(
        jsonResponse({
          time: '2026-03-15T12:00:00Z',
          portfolio_id: 'default',
          sharpe: 1.2345,
          drawdown: -0.0876,
          exposures_json: { ETF: 0.6 },
          cash_balance: 250,
          base_currency: 'EUR',
          benchmark_ticker: 'SPY',
        }),
      )
    }
    if (url.includes('/advisor/advise')) {
      return Promise.resolve(
        jsonResponse({
          proposal: {
            proposal: 'Trim concentrated ETF sleeve',
            rationale: 'HHI elevated vs risk budget',
            metric_references: [{ name: 'sharpe', value: 1.2345 }],
            confidence: 0.7,
          },
          holdings_count: 2,
          journal_entry: null,
        }),
      )
    }
    return Promise.resolve(jsonResponse({ detail: 'not mocked' }, 500))
  })
}

function renderOverview(): ReturnType<typeof render> {
  return render(
    <MemoryRouter initialEntries={['/']}>
      <App />
    </MemoryRouter>,
  )
}

describe('Vista Overview (§17.4)', () => {
  beforeEach(() => {
    clearLocalApiKey()
    setLocalApiKey('mock-ui-key')
    vi.stubGlobal('fetch', mockOverviewApi())
  })

  afterEach(() => {
    clearLocalApiKey()
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('renders holdings summary + latest metrics from API mock', async () => {
    renderOverview()

    expect(
      screen.getByRole('heading', { name: /^overview$/i }),
    ).toBeInTheDocument()

    await waitFor(() => {
      expect(screen.getByTestId('overview-metric-sharpe')).toHaveTextContent(
        '1.2345',
      )
    })
    expect(screen.getByTestId('overview-metric-drawdown')).toHaveTextContent(
      '-0.0876',
    )
    expect(screen.getByTestId('overview-metric-cash')).toHaveTextContent(
      '250.0000',
    )
    expect(screen.getByTestId('overview-metric-benchmark')).toHaveTextContent(
      'SPY',
    )
    expect(
      screen.getByTestId('overview-metric-base-currency'),
    ).toHaveTextContent('EUR')
    expect(screen.getByTestId('overview-metrics-time')).toHaveTextContent(
      '2026-03-15T12:00:00Z',
    )
    expect(screen.getByTestId('overview-holding-11')).toHaveTextContent('7')
    expect(screen.getByTestId('overview-holding-11')).toHaveTextContent('3.5')
    expect(screen.getByTestId('overview-holding-12')).toHaveTextContent('9')
    expect(screen.getByTestId('overview-portfolio-scope')).toHaveTextContent(
      /2 holdings/i,
    )
  })

  it('Advise CTA shows proposal text only; no execute trade', async () => {
    renderOverview()

    await waitFor(() => {
      expect(screen.getByTestId('portfolio-switcher')).toBeInTheDocument()
    })

    expect(screen.getByTestId('advise-cta')).toBeInTheDocument()
    expect(screen.getByTestId('overview-advise-empty')).toBeInTheDocument()
    expect(screen.queryByText(/execute trade/i)).not.toBeInTheDocument()
    expect(screen.queryByText(/place order/i)).not.toBeInTheDocument()
    expect(
      screen.queryByRole('button', { name: /execute trade/i }),
    ).not.toBeInTheDocument()

    fireEvent.click(screen.getByTestId('advise-cta'))

    expect(
      await screen.findByTestId('overview-advise-proposal'),
    ).toBeInTheDocument()
    expect(screen.getByTestId('overview-advise-proposal-text')).toHaveTextContent(
      'Trim concentrated ETF sleeve',
    )
    expect(screen.getByTestId('overview-advise-rationale')).toHaveTextContent(
      'HHI elevated vs risk budget',
    )
    expect(screen.getByTestId('overview-advise-proposal')).toHaveTextContent(
      /proposta only — no trade/i,
    )
    expect(screen.getByTestId('overview-advise-review')).toHaveAttribute(
      'href',
      '/decisions',
    )
    expect(screen.getByTestId('overview-advise-review')).toHaveTextContent(
      /Conferma o rifiuta/i,
    )
    expect(screen.queryByText(/execute trade/i)).not.toBeInTheDocument()
  })
})

describe('Display cash / benchmark / base_currency (§17.7 / §14)', () => {
  afterEach(() => {
    clearLocalApiKey()
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('PATCH portfolio fields reflected on overview from metrics/portfolio API', async () => {
    clearLocalApiKey()
    setLocalApiKey('mock-ui-key')
    let patched = false
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation((input: RequestInfo | URL) => {
        const url = String(input)
        if (url.includes('/portfolios') && !url.match(/\/portfolios\/[^/?]+/)) {
          return Promise.resolve(
            jsonResponse([
              {
                id: 'default',
                name: 'Default',
                base_currency: patched ? 'USD' : 'EUR',
                cash_balance: patched ? 1000 : 250,
                benchmark_ticker: patched ? 'QQQ' : 'SPY',
                created_at: '2026-01-01T00:00:00Z',
              },
            ]),
          )
        }
        if (url.includes('/holdings')) {
          return Promise.resolve(jsonResponse([]))
        }
        if (url.includes('/analytics/metrics/')) {
          return Promise.resolve(
            jsonResponse({
              time: '2026-03-15T12:00:00Z',
              portfolio_id: 'default',
              sharpe: 1.0,
              drawdown: -0.01,
              exposures_json: {},
              cash_balance: patched ? 1000 : 250,
              base_currency: patched ? 'USD' : 'EUR',
              benchmark_ticker: patched ? 'QQQ' : 'SPY',
            }),
          )
        }
        return Promise.resolve(jsonResponse({ detail: 'not mocked' }, 500))
      }),
    )

    const { unmount } = renderOverview()
    await waitFor(() => {
      expect(screen.getByTestId('overview-metric-cash')).toHaveTextContent(
        '250.0000',
      )
    })
    expect(screen.getByTestId('overview-metric-benchmark')).toHaveTextContent(
      'SPY',
    )
    expect(
      screen.getByTestId('overview-metric-base-currency'),
    ).toHaveTextContent('EUR')

    patched = true
    unmount()
    renderOverview()

    await waitFor(() => {
      expect(screen.getByTestId('overview-metric-cash')).toHaveTextContent(
        '1000.0000',
      )
    })
    expect(screen.getByTestId('overview-metric-benchmark')).toHaveTextContent(
      'QQQ',
    )
    expect(
      screen.getByTestId('overview-metric-base-currency'),
    ).toHaveTextContent('USD')
  })
})
