import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../App'
import { clearLocalApiKey, setLocalApiKey } from '../api/auth'

/**
 * §17.5 HITL write path Verifica:
 * Advise → textual AdvisorProposal; Confirm/Reject POST decisions;
 * holdings quantities must stay unchanged (no trade execution).
 */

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

const INITIAL_HOLDINGS: HoldingRow[] = [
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
    quantity: 10,
    avg_cost: 100,
    updated_at: '2026-01-02T00:00:00Z',
  },
]

const PROPOSAL = {
  proposal: 'Rebalance toward broader equity sleeve',
  rationale: 'Concentration risk vs Analytics HHI',
  metric_references: [{ name: 'sharpe', value: 1.1 }],
  confidence: 0.65,
}

function mockHitlApi() {
  let holdings: HoldingRow[] = INITIAL_HOLDINGS.map((h) => ({ ...h }))
  let journalId = 200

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
              cash_balance: 250,
              benchmark_ticker: 'SPY',
              created_at: '2026-01-01T00:00:00Z',
            },
          ]),
        )
      }

      if (url.includes('/holdings/upsert') || /\/holdings\/\d+/.test(url)) {
        // HITL advise/confirm/reject must never hit holdings writes.
        return Promise.resolve(jsonResponse({ detail: 'forbidden write' }, 500))
      }

      if (url.includes('/holdings') && method === 'GET') {
        return Promise.resolve(jsonResponse(holdings.map((h) => ({ ...h }))))
      }

      if (url.includes('/analytics/metrics/')) {
        return Promise.resolve(
          jsonResponse({
            time: '2026-07-30T12:00:00Z',
            portfolio_id: 'default',
            sharpe: 1.1,
            drawdown: -0.05,
            exposures_json: { by_asset: { AAPL: 0.7 } },
            cash_balance: 250,
            base_currency: 'EUR',
            benchmark_ticker: 'SPY',
          }),
        )
      }

      if (url.includes('/advisor/advise') && method === 'POST') {
        // Proposal only — do not mutate holdings quantities.
        return Promise.resolve(
          jsonResponse({
            proposal: PROPOSAL,
            holdings_count: holdings.length,
            journal_entry: null,
          }),
        )
      }

      if (url.includes('/decisions/confirm') && method === 'POST') {
        journalId += 1
        return Promise.resolve(
          jsonResponse({
            journal_entry: {
              id: journalId,
              date: '2026-07-30',
              decision: PROPOSAL.proposal,
              reasoning_text: PROPOSAL.rationale,
              status: 'accepted',
              portfolio_id: 'default',
            },
            holdings_unchanged: true,
          }),
        )
      }

      if (url.includes('/decisions/reject') && method === 'POST') {
        journalId += 1
        return Promise.resolve(
          jsonResponse({
            journal_entry: {
              id: journalId,
              date: '2026-07-30',
              decision: PROPOSAL.proposal,
              reasoning_text: PROPOSAL.rationale,
              status: 'rejected',
              portfolio_id: 'default',
            },
            holdings_unchanged: true,
          }),
        )
      }

      if (
        method === 'GET' &&
        url.includes('/decisions') &&
        !url.includes('/decisions/confirm') &&
        !url.includes('/decisions/reject')
      ) {
        return Promise.resolve(jsonResponse({ results: [] }))
      }

      return Promise.resolve(jsonResponse({ detail: 'not mocked' }, 500))
    },
  )

  return {
    fetchMock,
    snapshotQuantities: () =>
      holdings.map((h) => ({ id: h.id, quantity: h.quantity })),
  }
}

function renderApp(path = '/'): ReturnType<typeof render> {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  )
}

function assertQuantitiesUnchanged(): void {
  const row11 = screen.getByTestId('overview-holding-11')
  const row12 = screen.getByTestId('overview-holding-12')
  expect(within(row11).getByText('3.5')).toBeInTheDocument()
  expect(within(row12).getByText('10')).toBeInTheDocument()
}

function assertNoHoldingsWrite(fetchMock: ReturnType<typeof vi.fn>): void {
  const writes = fetchMock.mock.calls.filter(([input, init]) => {
    const url = String(input)
    const method = ((init as RequestInit | undefined)?.method ?? 'GET').toUpperCase()
    if (url.includes('/holdings/upsert')) return true
    if (/\/holdings\/\d+/.test(url) && method === 'DELETE') return true
    if (url.includes('/holdings') && (method === 'POST' || method === 'PATCH' || method === 'PUT')) {
      return true
    }
    return false
  })
  expect(writes).toEqual([])
}

function assertNoTradeCta(): void {
  expect(screen.queryByText(/execute trade/i)).not.toBeInTheDocument()
  expect(screen.queryByText(/place order/i)).not.toBeInTheDocument()
  expect(
    screen.queryByRole('button', { name: /execute trade|place order/i }),
  ).not.toBeInTheDocument()
}

