import { useId, useState, type ReactNode } from 'react'
import { NavLink } from 'react-router-dom'
import './NavBar.css'

export type NavBarItem = {
  id: string
  label: string
  /** SPA path for React Router (client navigation, no full reload). */
  to?: string
  href?: string
  /** Explicit active override when not using router `to`. */
  active?: boolean
}

export type NavBarProps = {
  brand?: string
  items?: NavBarItem[]
  actions?: ReactNode
  className?: string
}

/**
 * Top navigation — DESIGN.md `nav-bar` (dark canvas, 64px, button-md labels).
 * Prefer `to` + NavLink for in-app routes so navigation stays client-side.
 * Mobile: centre links collapse into a hamburger (DESIGN.md nav-bar mobile).
 */
export function NavBar({
  brand = 'PIS',
  items = [],
  actions,
  className = '',
}: NavBarProps) {
  const [menuOpen, setMenuOpen] = useState(false)
  const menuId = useId()

  function renderLink(item: NavBarItem, onNavigate?: () => void) {
    if (item.to != null) {
      return (
        <NavLink
          key={item.id}
          to={item.to}
          end={item.to === '/'}
          className={({ isActive }) =>
            [
              'pis-nav-bar__link',
              isActive || item.active ? 'pis-nav-bar__link--active' : '',
            ]
              .filter(Boolean)
              .join(' ')
          }
          onClick={onNavigate}
        >
          {item.label}
        </NavLink>
      )
    }
    return (
      <a
        key={item.id}
        href={item.href ?? `#${item.id}`}
        className={[
          'pis-nav-bar__link',
          item.active ? 'pis-nav-bar__link--active' : '',
        ]
          .filter(Boolean)
          .join(' ')}
        aria-current={item.active ? 'page' : undefined}
        onClick={onNavigate}
      >
        {item.label}
      </a>
    )
  }

  return (
    <header
      className={[
        'pis-nav-bar',
        menuOpen ? 'pis-nav-bar--menu-open' : '',
        className,
      ]
        .filter(Boolean)
        .join(' ')}
    >
      <div className="pis-nav-bar__brand">{brand}</div>
      {items.length > 0 ? (
        <>
          <button
            type="button"
            className="pis-nav-bar__menu-toggle"
            aria-expanded={menuOpen}
            aria-controls={menuId}
            aria-label={menuOpen ? 'Close menu' : 'Open menu'}
            data-testid="nav-menu-toggle"
            onClick={() => {
              setMenuOpen((open) => !open)
            }}
          >
            <span className="pis-nav-bar__menu-icon" aria-hidden="true" />
          </button>
          <nav
            id={menuId}
            className="pis-nav-bar__links"
            aria-label="Primary"
            data-testid="nav-primary"
          >
            {items.map((item) =>
              renderLink(item, () => {
                setMenuOpen(false)
              }),
            )}
          </nav>
        </>
      ) : null}
      {actions ? <div className="pis-nav-bar__actions">{actions}</div> : null}
    </header>
  )
}
