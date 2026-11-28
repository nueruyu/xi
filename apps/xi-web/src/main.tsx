import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { App } from '@/composition'
import './index.css'

const root = document.getElementById('root')
if (!root) throw new Error('Missing xi mount point.')
createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
