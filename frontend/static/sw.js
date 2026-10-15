/* ==========================================================================
   OMNIDASH — SERVICE WORKER (OFFLINE APP SHELL)
   Cache-first for static shell assets, network-first for live telemetry.
   Zero caching of API state as truth. Resilient offline kiosk shell.
   ========================================================================== */

const CACHE_NAME = 'omnidash-shell-v2.7';

const SHELL_URLS = [
  '/',
  '/profile',
  '/arena',
  '/vault',
  '/reference',
  '/roadmap',
  '/concepts',
  '/manifest.json',
  '/static/logo.svg',
  '/static/css/style.css?v=2.7',
  '/static/fonts/fonts.css?v=2.7',
  '/static/fonts/jetbrains-mono-400.woff2',
  '/static/fonts/jetbrains-mono-500.woff2',
  '/static/fonts/jetbrains-mono-600.woff2',
  '/static/fonts/jetbrains-mono-700.woff2',
  '/static/fonts/share-tech-mono-400.woff2',
  '/static/fonts/vt323-400.woff2',
  '/static/js/utils/api.js?v=2.7',
  '/static/js/utils/storage.js?v=2.7',
  '/static/js/utils/dom.js?v=2.7',
  '/static/js/utils/time.js?v=2.7',
  '/static/js/utils/bus.js?v=2.7',
  '/static/js/utils/keys.js?v=2.7',
  '/static/js/utils/audio.js?v=2.7',
  '/static/js/utils/ticker.js?v=2.7',
  '/static/js/modules/command-palette.js?v=2.7',
  '/static/js/modules/global-timer.js?v=2.7',
  '/static/vendor/highlight.css',
  '/static/vendor/highlight.min.js',
  '/static/vendor/marked.min.js',
  '/static/vendor/katex/katex.min.css',
  '/static/vendor/katex/katex.min.js',
  '/static/vendor/katex/auto-render.min.js'
];

self.addEventListener('install', (event) => {
  self.skipWaiting();
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => {
      return cache.addAll(SHELL_URLS).catch((err) => {
        console.warn('[SW] Some shell assets failed to pre-cache:', err);
      });
    })
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) => {
      return Promise.all(
        keys.map((key) => {
          if (key !== CACHE_NAME) {
            console.log('[SW] Deleting old cache:', key);
            return caches.delete(key);
          }
        })
      );
    }).then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const url = new URL(event.request.url);

  // Bypass non-GET requests and SSE stream
  if (event.request.method !== 'GET' || url.pathname === '/api/stream') {
    return;
  }

  // API endpoints: Network-first, NEVER cache as source of truth
  if (url.pathname.startsWith('/api/') || url.pathname.startsWith('/healthz')) {
    event.respondWith(
      fetch(event.request).catch(() => {
        return new Response(
          JSON.stringify({ error: 'offline', message: 'Backend unreachable. Running offline.' }),
          {
            status: 503,
            headers: { 'Content-Type': 'application/json' }
          }
        );
      })
    );
    return;
  }

  // Navigation requests: Network-first with cache fallback
  if (event.request.mode === 'navigate') {
    event.respondWith(
      fetch(event.request).catch(async () => {
        const cached = await caches.match(event.request);
        if (cached) return cached;
        const root = await caches.match('/');
        if (root) return root;
        return new Response('<h1>OmniDash Offline</h1><p>Check network connection.</p>', {
          status: 503,
          headers: { 'Content-Type': 'text/html' }
        });
      })
    );
    return;
  }

  // Static assets: Cache-first with stale-while-revalidate
  event.respondWith(
    caches.match(event.request).then((cachedResponse) => {
      const fetchPromise = fetch(event.request).then((networkResponse) => {
        if (networkResponse && networkResponse.status === 200) {
          const responseToCache = networkResponse.clone();
          caches.open(CACHE_NAME).then((cache) => {
            cache.put(event.request, responseToCache);
          });
        }
        return networkResponse;
      }).catch(() => null);

      return cachedResponse || fetchPromise;
    })
  );
});
