import type { ReactNode } from 'react'
import { NavBar, type NavBarItem } from '../components'
import './AppShell.css'

export type AppShellProps = {
  brand?: string
  navItems?: NavBarItem[]
  navActions?: ReactNode
  children: ReactNode
  className?: string
}

/**
 * Product SPA chrome — DESIGN.md `app-shell`:
 * dark `nav-bar` + canvas bands; no marketing hero overload.
 * Brand wordmark defaults to PIS (§17.3).
 */
export function AppShell({
  brand = 'PIS',
  navItems = [],
  navActions,
  children,
  className = '',
}: AppShellProps) {
  return (
    <div
      className={['pis-app-shell', className].filter(Boolean).join(' ')}
      data-testid="app-shell"
    >
      <NavBar brand={brand} items={navItems} actions={navActions} />
      <div className="pis-app-shell__bands">{children}</div>
    </div>
  )
}
