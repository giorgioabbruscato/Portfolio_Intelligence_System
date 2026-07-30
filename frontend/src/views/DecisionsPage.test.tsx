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

const PROPOSAL = {
  proposal: 'Trim concentrated ETF sleeve',
  rationale: 'HHI elevated vs risk budget',
  metric_references: [{ name: 'sharpe', value: 1.2345 }],
  confidence: 0.7,
}

type HoldingRow = {
  id: number
  portfolio_id: string
  asset_id: number
  quantity: number
  avg_cost: number
  updated_at: string
}

const SEEDED_HOLDINGS: HoldingRow[] = [
  {
    id: 1,
    portfolio_id: 'default',
    asset_id: 10,
    quantity: 12.5,
    avg_cost: 100,
    updated_at: '2026-07-01T00:00:00Z',
  },
  {
    id: 2,
    portfolio_id: 'default',
    asset_id: 20,
    quantity: 3,
    avg_cost: 50,
    updated_at: '2026-07-02T00:00:00Z',
  },
]

function holdingsQuantities(rows: HoldingRow[]): Record<number, number> {
  return Object.fromEntries(rows.map((h) => [h.id, h.quantity]))
}

function isHoldingsMutatingRequest(url: string, method: string): boolean {
  if (!url.includes('/holdings')) return false
  if (method === 'GET') return false
  // POST/PATCH/DELETE (create, upsert, patch, delete) must not run on HITL path
  return method === 'POST' || method === 'PATCH' || method === 'DELETE' || method === 'PUT'
}

type TimelineEntry = {
  id: number
  date: string
  decision: string
  reasoning_text: string
  status: string
  portfolio_id: string
  outcome_json?: Record<string, unknown> | null
}

const SEEDED_TIMELINE: TimelineEntry[] = [
  {
    id: 201,
    date: '2026-07-28',
    decision: 'Trim sleeve A',
    reasoning_text: 'HHI elevated',
    status: 'accepted',
    portfolio_id: 'default',
  },
  {
    id: 202,
    date: '2026-07-29',
    decision: 'Skip rebalance',
    reasoning_text: 'No edge vs cost',
    status: 'rejected',
    portfolio_id: 'default',
  },
  {
    id: 203,
    date: '2026-07-30',
    decision: 'Hold cash sleeve',
    reasoning_text: 'Awaiting data',
    status: 'proposed',
    portfolio_id: 'default',
  },
]

function mockDecisionsApi(options?: {
  confirmStatus?: string
  rejectStatus?: string
  initialHoldings?: HoldingRow[]
  timeline?: TimelineEntry[]
}) {
  const confirmStatus = options?.confirmStatus ?? 'accepted'
  const rejectStatus = options?.rejectStatus ?? 'rejected'
  const holdings: HoldingRow[] = (options?.initialHoldings ?? []).map((h) => ({
    ...h,
  }))
  let timeline: TimelineEntry[] = (options?.timeline ?? SEEDED_TIMELINE).map(
    (e) => ({ ...e }),
  )
  const holdingsMutatingCalls: Array<{ url: string; method: string }> = []

  const fetchMock = vi.fn().mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    const method = (init?.method ?? 'GET').toUpperCase()

    if (isHoldingsMutatingRequest(url, method)) {
      holdingsMutatingCalls.push({ url, method })
    }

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
    if (url.includes('/holdings') && method === 'GET') {
      return Promise.resolve(jsonResponse(holdings))
    }
    if (url.includes('/analytics/metrics/')) {
      return Promise.resolve(jsonResponse({ detail: 'not found' }, 404))
    }
    if (url.includes('/advisor/advise') && method === 'POST') {
      return Promise.resolve(
        jsonResponse({
          proposal: PROPOSAL,
          holdings_count: holdings.length,
          journal_entry: null,
        }),
      )
    }
    // Timeline list — match GET /decisions before confirm/reject paths.
    if (
      method === 'GET' &&
      url.includes('/decisions') &&
      !url.includes('/decisions/confirm') &&
      !url.includes('/decisions/reject')
    ) {
      const parsed = new URL(url, 'http://api.test')
      const status = parsed.searchParams.get('status')
      const start = parsed.searchParams.get('start')
      const end = parsed.searchParams.get('end')
      let results = timeline.map((e) => ({ ...e }))
      if (status) {
        results = results.filter((e) => e.status === status)
      }
      if (start) {
        results = results.filter((e) => e.date >= start)
      }
      if (end) {
        results = results.filter((e) => e.date <= end)
      }
      return Promise.resolve(jsonResponse({ results }))
    }
    if (url.includes('/decisions/confirm') && method === 'POST') {
      const entry: TimelineEntry = {
        id: 101,
        date: '2026-07-30',
        decision: PROPOSAL.proposal,
        reasoning_text: PROPOSAL.rationale,
        status: confirmStatus,
        portfolio_id: 'default',
      }
      timeline = [entry, ...timeline]
      return Promise.resolve(
        jsonResponse({
          journal_entry: entry,
          holdings_unchanged: true,
        }),
      )
    }
    if (url.includes('/decisions/reject') && method === 'POST') {
      const entry: TimelineEntry = {
        id: 102,
        date: '2026-07-30',
        decision: PROPOSAL.proposal,
        reasoning_text: PROPOSAL.rationale,
        status: rejectStatus,
        portfolio_id: 'default',
      }
      timeline = [entry, ...timeline]
      return Promise.resolve(
        jsonResponse({
          journal_entry: entry,
          holdings_unchanged: true,
        }),
      )
    }
    return Promise.resolve(jsonResponse({ detail: 'not mocked' }, 500))
  })

  return Object.assign(fetchMock, {
    getHoldings: () => holdings.map((h) => ({ ...h })),
    getHoldingsMutatingCalls: () => [...holdingsMutatingCalls],
    getTimeline: () => timeline.map((e) => ({ ...e })),
  })
}

