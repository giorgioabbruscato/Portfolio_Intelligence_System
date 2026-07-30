import { useCallback, useEffect, useState } from 'react'
import {
  ApiError,
  createApiClient,
  listAlertEvents,
  listAlertRules,
  type AlertEventOut,
  type AlertRuleOut,
} from '../api'
import { EmptyState, SurfaceBand } from '../components'
import { usePortfolio } from '../portfolio/PortfolioContext'
import { emptyCopy } from './emptyCopy'
import '../App.css'
import './AlertsPage.css'

type LoadStatus =
  | { kind: 'loading' }
  | { kind: 'ok' }
  | { kind: 'error'; message: string }

function formatThreshold(value: number): string {
  return Number.isFinite(value) ? value.toFixed(4) : String(value)
}

/**
 * Alerts route (§17.7 / §25): read-only rules + events.
 * Notify only — no auto-rebalance or trade CTAs.
 */
export function AlertsPage() {
  const { portfolioId } = usePortfolio()
  const [status, setStatus] = useState<LoadStatus>({ kind: 'loading' })
  const [rules, setRules] = useState<AlertRuleOut[]>([])
  const [events, setEvents] = useState<AlertEventOut[]>([])

  const load = useCallback(async () => {
    setStatus({ kind: 'loading' })
    const client = createApiClient()
    try {
      const [nextRules, nextEvents] = await Promise.all([
        listAlertRules(portfolioId, client),
        listAlertEvents(portfolioId, client),
      ])
      setRules(nextRules)
      setEvents(nextEvents)
      setStatus({ kind: 'ok' })
    } catch (error) {
      const message =
        error instanceof ApiError
          ? `API error ${error.status}`
          : 'Failed to load alerts'
      setRules([])
      setEvents([])
      setStatus({ kind: 'error', message })
    }
  }, [portfolioId])

  useEffect(() => {
    void load()
  }, [load])

  return (
    <>
      <SurfaceBand tone="dark" as="main" className="app-main-band">
        <div className="pis-app-shell__content">
          <h1 className="pis-app-shell__page-title">Alerts</h1>
          <p className="pis-surface-band__body pis-alerts__lede">
            Notify-only rules and breach events for the selected portfolio.
            Thresholds never auto-rebalance or place trades.
          </p>
          <p
            className="pis-alerts__scope"
            data-testid="alerts-portfolio-scope"
          >
            Portfolio <code>{portfolioId}</code>
          </p>
        </div>
      </SurfaceBand>

      <SurfaceBand tone="light">
        <div className="pis-app-shell__content">
          {status.kind === 'loading' ? (
            <p
              className="pis-alerts__status"
              data-testid="alerts-loading"
              role="status"
            >
              {emptyCopy.alerts.loading}
            </p>
          ) : null}
          {status.kind === 'error' ? (
            <p
              className="pis-alerts__status pis-alerts__status--error"
              role="alert"
              data-testid="alerts-error"
            >
              {status.message}
            </p>
          ) : null}

          <section
            aria-labelledby="alerts-rules-heading"
            data-testid="alerts-rules"
          >
            <h2
              id="alerts-rules-heading"
              className="pis-alerts__section-title"
            >
              Rules
            </h2>
            <p className="pis-surface-band__body pis-alerts__lede">
              Thresholds from <code>GET /alerts/rules</code> — display only.
            </p>
            {status.kind === 'ok' && rules.length === 0 ? (
              <EmptyState
                tone="light"
                title={emptyCopy.alerts.rulesEmptyTitle}
                description={emptyCopy.alerts.rulesEmptyDescription}
                data-testid="alerts-rules-empty"
              />
            ) : null}
            {rules.length > 0 ? (
              <ul className="pis-alerts__list" data-testid="alerts-rules-list">
                {rules.map((rule) => (
                  <li
                    key={rule.id}
                    className="pis-alerts__item"
                    data-testid={`alerts-rule-${rule.id}`}
                  >
                    <div className="pis-alerts__item-meta">
                      <span data-testid={`alerts-rule-${rule.id}-metric`}>
                        {rule.metric}
                      </span>
                      <span
                        className="pis-alerts__badge"
                        data-testid={`alerts-rule-${rule.id}-active`}
                      >
                        {rule.active ? 'active' : 'inactive'}
                      </span>
                    </div>
                    <p
                      className="pis-alerts__primary"
                      data-testid={`alerts-rule-${rule.id}-threshold`}
                    >
                      {rule.operator} {formatThreshold(rule.threshold)}
                    </p>
                    <p className="pis-alerts__secondary">
                      Created {rule.created_at}
                    </p>
                  </li>
                ))}
              </ul>
            ) : null}
          </section>

          <section
            className="pis-alerts__events-section"
            aria-labelledby="alerts-events-heading"
            data-testid="alerts-events"
          >
            <h2
              id="alerts-events-heading"
              className="pis-alerts__section-title"
            >
              Events
            </h2>
            <p className="pis-surface-band__body pis-alerts__lede">
              Breach records from <code>GET /alerts/events</code> — notify
              only.
            </p>
            {status.kind === 'ok' && events.length === 0 ? (
              <EmptyState
                tone="light"
                title={emptyCopy.alerts.eventsEmptyTitle}
                description={emptyCopy.alerts.eventsEmptyDescription}
                data-testid="alerts-events-empty"
              />
            ) : null}
            {events.length > 0 ? (
              <ul
                className="pis-alerts__list"
                data-testid="alerts-events-list"
              >
                {events.map((event) => (
                  <li
                    key={event.id}
                    className="pis-alerts__item"
                    data-testid={`alerts-event-${event.id}`}
                  >
                    <div className="pis-alerts__item-meta">
                      <span data-testid={`alerts-event-${event.id}-time`}>
                        {event.triggered_at}
                      </span>
                      <span
                        className="pis-alerts__badge"
                        data-testid={`alerts-event-${event.id}-rule`}
                      >
                        rule #{event.rule_id}
                      </span>
                    </div>
                    <p
                      className="pis-alerts__primary"
                      data-testid={`alerts-event-${event.id}-value`}
                    >
                      value {formatThreshold(event.metric_value)}
                    </p>
                    {event.message ? (
                      <p
                        className="pis-alerts__secondary"
                        data-testid={`alerts-event-${event.id}-message`}
                      >
                        {event.message}
                      </p>
                    ) : null}
                  </li>
                ))}
              </ul>
            ) : null}
          </section>
        </div>
      </SurfaceBand>
    </>
  )
}
