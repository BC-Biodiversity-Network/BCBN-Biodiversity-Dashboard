// What it does: Starts the website: puts Site (top bar and page) on screen.
// Where you see it: Not visible; the browser runs it first.
// Used by: frontend/index.html

import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'

import Site from './Site.jsx'
import './index.css'

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <Site />
  </StrictMode>,
)
