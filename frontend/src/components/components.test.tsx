import { readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import { Button } from './Button'
import { EmptyState } from './EmptyState'
import { NavBar } from './NavBar'
import { SurfaceBand } from './SurfaceBand'
import { TextInput } from './TextInput'

describe('base components (DESIGN.md)', () => {
  it('renders Button variants primary/dark/soft/outline', () => {
    const { rerender } = render(<Button variant="primary">Primary</Button>)
    expect(screen.getByRole('button', { name: 'Primary' })).toHaveClass(
      'pis-btn--primary',
    )

    rerender(<Button variant="dark">Dark</Button>)
    expect(screen.getByRole('button', { name: 'Dark' })).toHaveClass(
      'pis-btn--dark',
    )

    rerender(<Button variant="soft">Soft</Button>)
    expect(screen.getByRole('button', { name: 'Soft' })).toHaveClass(
      'pis-btn--soft',
    )

    rerender(<Button variant="outline">Outline</Button>)
    expect(screen.getByRole('button', { name: 'Outline' })).toHaveClass(
      'pis-btn--outline-light',
    )

    rerender(
      <Button variant="outline" onDark>
        Outline dark
      </Button>,
    )
    expect(screen.getByRole('button', { name: 'Outline dark' })).toHaveClass(
      'pis-btn--outline-dark',
    )
  })

  it('renders TextInput with label and accessible control', () => {
    render(<TextInput label="Ticker" name="ticker" placeholder="AAPL" />)
    expect(screen.getByLabelText('Ticker')).toBeInTheDocument()
    expect(screen.getByPlaceholderText('AAPL')).toHaveClass('pis-text-input')
  })

  it('renders NavBar brand and links', () => {
    render(
      <MemoryRouter initialEntries={['/']}>
        <NavBar
          brand="PIS"
          items={[
            { id: 'overview', label: 'Overview', to: '/' },
            { id: 'holdings', label: 'Holdings', to: '/holdings' },
          ]}
          actions={<Button variant="primary">Advise</Button>}
        />
      </MemoryRouter>,
    )
    expect(screen.getByText('PIS')).toBeInTheDocument()
    expect(screen.getByRole('navigation', { name: 'Primary' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Overview' })).toHaveAttribute(
      'aria-current',
      'page',
    )
    expect(screen.getByRole('button', { name: 'Advise' })).toBeInTheDocument()
    expect(screen.getByTestId('nav-menu-toggle')).toBeInTheDocument()
  })

  it('NavBar hash href mode still marks active without router to', () => {
    render(
      <NavBar
        brand="PIS"
        items={[
          { id: 'overview', label: 'Overview', active: true },
          { id: 'holdings', label: 'Holdings' },
        ]}
      />,
    )
    expect(screen.getByRole('link', { name: 'Overview' })).toHaveAttribute(
      'aria-current',
      'page',
    )
    expect(screen.getByRole('link', { name: 'Overview' })).toHaveAttribute(
      'href',
      '#overview',
    )
  })

  it('renders surface bands dark and light', () => {
    const { container } = render(
      <>
        <SurfaceBand tone="dark" data-testid="band-dark">
          Dark band
        </SurfaceBand>
        <SurfaceBand tone="light" data-testid="band-light">
          Light band
        </SurfaceBand>
      </>,
    )
    expect(container.querySelector('.pis-surface-band--dark')).toHaveTextContent(
      'Dark band',
    )
    expect(container.querySelector('.pis-surface-band--light')).toHaveTextContent(
      'Light band',
    )
  })

  it('renders EmptyState with DESIGN.md surface tokens (light + dark)', () => {
    render(
      <>
        <EmptyState
          tone="light"
          title="No holdings in this portfolio yet."
          description="Catalogue write only — no trade execution."
          data-testid="empty-light"
        />
        <EmptyState
          tone="dark"
          title="No proposal yet."
          description="Advise returns text for human review."
          data-testid="empty-dark"
        />
      </>,
    )
    const light = screen.getByTestId('empty-light')
    expect(light).toHaveClass('pis-empty-state', 'pis-empty-state--light')
    expect(light).toHaveTextContent('No holdings in this portfolio yet.')
    expect(light).toHaveTextContent(/no trade execution/i)

    const dark = screen.getByTestId('empty-dark')
    expect(dark).toHaveClass('pis-empty-state', 'pis-empty-state--dark')
    expect(dark).toHaveAttribute('role', 'status')
  })
})

describe('typography substitutes (DESIGN.md)', () => {
  it('documents Inter body + Inter Display in place of Aeonik Pro', () => {
    const root = join(dirname(fileURLToPath(import.meta.url)), '..')
    const tokens = readFileSync(join(root, 'styles/tokens.css'), 'utf8')
    expect(tokens).toMatch(/Inter Display/)
    expect(tokens).toMatch(/Aeonik Pro/)
    expect(tokens).toContain('--font-display: "Inter Display", Inter, sans-serif;')
    expect(tokens).toContain('--font-body: Inter, sans-serif;')
  })
})
