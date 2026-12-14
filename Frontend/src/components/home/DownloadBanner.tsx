import { Capacitor } from '@capacitor/core';
import { useState } from 'react';

export default function DownloadBanner() {
  const [closed, setClosed] = useState(false);
  if (closed || Capacitor.isNativePlatform()) return null;
  const configured = import.meta.env.VITE_APP_DOWNLOAD_URL?.trim();
  let url: string | null = null;
  if (configured) {
    try {
      const parsed = new URL(configured);
      if (parsed.protocol === 'https:' || parsed.protocol === 'http:') url = parsed.href;
    } catch {
      console.error('VITE_APP_DOWNLOAD_URL no es una URL válida.');
    }
  }
  return <aside aria-label="Descarga Grumpis Game" className="bg-orange-950 px-4 py-3 text-white">
    <div className="mx-auto flex max-w-5xl flex-wrap items-center gap-3">
      <div className="min-w-0 flex-1">
        <p className="font-black text-orange-300">¡Lleva Grumpis Game contigo!</p>
        <p className="text-sm text-orange-100">Instala la app para registrar tus pasos. Los sobres mantienen su espera de 24 horas.</p>
      </div>
      {url ? <a href={url} target="_blank" rel="noopener noreferrer" className="rounded-xl bg-orange-600 px-4 py-3 text-sm font-bold">Descargar app</a>
        : <span className="text-sm text-orange-200">Enlace de descarga no disponible.</span>}
      <button onClick={() => setClosed(true)} aria-label="Cerrar aviso de descarga" className="min-h-11 min-w-11 rounded-xl border border-orange-700 text-xl">×</button>
    </div>
  </aside>;
}
