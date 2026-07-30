import { readFileSync, readdirSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../App'
import { clearLocalApiKey, setLocalApiKey } from '../api/auth'
import { emptyCopy } from './emptyCopy'

function jsonResponse(data: unknown, status = 200): Response {
  return new Response(JSON.stringify(data), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

/** Empty portfolio: no holdings, no metrics snapshot (404). */
function mockEmptyPortfolioApi() {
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
          series: { drawdown: [], sharpe: [] },
        }),
      )
    }
    if (url.includes('/analytics/metrics/')) {
      return Promise.resolve(jsonResponse({ detail: 'Not found' }, 404))
    }
    if (url.includes('/journal/search')) {
      return Promise.resolve(jsonResponse({ results: [], count: 0 }))
    }
    if (
      url.includes('/decisions') &&
      !url.includes('/decisions/confirm') &&
      !url.includes('/decisions/reject')
    ) {
      return Promise.resolve(jsonResponse({ results: [] }))
    }
    if (url.includes('/alerts/rules') || url.includes('/alerts/events')) {
      return Promise.resolve(jsonResponse([]))
    }
    return Promise.resolve(jsonResponse({ detail: 'not mocked' }, 500))
  })
}

function renderAt(path: string): ReturnType<typeof render> {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  )
}

function assertNoOrderExecutionUi(): void {
  expect(screen.queryByText(/execute trade/i)).not.toBeInTheDocument()
  expect(screen.queryByText(/place order/i)).not.toBeInTheDocument()
  expect(screen.queryByText(/esegui ordine/i)).not.toBeInTheDocument()
  expect(
    screen.queryByRole('button', { name: /execute trade|place order/i }),
  ).not.toBeInTheDocument()
}

describe('Empty states (§17.4 DESIGN.md)', () => {
  beforeEach(() => {
    clearLocalApiKey()
    setLocalApiKey('mock-ui-key')
    vi.stubGlobal('fetch', mockEmptyPortfolioApi())
  })

  afterEach(() => {
    clearLocalApiKey()
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('empty portfolio → EmptyState on Overview and Holdings; no order UI', async () => {
    renderAt('/')

    await waitFor(() => {
      expect(screen.getByTestId('overview-holdings-empty')).toBeInTheDocument()
    })
    const holdingsEmpty = screen.getByTestId('overview-holdings-empty')
    expect(holdingsEmpty).toHaveClass('pis-empty-state')
    expect(holdingsEmpty).toHaveTextContent(emptyCopy.holdings.title)
    expect(holdingsEmpty).toHaveTextContent(emptyCopy.holdings.description)

    expect(screen.getByTestId('overview-metrics-empty')).toHaveClass(
      'pis-empty-state',
    )
    expect(screen.getByTestId('overview-advise-empty')).toHaveClass(
      'pis-empty-state',
    )
    assertNoOrderExecutionUi()

    fireEvent.click(screen.getByRole('link', { name: /^holdings$/i }))

    await waitFor(() => {
      expect(screen.getByTestId('holdings-empty')).toBeInTheDocument()
    })
    const pageEmpty = screen.getByTestId('holdings-empty')
    expect(pageEmpty).toHaveClass('pis-empty-state')
    expect(pageEmpty).toHaveTextContent(emptyCopy.holdings.title)
    expect(pageEmpty).toHaveTextContent(/no trade execution/i)
    assertNoOrderExecutionUi()
  })

  it('empty portfolio → EmptyState on Metrics, Journal, Decisions; no order UI', async () => {
    renderAt('/metrics')

    await waitFor(() => {
      expect(screen.getByTestId('metrics-empty')).toBeInTheDocument()
    })
    expect(screen.getByTestId('metrics-empty')).toHaveClass('pis-empty-state')
    expect(screen.getByTestId('metrics-empty')).toHaveTextContent(
      emptyCopy.metrics.title,
    )
    expect(screen.getByTestId('metrics-exposures-empty')).toHaveClass(
      'pis-empty-state',
    )
    assertNoOrderExecutionUi()

    fireEvent.click(screen.getByRole('link', { name: /^journal$/i }))
    expect(screen.getByTestId('journal-results-idle')).toHaveClass(
      'pis-empty-state',
    )
    expect(screen.getByTestId('journal-results-idle')).toHaveTextContent(
      emptyCopy.journal.idleTitle,
    )

    fireEvent.change(screen.getByTestId('journal-search-query'), {
      target: { value: 'nothing' },
    })
    fireEvent.click(screen.getByTestId('journal-search-submit'))
    await waitFor(() => {
      expect(screen.getByTestId('journal-results-empty')).toBeInTheDocument()
    })
    expect(screen.getByTestId('journal-results-empty')).toHaveClass(
      'pis-empty-state',
    )
    assertNoOrderExecutionUi()

    fireEvent.click(screen.getByRole('link', { name: /^decisions$/i }))
    expect(screen.getByTestId('decisions-proposal-empty')).toHaveClass(
      'pis-empty-state',
    )
    expect(screen.getByTestId('decisions-proposal-empty')).toHaveTextContent(
      emptyCopy.decisions.title,
    )
    expect(screen.getByTestId('decisions-status-idle')).toHaveClass(
      'pis-empty-state',
    )
    await waitFor(() => {
      expect(screen.getByTestId('decisions-timeline-empty')).toBeInTheDocument()
    })
    expect(screen.getByTestId('decisions-timeline-empty')).toHaveTextContent(
      emptyCopy.decisions.timelineEmptyTitle,
    )
    assertNoOrderExecutionUi()

    fireEvent.click(screen.getByRole('link', { name: /^alerts$/i }))
    await waitFor(() => {
      expect(screen.getByTestId('alerts-rules-empty')).toBeInTheDocument()
    })
    expect(screen.getByTestId('alerts-rules-empty')).toHaveTextContent(
      emptyCopy.alerts.rulesEmptyTitle,
    )
    expect(screen.getByTestId('alerts-events-empty')).toHaveTextContent(
      emptyCopy.alerts.eventsEmptyTitle,
    )
    assertNoOrderExecutionUi()
  })

  it('frontend/src has no execute_trade / place_order / execute trade CTA paths', () => {
    const root = join(dirname(fileURLToPath(import.meta.url)), '..')
    const forbidden =
      /execute_trade|place_order|execute trade|esegui ordine/i

    function walk(dir: string): string[] {
      const out: string[] = []
      for (const entry of readdirSync(dir, { withFileTypes: true })) {
        const path = join(dir, entry.name)
        if (entry.isDirectory()) {
          out.push(...walk(path))
        } else if (/\.(tsx?|jsx?|css)$/.test(entry.name)) {
          out.push(path)
        }
      }
      return out
    }

    const offenders: string[] = []
    for (const file of walk(root)) {
      const text = readFileSync(file, 'utf8')
      if (forbidden.test(text)) {
        // Negative assertions in tests are allowed.
        if (file.endsWith('.test.ts') || file.endsWith('.test.tsx')) continue
        offenders.push(file)
      }
    }
    expect(offenders).toEqual([])
  })
})