function renderDecisions(): ReturnType<typeof render> {
  return render(
    <MemoryRouter initialEntries={['/decisions']}>
      <App />
    </MemoryRouter>,
  )
}

async function adviseThenOpenActions() {
  await waitFor(() => {
    expect(screen.getByTestId('advise-cta')).toBeInTheDocument()
  })
  fireEvent.click(screen.getByTestId('advise-cta'))
  expect(
    await screen.findByTestId('decisions-proposal-area'),
  ).toBeInTheDocument()
}

describe('Vista Decisions (§17.4 / §17.5)', () => {
  beforeEach(() => {
    clearLocalApiKey()
    setLocalApiKey('mock-ui-key')
    vi.stubGlobal('fetch', mockDecisionsApi())
  })

  afterEach(() => {
    clearLocalApiKey()
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('shows empty proposal area until Advise; Conferma/Rifiuta markup present after', async () => {
    renderDecisions()

    expect(
      screen.getByRole('heading', { name: /^decisions$/i }),
    ).toBeInTheDocument()
    expect(screen.getByTestId('decisions-proposal-empty')).toBeInTheDocument()
    expect(screen.queryByTestId('decisions-confirm')).not.toBeInTheDocument()
    expect(screen.queryByText(/execute trade/i)).not.toBeInTheDocument()
    expect(screen.queryByText(/place order/i)).not.toBeInTheDocument()
    expect(
      screen.queryByRole('button', { name: /execute trade/i }),
    ).not.toBeInTheDocument()

    await adviseThenOpenActions()

    expect(screen.getByTestId('decisions-proposal-text')).toHaveTextContent(
      PROPOSAL.proposal,
    )
    expect(screen.getByTestId('decisions-proposal-rationale')).toHaveTextContent(
      PROPOSAL.rationale,
    )
    expect(screen.getByTestId('decisions-actions')).toBeInTheDocument()
    expect(screen.getByTestId('decisions-confirm')).toHaveTextContent('Conferma')
    expect(screen.getByTestId('decisions-reject')).toHaveTextContent('Rifiuta')
    expect(screen.queryByText(/execute trade/i)).not.toBeInTheDocument()
    expect(screen.queryByText(/esegui ordine/i)).not.toBeInTheDocument()
  })

  it('Conferma POSTs /decisions/confirm with proposal text', async () => {
    const fetchMock = mockDecisionsApi()
    vi.stubGlobal('fetch', fetchMock)
    renderDecisions()

    await adviseThenOpenActions()
    fireEvent.click(screen.getByTestId('decisions-confirm'))

    await waitFor(() => {
      expect(screen.getByTestId('decisions-status-ok')).toBeInTheDocument()
    })

    const confirmCall = fetchMock.mock.calls.find(
      ([input, init]) =>
        String(input).includes('/decisions/confirm') &&
        (init as RequestInit | undefined)?.method === 'POST',
    )
    expect(confirmCall).toBeDefined()
    const body = JSON.parse(String((confirmCall![1] as RequestInit).body))
    expect(body).toMatchObject({
      decision: PROPOSAL.proposal,
      reasoning_text: PROPOSAL.rationale,
      portfolio_id: 'default',
    })
    expect(screen.getByTestId('decisions-result-decision')).toHaveTextContent(
      PROPOSAL.proposal,
    )
    expect(screen.getByTestId('decisions-status-ok')).toHaveTextContent(
      /Holdings unchanged/i,
    )
    expect(screen.getByTestId('decisions-status-ok')).toHaveTextContent(
      /Confermata/i,
    )
    expect(screen.getByTestId('decisions-proposal-empty')).toBeInTheDocument()
    expect(screen.getByTestId('decisions-outcome-form')).toBeInTheDocument()
  })

  it('Rifiuta POSTs /decisions/reject', async () => {
    const fetchMock = mockDecisionsApi()
    vi.stubGlobal('fetch', fetchMock)
    renderDecisions()

    await adviseThenOpenActions()
    fireEvent.click(screen.getByTestId('decisions-reject'))

    await waitFor(() => {
      expect(screen.getByTestId('decisions-status-ok')).toBeInTheDocument()
    })

    const rejectCall = fetchMock.mock.calls.find(
      ([input, init]) =>
        String(input).includes('/decisions/reject') &&
        (init as RequestInit | undefined)?.method === 'POST',
    )
    expect(rejectCall).toBeDefined()
    expect(screen.getByTestId('decisions-status-ok')).toHaveTextContent(
      /Rifiutata/i,
    )
    expect(screen.queryByTestId('decisions-outcome-form')).not.toBeInTheDocument()
  })

  it('§17.5 outcome form: PATCH updates UI from API; holdings unchanged', async () => {
    const baseline = holdingsQuantities(SEEDED_HOLDINGS)
    const realized = { note: 'Held as planned', result: 'recorded' }
    const fetchMock = mockDecisionsApi({ initialHoldings: SEEDED_HOLDINGS })
    const originalImpl = fetchMock.getMockImplementation()!
    fetchMock.mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      const method = (init?.method ?? 'GET').toUpperCase()
      if (
        url.includes('/journal/entries/') &&
        url.includes('/outcome') &&
        method === 'PATCH'
      ) {
        const body = JSON.parse(String(init?.body ?? '{}')) as {
          outcome_json: Record<string, unknown>
        }
        return Promise.resolve(
          jsonResponse({
            id: 101,
            date: '2026-07-30',
            decision: PROPOSAL.proposal,
            reasoning_text: PROPOSAL.rationale,
            status: 'outcome_recorded',
            portfolio_id: 'default',
            outcome_json: body.outcome_json,
          }),
        )
      }
      return originalImpl(input, init)
    })
    vi.stubGlobal('fetch', fetchMock)
    renderDecisions()

    await adviseThenOpenActions()
    fireEvent.click(screen.getByTestId('decisions-confirm'))
    await waitFor(() => {
      expect(screen.getByTestId('decisions-outcome-form')).toBeInTheDocument()
    })
    expect(holdingsQuantities(fetchMock.getHoldings())).toEqual(baseline)

    fireEvent.change(screen.getByTestId('decisions-outcome-note'), {
      target: { value: realized.note },
    })
    fireEvent.click(screen.getByTestId('decisions-outcome-submit'))

    await waitFor(() => {
      expect(screen.getByTestId('decisions-outcome-result')).toBeInTheDocument()
    })
    expect(screen.getByTestId('decisions-outcome-result')).toHaveTextContent(
      realized.note,
    )
    expect(screen.getByTestId('decisions-status-ok')).toHaveTextContent(
      /outcome_recorded/i,
    )
    expect(screen.getByTestId('decisions-status-ok')).toHaveTextContent(
      /Holdings unchanged/i,
    )
    expect(screen.queryByTestId('decisions-outcome-form')).not.toBeInTheDocument()

    const patchCall = fetchMock.mock.calls.find(
      ([input, init]) =>
        String(input).includes('/journal/entries/101/outcome') &&
        (init as RequestInit | undefined)?.method === 'PATCH',
    )
    expect(patchCall).toBeDefined()
    const patchBody = JSON.parse(String((patchCall![1] as RequestInit).body))
    expect(patchBody).toEqual({
      outcome_json: { note: realized.note, result: 'recorded' },
    })
    expect(holdingsQuantities(fetchMock.getHoldings())).toEqual(baseline)
    expect(fetchMock.getHoldingsMutatingCalls()).toEqual([])
    expect(screen.queryByText(/esegui ordine/i)).not.toBeInTheDocument()
  })

  it('§17.7 timeline: loads GET /decisions; status filter narrows list', async () => {
    const fetchMock = mockDecisionsApi()
    vi.stubGlobal('fetch', fetchMock)
    renderDecisions()

    await waitFor(() => {
      expect(screen.getByTestId('decisions-timeline-list')).toBeInTheDocument()
    })
    expect(screen.getByTestId('decisions-timeline-item-201')).toBeInTheDocument()
    expect(screen.getByTestId('decisions-timeline-item-202')).toBeInTheDocument()
    expect(screen.getByTestId('decisions-timeline-item-203')).toBeInTheDocument()

    const listCall = fetchMock.mock.calls.find(
      ([input, init]) =>
        String(input).includes('/decisions') &&
        !String(input).includes('/confirm') &&
        !String(input).includes('/reject') &&
        ((init as RequestInit | undefined)?.method ?? 'GET').toUpperCase() ===
          'GET',
    )
    expect(listCall).toBeDefined()
    expect(String(listCall![0])).toContain('portfolio_id=default')

    fireEvent.change(screen.getByTestId('decisions-timeline-status'), {
      target: { value: 'rejected' },
    })
    fireEvent.click(screen.getByTestId('decisions-timeline-refresh'))

    await waitFor(() => {
      expect(screen.getByTestId('decisions-timeline-item-202')).toBeInTheDocument()
    })
    expect(screen.queryByTestId('decisions-timeline-item-201')).not.toBeInTheDocument()
    expect(screen.queryByTestId('decisions-timeline-item-203')).not.toBeInTheDocument()
    expect(screen.getByTestId('decisions-timeline-status-202')).toHaveTextContent(
      'rejected',
    )

    const filteredCall = fetchMock.mock.calls.find(
      ([input]) =>
        String(input).includes('/decisions') &&
        String(input).includes('status=rejected'),
    )
    expect(filteredCall).toBeDefined()
    expect(fetchMock.getHoldingsMutatingCalls()).toEqual([])
    expect(screen.queryByText(/execute trade/i)).not.toBeInTheDocument()
  })

  it('§17.7 timeline HITL: confirm/reject/outcome refresh list; holdings unchanged', async () => {
    const baseline = holdingsQuantities(SEEDED_HOLDINGS)
    const fetchMock = mockDecisionsApi({ initialHoldings: SEEDED_HOLDINGS })
    const originalImpl = fetchMock.getMockImplementation()!
    fetchMock.mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      const method = (init?.method ?? 'GET').toUpperCase()
      if (
        url.includes('/journal/entries/') &&
        url.includes('/outcome') &&
        method === 'PATCH'
      ) {
        const body = JSON.parse(String(init?.body ?? '{}')) as {
          outcome_json: Record<string, unknown>
        }
        const entry = {
          id: 201,
          date: '2026-07-28',
          decision: 'Trim sleeve A',
          reasoning_text: 'HHI elevated',
          status: 'outcome_recorded',
          portfolio_id: 'default',
          outcome_json: body.outcome_json,
        }
        return Promise.resolve(jsonResponse(entry))
      }
      return originalImpl(input, init)
    })
    vi.stubGlobal('fetch', fetchMock)
    renderDecisions()

    await waitFor(() => {
      expect(screen.getByTestId('decisions-timeline-list')).toBeInTheDocument()
    })
    expect(holdingsQuantities(fetchMock.getHoldings())).toEqual(baseline)

    await adviseThenOpenActions()
    fireEvent.click(screen.getByTestId('decisions-confirm'))
    await waitFor(() => {
      expect(screen.getByTestId('decisions-status-ok')).toHaveTextContent(
        /Confermata/i,
      )
    })
    expect(holdingsQuantities(fetchMock.getHoldings())).toEqual(baseline)
    expect(fetchMock.getHoldingsMutatingCalls()).toEqual([])

    fireEvent.click(screen.getByTestId('decisions-timeline-outcome-201'))
    expect(screen.getByTestId('decisions-outcome-form')).toBeInTheDocument()
    fireEvent.change(screen.getByTestId('decisions-outcome-note'), {
      target: { value: 'Closed as planned' },
    })
    fireEvent.click(screen.getByTestId('decisions-outcome-submit'))
    await waitFor(() => {
      expect(screen.getByTestId('decisions-outcome-result')).toBeInTheDocument()
    })
    expect(holdingsQuantities(fetchMock.getHoldings())).toEqual(baseline)
    expect(fetchMock.getHoldingsMutatingCalls()).toEqual([])
  })

  it('§17.5 HITL: after advise/confirm/reject holdings quantities stay unchanged', async () => {
    const baseline = holdingsQuantities(SEEDED_HOLDINGS)
    const fetchMock = mockDecisionsApi({ initialHoldings: SEEDED_HOLDINGS })
    vi.stubGlobal('fetch', fetchMock)

    render(
      <MemoryRouter initialEntries={['/']}>
        <App />
      </MemoryRouter>,
    )

    await waitFor(() => {
      expect(screen.getByTestId('advise-cta')).toBeInTheDocument()
    })
    expect(holdingsQuantities(fetchMock.getHoldings())).toEqual(baseline)

    // Advise → textual AdvisorProposal on Overview
    fireEvent.click(screen.getByTestId('advise-cta'))
    expect(
      await screen.findByTestId('overview-advise-proposal-text'),
    ).toHaveTextContent(PROPOSAL.proposal)
    expect(screen.getByTestId('overview-advise-rationale')).toHaveTextContent(
      PROPOSAL.rationale,
    )
    expect(holdingsQuantities(fetchMock.getHoldings())).toEqual(baseline)
    expect(fetchMock.getHoldingsMutatingCalls()).toEqual([])

    // Decisions: Confirm → POST /decisions/confirm
    fireEvent.click(screen.getByRole('link', { name: /^decisions$/i }))
    expect(
      await screen.findByTestId('decisions-proposal-text'),
    ).toHaveTextContent(PROPOSAL.proposal)
    fireEvent.click(screen.getByTestId('decisions-confirm'))
    await waitFor(() => {
      expect(screen.getByTestId('decisions-status-ok')).toBeInTheDocument()
    })
    expect(
      fetchMock.mock.calls.some(
        ([input, init]) =>
          String(input).includes('/decisions/confirm') &&
          (init as RequestInit | undefined)?.method === 'POST',
      ),
    ).toBe(true)
    expect(holdingsQuantities(fetchMock.getHoldings())).toEqual(baseline)
    expect(fetchMock.getHoldingsMutatingCalls()).toEqual([])

    // Advise again → Reject → POST /decisions/reject
    fireEvent.click(screen.getByTestId('advise-cta'))
    expect(
      await screen.findByTestId('decisions-proposal-text'),
    ).toHaveTextContent(PROPOSAL.proposal)
    fireEvent.click(screen.getByTestId('decisions-reject'))
    await waitFor(() => {
      expect(screen.getByTestId('decisions-status-ok')).toHaveTextContent(
        /Rifiutata/i,
      )
    })
    expect(
      fetchMock.mock.calls.some(
        ([input, init]) =>
          String(input).includes('/decisions/reject') &&
          (init as RequestInit | undefined)?.method === 'POST',
      ),
    ).toBe(true)
    expect(holdingsQuantities(fetchMock.getHoldings())).toEqual(baseline)
    expect(fetchMock.getHoldingsMutatingCalls()).toEqual([])

    // Holdings UI still shows original quantities (HITL never wrote)
    fireEvent.click(screen.getByRole('link', { name: /^holdings$/i }))
    expect(await screen.findByTestId('holdings-table')).toBeInTheDocument()
    expect(screen.getByTestId('holdings-row-1')).toHaveTextContent('12.5')
    expect(screen.getByTestId('holdings-row-2')).toHaveTextContent('3')
    expect(holdingsQuantities(fetchMock.getHoldings())).toEqual(baseline)
    expect(fetchMock.getHoldingsMutatingCalls()).toEqual([])
  })
})
