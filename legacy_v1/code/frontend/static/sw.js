/* ==========================================================================
   OMNIDASH — SERVICE WORKER (OFFLINE APP SHELL)
   Cache-first for static shell assets, network-first for live telemetry.
   Zero caching of API state as truth. Resilient offline kiosk shell.
   ========================================================================== */

const ASSET_VERSION = (typeof self !== 'undefined' && self.location)
  ? (new URL(self.location).searchParams.get('v') || '4.0')
  : '4.0';

const CACHE_NAME = `omnidash-shell-v${ASSET_VERSION}`;

const SHELL_URLS = [
  '/',
  '/profile',
  '/arena',
  '/drive',
  '/reference',
  '/manifest.json',
  '/static/logo.svg',
  '/static/icon-192.png',
  '/static/icon-512.png',
  '/static/icon-maskable.png',
  '/static/apple-touch-icon.png',
  `/static/css/style.css?v=${ASSET_VERSION}`,
  `/static/css/modules/tokens.css?v=${ASSET_VERSION}`,
  `/static/css/modules/components.css?v=${ASSET_VERSION}`,
  `/static/css/modules/dashboard.css?v=${ASSET_VERSION}`,
  `/static/css/modules/profile.css?v=${ASSET_VERSION}`,
  `/static/css/modules/arena.css?v=${ASSET_VERSION}`,
  `/static/css/modules/vault.css?v=${ASSET_VERSION}`,
  `/static/css/modules/responsive.css?v=${ASSET_VERSION}`,
  `/static/css/modules/reference.css?v=${ASSET_VERSION}`,
  `/static/fonts/fonts.css?v=${ASSET_VERSION}`,
  '/static/fonts/jetbrains-mono-400.woff2',
  '/static/fonts/jetbrains-mono-500.woff2',
  '/static/fonts/jetbrains-mono-600.woff2',
  '/static/fonts/jetbrains-mono-700.woff2',
  '/static/fonts/share-tech-mono-400.woff2',
  '/static/fonts/vt323-400.woff2',
  `/static/js/utils/api.js?v=${ASSET_VERSION}`,
  `/static/js/utils/storage.js?v=${ASSET_VERSION}`,
  `/static/js/utils/dom.js?v=${ASSET_VERSION}`,
  `/static/js/utils/time.js?v=${ASSET_VERSION}`,
  `/static/js/utils/bus.js?v=${ASSET_VERSION}`,
  `/static/js/utils/keys.js?v=${ASSET_VERSION}`,
  `/static/js/utils/audio.js?v=${ASSET_VERSION}`,
  `/static/js/modules/palette.js?v=${ASSET_VERSION}`,
  `/static/js/timer-global.js?v=${ASSET_VERSION}`,
  `/static/js/timer-worker.js?v=${ASSET_VERSION}`,
  `/static/js/app.js?v=${ASSET_VERSION}`,
  `/static/js/vault.js?v=${ASSET_VERSION}`,
  `/static/js/modules/heatmap.js?v=${ASSET_VERSION}`,
  `/static/js/modules/audio-ui.js?v=${ASSET_VERSION}`,
  `/static/js/modules/nav.js?v=${ASSET_VERSION}`,
  `/static/js/modules/timer.js?v=${ASSET_VERSION}`,
  `/static/js/modules/math.js?v=${ASSET_VERSION}`,
  `/static/js/modules/typing.js?v=${ASSET_VERSION}`,
  `/static/js/modules/zen.js?v=${ASSET_VERSION}`,
  `/static/js/modules/puzzles.js?v=${ASSET_VERSION}`,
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

  // JavaScript application scripts: Network-first with cache fallback
  // Guarantees live updates take effect immediately on reload, while offline kiosk remains 100% resilient
  if (url.pathname.endsWith('.js')) {
    event.respondWith(
      fetch(event.request)
        .then((networkResponse) => {
          if (networkResponse && networkResponse.status === 200) {
            const responseToCache = networkResponse.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(event.request, responseToCache));
          }
          return networkResponse;
        })
        .catch(async () => {
          const cached = await caches.match(event.request);
          if (cached) return cached;
          return caches.match(event.request, { ignoreSearch: true });
        })
    );
    return;
  }

  // Other static assets (CSS, fonts, images): Cache-first with stale-while-revalidate
  event.respondWith(
    caches.match(event.request).then((cachedResponse) => {
      if (cachedResponse) {
        fetch(event.request).then((networkResponse) => {
          if (networkResponse && networkResponse.status === 200) {
            const responseToCache = networkResponse.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(event.request, responseToCache));
          }
        }).catch(() => null);
        return cachedResponse;
      }

      return caches.match(event.request, { ignoreSearch: true }).then((looseMatch) => {
        if (looseMatch) return looseMatch;

        return fetch(event.request).then((networkResponse) => {
          if (networkResponse && networkResponse.status === 200) {
            const responseToCache = networkResponse.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(event.request, responseToCache));
          }
          return networkResponse;
        }).catch(() => null);
      });
    })
  );
});
