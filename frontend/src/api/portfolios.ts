import type { ApiClient } from './client'
import { apiClient } from './client'
import type { PortfolioOut } from './types'

export function listPortfolios(
  client: ApiClient = apiClient,
): Promise<PortfolioOut[]> {
  return client.get<PortfolioOut[]>('/portfolios')
}

export function getPortfolio(
  portfolioId: string,
  client: ApiClient = apiClient,
): Promise<PortfolioOut> {
  return client.get<PortfolioOut>(
    `/portfolios/${encodeURIComponent(portfolioId)}`,
  )
}
