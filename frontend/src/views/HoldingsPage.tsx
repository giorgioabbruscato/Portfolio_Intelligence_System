import { useState, type FormEvent } from 'react'
import {
  ApiError,
  createApiClient,
  deleteHolding,
  upsertHolding,
  type HoldingUpsert,
} from '../api'
import { Button, EmptyState, SurfaceBand, TextInput } from '../components'
import { usePortfolio } from '../portfolio/PortfolioContext'
import { emptyCopy } from './emptyCopy'
import '../App.css'
import './HoldingsPage.css'

type FormState = {
  ticker: string
  quantity: string
  avgCost: string
}

type WriteStatus =
  | { kind: 'idle' }
  | { kind: 'saving' }
  | { kind: 'ok'; message: string }
  | { kind: 'error'; message: string }

const EMPTY_FORM: FormState = {
  ticker: '',
  quantity: '',
  avgCost: '',
}

/**
 * Holdings catalogue (§17.4): table + upsert form (HITL-safe CRUD).
 * Writes go through `/holdings/upsert` and DELETE — never trade execution.
 */
export function HoldingsPage() {
  const { portfolioId, holdings, status, refreshScope, portfolios } =
    usePortfolio()
  const [form, setForm] = useState<FormState>(EMPTY_FORM)
  const [writeStatus, setWriteStatus] = useState<WriteStatus>({ kind: 'idle' })
  const [deletingId, setDeletingId] = useState<number | null>(null)

  const portfolio = portfolios.find((p) => p.id === portfolioId)
  const ready = status.kind === 'ready'
  const loading = status.kind === 'loading' || status.kind === 'idle'
  const busy = writeStatus.kind === 'saving' || deletingId != null

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const ticker = form.ticker.trim().toUpperCase()
    const quantity = Number(form.quantity)
    const avgCost = Number(form.avgCost)

    if (!ticker) {
      setWriteStatus({ kind: 'error', message: 'Ticker is required.' })
      return
    }
    if (!Number.isFinite(quantity) || quantity < 0) {
      setWriteStatus({
        kind: 'error',
        message: 'Quantity must be a number ≥ 0.',
      })
      return
    }
    if (!Number.isFinite(avgCost) || avgCost < 0) {
      setWriteStatus({
        kind: 'error',
        message: 'Avg cost must be a number ≥ 0.',
      })
      return
    }

    const body: HoldingUpsert = {
      portfolio_id: portfolioId,
      ticker,
      quantity,
      avg_cost: avgCost,
    }

    setWriteStatus({ kind: 'saving' })
    const client = createApiClient()
    try {
      const saved = await upsertHolding(body, client)
      await refreshScope()
      setForm(EMPTY_FORM)
      setWriteStatus({
        kind: 'ok',
        message: `Saved holding #${saved.id} for ${ticker} (HITL upsert — no trade).`,
      })
    } catch (error) {
      const message =
        error instanceof ApiError
          ? `API error ${error.status}`
          : 'Failed to upsert holding'
      setWriteStatus({ kind: 'error', message })
    }
  }

  async function onDelete(holdingId: number) {
    setDeletingId(holdingId)
    setWriteStatus({ kind: 'idle' })
    const client = createApiClient()
    try {
      await deleteHolding(holdingId, client)
      await refreshScope()
      setWriteStatus({
        kind: 'ok',
        message: `Removed holding #${holdingId} (HITL delete — no trade).`,
      })
    } catch (error) {
      const message =
        error instanceof ApiError
          ? `API error ${error.status}`
          : 'Failed to delete holding'
      setWriteStatus({ kind: 'error', message })
    } finally {
      setDeletingId(null)
    }
  }

  return (
    <>
      <SurfaceBand tone="dark" as="main" className="app-main-band">
        <div className="pis-app-shell__content">
          <h1 className="pis-app-shell__page-title">Holdings</h1>
          <p className="pis-surface-band__body pis-holdings__lede">
            Catalogue write path — upsert by ticker or delete a row. Proposals
            only elsewhere; no trade execution.
          </p>
          <p
            className="pis-holdings__meta"
            data-testid="holdings-portfolio-scope"
          >
            Portfolio <strong>{portfolio?.name ?? portfolioId}</strong>
            {ready ? ` — ${holdings.length} holdings` : null}
            {loading ? ' — loading…' : null}
          </p>
        </div>
      </SurfaceBand>

      <SurfaceBand tone="light">
        <div className="pis-app-shell__content">
          <section
            aria-labelledby="holdings-upsert-heading"
            data-testid="holdings-upsert"
          >
            <h2
              id="holdings-upsert-heading"
              className="pis-holdings__section-title"
            >
              Upsert holding
            </h2>
            <p className="pis-surface-band__body pis-holdings__lede">
              Creates or updates quantity / avg cost for a ticker in this
              portfolio. Does not place an order.
            </p>
            <form
              className="pis-holdings__form"
              onSubmit={(event) => {
                void onSubmit(event)
              }}
              data-testid="holdings-upsert-form"
            >
              <TextInput
                label="Ticker"
                name="ticker"
                value={form.ticker}
                onChange={(e) =>
                  setForm((prev) => ({ ...prev, ticker: e.target.value }))
                }
                autoComplete="off"
                required
                data-testid="holdings-upsert-ticker"
              />
              <TextInput
                label="Quantity"
                name="quantity"
                type="number"
                inputMode="decimal"
                min={0}
                step="any"
                value={form.quantity}
                onChange={(e) =>
                  setForm((prev) => ({ ...prev, quantity: e.target.value }))
                }
                required
                data-testid="holdings-upsert-quantity"
              />
              <TextInput
                label="Avg cost"
                name="avg_cost"
                type="number"
                inputMode="decimal"
                min={0}
                step="any"
                value={form.avgCost}
                onChange={(e) =>
                  setForm((prev) => ({ ...prev, avgCost: e.target.value }))
                }
                required
                data-testid="holdings-upsert-avg-cost"
              />
              <div className="pis-holdings__form-actions">
                <Button
                  type="submit"
                  variant="dark"
                  disabled={busy || loading}
                  data-testid="holdings-upsert-submit"
                >
                  {writeStatus.kind === 'saving' ? 'Saving…' : 'Save holding'}
                </Button>
              </div>
            </form>
            {writeStatus.kind === 'ok' ? (
              <p
                className="pis-holdings__status pis-holdings__status--ok"
                role="status"
                data-testid="holdings-write-ok"
              >
                {writeStatus.message}
              </p>
            ) : null}
            {writeStatus.kind === 'error' ? (
              <p
                className="pis-holdings__status pis-holdings__status--error"
                role="alert"
                data-testid="holdings-write-error"
              >
                {writeStatus.message}
              </p>
            ) : null}
          </section>

          <section
            className="pis-holdings__table-section"
            aria-labelledby="holdings-table-heading"
            data-testid="holdings-table-section"
          >
            <h2
              id="holdings-table-heading"
              className="pis-holdings__section-title"
            >
              Current positions
            </h2>
            {holdings.length === 0 ? (
              <EmptyState
                tone="light"
                title={
                  ready
                    ? emptyCopy.holdings.title
                    : emptyCopy.holdings.loading
                }
                description={
                  ready ? emptyCopy.holdings.description : undefined
                }
                data-testid="holdings-empty"
              />
            ) : (
              <table className="pis-holdings__table" data-testid="holdings-table">
                <thead>
                  <tr>
                    <th scope="col">Id</th>
                    <th scope="col">Asset id</th>
                    <th scope="col">Quantity</th>
                    <th scope="col">Avg cost</th>
                    <th scope="col">Updated</th>
                    <th scope="col">
                      <span className="pis-holdings__sr-only">Actions</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {holdings.map((h) => (
                    <tr key={h.id} data-testid={`holdings-row-${h.id}`}>
                      <td>{h.id}</td>
                      <td>{h.asset_id}</td>
                      <td>{h.quantity}</td>
                      <td>{h.avg_cost}</td>
                      <td>{h.updated_at}</td>
                      <td>
                        <Button
                          type="button"
                          variant="soft"
                          disabled={busy}
                          onClick={() => {
                            void onDelete(h.id)
                          }}
                          data-testid={`holdings-delete-${h.id}`}
                        >
                          {deletingId === h.id ? 'Removing…' : 'Remove'}
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </section>
        </div>
      </SurfaceBand>
    </>
  )
}
