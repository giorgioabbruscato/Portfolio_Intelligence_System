import type { ButtonHTMLAttributes, ReactNode } from 'react'
import './Button.css'

export type ButtonVariant = 'primary' | 'dark' | 'soft' | 'outline'

export type ButtonProps = {
  variant?: ButtonVariant
  /** When variant is `outline`, use dark-canvas outline tokens. */
  onDark?: boolean
  children: ReactNode
} & ButtonHTMLAttributes<HTMLButtonElement>

/**
 * Pill button — DESIGN.md `button-primary` / `button-dark` / `button-soft` /
 * `button-outline-light` | `button-outline-dark`.
 */
export function Button({
  variant = 'primary',
  onDark = false,
  children,
  className = '',
  type = 'button',
  ...rest
}: ButtonProps) {
  const outlineMod =
    variant === 'outline' ? (onDark ? 'pis-btn--outline-dark' : 'pis-btn--outline-light') : ''
  const classes = [
    'pis-btn',
    variant === 'outline' ? outlineMod : `pis-btn--${variant}`,
    className,
  ]
    .filter(Boolean)
    .join(' ')

  return (
    <button type={type} className={classes} {...rest}>
      {children}
    </button>
  )
}
