import type { InputHTMLAttributes } from 'react'
import './TextInput.css'

export type TextInputProps = {
  label?: string
  id?: string
} & InputHTMLAttributes<HTMLInputElement>

/**
 * Default text field — DESIGN.md `text-input` (56px, rounded-md, hairline).
 */
export function TextInput({
  label,
  id,
  className = '',
  type = 'text',
  ...rest
}: TextInputProps) {
  const inputId = id ?? rest.name

  return (
    <label className={['pis-text-input-field', className].filter(Boolean).join(' ')}>
      {label ? <span className="pis-text-input-label">{label}</span> : null}
      <input id={inputId} className="pis-text-input" type={type} {...rest} />
    </label>
  )
}
