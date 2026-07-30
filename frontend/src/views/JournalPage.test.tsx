import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../App'
import { clearLocalApiKey, setLocalApiKey } from '../api/auth'
import type { JournalEntryOut } from '../api'

function jsonResponse(data: unknown, status = 200): Response {
  return new Response(JSON.stringify(data), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

const HIT: JournalEntryOut = {
  id: 42,
  date: '2026-03-10',
  decision: 'reduce equity overweight',
  reasoning_text: 'Drawdown widened after rate surprise; trim beta.',
  status: 'accepted',
  portfolio_id: 'default',
}

function mockJournalApi(options?: { searchResults?: JournalEntryOut[] }) {
  const searchResults = options?.searchResults ?? [HIT]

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
    if (url.includes('/analytics/metrics/')) {
      return Promise.resolve(jsonResponse({ detail: 'not found' }, 404))
    }
    if (url.includes('/journal/search')) {
      return Promise.resolve(jsonResponse({ results: searchResults }))
    }
    return Promise.resolve(jsonResponse({ detail: 'not mocked' }, 500))
  })
}

function renderJournal(): ReturnType<typeof render> {
  return render(
    <MemoryRouter initialEntries={['/journal']}>
      <App />
    </MemoryRouter>,
  )
}

async function submitQuery(q: string) {
  fireEvent.change(screen.getByTestId('journal-search-query'), {
    target: { value: q },
  })
  fireEvent.click(screen.getByTestId('journal-search-submit'))
}

describe('Vista Journal (§17.4)', () => {
  beforeEach(() => {
    clearLocalApiKey()
    setLocalApiKey('mock-ui-key')
    vi.stubGlobal('fetch', mockJournalApi())
  })

  afterEach(() => {
    clearLocalApiKey()
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('has search input and lists results from GET /journal/search', async () => {
    const fetchMock = mockJournalApi()
    vi.stubGlobal('fetch', fetchMock)
    renderJournal()

    expect(
      screen.getByRole('heading', { name: /^journal$/i }),
    ).toBeInTheDocument()
    expect(screen.getByTestId('journal-search-query')).toBeInTheDocument()
    expect(screen.getByTestId('journal-results-idle')).toBeInTheDocument()

    await submitQuery('drawdown')

    await waitFor(() => {
      expect(screen.getByTestId('journal-results-list')).toBeInTheDocument()
    })

    expect(screen.getByTestId('journal-result-42-decision')).toHaveTextContent(
      'reduce equity overweight',
    )
    expect(screen.getByTestId('journal-result-42-reasoning')).toHaveTextContent(
      /Drawdown widened/,
    )
    expect(screen.getByTestId('journal-result-42-date')).toHaveTextContent(
      '2026-03-10',
    )
    expect(screen.getByTestId('journal-result-42-status')).toHaveTextContent(
      'accepted',
    )

    const searchCall = fetchMock.mock.calls.find(([input]) =>
      String(input).includes('/journal/search'),
    )
    expect(searchCall).toBeDefined()
    expect(String(searchCall![0])).toMatch(/\/journal\/search\?/)
    expect(String(searchCall![0])).toMatch(/q=drawdown/)
  })

  it('shows empty state when search returns no hits', async () => {
    vi.stubGlobal('fetch', mockJournalApi({ searchResults: [] }))
    renderJournal()

    await submitQuery('nothing similar')

    await waitFor(() => {
      expect(screen.getByTestId('journal-results-empty')).toBeInTheDocument()
    })
    expect(screen.queryByTestId('journal-results-list')).not.toBeInTheDocument()
    expect(screen.getByTestId('journal-results-empty')).toHaveTextContent(
      /No similar journal entries/,
    )
  })
})
