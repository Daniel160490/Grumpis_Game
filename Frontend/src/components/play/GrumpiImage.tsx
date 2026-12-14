import { useState } from 'react';

export default function GrumpiImage({ src, name }: { src: string | null; name: string }) {
  const [failedSrc, setFailedSrc] = useState<string | null>(null);

  if (!src || src === failedSrc) {
    return <div role="img" aria-label={`Imagen no disponible: ${name}`} className="flex h-full w-full items-center justify-center bg-slate-800 text-5xl">🃏</div>;
  }
  return <img src={src} alt={name} onError={() => setFailedSrc(src)} className="h-full w-full object-contain" />;
}
