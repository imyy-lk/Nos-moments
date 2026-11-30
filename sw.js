/* Nos moments — service worker
 * Page et données : le réseau d'abord (toujours à jour), la copie locale si
 * le réseau ne répond pas (métro, avion). Polices et carte : la copie locale
 * d'abord. Tout le reste (Supabase, API, images) passe sans être touché.
 */
const V = 'nm-v1';
const SHELL = `${V}-shell`, DATA = `${V}-data`, STATIC = `${V}-static`;
const PRECACHE = ['/', '/manifest.webmanifest', '/icons/icon-192.png', '/icons/icon-512.png', '/icons/apple-touch-icon.png'];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(SHELL).then(c => Promise.all(PRECACHE.map(u => c.add(u).catch(() => {})))).then(() => self.skipWaiting()));
});

self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => ![SHELL, DATA, STATIC].includes(k)).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});

const timeout = (ms) => new Promise((_, rej) => setTimeout(() => rej(new Error('timeout')), ms));

async function networkFirst(req, cacheName, key, ms) {
  const cache = await caches.open(cacheName);
  try {
    const res = await Promise.race([fetch(req), timeout(ms)]);
    if (res && res.ok) cache.put(key, res.clone());
    return res;
  } catch {
    const hit = await cache.match(key, { ignoreSearch: true });
    if (hit) return hit;
    throw new Error('hors ligne');
  }
}

async function cacheFirst(req, cacheName) {
  const cache = await caches.open(cacheName);
  const hit = await cache.match(req);
  if (hit) return hit;
  const res = await fetch(req);
  if (res && (res.ok || res.type === 'opaque')) cache.put(req, res.clone());
  return res;
}

self.addEventListener('fetch', e => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);

  if (url.origin === self.location.origin) {
    if (req.mode === 'navigate' || url.pathname === '/' || url.pathname === '/index.html') {
      e.respondWith(networkFirst(req, SHELL, '/', 3500));
      return;
    }
    if (url.pathname.startsWith('/data/') && url.pathname.endsWith('.json')) {
      e.respondWith(networkFirst(req, DATA, url.pathname, 6000));
      return;
    }
    if (url.pathname.startsWith('/icons/') || url.pathname === '/manifest.webmanifest') {
      e.respondWith(cacheFirst(req, STATIC));
      return;
    }
    return;
  }

  // Données du script de nuit, lues sur le dépôt GitHub
  if (url.hostname === 'raw.githubusercontent.com' && /\/data\/[\w-]+\.json$/.test(url.pathname)) {
    e.respondWith(networkFirst(req, DATA, '/data/' + url.pathname.split('/').pop(), 6000));
    return;
  }

  // Polices Google et carte Leaflet : quelques fichiers qui ne changent pas
  if (url.hostname === 'fonts.googleapis.com' || url.hostname === 'fonts.gstatic.com' || (url.hostname === 'unpkg.com' && url.pathname.startsWith('/leaflet@'))) {
    e.respondWith(cacheFirst(req, STATIC));
  }
});
