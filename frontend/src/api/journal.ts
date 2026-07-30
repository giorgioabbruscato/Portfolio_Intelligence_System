import type { ApiClient } from './client'
import { apiClient } from './client'
import type {
  JournalEntryCreate,
  JournalEntryOut,
  JournalOutcomeUpdate,
  JournalSearchResponse,
} from './types'

export function createJournalEntry(
  body: JournalEntryCreate,
  client: ApiClient = apiClient,
): Promise<JournalEntryOut> {
  return client.post<JournalEntryOut>('/journal/entries', body)
}

export function patchJournalOutcome(
  entryId: number,
  body: JournalOutcomeUpdate,
  client: ApiClient = apiClient,
): Promise<JournalEntryOut> {
  return client.patch<JournalEntryOut>(`/journal/entries/${entryId}/outcome`, body)
}

export function searchJournal(
  q: string,
  topK = 5,
  client: ApiClient = apiClient,
): Promise<JournalSearchResponse> {
  return client.get<JournalSearchResponse>('/journal/search', { q, top_k: topK })
}
