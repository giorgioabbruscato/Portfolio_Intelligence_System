import type { HTMLAttributes, ReactNode } from 'react'
import './SurfaceBand.css'

export type SurfaceBandTone = 'dark' | 'light'

export type SurfaceBandProps = {
  tone: SurfaceBandTone
  children: ReactNode
  as?: 'section' | 'div' | 'main'
} & Omit<HTMLAttributes<HTMLElement>, 'children'>

/**
 * Full-bleed canvas band — DESIGN.md two-mode system
 * (`canvas-dark` storytelling / `canvas-light` catalogue).
 */
export function SurfaceBand({
  tone,
  children,
  as: Tag = 'section',
  className = '',
  ...rest
}: SurfaceBandProps) {
  const classes = ['pis-surface-band', `pis-surface-band--${tone}`, className]
    .filter(Boolean)
    .join(' ')

  return (
    <Tag className={classes} {...rest}>
      {children}
    </Tag>
  )
}
