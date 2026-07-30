import type { MetricsHistoryOut, MetricsSeriesPoint } from '../api'

function isSeriesPoint(value: unknown): value is MetricsSeriesPoint {
  if (value == null || typeof value !== 'object' || Array.isArray(value)) {
    return false
  }
  const row = value as Record<string, unknown>
  if (typeof row.t !== 'string') return false
  return row.v === null || typeof row.v === 'number'
}

/**
 * Drawdown time series from history `series.drawdown` (Python/Analytics).
 * Format/select only — never recompute drawdown in TypeScript.
 */
export function drawdownSeriesFromHistory(
  history: MetricsHistoryOut,
): MetricsSeriesPoint[] {
  const raw = history.series.drawdown
  if (!Array.isArray(raw)) return []
  return raw.filter(isSeriesPoint)
}

/**
 * Equity curve from the latest snapshot `extended_json.equity_curve`.
 * Format/select only — never rebuild equity from prices/holdings in TS.
 */
export function equitySeriesFromHistory(
  history: MetricsHistoryOut,
): MetricsSeriesPoint[] {
  for (let i = history.snapshots.length - 1; i >= 0; i -= 1) {
    const curve = history.snapshots[i]?.extended_json?.equity_curve
    if (!Array.isArray(curve)) continue
    const points = curve.filter(isSeriesPoint)
    if (points.length > 0) return points
  }
  return []
}
