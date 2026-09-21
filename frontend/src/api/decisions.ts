import type { ApiClient } from './client'
import { apiClient } from './client'
import type {
  DecisionActionRequest,
  DecisionActionResponse,
  DecisionsListParams,
  DecisionsListResponse,
} from './types'

export function listDecisions(
  params: DecisionsListParams = {},
  client: ApiClient = apiClient,
): Promise<DecisionsListResponse> {
  return client.get<DecisionsListResponse>('/decisions', {
    portfolio_id: params.portfolio_id,
    status: params.status,
    start: params.start,
    end: params.end,
    limit: params.limit,
    offset: params.offset,
  })
}

export function confirmDecision(
  body: DecisionActionRequest,
  client: ApiClient = apiClient,
): Promise<DecisionActionResponse> {
  return client.post<DecisionActionResponse>('/decisions/confirm', body)
}

export function rejectDecision(
  body: DecisionActionRequest,
  client: ApiClient = apiClient,
): Promise<DecisionActionResponse> {
  return client.post<DecisionActionResponse>('/decisions/reject', body)
}
