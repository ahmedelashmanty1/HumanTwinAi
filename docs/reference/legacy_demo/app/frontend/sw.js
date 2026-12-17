// Minimal service worker so phones can install the app. It caches only the app shell; every /api call goes to the server.
const SHELL = 'ht-shell-v1';
self.addEventListener('install', e => e.waitUntil(caches.open(SHELL).then(c => c.addAll(['/m', '/manifest.webmanifest', '/assets/logo-icon.png', '/assets/icon-192.png']))));
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
self.addEventListener('fetch', e => {
  const u = new URL(e.request.url);
  if (e.request.method !== 'GET' || u.pathname.startsWith('/api/')) return;
  e.respondWith(fetch(e.request).catch(() => caches.match(e.request)));
});
