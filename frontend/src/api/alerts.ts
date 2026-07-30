import type { ApiClient } from './client'
import { apiClient } from './client'
import type { AlertEventOut, AlertRuleOut } from './types'

/** List notify-only alert rules for a portfolio (`GET /alerts/rules`). */
export function listAlertRules(
  portfolioId: string,
  client: ApiClient = apiClient,
): Promise<AlertRuleOut[]> {
  return client.get<AlertRuleOut[]>('/alerts/rules', {
    portfolio_id: portfolioId,
  })
}

/** List breach events for a portfolio (`GET /alerts/events`). */
export function listAlertEvents(
  portfolioId: string,
  client: ApiClient = apiClient,
): Promise<AlertEventOut[]> {
  return client.get<AlertEventOut[]>('/alerts/events', {
    portfolio_id: portfolioId,
  })
}
