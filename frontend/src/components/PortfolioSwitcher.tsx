import './PortfolioSwitcher.css'

export type PortfolioSwitcherOption = {
  id: string
  name: string
}

export type PortfolioSwitcherProps = {
  portfolioId: string
  portfolios: PortfolioSwitcherOption[]
  onChange: (portfolioId: string) => void
  disabled?: boolean
  className?: string
  id?: string
}

/**
 * Global portfolio select for app-shell nav (§17.3 / §17.7).
 * Options are API portfolios (`GET /portfolios`); dark-nav styling via
 * surface-elevated / on-dark tokens (DESIGN.md).
 */
export function PortfolioSwitcher({
  portfolioId,
  portfolios,
  onChange,
  disabled = false,
  className = '',
  id = 'pis-portfolio-switcher',
}: PortfolioSwitcherProps) {
  const options =
    portfolios.length > 0
      ? portfolios
      : [{ id: portfolioId, name: portfolioId }]

  return (
    <label className={['pis-portfolio-switcher', className].filter(Boolean).join(' ')}>
      <span className="pis-portfolio-switcher__label">Portfolio</span>
      <select
        id={id}
        className="pis-portfolio-switcher__select"
        value={portfolioId}
        disabled={disabled}
        aria-label="Portfolio"
        data-testid="portfolio-switcher"
        onChange={(event) => {
          onChange(event.target.value)
        }}
      >
        {options.map((p) => (
          <option key={p.id} value={p.id}>
            {p.name}
          </option>
        ))}
      </select>
    </label>
  )
}
