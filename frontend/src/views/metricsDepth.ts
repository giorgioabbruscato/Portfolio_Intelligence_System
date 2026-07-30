import type { JsonObject, MetricsOut, MetricsSeriesPoint } from '../api'

/** Correlation matrix as returned in Analytics `extended_json`. */
export type CorrelationMatrixView = {
  tickers: string[]
  matrix: (number | null)[][]
}

function isSeriesPoint(value: unknown): value is MetricsSeriesPoint {
  if (value == null || typeof value !== 'object' || Array.isArray(value)) {
    return false
  }
  const row = value as Record<string, unknown>
  if (typeof row.t !== 'string') return false
  return row.v === null || typeof row.v === 'number'
}

/**
 * Select a `{t,v}[]` series from `extended_json[key]`.
 * Format/select only — never recompute rolling Sharpe/vol in TypeScript.
 */
export function seriesFromExtended(
  extended: JsonObject | null | undefined,
  key: string,
): MetricsSeriesPoint[] {
  if (extended == null) return []
  const raw = extended[key]
  if (!Array.isArray(raw)) return []
  return raw.filter(isSeriesPoint)
}

export function rollingSharpeFromMetrics(
  metrics: MetricsOut | null,
): MetricsSeriesPoint[] {
  return seriesFromExtended(metrics?.extended_json ?? null, 'rolling_sharpe')
}

export function rollingVolatilityFromMetrics(
  metrics: MetricsOut | null,
): MetricsSeriesPoint[] {
  return seriesFromExtended(metrics?.extended_json ?? null, 'rolling_volatility')
}

/**
 * Select correlation matrix from Analytics `extended_json`.
 * Display only — never recompute pairwise correlations in TypeScript.
 */
export function correlationMatrixFromMetrics(
  metrics: MetricsOut | null,
): CorrelationMatrixView | null {
  const raw = metrics?.extended_json?.correlation_matrix
  if (raw == null || typeof raw !== 'object' || Array.isArray(raw)) {
    return null
  }
  const obj = raw as Record<string, unknown>
  if (!Array.isArray(obj.tickers) || !Array.isArray(obj.matrix)) {
    return null
  }
  const tickers = obj.tickers.filter((t): t is string => typeof t === 'string')
  if (tickers.length === 0) return null

  const matrix: (number | null)[][] = []
  for (const row of obj.matrix) {
    if (!Array.isArray(row)) return null
    matrix.push(
      row.map((cell) => {
        if (cell === null) return null
        if (typeof cell === 'number' && Number.isFinite(cell)) return cell
        return null
      }),
    )
  }
  return { tickers, matrix }
}

/** True when snapshot exposes any §13 depth field the UI can show. */
export function hasMetricsDepthFields(metrics: MetricsOut | null): boolean {
  if (metrics == null) return false
  if (metrics.hhi != null || metrics.beta != null) return true
  if (rollingSharpeFromMetrics(metrics).length > 0) return true
  if (rollingVolatilityFromMetrics(metrics).length > 0) return true
  return correlationMatrixFromMetrics(metrics) != null
}
