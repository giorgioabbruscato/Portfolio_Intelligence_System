/**
 * Shared empty / idle copy for §17.4 views — consistent HITL language.
 * Never describe trade execution; proposals / catalogue writes only.
 */

export const emptyCopy = {
  holdings: {
    title: 'No holdings in this portfolio yet.',
    description:
      'Use the upsert form or CSV import to add a position. Catalogue write only — no trade execution.',
    loading: 'Holdings load with portfolio scope.',
  },
  importCsv: {
    idleTitle: 'No CSV preview yet.',
    idleDescription:
      'Upload a holdings CSV and run Preview (dry-run). Apply only after you confirm — no trade execution.',
    previewEmptyTitle: 'Dry-run found no planned upserts.',
    previewEmptyDescription:
      'Fix parse errors or choose another file. Dry-run never mutates holdings.',
  },
  metrics: {
    title: 'No metrics snapshot yet for this portfolio.',
    description:
      'Analytics writes snapshots in Python. This view displays them only — no recalculation.',
    loading: 'Metrics load with portfolio scope.',
    exposuresTitle: 'No exposures until a metrics snapshot exists.',
    exposuresLoading: 'Exposures load with portfolio metrics.',
    exposuresNoGroups: 'Snapshot has no exposure groups.',
    exposuresEmptyGroup: 'Empty group.',
    chartsLoading: 'Loading metrics history…',
    chartsEmpty: 'No metrics history series for this portfolio yet.',
    chartsEmptyDescription:
      'Charts plot equity and drawdown series from Analytics — display only.',
    depthEmpty: 'No rolling, correlation, beta, or HHI fields in this snapshot.',
    depthEmptyDescription:
      'Depth panels appear when Analytics exposes those fields — display only.',
    rollingEmpty: 'No rolling series in extended_json.',
    correlationEmpty: 'No correlation_matrix in extended_json.',
  },
  advise: {
    title: 'No proposal yet.',
    description:
      'Advise returns text for human review — never an executed trade.',
  },
  journal: {
    idleTitle: 'No search yet.',
    idleDescription: 'Submit a query to list similar journal entries.',
    emptyTitle: 'No similar journal entries for this query.',
    emptyDescription:
      'Try different wording. Journal is memory only — no trade execution.',
  },
  decisions: {
    title: 'Nessuna proposta.',
    description:
      'Use Advise for a proposta, then conferma or rifiuta — never an order CTA.',
    statusIdleTitle: 'No HITL action yet.',
    statusIdleDescription:
      'Conferma or rifiuta records a journal entry — holdings stay unchanged.',
    timelineLoading: 'Loading decision timeline…',
    timelineEmptyTitle: 'No decisions in this filter.',
    timelineEmptyDescription:
      'Adjust status or date filters, or conferma / rifiuta a proposta — holdings stay unchanged.',
  },
  alerts: {
    loading: 'Loading alert rules and events…',
    rulesEmptyTitle: 'No alert rules for this portfolio.',
    rulesEmptyDescription:
      'Rules are notify thresholds only — no auto-rebalance or trade.',
    eventsEmptyTitle: 'No alert events yet.',
    eventsEmptyDescription:
      'Breach events appear when Analytics evaluates rules — notify only, never trade.',
  },
} as const
