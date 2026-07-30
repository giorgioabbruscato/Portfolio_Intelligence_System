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

type HoldingRow = {
  id: number
  portfolio_id: string
  asset_id: number
  quantity: number
  avg_cost: number
  updated_at: string
}

function mockHoldingsApi(options?: {
  initialHoldings?: HoldingRow[]
}) {
  let holdings: HoldingRow[] = options?.initialHoldings
    ? [...options.initialHoldings]
    : []

  const fetchMock = vi.fn().mockImplementation(
    (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      const method = (init?.method ?? 'GET').toUpperCase()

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

      if (url.includes('/analytics/metrics/')) {
        return Promise.resolve(jsonResponse({ detail: 'not found' }, 404))
      }

      if (url.includes('/holdings/import') && method === 'POST') {
        const dryRun = !url.includes('dry_run=false')
        const report = {
          dry_run: dryRun,
          applied_count: dryRun ? 0 : 1,
          planned_count: 1,
          error_count: 0,
          rows: [
            {
              line_number: 2,
              status: dryRun ? 'planned' : 'applied',
              ticker: 'VWCE',
              portfolio_id: 'default',
              quantity: 10.5,
              avg_cost: 80.25,
              holding_id: dryRun ? null : 201,
              message: null,
            },
          ],
          errors: [],
        }
        if (!dryRun) {
          holdings = [
            {
              id: 201,
              portfolio_id: 'default',
              asset_id: 77,
              quantity: 10.5,
              avg_cost: 80.25,
              updated_at: '2026-07-30T15:00:00Z',
            },
          ]
        }
        return Promise.resolve(jsonResponse(report))
      }

      if (url.includes('/holdings/upsert') && method === 'POST') {
        const body = JSON.parse(String(init?.body ?? '{}')) as {
          portfolio_id?: string
          ticker: string
          quantity: number
          avg_cost: number
        }
        const saved: HoldingRow = {
          id: 101,
          portfolio_id: body.portfolio_id ?? 'default',
          asset_id: 55,
          quantity: body.quantity,
          avg_cost: body.avg_cost,
          updated_at: '2026-07-30T12:00:00Z',
        }
        holdings = [saved]
        return Promise.resolve(jsonResponse(saved))
      }

      if (url.match(/\/holdings\/\d+$/) && method === 'DELETE') {
        const id = Number(url.match(/\/holdings\/(\d+)$/)?.[1])
        holdings = holdings.filter((h) => h.id !== id)
        return Promise.resolve(new Response(null, { status: 204 }))
      }

      if (url.includes('/holdings') && method === 'GET') {
        return Promise.resolve(jsonResponse(holdings))
      }

      return Promise.resolve(jsonResponse({ detail: 'not mocked' }, 500))
    },
  )

  return fetchMock
}

function renderHoldings(): ReturnType<typeof render> {
  return render(
    <MemoryRouter initialEntries={['/holdings']}>
      <App />
    </MemoryRouter>,
  )
}

