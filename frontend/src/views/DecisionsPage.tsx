import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { useOutletContext } from 'react-router-dom'
import {
  ApiError,
  confirmDecision,
  createApiClient,
  patchJournalOutcome,
  rejectDecision,
  type AdvisorProposal,
  type JournalEntryOut,
} from '../api'
import { Button, EmptyState, SurfaceBand, TextInput } from '../components'
import { usePortfolio } from '../portfolio/PortfolioContext'
import type { OverviewOutletContext } from './OverviewPage'
import { emptyCopy } from './emptyCopy'
import '../App.css'
import './DecisionsPage.css'

type HitlAction = 'confirm' | 'reject' | 'outcome'

type ActionStatus =
  | { kind: 'idle' }
  | { kind: 'submitting'; action: HitlAction }
  | { kind: 'ok'; action: HitlAction; entry: JournalEntryOut }
  | { kind: 'error'; message: string }

type DecisionsOutletContext = OverviewOutletContext & {
  portfolioId?: string
  clearAdviseProposal?: () => void
}

function canRecordOutcome(entry: JournalEntryOut): boolean {
  return entry.status === 'accepted' || entry.status == null
}

/**
 * Decisions route (§17.5): proposta → conferma / rifiuta → outcome journal.
 * Uses confirm/reject + `PATCH .../outcome` — never trade execution.
 */
