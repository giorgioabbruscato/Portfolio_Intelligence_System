import type { ApiClient } from './client'
import { apiClient } from './client'
import type { MetricsHistoryOut, MetricsOut } from './types'

export function getMetrics(
  portfolioId: string,
  options: { compute?: boolean } = {},
  client: ApiClient = apiClient,
): Promise<MetricsOut> {
  return client.get<MetricsOut>(`/analytics/metrics/${encodeURIComponent(portfolioId)}`, {
    compute: options.compute === true ? true : undefined,
  })
}

export function getMetricsHistory(
  portfolioId: string,
  options: { start?: string; end?: string } = {},
  client: ApiClient = apiClient,
): Promise<MetricsHistoryOut> {
  return client.get<MetricsHistoryOut>(
    `/analytics/metrics/${encodeURIComponent(portfolioId)}/history`,
    {
      start: options.start,
      end: options.end,
    },
  )
}
