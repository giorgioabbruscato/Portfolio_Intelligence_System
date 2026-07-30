import { useCallback, useEffect, useState } from 'react'
import { Outlet } from 'react-router-dom'
import {
  ApiError,
  UNAUTHORIZED_USER_MESSAGE,
  advise,
  createApiClient,
  isUnauthorized,
  type AdvisorProposal,
} from './api'
import { Button, PortfolioSwitcher, type NavBarItem } from './components'
import { AppShell } from './layout/AppShell'
import {
  PortfolioProvider,
  usePortfolio,
} from './portfolio/PortfolioContext'
import type { OverviewOutletContext } from './views/OverviewPage'
import './App.css'

export const APP_NAV_ITEMS: NavBarItem[] = [
  { id: 'overview', label: 'Overview', to: '/' },
  { id: 'holdings', label: 'Holdings', to: '/holdings' },
  { id: 'metrics', label: 'Metrics', to: '/metrics' },
  { id: 'journal', label: 'Journal', to: '/journal' },
  { id: 'decisions', label: 'Decisions', to: '/decisions' },
  { id: 'alerts', label: 'Alerts', to: '/alerts' },
]

type AuthStatus =
  | { kind: 'idle' }
  | { kind: 'loading' }
  | { kind: 'unauthorized'; message: string }
  | { kind: 'ok'; message: string }
  | { kind: 'error'; message: string }

/**
 * Shared product chrome + route outlet.
 * Brand PIS, nav-bar tokens, global portfolio switcher from GET /portfolios
 * (§17.3 shell / §17.7 entity list).
 * Advise stays in nav-bar actions (DESIGN.md app-shell HITL).
 */
export function AppLayout() {
  return (
    <PortfolioProvider>
      <AppLayoutChrome />
    </PortfolioProvider>
  )
}

function AppLayoutChrome() {
  const { portfolioId, setPortfolioId, portfolios, status } = usePortfolio()
  const [authStatus, setAuthStatus] = useState<AuthStatus>({ kind: 'idle' })
  const [adviseProposal, setAdviseProposal] = useState<AdvisorProposal | null>(
    null,
  )

  useEffect(() => {
    setAdviseProposal(null)
    setAuthStatus({ kind: 'idle' })
  }, [portfolioId])

  const runAdvise = useCallback(async () => {
    setAuthStatus({ kind: 'loading' })
    const client = createApiClient()
    try {
      const result = await advise(
        { portfolio_id: portfolioId, query_text: 'review risk' },
        client,
      )
      setAdviseProposal(result.proposal)
      setAuthStatus({
        kind: 'ok',
        message: `Advise ok (${result.holdings_count} holdings). Proposal only — no trade.`,
      })
    } catch (error) {
      setAdviseProposal(null)
      if (isUnauthorized(error)) {
        setAuthStatus({
          kind: 'unauthorized',
          message: UNAUTHORIZED_USER_MESSAGE,
        })
        return
      }
      const message =
        error instanceof ApiError
          ? `API error ${error.status}`
          : 'Request failed'
      setAuthStatus({ kind: 'error', message })
    }
  }, [portfolioId])

  const clearAdviseProposal = useCallback(() => {
    setAdviseProposal(null)
  }, [])

  const outletContext: OverviewOutletContext & { portfolioId: string } = {
    portfolioId,
    adviseProposal,
    clearAdviseProposal,
  }

  return (
    <AppShell
      brand="PIS"
      navItems={APP_NAV_ITEMS}
      navActions={
        <>
          <PortfolioSwitcher
            portfolioId={portfolioId}
            portfolios={portfolios}
            onChange={setPortfolioId}
            disabled={status.kind === 'loading'}
          />
          <Button
            variant="primary"
            onClick={() => {
              void runAdvise()
            }}
            disabled={authStatus.kind === 'loading'}
            data-testid="advise-cta"
          >
            Advise
          </Button>
        </>
      }
    >
      {authStatus.kind === 'unauthorized' ? (
        <p
          className="pis-auth-banner pis-auth-banner--unauthorized pis-auth-banner--layout"
          role="alert"
          data-testid="auth-unauthorized"
        >
          {authStatus.message}
        </p>
      ) : null}
      {authStatus.kind === 'ok' ? (
        <p
          className="pis-auth-banner pis-auth-banner--ok pis-auth-banner--layout"
          role="status"
          data-testid="auth-ok"
        >
          {authStatus.message}
        </p>
      ) : null}
      {authStatus.kind === 'error' ? (
        <p
          className="pis-auth-banner pis-auth-banner--error pis-auth-banner--layout"
          role="alert"
          data-testid="auth-error"
        >
          {authStatus.message}
        </p>
      ) : null}
      {status.kind === 'error' ? (
        <p
          className="pis-auth-banner pis-auth-banner--error pis-auth-banner--layout"
          role="alert"
          data-testid="portfolio-scope-error"
        >
          {status.message}
        </p>
      ) : null}
      <Outlet context={outletContext} />
    </AppShell>
  )
}
