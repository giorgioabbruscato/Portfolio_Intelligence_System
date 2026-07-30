import { SurfaceBand } from '../components'

export type PlaceholderPageProps = {
  title: string
  description: string
}

/** Lightweight route placeholder until §17.4 view implementations. */
export function PlaceholderPage({ title, description }: PlaceholderPageProps) {
  return (
    <SurfaceBand tone="dark" as="main" className="app-main-band">
      <div className="pis-app-shell__content">
        <h1 className="pis-app-shell__page-title">{title}</h1>
        <p className="pis-surface-band__body">{description}</p>
      </div>
    </SurfaceBand>
  )
}
