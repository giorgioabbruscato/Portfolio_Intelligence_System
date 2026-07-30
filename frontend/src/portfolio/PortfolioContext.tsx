import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'
import {
  ApiError,
  createApiClient,
  DEFAULT_PORTFOLIO_ID,
  getMetrics,
  listHoldings,
  listPortfolios,
  type HoldingOut,
  type MetricsOut,
  type PortfolioOut,
} from '../api'

const FALLBACK_PORTFOLIOS: PortfolioOut[] = [
  {
    id: DEFAULT_PORTFOLIO_ID,
    name: 'Default',
    base_currency: 'EUR',
    cash_balance: 0,
    benchmark_ticker: null,
    created_at: new Date(0).toISOString(),
  },
]

export type PortfolioScopeStatus =
  | { kind: 'idle' | 'loading' }
  | { kind: 'ready' }
  | { kind: 'error'; message: string }

export type PortfolioContextValue = {
  portfolioId: string
  setPortfolioId: (id: string) => void
  portfolios: PortfolioOut[]
  holdings: HoldingOut[]
  metrics: MetricsOut | null
  status: PortfolioScopeStatus
  refreshScope: () => Promise<void>
}

const PortfolioContext = createContext<PortfolioContextValue | null>(null)

export type PortfolioProviderProps = {
  children: ReactNode
  /** Injected client for tests; defaults to live createApiClient(). */
  client?: ReturnType<typeof createApiClient>
  initialPortfolioId?: string
}

/**
 * Global portfolio scope for all SPA views (§17.3 / §17.7).
 * Options come from `GET /portfolios`; changing `portfolioId` refetches
 * holdings + metrics for that id.
 */
export function PortfolioProvider({
  children,
  client: clientProp,
  initialPortfolioId = DEFAULT_PORTFOLIO_ID,
}: PortfolioProviderProps) {
  const client = useMemo(
    () => clientProp ?? createApiClient(),
    [clientProp],
  )
  const [portfolioId, setPortfolioIdState] = useState(initialPortfolioId)
  const [portfolios, setPortfolios] = useState<PortfolioOut[]>(FALLBACK_PORTFOLIOS)
  const [holdings, setHoldings] = useState<HoldingOut[]>([])
  const [metrics, setMetrics] = useState<MetricsOut | null>(null)
  const [status, setStatus] = useState<PortfolioScopeStatus>({ kind: 'idle' })

  const setPortfolioId = useCallback((id: string) => {
    const next = id.trim() || DEFAULT_PORTFOLIO_ID
    setPortfolioIdState(next)
  }, [])

  useEffect(() => {
    let cancelled = false
    void (async () => {
      try {
        const list = await listPortfolios(client)
        if (cancelled) return
        if (list.length > 0) {
          setPortfolios(list)
          setPortfolioIdState((current) =>
            list.some((p) => p.id === current) ? current : list[0]!.id,
          )
        } else {
          setPortfolios(FALLBACK_PORTFOLIOS)
        }
      } catch {
        if (!cancelled) {
          setPortfolios(FALLBACK_PORTFOLIOS)
        }
      }
    })()
    return () => {
      cancelled = true
    }
  }, [client])

  const refreshScope = useCallback(async () => {
    setStatus({ kind: 'loading' })
    try {
      try {
        const list = await listPortfolios(client)
        if (list.length > 0) {
          setPortfolios(list)
        }
      } catch {
        // Keep last known portfolio list; holdings/metrics still refresh.
      }
      const nextHoldings = await listHoldings(portfolioId, client)
      let nextMetrics: MetricsOut | null = null
      try {
        nextMetrics = await getMetrics(portfolioId, {}, client)
      } catch (error) {
        // Empty portfolio / no snapshot yet is expected (404).
        if (!(error instanceof ApiError && error.status === 404)) {
          throw error
        }
      }
      setHoldings(nextHoldings)
      setMetrics(nextMetrics)
      setStatus({ kind: 'ready' })
    } catch (error) {
      const message =
        error instanceof ApiError
          ? `API error ${error.status}`
          : 'Failed to load portfolio scope'
      setHoldings([])
      setMetrics(null)
      setStatus({ kind: 'error', message })
    }
  }, [client, portfolioId])

  useEffect(() => {
    void refreshScope()
  }, [refreshScope])

  const value = useMemo<PortfolioContextValue>(
    () => ({
      portfolioId,
      setPortfolioId,
      portfolios,
      holdings,
      metrics,
      status,
      refreshScope,
    }),
    [
      portfolioId,
      setPortfolioId,
      portfolios,
      holdings,
      metrics,
      status,
      refreshScope,
    ],
  )

  return (
    <PortfolioContext.Provider value={value}>{children}</PortfolioContext.Provider>
  )
}

export function usePortfolio(): PortfolioContextValue {
  const ctx = useContext(PortfolioContext)
  if (ctx == null) {
    throw new Error('usePortfolio must be used within PortfolioProvider')
  }
  return ctx
}
