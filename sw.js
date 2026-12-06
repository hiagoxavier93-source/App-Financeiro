/* Service worker do Caixa e Reserva: deixa o app abrir sem internet.
   A página vem da rede primeiro (para receber atualizações) e do cache quando não há conexão.
   Ao mudar a lista de arquivos, troque a versão em CACHE. */
const CACHE = "caixa-reserva-v1";
const CORE = ["./", "./index.html", "./manifest.webmanifest", "./icons/icon-192.png", "./icons/icon-512.png", "./icons/apple-touch-icon.png"];

self.addEventListener("install", e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(CORE)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});
const guardar = (req, res) => { if (res && (res.ok || res.type === "opaque")) { const c = res.clone(); caches.open(CACHE).then(k => k.put(req, c)); } return res; };
self.addEventListener("fetch", e => {
  const r = e.request;
  if (r.method !== "GET") return;
  const u = new URL(r.url);
  if (u.origin === location.origin) {
    if (r.mode === "navigate") {
      e.respondWith(fetch(r).then(res => guardar(r, res)).catch(() => caches.match(r).then(m => m || caches.match("./index.html"))));
    } else {
      e.respondWith(caches.match(r).then(m => m || fetch(r).then(res => guardar(r, res))));
    }
  } else if (/^fonts\.(googleapis|gstatic)\.com$/.test(u.hostname)) {
    e.respondWith(caches.match(r).then(m => m || fetch(r).then(res => guardar(r, res))));
  }
});
