export { ApiError, apiClient, createApiClient } from './client'
export type { ApiClient, ApiClientOptions, QueryValue } from './client'

export {
  LOCAL_API_KEY_STORAGE_KEY,
  UNAUTHORIZED_USER_MESSAGE,
  clearLocalApiKey,
  envApiKey,
  getLocalApiKey,
  isUnauthorized,
  resolveApiKey,
  setLocalApiKey,
} from './auth'
export type { StorageLike } from './auth'

export type * from './types'

export {
  listHoldings,
  getHolding,
  createHolding,
  updateHolding,
  upsertHolding,
  deleteHolding,
  importHoldingsCsv,
} from './holdings'
export type { ImportHoldingsCsvOptions } from './holdings'

export { listPortfolios, getPortfolio } from './portfolios'

export { getMetrics, getMetricsHistory } from './metrics'

export { DEFAULT_PORTFOLIO_ID } from './types'

export { advise } from './advise'

export {
  createJournalEntry,
  patchJournalOutcome,
  searchJournal,
} from './journal'

export { listDecisions, confirmDecision, rejectDecision } from './decisions'


export { listAlertRules, listAlertEvents } from './alerts'
