import { useState, type FormEvent } from 'react'
import {
  ApiError,
  createApiClient,
  searchJournal,
  type JournalEntryOut,
} from '../api'
import { Button, EmptyState, SurfaceBand, TextInput } from '../components'
import { emptyCopy } from './emptyCopy'
import '../App.css'
import './JournalPage.css'

type SearchStatus =
  | { kind: 'idle' }
  | { kind: 'searching' }
  | { kind: 'ok' }
  | { kind: 'error'; message: string }

/**
 * Journal route (§17.4): similarity search via `GET /journal/search`.
 * Read path only — displays past decisions; no trade execution.
 */
export function JournalPage() {
  const [query, setQuery] = useState('')
  const [status, setStatus] = useState<SearchStatus>({ kind: 'idle' })
  const [results, setResults] = useState<JournalEntryOut[] | null>(null)

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const q = query.trim()
    if (!q) {
      setStatus({ kind: 'error', message: 'Enter a search query.' })
      return
    }

    setStatus({ kind: 'searching' })
    const client = createApiClient()
    try {
      const response = await searchJournal(q, 10, client)
      setResults(response.results)
      setStatus({ kind: 'ok' })
    } catch (error) {
      const message =
        error instanceof ApiError
          ? `API error ${error.status}`
          : 'Failed to search journal'
      setStatus({ kind: 'error', message })
    }
  }

  const searching = status.kind === 'searching'
  const hasSearched = results != null

  return (
    <>
      <SurfaceBand tone="dark" as="main" className="app-main-band">
        <div className="pis-app-shell__content">
          <h1 className="pis-app-shell__page-title">Journal</h1>
          <p className="pis-surface-band__body pis-journal__lede">
            Vector search over past decisions — recall similar reasoning from
            the JournalAgent. Memory only; no trade execution.
          </p>
        </div>
      </SurfaceBand>

      <SurfaceBand tone="light">
        <div className="pis-app-shell__content">
          <section
            aria-labelledby="journal-search-heading"
            data-testid="journal-search"
          >
            <h2
              id="journal-search-heading"
              className="pis-journal__section-title"
            >
              Search
            </h2>
            <p className="pis-surface-band__body pis-journal__lede">
              Query text is embedded and matched against stored journal entries
              via <code>GET /journal/search</code>.
            </p>
            <form
              className="pis-journal__form"
              onSubmit={(event) => {
                void onSubmit(event)
              }}
              data-testid="journal-search-form"
            >
              <TextInput
                label="Query"
                name="q"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                autoComplete="off"
                required
                placeholder="e.g. drawdown risk after rate hike"
                data-testid="journal-search-query"
              />
              <div className="pis-journal__form-actions">
                <Button
                  type="submit"
                  variant="dark"
                  disabled={searching}
                  data-testid="journal-search-submit"
                >
                  {searching ? 'Searching…' : 'Search'}
                </Button>
              </div>
            </form>
            {status.kind === 'error' ? (
              <p
                className="pis-journal__status pis-journal__status--error"
                role="alert"
                data-testid="journal-search-error"
              >
                {status.message}
              </p>
            ) : null}
          </section>

          <section
            className="pis-journal__results-section"
            aria-labelledby="journal-results-heading"
            data-testid="journal-results"
          >
            <h2
              id="journal-results-heading"
              className="pis-journal__section-title"
            >
              Results
            </h2>
            {!hasSearched ? (
              <EmptyState
                tone="light"
                title={emptyCopy.journal.idleTitle}
                description={emptyCopy.journal.idleDescription}
                data-testid="journal-results-idle"
              />
            ) : results.length === 0 ? (
              <EmptyState
                tone="light"
                title={emptyCopy.journal.emptyTitle}
                description={emptyCopy.journal.emptyDescription}
                data-testid="journal-results-empty"
              />
            ) : (
              <ul className="pis-journal__list" data-testid="journal-results-list">
                {results.map((entry) => (
                  <li
                    key={entry.id}
                    className="pis-journal__item"
                    data-testid={`journal-result-${entry.id}`}
                  >
                    <div className="pis-journal__item-meta">
                      <span data-testid={`journal-result-${entry.id}-date`}>
                        {entry.date}
                      </span>
                      {entry.status ? (
                        <span
                          className="pis-journal__badge"
                          data-testid={`journal-result-${entry.id}-status`}
                        >
                          {entry.status}
                        </span>
                      ) : null}
                    </div>
                    <p
                      className="pis-journal__decision"
                      data-testid={`journal-result-${entry.id}-decision`}
                    >
                      {entry.decision}
                    </p>
                    <p
                      className="pis-journal__reasoning"
                      data-testid={`journal-result-${entry.id}-reasoning`}
                    >
                      {entry.reasoning_text}
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      </SurfaceBand>
    </>
  )
}
