/* Service worker : met l'interface en cache pour qu'elle s'ouvre même serveur éteint.
   Réseau d'abord avec délai court, sinon copie en cache. Les appels à l'API ne sont jamais mis en cache.
   Changer VERSION à chaque publication pour que les appareils installés récupèrent la mise à jour. */
const VERSION = 'mind-the-gap-v8';
const ASSETS = [
  './', 'index.html', 'styles.css', 'config.js', 'manifest.webmanifest', 'icons/icon.svg', 'icons/apple-touch-icon.png',
  'js/app.js', 'js/api.js', 'js/i18n.js', 'js/passkey.js', 'js/ui.js',
  'js/screens/login.js', 'js/screens/credentials.js', 'js/screens/welcome.js',
  'js/screens/home.js', 'js/screens/settings.js', 'js/screens/admin.js',
  'js/screens/tell.js',
  'js/screens/review.js',
  'js/voice.js',
  'js/recorder.js',
  'js/answer.js',
  'js/screens/exercise.js',
  'js/feedback.js',
  'js/screens/fluency.js',
  'js/screens/listen.js',
  'js/screens/roleplay.js',
  'js/screens/chat.js',
  'js/screens/lessons.js',
];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(VERSION).then(c => c.addAll(ASSETS.map(u => new Request(u, { cache: 'reload' })))).then(() => self.skipWaiting()));
});

self.addEventListener('activate', e => {
  e.waitUntil(
    caches.keys()
      .then(keys => Promise.all(keys.filter(k => k !== VERSION).map(k => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', e => {
  const req = e.request;
  if (req.method !== 'GET' || new URL(req.url).origin !== location.origin) return;
  e.respondWith((async () => {
    const cache = await caches.open(VERSION);
    const network = fetch(req, { cache: 'no-cache' }).then(res => {
      if (res.ok) cache.put(req, res.clone());
      return res;
    });
    const cached = await cache.match(req, { ignoreSearch: true });
    if (!cached) return network;
    const timeout = new Promise(resolve => setTimeout(() => resolve(cached), 2500));
    return Promise.race([network.catch(() => cached), timeout]);
  })());
});
