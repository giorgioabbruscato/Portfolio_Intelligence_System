import { useEffect, useState } from 'react'
import {
  ApiError,
  createApiClient,
  getMetricsHistory,
  type JsonObject,
  type MetricsHistoryOut,
  type MetricsSeriesPoint,
} from '../api'
import { usePortfolio } from '../portfolio/PortfolioContext'
import { EmptyState, SeriesChart, SurfaceBand } from '../components'
import { emptyCopy } from './emptyCopy'
import {
  drawdownSeriesFromHistory,
  equitySeriesFromHistory,
} from './metricsHistory'
import '../App.css'
import './MetricsPage.css'

/** Display formatting only — never recompute Sharpe/drawdown in TS. */
function formatMetric(value: number | string | null | undefined): string {
  if (value == null || value === '') return '—'
  if (typeof value === 'number') {
    return Number.isFinite(value) ? value.toFixed(4) : '—'
  }
  return String(value)
}

function formatWeight(value: unknown): string {
  if (typeof value === 'number' && Number.isFinite(value)) {
    return value.toFixed(4)
  }
  if (typeof value === 'string' && value !== '') return value
  return '—'
}

function asWeightMap(value: unknown): Record<string, unknown> | null {
  if (value == null || typeof value !== 'object' || Array.isArray(value)) {
    return null
  }
  return value as Record<string, unknown>
}

function exposureGroups(exposures: JsonObject): {
  key: string
  rows: { label: string; weight: unknown }[]
}[] {
  const known = ['by_asset', 'by_sector'] as const
  const groups: { key: string; rows: { label: string; weight: unknown }[] }[] =
    []

  for (const key of known) {
    const map = asWeightMap(exposures[key])
    if (map == null) continue
    const rows = Object.keys(map)
      .sort((a, b) => a.localeCompare(b))
      .map((label) => ({ label, weight: map[label] }))
    groups.push({ key, rows })
  }

  for (const key of Object.keys(exposures).sort((a, b) => a.localeCompare(b))) {
    if ((known as readonly string[]).includes(key)) continue
    const map = asWeightMap(exposures[key])
    if (map == null) continue
    const rows = Object.keys(map)
      .sort((a, b) => a.localeCompare(b))
      .map((label) => ({ label, weight: map[label] }))
    groups.push({ key, rows })
  }

  return groups
}

function groupTitle(key: string): string {
  if (key === 'by_asset') return 'By asset'
  if (key === 'by_sector') return 'By sector'
  return key
}

type HistoryStatus =
  | { kind: 'idle' | 'loading' }
  | { kind: 'ready'; history: MetricsHistoryOut }
  | { kind: 'error'; message: string }

/**
 * Metrics route (§17.4 + §17.6): sharpe, drawdown, exposures + history charts.
 * Display-only of Analytics JSON / series. No Sharpe/drawdown recalculation in TS.
 */
