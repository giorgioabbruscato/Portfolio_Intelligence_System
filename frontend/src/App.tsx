import { Route, Routes } from 'react-router-dom'
import { AppLayout } from './AppLayout'
import {
  DecisionsPage,
  HoldingsPage,
  JournalPage,
  MetricsPage,
  OverviewPage,
} from './views'

/**
 * SPA routes (§17.3): `/` Overview, `/holdings`, `/metrics`, `/journal`, `/decisions`.
 */
function App() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route index element={<OverviewPage />} />
        <Route path="holdings" element={<HoldingsPage />} />
        <Route path="metrics" element={<MetricsPage />} />
        <Route path="journal" element={<JournalPage />} />
        <Route path="decisions" element={<DecisionsPage />} />
      </Route>
    </Routes>
  )
}

export default App
