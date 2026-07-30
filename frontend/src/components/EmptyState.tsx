import type { HTMLAttributes, ReactNode } from 'react'
import './EmptyState.css'

export type EmptyStateTone = 'dark' | 'light'

export type EmptyStateProps = {
  /** Canvas band tone — matches SurfaceBand two-mode system. */
  tone?: EmptyStateTone
  /** Short heading (body-md-bold / heading-sm scale). */
  title: string
  /** Supporting copy — Inter body-md, mute / on-dark-mute. */
  description?: ReactNode
  children?: ReactNode
} & Omit<HTMLAttributes<HTMLDivElement>, 'children' | 'title'>

/**
 * Empty / idle notice — DESIGN.md surface treatment without marketing hero.
 * Light: `{colors.surface-soft}` + hairline; dark: `{colors.surface-elevated}`.
 * Rounded `{rounded.lg}`, body Inter — never invents palette or order CTAs.
 */
export function EmptyState({
  tone = 'light',
  title,
  description,
  children,
  className = '',
  ...rest
}: EmptyStateProps) {
  const classes = [
    'pis-empty-state',
    `pis-empty-state--${tone}`,
    className,
  ]
    .filter(Boolean)
    .join(' ')

  return (
    <div className={classes} role="status" {...rest}>
      <p className="pis-empty-state__title">{title}</p>
      {description != null ? (
        <p className="pis-empty-state__description">{description}</p>
      ) : null}
      {children}
    </div>
  )
}
