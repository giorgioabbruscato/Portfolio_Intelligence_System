import { afterEach, describe, expect, it, vi } from 'vitest'
import { advise } from './advise'
import { ApiError, createApiClient } from './client'
import { confirmDecision, listDecisions, rejectDecision } from './decisions'
import {
  createHolding,
  deleteHolding,
  listHoldings,
  upsertHolding,
} from './holdings'
import { createJournalEntry, searchJournal } from './journal'
import { getMetrics, getMetricsHistory } from './metrics'
import { listPortfolios } from './portfolios'
import type {
  AdviseResponse,
  DecisionActionResponse,
  HoldingOut,
  JournalEntryOut,
  MetricsOut,
  PortfolioOut,
} from './types'

function jsonResponse(data: unknown, status = 200): Response {
  return new Response(JSON.stringify(data), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

describe('api client fetch wrapper', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('listPortfolios GETs /portfolios', async () => {
    const list: PortfolioOut[] = [
      {
        id: 'default',
        name: 'Default',
        base_currency: 'EUR',
        cash_balance: 0,
        created_at: '2026-01-01T00:00:00Z',
      },
    ]
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(list))
    const client = createApiClient({
      baseUrl: 'http://api.test',
      fetch: fetchMock as unknown as typeof fetch,
    })

    const result = await listPortfolios(client)

    expect(result).toEqual(list)
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect(url).toBe('http://api.test/portfolios')
    expect(init.method).toBe('GET')
  })

  it('listHoldings GETs /holdings with portfolio_id query', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse([] satisfies HoldingOut[]))
    const client = createApiClient({
      baseUrl: 'http://api.test',
      fetch: fetchMock as unknown as typeof fetch,
    })

    await listHoldings('alpha', client)

    expect(fetchMock).toHaveBeenCalledTimes(1)
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect(url).toBe('http://api.test/holdings?portfolio_id=alpha')
    expect(init.method).toBe('GET')
  })

  it('createHolding POSTs JSON body to /holdings', async () => {
    const holding: HoldingOut = {
      id: 1,
      portfolio_id: 'default',
      asset_id: 9,
      quantity: 10,
      avg_cost: 12.5,
      updated_at: '2026-01-01T00:00:00Z',
    }
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(holding, 201))
    const client = createApiClient({
      baseUrl: 'http://api.test',
      fetch: fetchMock as unknown as typeof fetch,
    })
    const body = {
      portfolio_id: 'default',
      asset_id: 9,
      quantity: 10,
      avg_cost: 12.5,
    }

    const result = await createHolding(body, client)

    expect(result).toEqual(holding)
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect(url).toBe('http://api.test/holdings')
    expect(init.method).toBe('POST')
    expect(init.body).toBe(JSON.stringify(body))
    const headers = new Headers(init.headers)
    expect(headers.get('Content-Type')).toBe('application/json')
  })

  it('upsertHolding POSTs to /holdings/upsert', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse({
        id: 2,
        portfolio_id: 'default',
        asset_id: 3,
        quantity: 1,
        avg_cost: 100,
        updated_at: '2026-01-01T00:00:00Z',
      } satisfies HoldingOut),
    )
    const client = createApiClient({
      baseUrl: 'http://api.test',
      fetch: fetchMock as unknown as typeof fetch,
    })
    const body = {
      ticker: 'AAPL',
      quantity: 1,
      avg_cost: 100,
      type: 'STOCK' as const,
    }

    await upsertHolding(body, client)

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect(url).toBe('http://api.test/holdings/upsert')
    expect(init.method).toBe('POST')
    expect(init.body).toBe(JSON.stringify(body))
  })

  it('deleteHolding DELETEs /holdings/{id}', async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(null, { status: 204 }))
    const client = createApiClient({
      baseUrl: 'http://api.test',
      fetch: fetchMock as unknown as typeof fetch,
    })

    await deleteHolding(42, client)

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect(url).toBe('http://api.test/holdings/42')
    expect(init.method).toBe('DELETE')
  })

  it('getMetrics GETs /analytics/metrics/{id}', async () => {
    const metrics: MetricsOut = {
      time: '2026-01-01T00:00:00Z',
      portfolio_id: 'default',
      sharpe: 1.2,
      drawdown: -0.1,
      exposures_json: { AAPL: 1 },
      cash_balance: 0,
      base_currency: 'USD',
      benchmark_ticker: null,
    }
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(metrics))
    const client = createApiClient({
      baseUrl: 'http://api.test',
      fetch: fetchMock as unknown as typeof fetch,
    })

    const result = await getMetrics('default', { compute: true }, client)

    expect(result.sharpe).toBe(1.2)
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect(url).toBe('http://api.test/analytics/metrics/default?compute=true')
    expect(init.method).toBe('GET')
  })

  it('getMetricsHistory GETs history path with optional range', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse({
        portfolio_id: 'default',
        snapshots: [],
        series: { sharpe: [] },
      }),
    )
    const client = createApiClient({
      baseUrl: 'http://api.test',
      fetch: fetchMock as unknown as typeof fetch,
    })

    await getMetricsHistory(
      'default',
      { start: '2026-01-01T00:00:00Z', end: '2026-02-01T00:00:00Z' },
      client,
    )

    const [url] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect(url).toBe(
      'http://api.test/analytics/metrics/default/history?start=2026-01-01T00%3A00%3A00Z&end=2026-02-01T00%3A00%3A00Z',
    )
  })

  it('advise POSTs /advisor/advise body', async () => {
    const response: AdviseResponse = {
      proposal: {
        proposal: 'Hold',
        rationale: 'Stable sharpe',
        metric_references: [{ name: 'sharpe', value: 1.1 }],
        confidence: 0.7,
      },
      holdings_count: 2,
      journal_entry: null,
    }
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(response))
    const client = createApiClient({
      baseUrl: 'http://api.test',
      apiKey: 'test-key',
      fetch: fetchMock as unknown as typeof fetch,
    })
    const body = { portfolio_id: 'default', query_text: 'review risk' }

    const result = await advise(body, client)

    expect(result.holdings_count).toBe(2)
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect(url).toBe('http://api.test/advisor/advise')
    expect(init.method).toBe('POST')
    expect(init.body).toBe(JSON.stringify(body))
    const headers = new Headers(init.headers)
    expect(headers.get('X-API-Key')).toBe('test-key')
  })

  it('searchJournal GETs /journal/search with q and top_k', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ results: [] }))
    const client = createApiClient({
      baseUrl: 'http://api.test',
      fetch: fetchMock as unknown as typeof fetch,
    })

    await searchJournal('drawdown', 3, client)

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect(url).toBe('http://api.test/journal/search?q=drawdown&top_k=3')
    expect(init.method).toBe('GET')
  })

  it('createJournalEntry POSTs /journal/entries', async () => {
    const entry: JournalEntryOut = {
      id: 7,
      date: '2026-01-01',
      decision: 'accept',
      reasoning_text: 'ok',
      status: 'accepted',
      portfolio_id: 'default',
    }
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(entry))
    const client = createApiClient({
      baseUrl: 'http://api.test',
      fetch: fetchMock as unknown as typeof fetch,
    })
    const body = {
      decision: 'accept',
      reasoning_text: 'ok',
      portfolio_id: 'default',
      status: 'accepted' as const,
    }

    await createJournalEntry(body, client)

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect(url).toBe('http://api.test/journal/entries')
    expect(init.method).toBe('POST')
    expect(init.body).toBe(JSON.stringify(body))
  })

  it('listDecisions GETs /decisions with filters', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ results: [] }))
    const client = createApiClient({
      baseUrl: 'http://api.test',
      fetch: fetchMock as unknown as typeof fetch,
    })

    await listDecisions(
      { portfolio_id: 'default', status: 'proposed', start: '2026-01-01' },
      client,
    )

    const [url] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect(url).toBe(
      'http://api.test/decisions?portfolio_id=default&status=proposed&start=2026-01-01',
    )
  })

  it('confirmDecision and rejectDecision POST expected paths/bodies', async () => {
    const payload: DecisionActionResponse = {
      journal_entry: {
        id: 1,
        date: '2026-01-01',
        decision: 'trim',
        reasoning_text: 'risk',
        status: 'accepted',
      },
      holdings_unchanged: true,
    }
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse(payload))
      .mockResolvedValueOnce(
        jsonResponse({
          ...payload,
          journal_entry: { ...payload.journal_entry, status: 'rejected' },
        }),
      )
    const client = createApiClient({
      baseUrl: 'http://api.test',
      fetch: fetchMock as unknown as typeof fetch,
    })
    const body = {
      decision: 'trim',
      reasoning_text: 'risk',
      portfolio_id: 'default',
    }

    await confirmDecision(body, client)
    await rejectDecision(body, client)

    const [confirmUrl, confirmInit] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect(confirmUrl).toBe('http://api.test/decisions/confirm')
    expect(confirmInit.method).toBe('POST')
    expect(confirmInit.body).toBe(JSON.stringify(body))

    const [rejectUrl, rejectInit] = fetchMock.mock.calls[1] as [string, RequestInit]
    expect(rejectUrl).toBe('http://api.test/decisions/reject')
    expect(rejectInit.method).toBe('POST')
    expect(rejectInit.body).toBe(JSON.stringify(body))
  })

  it('throws ApiError with status/body on non-OK responses', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse({ detail: 'Invalid or missing API key' }, 401),
    )
    const client = createApiClient({
      baseUrl: 'http://api.test',
      fetch: fetchMock as unknown as typeof fetch,
    })

    await expect(advise({ query_text: 'x' }, client)).rejects.toMatchObject({
      name: 'ApiError',
      status: 401,
      body: { detail: 'Invalid or missing API key' },
    } satisfies Partial<ApiError>)
  })

  it('does not send X-API-Key when apiKey is empty', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse([]))
    const client = createApiClient({
      baseUrl: 'http://api.test',
      apiKey: '',
      fetch: fetchMock as unknown as typeof fetch,
    })

    await listHoldings('default', client)

    const headers = new Headers(
      (fetchMock.mock.calls[0] as [string, RequestInit])[1].headers,
    )
    expect(headers.get('X-API-Key')).toBeNull()
  })
})
