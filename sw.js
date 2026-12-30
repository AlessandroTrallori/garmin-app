// Tiene sul telefono tutti i file dell'app, così si apre anche senza rete. I dati non passano di qui.
const NOME = "oltrepasso-aee26a055e22", FILE = ["./", "app.js", "app.zip", "avvio.js", "base.css", "cerca.js", "collegamento.js", "comune.js", "copie.js", "font/LICENSE-archivo", "font/archivo.woff2", "icona-180.png", "icona-512.png", "icona.svg", "lingua.js", "lingue/en.js", "manifest.webmanifest", "mappe.js", "motore.js", "ologramma/corpo.bin", "ologramma.js", "pagine/anno.css", "pagine/anno.js", "pagine/attivita.css", "pagine/attivita.js", "pagine/calendario.css", "pagine/calendario.js", "pagine/coach.css", "pagine/coach.js", "pagine/conoscenza.js", "pagine/diario.js", "pagine/efficienza.css", "pagine/efficienza.js", "pagine/esplora.css", "pagine/esplora.js", "pagine/forma.css", "pagine/forma.js", "pagine/mappa.css", "pagine/mappa.js", "pagine/muscoli.css", "pagine/muscoli.js", "pagine/panoramica.css", "pagine/panoramica.js", "pagine/previsioni.css", "pagine/previsioni.js", "pagine/record.css", "pagine/record.js", "pagine/recupero.css", "pagine/recupero.js", "pagine/riepiloghi.css", "pagine/riepiloghi.js", "pagine/salute.css", "pagine/salute.js", "pagine/segmenti.css", "pagine/segmenti.js", "pagine/sfida.css", "pagine/sfida.js", "pagine/verdetto.js", "poster/colori.js", "poster/composizioni.js", "poster/dati.js", "poster/scena.js", "py/pyodide-lock.json", "py/pyodide.asm.mjs", "py/pyodide.asm.wasm", "py/pyodide.mjs", "py/python_stdlib.zip", "telefono.css", "vendor/LICENSE-echarts", "vendor/LICENSE-maplibre", "vendor/echarts.min.js", "vendor/maplibre-gl-shared.mjs", "vendor/maplibre-gl-worker.mjs", "vendor/maplibre-gl.css", "vendor/maplibre-gl.mjs"];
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
