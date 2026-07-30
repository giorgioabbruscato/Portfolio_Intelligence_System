import type { MetricsSeriesPoint } from '../api'
import './SeriesChart.css'

export type SeriesChartTone = 'dark' | 'light'

export type SeriesChartProps = {
  title: string
  points: MetricsSeriesPoint[]
  tone?: SeriesChartTone
  emptyLabel?: string
  'data-testid'?: string
}

const WIDTH = 640
const HEIGHT = 200
const PAD_X = 12
const PAD_Y = 16

/** Geometry only — maps API `{t,v}` points into SVG coordinates. No metrics math. */
function plotPath(points: MetricsSeriesPoint[]): {
  d: string
  count: number
} | null {
  const finite = points.filter(
    (p): p is { t: string; v: number } =>
      typeof p.v === 'number' && Number.isFinite(p.v),
  )
  if (finite.length === 0) return null

  let minV = finite[0]!.v
  let maxV = finite[0]!.v
  for (const p of finite) {
    if (p.v < minV) minV = p.v
    if (p.v > maxV) maxV = p.v
  }
  const span = maxV - minV
  const ySpan = span === 0 ? 1 : span
  const innerW = WIDTH - PAD_X * 2
  const innerH = HEIGHT - PAD_Y * 2
  const n = finite.length

  const coords = finite.map((p, i) => {
    const x = PAD_X + (n === 1 ? innerW / 2 : (i / (n - 1)) * innerW)
    const y = PAD_Y + innerH - ((p.v - minV) / ySpan) * innerH
    return `${x.toFixed(2)},${y.toFixed(2)}`
  })

  return { d: `M ${coords.join(' L ')}`, count: n }
}

function formatPointValue(v: number | null): string {
  if (v == null || !Number.isFinite(v)) return '—'
  return v.toFixed(4)
}

/**
 * Lightweight SVG line chart — plots Python/Analytics series only.
 * Scales coordinates for display; does not recompute Sharpe/drawdown/equity.
 */
export function SeriesChart({
  title,
  points,
  tone = 'dark',
  emptyLabel = 'No series points from Analytics.',
  'data-testid': testId,
}: SeriesChartProps) {
  const plotted = plotPath(points)
  const first = points.find((p) => typeof p.v === 'number' && Number.isFinite(p.v))
  const last = [...points]
    .reverse()
    .find((p) => typeof p.v === 'number' && Number.isFinite(p.v))

  return (
    <figure
      className={`pis-series-chart pis-series-chart--${tone}`}
      data-testid={testId}
      data-point-count={plotted?.count ?? 0}
    >
      <figcaption className="pis-series-chart__title">{title}</figcaption>
      {plotted == null ? (
        <p className="pis-series-chart__empty" data-testid={testId ? `${testId}-empty` : undefined}>
          {emptyLabel}
        </p>
      ) : (
        <>
          <svg
            className="pis-series-chart__svg"
            viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
            role="img"
            aria-label={title}
            data-testid={testId ? `${testId}-svg` : undefined}
          >
            <path
              className="pis-series-chart__line"
              d={plotted.d}
              fill="none"
              data-testid={testId ? `${testId}-path` : undefined}
            />
          </svg>
          <p className="pis-series-chart__meta" data-testid={testId ? `${testId}-meta` : undefined}>
            {first != null ? (
              <>
                <span data-testid={testId ? `${testId}-first` : undefined}>
                  {formatPointValue(first.v)}
                </span>
                {last != null && last !== first ? (
                  <>
                    {' → '}
                    <span data-testid={testId ? `${testId}-last` : undefined}>
                      {formatPointValue(last.v)}
                    </span>
                  </>
                ) : null}
              </>
            ) : null}
          </p>
        </>
      )}
    </figure>
  )
}
