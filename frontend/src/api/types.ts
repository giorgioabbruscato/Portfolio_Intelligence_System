/**
 * SPA types aligned with Pydantic schemas in `src/pis/api/` + advisor schema.
 * Dates/datetimes are ISO strings as returned by FastAPI JSON encoding.
 */

export type AssetType = 'ETF' | 'STOCK' | 'CASH'

export type DecisionStatus =
  | 'proposed'
  | 'accepted'
  | 'rejected'
  | 'outcome_recorded'

export type JsonObject = Record<string, unknown>

/** Seed / fallback portfolio id until UI CRUD lists more (§12 API). */
export const DEFAULT_PORTFOLIO_ID = 'default'

/** `PortfolioOut` — `src/pis/api/schemas.py` */
export interface PortfolioOut {
  id: string
  name: string
  base_currency: string
  cash_balance: number | string
  benchmark_ticker?: string | null
  created_at: string
}

/** `HoldingOut` — `src/pis/api/schemas.py` */
export interface HoldingOut {
  id: number
  portfolio_id: string
  asset_id: number
  quantity: number
  avg_cost: number
  updated_at: string
}

/** `HoldingCreate` */
export interface HoldingCreate {
  portfolio_id?: string
  asset_id: number
  quantity: number
  avg_cost: number
}

/** `HoldingUpdate` */
export interface HoldingUpdate {
  quantity?: number
  avg_cost?: number
}

/** `HoldingUpsert` */
export interface HoldingUpsert {
  portfolio_id?: string
  ticker: string
  quantity: number
  avg_cost: number
  type?: AssetType
  currency?: string
  sector?: string | null
}

/** `MetricsOut` — `src/pis/api/routes_analytics.py` */
export interface MetricsOut {
  time: string
  portfolio_id: string
  sharpe: number | null
  drawdown: number | null
  exposures_json: JsonObject
  hhi?: number | null
  beta?: number | null
  extended_json?: JsonObject | null
  cash_balance?: number | string
  base_currency?: string | null
  benchmark_ticker?: string | null
}

/** Chart series point from metrics history. */
export interface MetricsSeriesPoint {
  t: string
  v: number | null
}

/** `MetricsHistoryOut` */
export interface MetricsHistoryOut {
  portfolio_id: string
  snapshots: MetricsOut[]
  series: Record<string, MetricsSeriesPoint[]>
  limit: number
  offset: number
}

/** `MetricReference` — `src/pis/agents/advisor/schema.py` */
export interface MetricReference {
  name: string
  value: number | string | JsonObject | unknown[] | null
}

/** `AdvisorProposal` */
export interface AdvisorProposal {
  proposal: string
  rationale: string
  metric_references: MetricReference[]
  confidence?: number | null
}

/** `AdviseRequest` */
export interface AdviseRequest {
  portfolio_id?: string
  query_text: string
}

/** `AdviseResponse` */
export interface AdviseResponse {
  proposal: AdvisorProposal
  holdings_count: number
  journal_entry: JournalEntryOut | null
}

/** `JournalEntryOut` — `src/pis/api/routes_journal.py` */
export interface JournalEntryOut {
  id: number
  date: string
  decision: string
  reasoning_text: string
  outcome_json?: JsonObject | null
  status?: DecisionStatus | null
  proposal_json?: JsonObject | null
  portfolio_id?: string | null
}

/** `JournalEntryCreate` */
export interface JournalEntryCreate {
  decision: string
  reasoning_text: string
  outcome_json?: JsonObject | null
  entry_date?: string | null
  status?: DecisionStatus | null
  proposal_json?: JsonObject | null
  portfolio_id?: string | null
}

/** `JournalOutcomeUpdate` */
export interface JournalOutcomeUpdate {
  outcome_json: JsonObject
}

/** `JournalSearchResponse` */
export interface JournalSearchResponse {
  results: JournalEntryOut[]
}

/** `ConfirmDecisionRequest` / `RejectDecisionRequest` */
export interface DecisionActionRequest {
  decision: string
  reasoning_text: string
  outcome_json?: JsonObject | null
  portfolio_id?: string | null
}

/** `ConfirmDecisionResponse` / `RejectDecisionResponse` */
export interface DecisionActionResponse {
  journal_entry: JournalEntryOut
  holdings_unchanged: boolean
}

/** `DecisionsListResponse` */
export interface DecisionsListResponse {
  results: JournalEntryOut[]
  limit: number
  offset: number
}

export interface DecisionsListParams {
  portfolio_id?: string
  status?: DecisionStatus
  start?: string
  end?: string
  limit?: number
  offset?: number
}

/** `HoldingImportRowOut` — `src/pis/api/schemas.py` */
export interface HoldingImportRowOut {
  line_number: number
  status: string
  ticker?: string | null
  portfolio_id?: string | null
  quantity?: number | null
  avg_cost?: number | null
  holding_id?: number | null
  message?: string | null
}

/** `HoldingImportErrorOut` */
export interface HoldingImportErrorOut {
  line_number: number
  message: string
}

/** `HoldingImportReport` — HITL dry-run / apply result */
export interface HoldingImportReport {
  dry_run: boolean
  applied_count: number
  planned_count: number
  error_count: number
  rows: HoldingImportRowOut[]
  errors: HoldingImportErrorOut[]
}

/** Alert metric keys — `src/pis/models/enums.py` AlertMetric */
export type AlertMetric =
  | 'drawdown'
  | 'sector_weight_max'
  | 'cash_min'
  | 'sharpe'

/** Alert comparison ops — `AlertOperator` */
export type AlertOperator = 'lt' | 'lte' | 'gt' | 'gte' | 'eq'

/** `AlertRuleOut` — `src/pis/api/routes_alerts.py` */
export interface AlertRuleOut {
  id: number
  portfolio_id: string
  metric: AlertMetric
  operator: AlertOperator
  threshold: number
  active: boolean
  created_at: string
}

/** `AlertEventOut` — `src/pis/api/routes_alerts.py` */
export interface AlertEventOut {
  id: number
  rule_id: number
  portfolio_id: string
  triggered_at: string
  metric_value: number
  message?: string | null
  details_json?: JsonObject | null
}
