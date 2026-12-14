import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'
import { BrowserRouter } from 'react-router-dom'
import { Capacitor } from '@capacitor/core'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <BrowserRouter> 
      <App />
    </BrowserRouter>
  </StrictMode>,
)

if ('serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    if (Capacitor.isNativePlatform()) {
      navigator.serviceWorker.getRegistrations()
        .then(registrations => Promise.all(registrations.map(registration => registration.unregister())))
        .catch(err => console.error('Grumpi Protocol: Error al desactivar SW nativo', err));
    } else {
      navigator.serviceWorker.register('/sw.js')
        .then(reg => console.log('Grumpi Protocol: Service Worker Activo', reg))
        .catch(err => console.log('Grumpi Protocol: Error SW', err));
    }
  });
}
