import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import App from './App'

const srcDir = dirname(fileURLToPath(import.meta.url))

function jsonResponse(data: unknown, status = 200): Response {
  return new Response(JSON.stringify(data), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

function mockPortfolioApi() {
  return vi.fn().mockImplementation((input: RequestInfo | URL) => {
    const url = String(input)
    if (url.includes('/portfolios') && !url.match(/\/portfolios\/[^/?]+/)) {
      return Promise.resolve(
        jsonResponse([
          {
            id: 'default',
            name: 'Default',
            base_currency: 'EUR',
            cash_balance: 0,
            benchmark_ticker: null,
            created_at: '2026-01-01T00:00:00Z',
          },
          {
            id: 'alpha',
            name: 'Alpha',
            base_currency: 'USD',
            cash_balance: 100,
            benchmark_ticker: 'SPY',
            created_at: '2026-01-02T00:00:00Z',
          },
        ]),
      )
    }
    if (url.includes('/holdings')) {
      const portfolioId = new URL(url).searchParams.get('portfolio_id') ?? 'default'
      return Promise.resolve(
        jsonResponse([
          {
            id: portfolioId === 'alpha' ? 2 : 1,
            portfolio_id: portfolioId,
            asset_id: 1,
            quantity: portfolioId === 'alpha' ? 5 : 1,
            avg_cost: 10,
            updated_at: '2026-01-01T00:00:00Z',
          },
        ]),
      )
    }
    if (url.includes('/history')) {
      const match = url.match(/\/analytics\/metrics\/([^/?]+)/)
      const portfolioId = decodeURIComponent(match?.[1] ?? 'default')
      return Promise.resolve(
        jsonResponse({
          portfolio_id: portfolioId,
          snapshots: [],
          series: { drawdown: [], sharpe: [] },
        }),
      )
    }
    if (url.includes('/analytics/metrics/')) {
      const match = url.match(/\/analytics\/metrics\/([^/?]+)/)
      const portfolioId = decodeURIComponent(match?.[1] ?? 'default')
      return Promise.resolve(
        jsonResponse({
          time: '2026-01-01T00:00:00Z',
          portfolio_id: portfolioId,
          sharpe: portfolioId === 'alpha' ? 1.5 : 0.8,
          drawdown: -0.1,
          exposures_json: {},
        }),
      )
    }
    if (
      url.includes('/decisions') &&
      !url.includes('/decisions/confirm') &&
      !url.includes('/decisions/reject')
    ) {
      return Promise.resolve(jsonResponse({ results: [] }))
    }
    if (url.includes('/alerts/rules') || url.includes('/alerts/events')) {
      return Promise.resolve(jsonResponse([]))
    }
    return Promise.resolve(jsonResponse({ detail: 'not mocked' }, 500))
  })
}

function renderApp(initialPath = '/'): ReturnType<typeof render> {
  return render(
    <MemoryRouter initialEntries={[initialPath]}>
      <App />
    </MemoryRouter>,
  )
}

describe('App product shell', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', mockPortfolioApi())
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('renders Overview with PIS brand in nav-bar', async () => {
    renderApp('/')
    expect(screen.getByTestId('app-shell')).toBeInTheDocument()
    expect(
      screen.getByRole('heading', { name: /^overview$/i }),
    ).toBeInTheDocument()
    expect(
      screen.getByText(/^PIS$/, { selector: '.pis-nav-bar__brand' }),
    ).toBeInTheDocument()
    await waitFor(() => {
      expect(screen.getByTestId('portfolio-switcher')).toBeInTheDocument()
    })
    await waitFor(() => {
      expect(screen.getByTestId('overview-metric-sharpe')).toHaveTextContent(
        '0.8000',
      )
    })
    expect(screen.getByTestId('overview-holdings')).toBeInTheDocument()
    expect(screen.getByTestId('advise-cta')).toBeInTheDocument()
  })

  it('does not expose trade execution CTAs', () => {
    renderApp('/')
    expect(screen.queryByText(/execute trade/i)).not.toBeInTheDocument()
    expect(screen.queryByText(/place order/i)).not.toBeInTheDocument()
  })

  it('does not use marketing hero overload', () => {
    const { container } = renderApp('/')
    expect(container.querySelector('[class*="hero-band"]')).toBeNull()
    const title = screen.getByRole('heading', { name: /^overview$/i })
    expect(title).toHaveClass('pis-app-shell__page-title')
    expect(title.className).not.toMatch(/display-xxl|display-xl/)
  })
})

describe('React Router (§17.3)', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', mockPortfolioApi())
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  const routes: { path: string; heading: RegExp; link: string }[] = [
    { path: '/', heading: /^overview$/i, link: 'Overview' },
    { path: '/holdings', heading: /^holdings$/i, link: 'Holdings' },
    { path: '/metrics', heading: /^metrics$/i, link: 'Metrics' },
    { path: '/journal', heading: /^journal$/i, link: 'Journal' },
    { path: '/decisions', heading: /^decisions$/i, link: 'Decisions' },
    { path: '/alerts', heading: /^alerts$/i, link: 'Alerts' },
  ]

  it.each(routes)(
    'renders $path with active nav link $link',
    ({ path, heading, link }) => {
      renderApp(path)
      expect(screen.getByRole('heading', { name: heading })).toBeInTheDocument()
      expect(screen.getByRole('link', { name: link })).toHaveAttribute(
        'aria-current',
        'page',
      )
    },
  )

  it('navigates between routes without full reload; updates active nav', () => {
    renderApp('/')
    expect(
      screen.getByRole('heading', { name: /^overview$/i }),
    ).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Overview' })).toHaveAttribute(
      'aria-current',
      'page',
    )

    fireEvent.click(screen.getByRole('link', { name: 'Holdings' }))
    expect(
      screen.getByRole('heading', { name: /^holdings$/i }),
    ).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Holdings' })).toHaveAttribute(
      'aria-current',
      'page',
    )
    expect(screen.getByRole('link', { name: 'Overview' })).not.toHaveAttribute(
      'aria-current',
    )

    fireEvent.click(screen.getByRole('link', { name: 'Metrics' }))
    expect(
      screen.getByRole('heading', { name: /^metrics$/i }),
    ).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Metrics' })).toHaveAttribute(
      'aria-current',
      'page',
    )

    fireEvent.click(screen.getByRole('link', { name: 'Journal' }))
    expect(
      screen.getByRole('heading', { name: /^journal$/i }),
    ).toBeInTheDocument()

    fireEvent.click(screen.getByRole('link', { name: 'Decisions' }))
    expect(
      screen.getByRole('heading', { name: /^decisions$/i }),
    ).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Decisions' })).toHaveAttribute(
      'aria-current',
      'page',
    )

    fireEvent.click(screen.getByRole('link', { name: 'Alerts' }))
    expect(
      screen.getByRole('heading', { name: /^alerts$/i }),
    ).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Alerts' })).toHaveAttribute(
      'aria-current',
      'page',
    )

    expect(screen.getByTestId('app-shell')).toBeInTheDocument()
  })
})

