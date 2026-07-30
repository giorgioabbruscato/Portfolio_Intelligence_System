import { useOutletContext, Link } from 'react-router-dom'
import { ApiKeySettings, EmptyState, SurfaceBand } from '../components'
import type { AdvisorProposal } from '../api'
import { usePortfolio } from '../portfolio/PortfolioContext'
import { emptyCopy } from './emptyCopy'
import '../App.css'
import './OverviewPage.css'

export type OverviewOutletContext = {
  adviseProposal: AdvisorProposal | null
  clearAdviseProposal?: () => void
}

function formatMetric(value: number | string | null | undefined): string {
  if (value == null || value === '') return '—'
  if (typeof value === 'number') {
    return Number.isFinite(value) ? value.toFixed(4) : '—'
  }
  return String(value)
}

/**
 * Overview route (§17.4 + §17.7): holdings summary + latest metrics + cash /
 * benchmark / base_currency from API (§14). Advise CTA lives in AppLayout nav
 * (DESIGN.md app-shell HITL — proposal only).
 */
export function OverviewPage() {
  const { portfolioId, holdings, metrics, status, portfolios } = usePortfolio()
  const outlet = useOutletContext<OverviewOutletContext | undefined>()
  const adviseProposal = outlet?.adviseProposal ?? null

  const portfolio = portfolios.find((p) => p.id === portfolioId)
  const ready = status.kind === 'ready'
  const loading = status.kind === 'loading' || status.kind === 'idle'
  /** Display API fields only (§14 / §17.7) — metrics echo, else portfolio entity. */
  const displayCash = metrics?.cash_balance ?? portfolio?.cash_balance
  const displayBase =
    metrics?.base_currency ?? portfolio?.base_currency ?? null
  const displayBenchmark =
    metrics?.benchmark_ticker ?? portfolio?.benchmark_ticker ?? null

  return (
    <>
      <SurfaceBand tone="dark" as="main" className="app-main-band">
        <div className="pis-app-shell__content">
          <h1 className="pis-app-shell__page-title">Overview</h1>
          <p className="pis-surface-band__body pis-overview__lede">
            Portfolio Intelligence System — proposals only; numbers from
            Analytics. No trade execution.
          </p>
          <p
            className="pis-overview__meta"
            data-testid="overview-portfolio-scope"
          >
            Portfolio <strong>{portfolio?.name ?? portfolioId}</strong>
            {displayBase ? ` · ${displayBase}` : null}
            {ready ? ` — ${holdings.length} holdings` : null}
            {loading ? ' — loading…' : null}
          </p>

          <section
            className="pis-overview__section"
            aria-labelledby="overview-context-heading"
            data-testid="overview-portfolio-context"
          >
            <h2
              id="overview-context-heading"
              className="pis-overview__section-title"
            >
              Portfolio context
            </h2>
            <ul className="pis-overview__metrics">
              <li className="pis-overview__metric">
                <span className="pis-overview__metric-label">Cash</span>
                <span
                  className="pis-overview__metric-value"
                  data-testid="overview-metric-cash"
                >
                  {formatMetric(displayCash)}
                </span>
              </li>
              <li className="pis-overview__metric">
                <span className="pis-overview__metric-label">Benchmark</span>
                <span
                  className="pis-overview__metric-value"
                  data-testid="overview-metric-benchmark"
                >
                  {displayBenchmark ?? '—'}
                </span>
              </li>
              <li className="pis-overview__metric">
                <span className="pis-overview__metric-label">Base currency</span>
                <span
                  className="pis-overview__metric-value"
                  data-testid="overview-metric-base-currency"
                >
                  {displayBase ?? '—'}
                </span>
              </li>
            </ul>
          </section>

          <section
            className="pis-overview__section"
            aria-labelledby="overview-metrics-heading"
            data-testid="overview-metrics"
          >
            <h2
              id="overview-metrics-heading"
              className="pis-overview__section-title"
            >
              Latest metrics
            </h2>
            {metrics == null ? (
              <EmptyState
                tone="dark"
                title={
                  ready
                    ? emptyCopy.metrics.title
                    : emptyCopy.metrics.loading
                }
                description={
                  ready ? emptyCopy.metrics.description : undefined
                }
                data-testid="overview-metrics-empty"
              />
            ) : (
              <>
                <p className="pis-overview__meta" data-testid="overview-metrics-time">
                  Snapshot {metrics.time}
                </p>
                <ul className="pis-overview__metrics">
                  <li className="pis-overview__metric">
                    <span className="pis-overview__metric-label">Sharpe</span>
                    <span
                      className="pis-overview__metric-value"
                      data-testid="overview-metric-sharpe"
                    >
                      {formatMetric(metrics.sharpe)}
                    </span>
                  </li>
                  <li className="pis-overview__metric">
                    <span className="pis-overview__metric-label">Drawdown</span>
                    <span
                      className="pis-overview__metric-value"
                      data-testid="overview-metric-drawdown"
                    >
                      {formatMetric(metrics.drawdown)}
                    </span>
                  </li>
                </ul>
              </>
            )}
          </section>

          <section
            className="pis-overview__section"
            aria-labelledby="overview-advise-heading"
            data-testid="overview-advise"
          >
            <h2
              id="overview-advise-heading"
              className="pis-overview__section-title"
            >
              Advise
            </h2>
            <p className="pis-surface-band__body">
              Use <strong>Advise</strong> in the nav bar for a text proposal
              only — never an executed trade.
            </p>
            {adviseProposal != null ? (
              <div
                className="pis-overview__proposal"
                data-testid="overview-advise-proposal"
                role="status"
              >
                <p className="pis-overview__proposal-kicker">
                  Proposta only — no trade
                </p>
                <p
                  className="pis-overview__proposal-text"
                  data-testid="overview-advise-proposal-text"
                >
                  {adviseProposal.proposal}
                </p>
                {adviseProposal.rationale ? (
                  <p
                    className="pis-overview__proposal-rationale"
                    data-testid="overview-advise-rationale"
                  >
                    {adviseProposal.rationale}
                  </p>
                ) : null}
                <Link
                  to="/decisions"
                  className="pis-btn pis-btn--outline-dark pis-overview__proposal-cta"
                  data-testid="overview-advise-review"
                >
                  Conferma o rifiuta
                </Link>
              </div>
            ) : (
              <EmptyState
                tone="dark"
                title={emptyCopy.advise.title}
                description={emptyCopy.advise.description}
                data-testid="overview-advise-empty"
              />
            )}
          </section>
        </div>
      </SurfaceBand>

      <SurfaceBand tone="light">
        <div className="pis-app-shell__content">
          <section
            aria-labelledby="overview-holdings-heading"
            data-testid="overview-holdings"
          >
            <h2
              id="overview-holdings-heading"
              className="pis-app-shell__page-title"
            >
              Holdings summary
            </h2>
            <p className="pis-surface-band__body pis-overview__lede">
              Read-only snapshot from API — CRUD lives on Holdings.
            </p>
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
                data-testid="overview-holdings-empty"
              />
            ) : (
              <table className="pis-overview__holdings">
                <thead>
                  <tr>
                    <th scope="col">Asset id</th>
                    <th scope="col">Quantity</th>
                    <th scope="col">Avg cost</th>
                  </tr>
                </thead>
                <tbody>
                  {holdings.map((h) => (
                    <tr key={h.id} data-testid={`overview-holding-${h.id}`}>
                      <td>{h.asset_id}</td>
                      <td>{h.quantity}</td>
                      <td>{h.avg_cost}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </section>
          <div className="pis-overview__api-key">
            <ApiKeySettings />
          </div>
        </div>
      </SurfaceBand>
    </>
  )
}