export function MetricsPage() {
  const { portfolioId, metrics, status, portfolios } = usePortfolio()
  const [historyStatus, setHistoryStatus] = useState<HistoryStatus>({
    kind: 'idle',
  })

  useEffect(() => {
    let cancelled = false
    setHistoryStatus({ kind: 'loading' })
    const client = createApiClient()
    void (async () => {
      try {
        const history = await getMetricsHistory(portfolioId, {}, client)
        if (!cancelled) {
          setHistoryStatus({ kind: 'ready', history })
        }
      } catch (error) {
        if (cancelled) return
        const message =
          error instanceof ApiError
            ? `API error ${error.status}`
            : 'Failed to load metrics history'
        setHistoryStatus({ kind: 'error', message })
      }
    })()
    return () => {
      cancelled = true
    }
  }, [portfolioId])

  const portfolio = portfolios.find((p) => p.id === portfolioId)
  const ready = status.kind === 'ready'
  const loading = status.kind === 'loading' || status.kind === 'idle'
  const groups =
    metrics == null ? [] : exposureGroups(metrics.exposures_json ?? {})

  let equityPoints: MetricsSeriesPoint[] = []
  let drawdownPoints: MetricsSeriesPoint[] = []
  if (historyStatus.kind === 'ready') {
    equityPoints = equitySeriesFromHistory(historyStatus.history)
    drawdownPoints = drawdownSeriesFromHistory(historyStatus.history)
  }
  const chartsHaveData = equityPoints.length > 0 || drawdownPoints.length > 0

  return (
    <>
      <SurfaceBand tone="dark" as="main" className="app-main-band">
        <div className="pis-app-shell__content">
          <h1 className="pis-app-shell__page-title">Metrics</h1>
          <p className="pis-surface-band__body pis-metrics__lede">
            Latest Analytics snapshot — display only. Sharpe, drawdown, and
            exposures come from Python; this view does not recompute them.
          </p>
          <p
            className="pis-metrics__meta"
            data-testid="metrics-portfolio-scope"
          >
            Portfolio <strong>{portfolio?.name ?? portfolioId}</strong>
            {portfolio?.base_currency
              ? ` · ${portfolio.base_currency}`
              : null}
            {loading ? ' — loading…' : null}
          </p>

          <section
            className="pis-metrics__section"
            aria-labelledby="metrics-headline-heading"
            data-testid="metrics-headline"
          >
            <h2
              id="metrics-headline-heading"
              className="pis-metrics__section-title"
            >
              Snapshot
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
                data-testid="metrics-empty"
              />
            ) : (
              <>
                <p
                  className="pis-metrics__meta"
                  data-testid="metrics-snapshot-time"
                >
                  Snapshot {metrics.time}
                </p>
                <ul className="pis-metrics__grid">
                  <li className="pis-metrics__metric">
                    <span className="pis-metrics__metric-label">Sharpe</span>
                    <span
                      className="pis-metrics__metric-value"
                      data-testid="metrics-sharpe"
                    >
                      {formatMetric(metrics.sharpe)}
                    </span>
                  </li>
                  <li className="pis-metrics__metric">
                    <span className="pis-metrics__metric-label">Drawdown</span>
                    <span
                      className="pis-metrics__metric-value"
                      data-testid="metrics-drawdown"
                    >
                      {formatMetric(metrics.drawdown)}
                    </span>
                  </li>
                </ul>
              </>
            )}
          </section>

          <section
            className="pis-metrics__section"
            aria-labelledby="metrics-charts-heading"
            data-testid="metrics-charts"
          >
            <h2
              id="metrics-charts-heading"
              className="pis-metrics__section-title"
            >
              Charts
            </h2>
            <p className="pis-surface-band__body pis-metrics__lede">
              Equity and drawdown from{' '}
              <code>{'GET /analytics/metrics/{id}/history'}</code> — SVG plot
              of Python series only.
            </p>
            {historyStatus.kind === 'loading' || historyStatus.kind === 'idle' ? (
              <EmptyState
                tone="dark"
                title={emptyCopy.metrics.chartsLoading}
                data-testid="metrics-charts-loading"
              />
            ) : historyStatus.kind === 'error' ? (
              <EmptyState
                tone="dark"
                title={historyStatus.message}
                data-testid="metrics-charts-error"
              />
            ) : !chartsHaveData ? (
              <EmptyState
                tone="dark"
                title={emptyCopy.metrics.chartsEmpty}
                description={emptyCopy.metrics.chartsEmptyDescription}
                data-testid="metrics-charts-empty"
              />
            ) : (
              <div className="pis-metrics__charts">
                <SeriesChart
                  title="Equity"
                  points={equityPoints}
                  tone="dark"
                  emptyLabel="No equity_curve in history snapshots."
                  data-testid="metrics-chart-equity"
                />
                <SeriesChart
                  title="Drawdown"
                  points={drawdownPoints}
                  tone="dark"
                  emptyLabel="No drawdown series in history."
                  data-testid="metrics-chart-drawdown"
                />
              </div>
            )}
          </section>
        </div>
      </SurfaceBand>

      <SurfaceBand tone="light">
        <div className="pis-app-shell__content">
          <section
            aria-labelledby="metrics-exposures-heading"
            data-testid="metrics-exposures"
          >
            <h2
              id="metrics-exposures-heading"
              className="pis-metrics__section-title pis-metrics__section-title--light"
            >
              Exposures
            </h2>
            <p className="pis-surface-band__body pis-metrics__lede">
              Weights from Analytics <code>exposures_json</code> — rendered as
              returned, not recalculated in the browser.
            </p>
            {metrics == null ? (
              <EmptyState
                tone="light"
                title={
                  ready
                    ? emptyCopy.metrics.exposuresTitle
                    : emptyCopy.metrics.exposuresLoading
                }
                data-testid="metrics-exposures-empty"
              />
            ) : groups.length === 0 ? (
              <EmptyState
                tone="light"
                title={emptyCopy.metrics.exposuresNoGroups}
                data-testid="metrics-exposures-empty"
              />
            ) : (
              groups.map((group) => (
                <div
                  key={group.key}
                  className="pis-metrics__exposure-group"
                  data-testid={`metrics-exposure-group-${group.key}`}
                >
                  <h3 className="pis-metrics__exposure-title">
                    {groupTitle(group.key)}
                  </h3>
                  {group.rows.length === 0 ? (
                    <EmptyState
                      tone="light"
                      title={emptyCopy.metrics.exposuresEmptyGroup}
                    />
                  ) : (
                    <table
                      className="pis-metrics__table"
                      data-testid={`metrics-exposure-table-${group.key}`}
                    >
                      <thead>
                        <tr>
                          <th scope="col">Key</th>
                          <th scope="col">Weight</th>
                        </tr>
                      </thead>
                      <tbody>
                        {group.rows.map((row) => (
                          <tr
                            key={row.label}
                            data-testid={`metrics-exposure-${group.key}-${row.label}`}
                          >
                            <td>{row.label}</td>
                            <td>{formatWeight(row.weight)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )}
                </div>
              ))
            )}
          </section>
        </div>
      </SurfaceBand>
    </>
  )
}
