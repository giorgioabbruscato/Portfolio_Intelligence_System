import { Route, Routes } from 'react-router-dom'
import { AppLayout } from './AppLayout'
import {
  AlertsPage,
  DecisionsPage,
  HoldingsPage,
  JournalPage,
  MetricsPage,
  OverviewPage,
} from './views'

/**
 * SPA routes (§17.3 / §17.7): `/` Overview, `/holdings`, `/metrics`,
 * `/journal`, `/decisions`, `/alerts`.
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
        <Route path="alerts" element={<AlertsPage />} />
      </Route>
    </Routes>
  )
}

export default App
