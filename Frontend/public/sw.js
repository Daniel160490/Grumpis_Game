const CACHE_NAME = 'grumpi-v2';
const urlsToCache = ['/', '/index.html'];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(urlsToCache))
  );
});

// Este evento se dispara cuando hay una notificación o sincronización de pasos
self.addEventListener('sync', (event) => {
  if (event.tag === 'sync-steps') {
    console.log('[SW] Intentando sincronizar pasos en segundo plano...');
    // Aquí podrías añadir lógica de Background Sync si usas una BD indexada
  }
});

self.addEventListener('fetch', (event) => {
  if (event.request.method !== 'GET' || new URL(event.request.url).origin !== self.location.origin) return;
  event.respondWith(
    caches.open(CACHE_NAME).then((cache) => cache.match(event.request)).then((response) => response || fetch(event.request))
  );
});