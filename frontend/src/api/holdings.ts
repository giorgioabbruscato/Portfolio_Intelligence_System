import type { ApiClient } from './client'
import { apiClient } from './client'
import type {
  HoldingCreate,
  HoldingOut,
  HoldingUpdate,
  HoldingUpsert,
} from './types'

export function listHoldings(
  portfolioId = 'default',
  client: ApiClient = apiClient,
): Promise<HoldingOut[]> {
  return client.get<HoldingOut[]>('/holdings', { portfolio_id: portfolioId })
}

export function getHolding(
  holdingId: number,
  client: ApiClient = apiClient,
): Promise<HoldingOut> {
  return client.get<HoldingOut>(`/holdings/${holdingId}`)
}

export function createHolding(
  body: HoldingCreate,
  client: ApiClient = apiClient,
): Promise<HoldingOut> {
  return client.post<HoldingOut>('/holdings', body)
}

export function updateHolding(
  holdingId: number,
  body: HoldingUpdate,
  client: ApiClient = apiClient,
): Promise<HoldingOut> {
  return client.patch<HoldingOut>(`/holdings/${holdingId}`, body)
}

export function upsertHolding(
  body: HoldingUpsert,
  client: ApiClient = apiClient,
): Promise<HoldingOut> {
  return client.post<HoldingOut>('/holdings/upsert', body)
}

export function deleteHolding(
  holdingId: number,
  client: ApiClient = apiClient,
): Promise<void> {
  return client.delete(`/holdings/${holdingId}`)
}