describe('Shared shell + portfolio switcher (§17.3 / §17.7)', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('cambio portfolio aggiorna fetch holdings/metrics', async () => {
    const fetchMock = mockPortfolioApi()
    vi.stubGlobal('fetch', fetchMock)

    renderApp('/')

    await waitFor(() => {
      expect(screen.getByTestId('portfolio-switcher')).toBeInTheDocument()
    })

    await waitFor(() => {
      const urls = fetchMock.mock.calls.map((c) => String(c[0]))
      expect(urls.some((u) => u.includes('/holdings?portfolio_id=default'))).toBe(
        true,
      )
      expect(urls.some((u) => u.includes('/analytics/metrics/default'))).toBe(
        true,
      )
    })

    const switcher = screen.getByTestId('portfolio-switcher')
    fireEvent.change(switcher, { target: { value: 'alpha' } })

    await waitFor(() => {
      const urls = fetchMock.mock.calls.map((c) => String(c[0]))
      expect(urls.some((u) => u.includes('/holdings?portfolio_id=alpha'))).toBe(
        true,
      )
      expect(urls.some((u) => u.includes('/analytics/metrics/alpha'))).toBe(true)
    })

    expect(switcher).toHaveValue('alpha')
    // Scope persists across route change (global shell).
    fireEvent.click(screen.getByRole('link', { name: 'Holdings' }))
    expect(screen.getByTestId('portfolio-switcher')).toHaveValue('alpha')
  })

  it('§17.7: switcher lists GET /portfolios and scopes holdings/metrics by id', async () => {
    const fetchMock = mockPortfolioApi()
    vi.stubGlobal('fetch', fetchMock)

    renderApp('/')

    await waitFor(() => {
      const urls = fetchMock.mock.calls.map((c) => String(c[0]))
      expect(urls.some((u) => /\/portfolios\/?(\?|$)/.test(u) || u.endsWith('/portfolios'))).toBe(
        true,
      )
    })

    const switcher = await screen.findByTestId('portfolio-switcher')
    await waitFor(() => {
      const options = within(switcher).getAllByRole('option')
      expect(options.map((o) => o.textContent)).toEqual(['Default', 'Alpha'])
      expect(options.map((o) => (o as HTMLOptionElement).value)).toEqual([
        'default',
        'alpha',
      ])
    })

    await waitFor(() => {
      expect(screen.getByTestId('overview-portfolio-scope')).toHaveTextContent(
        /Portfolio Default/,
      )
      expect(screen.getByTestId('overview-metric-sharpe')).toHaveTextContent(
        '0.8000',
      )
      expect(screen.getByTestId('overview-holding-1')).toBeInTheDocument()
    })

    fireEvent.change(switcher, { target: { value: 'alpha' } })

    await waitFor(() => {
      expect(switcher).toHaveValue('alpha')
      expect(screen.getByTestId('overview-portfolio-scope')).toHaveTextContent(
        /Portfolio Alpha/,
      )
      expect(screen.getByTestId('overview-metric-sharpe')).toHaveTextContent(
        '1.5000',
      )
      expect(screen.getByTestId('overview-holding-2')).toBeInTheDocument()
      expect(screen.queryByTestId('overview-holding-1')).not.toBeInTheDocument()
    })

    const urls = fetchMock.mock.calls.map((c) => String(c[0]))
    expect(urls.some((u) => u.includes('/holdings?portfolio_id=alpha'))).toBe(
      true,
    )
    expect(urls.some((u) => u.includes('/analytics/metrics/alpha'))).toBe(true)
  })

  it('layout desktop + mobile base: nav-bar tokens + hamburger CSS', () => {
    const navCss = readFileSync(join(srcDir, 'components/NavBar.css'), 'utf8')
    expect(navCss).toContain('--component-nav-bar-bg')
    expect(navCss).toContain('--component-nav-bar-height')
    expect(navCss).toContain('@media (max-width: 1023px)')
    expect(navCss).toContain('pis-nav-bar__menu-toggle')
    expect(navCss).toContain('pis-nav-bar--menu-open')

    vi.stubGlobal('fetch', mockPortfolioApi())
    renderApp('/')
    expect(screen.getByTestId('nav-menu-toggle')).toBeInTheDocument()
    expect(screen.getByTestId('nav-primary')).toBeInTheDocument()
    const brand = screen.getByText(/^PIS$/, { selector: '.pis-nav-bar__brand' })
    expect(brand).toBeInTheDocument()
  })

  it('mobile menu toggle expands primary nav', async () => {
    vi.stubGlobal('fetch', mockPortfolioApi())
    const { container } = renderApp('/')
    const header = container.querySelector('.pis-nav-bar')
    expect(header).not.toBeNull()
    expect(header).not.toHaveClass('pis-nav-bar--menu-open')

    fireEvent.click(screen.getByTestId('nav-menu-toggle'))
    expect(header).toHaveClass('pis-nav-bar--menu-open')
    expect(screen.getByTestId('nav-menu-toggle')).toHaveAttribute(
      'aria-expanded',
      'true',
    )

    const nav = screen.getByTestId('nav-primary')
    expect(within(nav).getByRole('link', { name: 'Metrics' })).toBeInTheDocument()
  })
})
