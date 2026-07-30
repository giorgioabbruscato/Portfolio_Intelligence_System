import { readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import { Button, SurfaceBand } from '../components'
import { AppShell } from './AppShell'

const layoutDir = dirname(fileURLToPath(import.meta.url))

describe('AppShell (product fintech chrome)', () => {
  it('renders dark nav-bar and canvas bands without marketing hero classes', () => {
    const { container } = render(
      <MemoryRouter>
        <AppShell
          brand="PIS"
          navItems={[
            { id: 'overview', label: 'Overview', to: '/', active: true },
            { id: 'holdings', label: 'Holdings', to: '/holdings' },
          ]}
          navActions={<Button variant="primary">Advise</Button>}
        >
          <SurfaceBand tone="dark" as="main">
            <h1 className="pis-app-shell__page-title">Overview</h1>
            <p className="pis-surface-band__body">
              Proposals only — numbers from Analytics.
            </p>
          </SurfaceBand>
          <SurfaceBand tone="light">
            <h2 className="pis-app-shell__page-title">Holdings</h2>
          </SurfaceBand>
        </AppShell>
      </MemoryRouter>,
    )

    const shell = screen.getByTestId('app-shell')
    expect(shell).toHaveClass('pis-app-shell')
    expect(container.querySelector('.pis-nav-bar')).toBeInTheDocument()
    expect(container.querySelector('.pis-surface-band--dark')).toBeInTheDocument()
    expect(container.querySelector('.pis-surface-band--light')).toBeInTheDocument()
    expect(container.querySelector('.pis-hero-band')).toBeNull()
    expect(container.querySelector('[class*="hero-band"]')).toBeNull()
    expect(screen.getByRole('heading', { name: 'Overview' })).toHaveClass(
      'pis-app-shell__page-title',
    )
  })

  it('CSS shell uses nav-bar and canvas tokens', () => {
    const shellCss = readFileSync(join(layoutDir, 'AppShell.css'), 'utf8')
    const navCss = readFileSync(
      join(layoutDir, '../components/NavBar.css'),
      'utf8',
    )
    const bandCss = readFileSync(
      join(layoutDir, '../components/SurfaceBand.css'),
      'utf8',
    )

    expect(navCss).toContain('--component-nav-bar-bg')
    expect(navCss).toContain('--component-nav-bar-height')
    expect(bandCss).toContain('--color-canvas-dark')
    expect(bandCss).toContain('--color-canvas-light')
    expect(shellCss).toContain('--component-app-shell-bg')
    expect(shellCss).toContain('--color-canvas-dark')
    expect(shellCss).not.toMatch(/--type-display-xxl|--type-display-xl|--component-hero-band/)
  })
})
