import { useState, type FormEvent } from 'react'
import {
  clearLocalApiKey,
  getLocalApiKey,
  setLocalApiKey,
} from '../api/auth'
import { Button } from './Button'
import { TextInput } from './TextInput'
import './ApiKeySettings.css'

export type ApiKeySettingsProps = {
  className?: string
  /** Called after local key is saved or cleared (e.g. refresh auth status). */
  onChange?: (configured: boolean) => void
}

/**
 * Local UI setting for `X-API-Key` (localStorage). Complements `VITE_PIS_API_KEY`.
 * Never hardcodes secrets.
 */
export function ApiKeySettings({ className = '', onChange }: ApiKeySettingsProps) {
  const [draft, setDraft] = useState(() => getLocalApiKey())
  const [savedHint, setSavedHint] = useState(() =>
    getLocalApiKey() ? 'Local API key saved in this browser.' : '',
  )

  function handleSave(event: FormEvent) {
    event.preventDefault()
    setLocalApiKey(draft)
    const configured = Boolean(getLocalApiKey())
    setSavedHint(
      configured
        ? 'Local API key saved in this browser.'
        : 'Local API key cleared. Env key still applies if set.',
    )
    onChange?.(configured)
  }

  function handleClear() {
    clearLocalApiKey()
    setDraft('')
    setSavedHint('Local API key cleared. Env key still applies if set.')
    onChange?.(false)
  }

  return (
    <form
      className={['pis-api-key-settings', className].filter(Boolean).join(' ')}
      onSubmit={handleSave}
      data-testid="api-key-settings"
      aria-labelledby="pis-api-key-settings-title"
    >
      <h3 id="pis-api-key-settings-title" className="pis-api-key-settings__title">
        API key (local)
      </h3>
      <p className="pis-api-key-settings__help">
        Sent as <code>X-API-Key</code> when the API has auth enabled. Prefer{' '}
        <code>VITE_PIS_API_KEY</code> in <code>frontend/.env</code>, or save a
        key here for this browser only. Never commit real keys.
      </p>
      <TextInput
        label="API key"
        id="pis-local-api-key"
        name="apiKey"
        type="password"
        autoComplete="off"
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
        placeholder="Optional local key"
      />
      <div className="pis-api-key-settings__actions">
        <Button type="submit" variant="primary">
          Save key
        </Button>
        <Button type="button" variant="outline" onClick={handleClear}>
          Clear
        </Button>
      </div>
      {savedHint ? (
        <p className="pis-api-key-settings__status" role="status">
          {savedHint}
        </p>
      ) : null}
    </form>
  )
}
