import type { ApiClient } from './client'
import { apiClient } from './client'
import type {
  AssetType,
  HoldingCreate,
  HoldingImportReport,
  HoldingOut,
  HoldingUpdate,
  HoldingUpsert,
} from './types'

export type ImportHoldingsCsvOptions = {
  /** Default true — preview only, never writes. */
  dryRun?: boolean
  portfolioId?: string
  assetType?: AssetType
  currency?: string
  filename?: string
}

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

/**
 * HITL CSV import (`POST /holdings/import`).
 * `dryRun=true` (default) returns a plan report only; apply requires `dryRun=false`.
 */
export function importHoldingsCsv(
  file: Blob,
  options: ImportHoldingsCsvOptions = {},
  client: ApiClient = apiClient,
): Promise<HoldingImportReport> {
  const formData = new FormData()
  formData.append('file', file, options.filename ?? 'holdings.csv')
  return client.postForm<HoldingImportReport>('/holdings/import', formData, {
    dry_run: options.dryRun ?? true,
    portfolio_id: options.portfolioId,
    asset_type: options.assetType,
    currency: options.currency,
  })
}
