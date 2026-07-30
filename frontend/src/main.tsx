import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import './index.css'
import App from './App.tsx'

/** Vite `base` is `/app/` in prod builds; strip trailing slash for RR basename. */
const routerBasename = import.meta.env.BASE_URL.replace(/\/$/, '') || '/'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <BrowserRouter basename={routerBasename === '/' ? undefined : routerBasename}>
      <App />
    </BrowserRouter>
  </StrictMode>,
)
