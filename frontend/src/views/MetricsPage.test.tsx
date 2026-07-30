import { readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../App'
import { clearLocalApiKey, setLocalApiKey } from '../api/auth'
import {
  drawdownSeriesFromHistory,
  equitySeriesFromHistory,
} from './metricsHistory'
import type { MetricsHistoryOut } from '../api'

function jsonResponse(data: unknown, status = 200): Response {
  return new Response(JSON.stringify(data), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

const EQUITY_CURVE = [
  { t: '2026-01-01T00:00:00Z', v: 100000 },
  { t: '2026-02-01T00:00:00Z', v: 105000 },
  { t: '2026-03-01T00:00:00Z', v: 98000 },
]

const DRAWDOWN_SERIES = [
  { t: '2026-01-01T00:00:00Z', v: 0 },
  { t: '2026-02-01T00:00:00Z', v: -0.02 },
  { t: '2026-03-01T00:00:00Z', v: -0.0876 },
]

const FIXTURE = {
  time: '2026-03-15T12:00:00Z',
  portfolio_id: 'default',
  sharpe: 1.2345,
  drawdown: -0.0876,
  exposures_json: {
    by_asset: { AAPL: 0.6, CASH: 0.15, VWCE: 0.25 },
    by_sector: { Cash: 0.15, Global: 0.25, Tech: 0.6 },
  },
  cash_balance: 250,
  base_currency: 'EUR',
  benchmark_ticker: 'SPY',
  extended_json: { equity_curve: EQUITY_CURVE },
}

const HISTORY_FIXTURE: MetricsHistoryOut = {
  portfolio_id: 'default',
  snapshots: [FIXTURE],
  series: {
    sharpe: [
      { t: '2026-01-01T00:00:00Z', v: 0.9 },
      { t: '2026-03-15T12:00:00Z', v: 1.2345 },
    ],
    drawdown: DRAWDOWN_SERIES,
  },
}

function mockMetricsApi(history: MetricsHistoryOut | null = HISTORY_FIXTURE) {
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
      return Promise.resolve(jsonResponse([]))
    }
    if (url.includes('/history')) {
      if (history == null) {
        return Promise.resolve(jsonResponse({ detail: 'not found' }, 404))
      }
      return Promise.resolve(jsonResponse(history))
    }
    if (url.includes('/analytics/metrics/')) {
      return Promise.resolve(jsonResponse(FIXTURE))
    }
    return Promise.resolve(jsonResponse({ detail: 'not mocked' }, 500))
  })
}

function renderMetrics(): ReturnType<typeof render> {
  return render(
    <MemoryRouter initialEntries={['/metrics']}>
      <App />
    </MemoryRouter>,
  )
}

