import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import App from './App'
import { useWorld } from './state/world'
import './styles.css'

// Dev-only hook so the smoke test (and you, in the console) can drive the world.
if (import.meta.env.DEV) Object.assign(window, { __world: useWorld })

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
