import type { ApiClient } from './client'
import { apiClient } from './client'
import type { MetricsHistoryOut, MetricsOut } from './types'

export function getMetrics(
  portfolioId: string,
  client: ApiClient = apiClient,
): Promise<MetricsOut> {
  return client.get<MetricsOut>(`/analytics/metrics/${encodeURIComponent(portfolioId)}`)
}

/** Recompute + persist snapshot (POST; requires API key when gate is on). */
export function computeMetrics(
  portfolioId: string,
  client: ApiClient = apiClient,
): Promise<MetricsOut> {
  return client.post<MetricsOut>(
    `/analytics/metrics/${encodeURIComponent(portfolioId)}/compute`,
  )
}

export function getMetricsHistory(
  portfolioId: string,
  options: { start?: string; end?: string; limit?: number; offset?: number } = {},
  client: ApiClient = apiClient,
): Promise<MetricsHistoryOut> {
  return client.get<MetricsHistoryOut>(
    `/analytics/metrics/${encodeURIComponent(portfolioId)}/history`,
    {
      start: options.start,
      end: options.end,
      limit: options.limit,
      offset: options.offset,
    },
  )
}
