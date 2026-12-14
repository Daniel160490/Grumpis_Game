import { useState } from 'react';

const localImages = import.meta.glob<string>('../../assets/grumpis/general/*.png', {
  eager: true,
  query: '?url',
  import: 'default',
});
const normalizedImages = Object.fromEntries(
  Object.entries(localImages).map(([path, url]) => [path.replace(/[\u200e\u200f]/g, ''), url]),
);

export default function GrumpiImage({ src, name }: { src: string | null; name: string }) {
  const [failedSrc, setFailedSrc] = useState<string | null>(null);
  const filename = src?.match(/^\/?assets\/grumpis\/general\/([^/]+\.png)$/i)?.[1];
  const imageKey = `../../assets/grumpis/general/${filename}`;
  const resolvedSrc = filename ? localImages[imageKey] || normalizedImages[imageKey] || src : src;

  if (!resolvedSrc || resolvedSrc === failedSrc) {
    return <div role="img" aria-label={`Imagen no disponible: ${name}`} className="flex h-full w-full items-center justify-center bg-slate-800 text-5xl">🃏</div>;
  }
  return <img src={resolvedSrc} alt={name} onError={() => setFailedSrc(resolvedSrc)} className="h-full w-full object-contain" />;
}