describe('Vista Holdings (§17.4)', () => {
  beforeEach(() => {
    clearLocalApiKey()
    setLocalApiKey('mock-ui-key')
  })

  afterEach(() => {
    clearLocalApiKey()
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('shows empty state when portfolio has no holdings', async () => {
    vi.stubGlobal('fetch', mockHoldingsApi({ initialHoldings: [] }))
    renderHoldings()

    expect(
      screen.getByRole('heading', { name: /^holdings$/i }),
    ).toBeInTheDocument()
    expect(screen.getByTestId('holdings-upsert-form')).toBeInTheDocument()

    await waitFor(() => {
      expect(screen.getByTestId('holdings-empty')).toBeInTheDocument()
    })
    expect(screen.getByTestId('holdings-empty')).toHaveTextContent(
      /no holdings in this portfolio yet/i,
    )
    expect(screen.getByTestId('holdings-empty')).toHaveClass('pis-empty-state')
    expect(screen.getByTestId('holdings-empty')).toHaveTextContent(
      /no trade execution/i,
    )
    expect(screen.queryByTestId('holdings-table')).not.toBeInTheDocument()
    expect(screen.queryByText(/execute trade/i)).not.toBeInTheDocument()
    expect(screen.queryByText(/place order/i)).not.toBeInTheDocument()
  })

  it('renders table from API and upsert submit calls write API', async () => {
    const fetchMock = mockHoldingsApi({
      initialHoldings: [
        {
          id: 11,
          portfolio_id: 'default',
          asset_id: 7,
          quantity: 3.5,
          avg_cost: 42.1,
          updated_at: '2026-01-01T00:00:00Z',
        },
      ],
    })
    vi.stubGlobal('fetch', fetchMock)
    renderHoldings()

    await waitFor(() => {
      expect(screen.getByTestId('holdings-row-11')).toBeInTheDocument()
    })
    expect(screen.getByTestId('holdings-table')).toBeInTheDocument()
    expect(screen.getByTestId('holdings-row-11')).toHaveTextContent('7')
    expect(screen.getByTestId('holdings-row-11')).toHaveTextContent('3.5')

    fireEvent.change(screen.getByTestId('holdings-upsert-ticker'), {
      target: { value: 'voo' },
    })
    fireEvent.change(screen.getByTestId('holdings-upsert-quantity'), {
      target: { value: '2' },
    })
    fireEvent.change(screen.getByTestId('holdings-upsert-avg-cost'), {
      target: { value: '400' },
    })
    fireEvent.click(screen.getByTestId('holdings-upsert-submit'))

    await waitFor(() => {
      expect(screen.getByTestId('holdings-write-ok')).toBeInTheDocument()
    })

    const upsertCall = fetchMock.mock.calls.find(([input, init]) => {
      const url = String(input)
      const method = String(
        (init as RequestInit | undefined)?.method ?? 'GET',
      ).toUpperCase()
      return url.includes('/holdings/upsert') && method === 'POST'
    })
    expect(upsertCall).toBeDefined()
    const [, init] = upsertCall!
    expect(JSON.parse(String(init?.body))).toEqual({
      portfolio_id: 'default',
      ticker: 'VOO',
      quantity: 2,
      avg_cost: 400,
    })

    await waitFor(() => {
      expect(screen.getByTestId('holdings-row-101')).toBeInTheDocument()
    })
    expect(screen.queryByText(/execute trade/i)).not.toBeInTheDocument()
    expect(
      screen.queryByRole('button', { name: /execute trade/i }),
    ).not.toBeInTheDocument()
  })
})

describe('Import CSV (§17.7 / §26 HITL)', () => {
  beforeEach(() => {
    clearLocalApiKey()
    setLocalApiKey('mock-ui-key')
  })

  afterEach(() => {
    clearLocalApiKey()
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('dry-run preview does not apply; apply only on confirm', async () => {
    const fetchMock = mockHoldingsApi({ initialHoldings: [] })
    vi.stubGlobal('fetch', fetchMock)
    renderHoldings()

    await waitFor(() => {
      expect(screen.getByTestId('holdings-import')).toBeInTheDocument()
    })

    const file = new File(
      ['ticker,quantity,avg_cost\nVWCE,10.5,80.25\n'],
      'holdings.csv',
      { type: 'text/csv' },
    )
    const input = screen.getByTestId('holdings-import-file')
    fireEvent.change(input, { target: { files: [file] } })

    expect(screen.getByTestId('holdings-import-apply')).toBeDisabled()

    fireEvent.click(screen.getByTestId('holdings-import-preview'))

    await waitFor(() => {
      expect(screen.getByTestId('holdings-import-report')).toBeInTheDocument()
    })
    expect(screen.getByTestId('holdings-import-report')).toHaveAttribute(
      'data-dry-run',
      'true',
    )
    expect(screen.getByTestId('holdings-import-summary')).toHaveTextContent(
      /dry-run/i,
    )
    expect(screen.getByTestId('holdings-empty')).toBeInTheDocument()

    const previewCalls = fetchMock.mock.calls.filter((call) => {
      const url = String(call[0])
      const method = String((call[1] as RequestInit | undefined)?.method ?? 'GET')
      return url.includes('/holdings/import') && method.toUpperCase() === 'POST'
    })
    expect(previewCalls).toHaveLength(1)
    expect(String(previewCalls[0][0])).toMatch(/dry_run=true/)
    expect(String(previewCalls[0][0])).not.toMatch(/dry_run=false/)

    fireEvent.click(screen.getByTestId('holdings-import-apply'))

    await waitFor(() => {
      expect(screen.getByTestId('holdings-import-report')).toHaveAttribute(
        'data-dry-run',
        'false',
      )
    })
    expect(screen.getByTestId('holdings-import-summary')).toHaveTextContent(
      /applied/i,
    )
    await waitFor(() => {
      expect(screen.getByTestId('holdings-table')).toBeInTheDocument()
    })
    expect(screen.getByTestId('holdings-row-201')).toBeInTheDocument()

    const importCalls = fetchMock.mock.calls.filter((call) => {
      const url = String(call[0])
      const method = String((call[1] as RequestInit | undefined)?.method ?? 'GET')
      return url.includes('/holdings/import') && method.toUpperCase() === 'POST'
    })
    expect(importCalls).toHaveLength(2)
    expect(String(importCalls[1][0])).toMatch(/dry_run=false/)
  })

  it('confirm apply stays disabled until dry-run preview succeeds', async () => {
    vi.stubGlobal('fetch', mockHoldingsApi({ initialHoldings: [] }))
    renderHoldings()

    await waitFor(() => {
      expect(screen.getByTestId('holdings-import-apply')).toBeDisabled()
    })

    const file = new File(['ticker,quantity,avg_cost\nAAPL,1,100\n'], 'a.csv', {
      type: 'text/csv',
    })
    fireEvent.change(screen.getByTestId('holdings-import-file'), {
      target: { files: [file] },
    })
    expect(screen.getByTestId('holdings-import-apply')).toBeDisabled()
  })
})
