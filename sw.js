/* 해볼락 재무(finance.haebollag.com) 서비스워커 — 네트워크 우선(network-first), 오프라인일 때만 캐시 사용.
 * 같은 출처(same-origin) GET만 다루고, /api 요청과 GET이 아닌 요청은 절대 가로채거나 캐시하지 않는다. */
const CACHE = 'haebollag-finance-v2';
const SHELL = ['/', '/index.html', '/manifest.json?v=1', '/icon-192.png?v=1', '/icon-512.png?v=1',
  '/icon-maskable-512.png?v=1', '/apple-touch-icon.png?v=1', '/favicon-32.png?v=1', '/favicon-16.png?v=1', '/favicon.ico?v=1'];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE).then((c) => c.addAll(SHELL)).catch(() => {}).then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  let url;
  try { url = new URL(req.url); } catch (e) { return; }
  if (req.method !== 'GET') return;
  if (url.origin !== self.location.origin) return;
  if (url.pathname === '/api' || url.pathname.indexOf('/api/') === 0) return;

  event.respondWith(
    fetch(req)
      .then((res) => {
        if (res && res.ok) {
          const copy = res.clone();
          caches.open(CACHE).then((c) => c.put(req, copy)).catch(() => {});
        }
        return res;
      })
      .catch(() => caches.match(req).then((hit) => hit || (req.mode === 'navigate' ? caches.match('/index.html') : undefined)))
  );
});
