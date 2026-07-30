import type { ApiClient } from './client'
import { apiClient } from './client'
import type { AdviseRequest, AdviseResponse } from './types'

export function advise(
  body: AdviseRequest,
  client: ApiClient = apiClient,
): Promise<AdviseResponse> {
  return client.post<AdviseResponse>('/advisor/advise', body)
}