function assertNoMetricRecalc(source: string): void {
  expect(source).not.toMatch(/Math\.(sqrt|pow|log|mean)/)
  expect(source).not.toMatch(/computeSharpe|maxDrawdown|stdDev|variance/i)
  expect(source).not.toMatch(/compute_equity|equityCurve\s*\(/i)
}

describe('Vista Metrics (§17.4)', () => {
  beforeEach(() => {
    clearLocalApiKey()
    setLocalApiKey('mock-ui-key')
    vi.stubGlobal('fetch', mockMetricsApi())
  })

  afterEach(() => {
    clearLocalApiKey()
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('renders sharpe, drawdown, exposures from Analytics fixture (display only)', async () => {
    renderMetrics()

    expect(
      screen.getByRole('heading', { name: /^metrics$/i }),
    ).toBeInTheDocument()

    await waitFor(() => {
      expect(screen.getByTestId('metrics-sharpe')).toHaveTextContent('1.2345')
    })
    expect(screen.getByTestId('metrics-drawdown')).toHaveTextContent('-0.0876')
    expect(screen.getByTestId('metrics-snapshot-time')).toHaveTextContent(
      '2026-03-15T12:00:00Z',
    )
    expect(screen.getByTestId('metrics-portfolio-scope')).toHaveTextContent(
      /Default/,
    )

    expect(screen.getByTestId('metrics-exposure-by_asset-AAPL')).toHaveTextContent(
      '0.6000',
    )
    expect(screen.getByTestId('metrics-exposure-by_asset-VWCE')).toHaveTextContent(
      '0.2500',
    )
    expect(screen.getByTestId('metrics-exposure-by_asset-CASH')).toHaveTextContent(
      '0.1500',
    )
    expect(screen.getByTestId('metrics-exposure-by_sector-Tech')).toHaveTextContent(
      '0.6000',
    )
    expect(
      screen.getByTestId('metrics-exposure-by_sector-Global'),
    ).toHaveTextContent('0.2500')
  })

  it('shows empty state when metrics snapshot is missing', async () => {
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
        if (url.includes('/history')) {
          return Promise.resolve(
            jsonResponse({
              portfolio_id: 'default',
              snapshots: [],
              series: { drawdown: [] },
            }),
          )
        }
        if (url.includes('/analytics/metrics/')) {
          return Promise.resolve(jsonResponse({ detail: 'not found' }, 404))
        }
        return Promise.resolve(jsonResponse({ detail: 'not mocked' }, 500))
      }),
    )

    renderMetrics()

    await waitFor(() => {
      expect(screen.getByTestId('metrics-empty')).toBeInTheDocument()
    })
    expect(screen.getByTestId('metrics-exposures-empty')).toBeInTheDocument()
    expect(screen.queryByTestId('metrics-sharpe')).not.toBeInTheDocument()
  })

  it('MetricsPage.tsx does not recalculate Sharpe or drawdown', () => {
    const here = dirname(fileURLToPath(import.meta.url))
    const source = readFileSync(join(here, 'MetricsPage.tsx'), 'utf8')
    // Forbid financial math helpers — display formatting (toFixed) is allowed.
    assertNoMetricRecalc(source)
    expect(source).not.toMatch(/Math\.(abs|max|min)/)
    expect(source).toMatch(/metrics\.sharpe/)
    expect(source).toMatch(/metrics\.drawdown/)
    expect(source).toMatch(/exposures_json/)
  })
})

describe('Charts metrics history (§17.6)', () => {
  beforeEach(() => {
    clearLocalApiKey()
    setLocalApiKey('mock-ui-key')
    vi.stubGlobal('fetch', mockMetricsApi())
  })

  afterEach(() => {
    clearLocalApiKey()
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('fixture series → equity and drawdown charts render', async () => {
    renderMetrics()

    await waitFor(() => {
      expect(screen.getByTestId('metrics-chart-equity')).toBeInTheDocument()
    })
    expect(screen.getByTestId('metrics-chart-drawdown')).toBeInTheDocument()
    expect(screen.getByTestId('metrics-chart-equity')).toHaveAttribute(
      'data-point-count',
      '3',
    )
    expect(screen.getByTestId('metrics-chart-drawdown')).toHaveAttribute(
      'data-point-count',
      '3',
    )
    expect(screen.getByTestId('metrics-chart-equity-path')).toBeInTheDocument()
    expect(screen.getByTestId('metrics-chart-drawdown-path')).toBeInTheDocument()
    // Display API values only (format), not recomputed.
    expect(screen.getByTestId('metrics-chart-equity-first')).toHaveTextContent(
      '100000.0000',
    )
    expect(screen.getByTestId('metrics-chart-equity-last')).toHaveTextContent(
      '98000.0000',
    )
    expect(screen.getByTestId('metrics-chart-drawdown-last')).toHaveTextContent(
      '-0.0876',
    )
  })

  it('extractors select Python series without recomputing', () => {
    expect(equitySeriesFromHistory(HISTORY_FIXTURE)).toEqual(EQUITY_CURVE)
    expect(drawdownSeriesFromHistory(HISTORY_FIXTURE)).toEqual(DRAWDOWN_SERIES)
  })

  it('TS chart path does not recalculate metrics (format/plot only)', () => {
    const here = dirname(fileURLToPath(import.meta.url))
    const page = readFileSync(join(here, 'MetricsPage.tsx'), 'utf8')
    const helpers = readFileSync(join(here, 'metricsHistory.ts'), 'utf8')
    const chart = readFileSync(
      join(here, '../components/SeriesChart.tsx'),
      'utf8',
    )
    assertNoMetricRecalc(page)
    assertNoMetricRecalc(helpers)
    assertNoMetricRecalc(chart)
    expect(page).toMatch(/getMetricsHistory/)
    expect(helpers).toMatch(/extended_json/)
    expect(helpers).toMatch(/series\.drawdown/)
    expect(chart).toMatch(/SVG/)
  })
})
