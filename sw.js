/* Service worker do “dá pra gastar?”: deixa o app abrir sem internet.
   Arquivos do próprio site vêm da rede primeiro (para receber atualizações) e do cache sem conexão ou se a rede demorar.
   O SDK do Firebase (endereço com versão fixa) e as fontes vêm do cache primeiro.
   Tudo o que o app precisa para abrir na nuvem (configuração e SDK) é guardado já na primeira visita.
   Os dados da nuvem não passam por aqui: o próprio Firestore guarda uma cópia local.
   Ao mudar a lista de arquivos, troque a versão em CACHE. Ao mudar a versão do SDK em index.html, troque FB_URL aqui. */
const CACHE = "caixa-reserva-v4", EXTERNOS = "caixa-reserva-externos"; /* externos não são apagados quando CACHE muda */
const CORE = ["./", "./index.html", "./firebase-config.js", "./manifest.webmanifest", "./icons/icon-192.png", "./icons/icon-512.png", "./icons/apple-touch-icon.png"];
const FB_URL = "https://www.gstatic.com/firebasejs/10.14.1/";
const SDK = ["app", "auth", "firestore"].map(n => FB_URL + "firebase-" + n + ".js");
const ESPERA = 3000; /* sinal fraco: depois disso abre pelo cache */
let lentaAte = 0; /* a rede acabou de não responder: os próximos arquivos não esperam tudo de novo */

/* Aproveita o que uma versão anterior já guardou. Se falhar, o app ainda guarda o SDK ao usá-lo. */
const guardarSDK = () => caches.open(EXTERNOS).then(c => Promise.all(SDK.map(async u => {
  if (await c.match(u)) return;
  const velho = await caches.match(u);
  return velho ? c.put(u, velho) : c.add(u);
}))).catch(() => {});
self.addEventListener("install", e => {
  e.waitUntil(Promise.all([caches.open(CACHE).then(c => c.addAll(CORE)), guardarSDK()]).then(() => self.skipWaiting()));
});
self.addEventListener("activate", e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE && k !== EXTERNOS).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});
const guardar = (nome, req, res) => { if (res && (res.ok || res.type === "opaque")) { const c = res.clone(); caches.open(nome).then(k => k.put(req, c)).catch(() => {}); } return res; };
const cacheAntes = r => caches.match(r).then(m => m || fetch(r).then(res => guardar(EXTERNOS, r, res)));
const depois = ms => new Promise(ok => setTimeout(ok, ms));
self.addEventListener("fetch", e => {
  const r = e.request;
  if (r.method !== "GET") return;
  const u = new URL(r.url);
  if (u.origin === location.origin) {
    let chegou = false;
    const rede = fetch(r).then(res => { chegou = true; lentaAte = 0; return guardar(CACHE, r, res); });
    const demorou = () => depois(Date.now() < lentaAte ? 200 : ESPERA).then(() => { if (!chegou) lentaAte = Date.now() + 10000; });
    const doCache = () => caches.match(r, { ignoreSearch: true }).then(m => m || (r.mode === "navigate" ? caches.match("./index.html") : undefined));
    e.waitUntil(rede.catch(() => {})); /* mesmo abrindo pelo cache, a atualização continua chegando */
    e.respondWith(Promise.race([rede, demorou().then(doCache).then(m => m || rede)])
      .catch(() => doCache().then(m => m || Response.error())));
  } else if (u.hostname === "www.gstatic.com" && u.pathname.startsWith("/firebasejs/")) {
    e.respondWith(cacheAntes(r));
  } else if (/^fonts\.(googleapis|gstatic)\.com$/.test(u.hostname)) {
    /* a fonte não pode segurar a abertura do app: sem resposta, usa a do aparelho */
    e.respondWith(Promise.race([cacheAntes(r), depois(ESPERA).then(() => Response.error())]));
  }
});