describe('HITL write path (§17.5)', () => {
  beforeEach(() => {
    clearLocalApiKey()
    setLocalApiKey('mock-ui-key')
  })

  afterEach(() => {
    clearLocalApiKey()
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('Advise → textual proposal; Confirm keeps holdings quantities unchanged', async () => {
    const { fetchMock, snapshotQuantities } = mockHitlApi()
    const before = snapshotQuantities()
    vi.stubGlobal('fetch', fetchMock)
    renderApp('/')

    await waitFor(() => {
      expect(screen.getByTestId('overview-holding-11')).toBeInTheDocument()
    })
    assertQuantitiesUnchanged()
    assertNoTradeCta()

    fireEvent.click(screen.getByTestId('advise-cta'))

    expect(
      await screen.findByTestId('overview-advise-proposal-text'),
    ).toHaveTextContent(PROPOSAL.proposal)
    expect(screen.getByTestId('overview-advise-rationale')).toHaveTextContent(
      PROPOSAL.rationale,
    )
    expect(screen.getByTestId('overview-advise-proposal')).toHaveTextContent(
      /proposta only — no trade/i,
    )
    assertQuantitiesUnchanged()
    expect(snapshotQuantities()).toEqual(before)

    fireEvent.click(screen.getByTestId('overview-advise-review'))

    expect(
      await screen.findByTestId('decisions-proposal-area'),
    ).toBeInTheDocument()
    expect(screen.getByTestId('decisions-proposal-text')).toHaveTextContent(
      PROPOSAL.proposal,
    )
    expect(screen.getByTestId('decisions-confirm')).toBeInTheDocument()
    expect(screen.getByTestId('decisions-reject')).toBeInTheDocument()
    assertNoTradeCta()

    fireEvent.click(screen.getByTestId('decisions-confirm'))

    await waitFor(() => {
      expect(screen.getByTestId('decisions-status-ok')).toBeInTheDocument()
    })
    expect(screen.getByTestId('decisions-status-ok')).toHaveTextContent(
      /Confermata/i,
    )
    expect(screen.getByTestId('decisions-status-ok')).toHaveTextContent(
      /Holdings unchanged/i,
    )
    expect(screen.getByTestId('decisions-outcome-form')).toBeInTheDocument()
    expect(screen.queryByText(/esegui ordine/i)).not.toBeInTheDocument()

    const confirmCall = fetchMock.mock.calls.find(
      ([input, init]) =>
        String(input).includes('/decisions/confirm') &&
        (init as RequestInit | undefined)?.method === 'POST',
    )
    expect(confirmCall).toBeDefined()
    expect(snapshotQuantities()).toEqual(before)
    assertNoHoldingsWrite(fetchMock)

    fireEvent.click(screen.getByRole('link', { name: /^overview$/i }))
    await waitFor(() => {
      expect(screen.getByTestId('overview-holding-11')).toBeInTheDocument()
    })
    assertQuantitiesUnchanged()
    assertNoTradeCta()
  })

  it('Advise → Reject keeps holdings quantities unchanged', async () => {
    const { fetchMock, snapshotQuantities } = mockHitlApi()
    const before = snapshotQuantities()
    vi.stubGlobal('fetch', fetchMock)
    renderApp('/decisions')

    await waitFor(() => {
      expect(screen.getByTestId('advise-cta')).toBeInTheDocument()
    })

    fireEvent.click(screen.getByTestId('advise-cta'))
    expect(
      await screen.findByTestId('decisions-proposal-area'),
    ).toBeInTheDocument()

    fireEvent.click(screen.getByTestId('decisions-reject'))

    await waitFor(() => {
      expect(screen.getByTestId('decisions-status-ok')).toBeInTheDocument()
    })
    expect(screen.getByTestId('decisions-status-ok')).toHaveTextContent(
      /Rifiutata/i,
    )
    expect(screen.getByTestId('decisions-status-ok')).toHaveTextContent(
      /Holdings unchanged/i,
    )
    expect(screen.queryByTestId('decisions-outcome-form')).not.toBeInTheDocument()

    const rejectCall = fetchMock.mock.calls.find(
      ([input, init]) =>
        String(input).includes('/decisions/reject') &&
        (init as RequestInit | undefined)?.method === 'POST',
    )
    expect(rejectCall).toBeDefined()
    expect(snapshotQuantities()).toEqual(before)
    assertNoHoldingsWrite(fetchMock)
    assertNoTradeCta()

    fireEvent.click(screen.getByRole('link', { name: /^overview$/i }))
    await waitFor(() => {
      expect(screen.getByTestId('overview-holding-11')).toBeInTheDocument()
    })
    assertQuantitiesUnchanged()
  })
})
