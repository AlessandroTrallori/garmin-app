// Tiene sul telefono tutti i file dell'app, così si apre anche senza rete. I dati non passano di qui.
const NOME = "oltrepasso-__VERSIONE__", FILE = __FILE__;
self.addEventListener("install", (e) => e.waitUntil(caches.open(NOME).then((c) => c.addAll(FILE.map((f) => new Request(f, { cache: "reload" })))).then(() => self.skipWaiting())));
self.addEventListener("activate", (e) => e.waitUntil((async () => {
  for (const k of await caches.keys()) if (k.startsWith("oltrepasso-") && k !== NOME) await caches.delete(k);
  await self.clients.claim();
})()));
self.addEventListener("fetch", (e) => {
  const u = new URL(e.request.url);
  if (e.request.method !== "GET" || u.origin !== location.origin) return;
  e.respondWith(caches.open(NOME).then((c) => c.match(e.request, { ignoreSearch: true })).then((r) => r ?? fetch(e.request)));
});