export function DecisionsPage() {
  const { portfolioId } = usePortfolio()
  const outlet = useOutletContext<DecisionsOutletContext | undefined>()
  const adviseProposal = outlet?.adviseProposal ?? null
  const clearAdviseProposal = outlet?.clearAdviseProposal

  const [status, setStatus] = useState<ActionStatus>({ kind: 'idle' })
  const [outcomeEntry, setOutcomeEntry] = useState<JournalEntryOut | null>(null)
  const [outcomeNote, setOutcomeNote] = useState('')

  useEffect(() => {
    setStatus({ kind: 'idle' })
    setOutcomeEntry(null)
    setOutcomeNote('')
  }, [portfolioId])

  const runAction = useCallback(
    async (action: 'confirm' | 'reject', proposal: AdvisorProposal) => {
      setStatus({ kind: 'submitting', action })
      const client = createApiClient()
      const body = {
        decision: proposal.proposal,
        reasoning_text: proposal.rationale || proposal.proposal,
        portfolio_id: portfolioId,
      }
      try {
        const response =
          action === 'confirm'
            ? await confirmDecision(body, client)
            : await rejectDecision(body, client)
        clearAdviseProposal?.()
        setOutcomeNote('')
        if (action === 'confirm' && canRecordOutcome(response.journal_entry)) {
          setOutcomeEntry(response.journal_entry)
        } else {
          setOutcomeEntry(null)
        }
        setStatus({
          kind: 'ok',
          action,
          entry: response.journal_entry,
        })
      } catch (error) {
        const message =
          error instanceof ApiError
            ? `API error ${error.status}`
            : `Failed to ${action} decision`
        setStatus({ kind: 'error', message })
      }
    },
    [clearAdviseProposal, portfolioId],
  )

  const submitOutcome = useCallback(
    async (event: FormEvent<HTMLFormElement>) => {
      event.preventDefault()
      if (outcomeEntry == null) return

      const note = outcomeNote.trim()
      if (!note) {
        setStatus({
          kind: 'error',
          message: 'Outcome note is required.',
        })
        return
      }

      const entryId = outcomeEntry.id
      setStatus({ kind: 'submitting', action: 'outcome' })
      const client = createApiClient()
      const outcome_json = { note, result: 'recorded' }
      try {
        const updated = await patchJournalOutcome(
          entryId,
          { outcome_json },
          client,
        )
        setOutcomeNote('')
        setOutcomeEntry(null)
        setStatus({ kind: 'ok', action: 'outcome', entry: updated })
      } catch (error) {
        const message =
          error instanceof ApiError
            ? `API error ${error.status}`
            : 'Failed to record outcome'
        setStatus({ kind: 'error', message })
      }
    },
    [outcomeEntry, outcomeNote],
  )

  const submitting = status.kind === 'submitting'
  const hasProposal = adviseProposal != null
  const showOutcomeForm = outcomeEntry != null

  return (
    <>
      <SurfaceBand tone="dark" as="main" className="app-main-band">
        <div className="pis-app-shell__content">
          <h1 className="pis-app-shell__page-title">Decisions</h1>
          <p className="pis-surface-band__body pis-decisions__lede">
            Human-in-the-loop: proposta, conferma o rifiuta — never an order
            CTA.
          </p>

          <section
            className="pis-decisions__section"
            aria-labelledby="decisions-proposal-heading"
            data-testid="decisions-proposal"
          >
            <h2
              id="decisions-proposal-heading"
              className="pis-decisions__section-title"
            >
              Proposta
            </h2>
            <p className="pis-surface-band__body">
              Run <strong>Advise</strong> in the nav bar, then{' '}
              <strong>conferma</strong> or <strong>rifiuta</strong> here.
              Labels stay proposta / conferma / rifiuta — never an order CTA.
            </p>

            {hasProposal ? (
              <div
                className="pis-decisions__proposal"
                data-testid="decisions-proposal-area"
                role="status"
              >
                <p className="pis-decisions__proposal-kicker">
                  Proposta only — no trade
                </p>
                <p
                  className="pis-decisions__proposal-text"
                  data-testid="decisions-proposal-text"
                >
                  {adviseProposal.proposal}
                </p>
                {adviseProposal.rationale ? (
                  <p
                    className="pis-decisions__proposal-rationale"
                    data-testid="decisions-proposal-rationale"
                  >
                    {adviseProposal.rationale}
                  </p>
                ) : null}

                <div
                  className="pis-decisions__actions"
                  data-testid="decisions-actions"
                >
                  <Button
                    variant="primary"
                    onClick={() => {
                      void runAction('confirm', adviseProposal)
                    }}
                    disabled={submitting}
                    data-testid="decisions-confirm"
                  >
                    {submitting && status.action === 'confirm'
                      ? 'Confermando…'
                      : 'Conferma'}
                  </Button>
                  <Button
                    variant="outline"
                    onDark
                    onClick={() => {
                      void runAction('reject', adviseProposal)
                    }}
                    disabled={submitting}
                    data-testid="decisions-reject"
                  >
                    {submitting && status.action === 'reject'
                      ? 'Rifiutando…'
                      : 'Rifiuta'}
                  </Button>
                </div>
              </div>
            ) : (
              <EmptyState
                tone="dark"
                title={emptyCopy.decisions.title}
                description={emptyCopy.decisions.description}
                data-testid="decisions-proposal-empty"
              />
            )}
          </section>
        </div>
      </SurfaceBand>

      <SurfaceBand tone="light">
        <div className="pis-app-shell__content">
          <section
            aria-labelledby="decisions-status-heading"
            data-testid="decisions-status"
          >
            <h2
              id="decisions-status-heading"
              className="pis-decisions__section-title pis-decisions__section-title--light"
            >
              Last action
            </h2>
            {status.kind === 'idle' ? (
              <EmptyState
                tone="light"
                title={emptyCopy.decisions.statusIdleTitle}
                description={emptyCopy.decisions.statusIdleDescription}
                data-testid="decisions-status-idle"
              />
            ) : null}
            {status.kind === 'error' ? (
              <p
                className="pis-decisions__status pis-decisions__status--error"
                role="alert"
                data-testid="decisions-status-error"
              >
                {status.message}
              </p>
            ) : null}
            {status.kind === 'ok' ? (
              <div
                className="pis-decisions__result"
                data-testid="decisions-status-ok"
                role="status"
              >
                <p className="pis-decisions__result-summary">
                  {status.action === 'confirm'
                    ? 'Confermata'
                    : status.action === 'reject'
                      ? 'Rifiutata'
                      : 'Outcome recorded'}{' '}
                  — journal entry #{status.entry.id}
                  {status.entry.status ? ` (${status.entry.status})` : ''}.
                  Holdings unchanged.
                </p>
                <p
                  className="pis-decisions__result-decision"
                  data-testid="decisions-result-decision"
                >
                  {status.entry.decision}
                </p>
                {status.action === 'outcome' && status.entry.outcome_json ? (
                  <pre
                    className="pis-decisions__outcome-json"
                    data-testid="decisions-outcome-result"
                  >
                    {JSON.stringify(status.entry.outcome_json, null, 2)}
                  </pre>
                ) : null}
              </div>
            ) : null}

            {showOutcomeForm ? (
              <section
                className="pis-decisions__outcome"
                aria-labelledby="decisions-outcome-heading"
                data-testid="decisions-outcome-form"
              >
                <h3
                  id="decisions-outcome-heading"
                  className="pis-decisions__outcome-title"
                >
                  Record outcome
                </h3>
                <p className="pis-decisions__outcome-lede">
                  Journal memory only — conferma recorded; outcome does not
                  change holdings.
                </p>
                <form
                  className="pis-decisions__outcome-form"
                  onSubmit={(event) => {
                    void submitOutcome(event)
                  }}
                >
                  <TextInput
                    id="decisions-outcome-note"
                    name="outcome_note"
                    label="Outcome note"
                    value={outcomeNote}
                    onChange={(event) => setOutcomeNote(event.target.value)}
                    disabled={submitting}
                    data-testid="decisions-outcome-note"
                    placeholder="What happened after conferma?"
                  />
                  <div className="pis-decisions__outcome-actions">
                    <Button
                      type="submit"
                      variant="primary"
                      disabled={submitting}
                      data-testid="decisions-outcome-submit"
                    >
                      {submitting && status.action === 'outcome'
                        ? 'Recording…'
                        : 'Save outcome'}
                    </Button>
                  </div>
                </form>
              </section>
            ) : null}
          </section>
        </div>
      </SurfaceBand>
    </>
  )
}
