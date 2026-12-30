// Mappe condivise: MapLibre con rilievo 3D, strade di OpenFreeMap e ripiego piatto senza WebGL.
import { h, movimentoRidotto, token } from "./comune.js";
import { LINGUA, tr } from "./lingua.js";

const QUOTE = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium";
const STRADE = "https://tiles.openfreemap.org/planet";
const RAD = Math.PI / 180;

// --- Colori: tutti ricavati dai token dell'app ------------------------------

const componenti = (esa) => [1, 3, 5].map((i) => parseInt(esa.slice(i, i + 2), 16));
/** Mescola due colori #rrggbb: quota 0 = a, 1 = b. */
export function mescola(a, b, quota) {
  const [x, y] = [componenti(a), componenti(b)];
  return `#${x.map((v, i) => Math.round(v + (y[i] - v) * quota).toString(16).padStart(2, "0")).join("")}`;
}
export const conAlfa = (esa, alfa) => `rgba(${componenti(esa).join(",")},${alfa})`;

/** Scala a una sola tinta, dal tenue all'acceso: restituisce t (0..1) -> colore. */
export function rampa(base) {
  const passi = [mescola(base, token("fondo"), 0.58), mescola(base, token("fondo"), 0.2), mescola(base, token("testo"), 0.18), mescola(base, token("testo"), 0.82)];
  return (t) => {
    const p = Math.min(0.9999, Math.max(0, t)) * (passi.length - 1), i = Math.floor(p);
    return mescola(passi[i], passi[i + 1], p - i);
  };
}

// --- Geometria --------------------------------------------------------------

export function limitiDi(punti) {
  let [o, s, e, n] = [Infinity, Infinity, -Infinity, -Infinity];
  for (const [x, y] of punti) { o = Math.min(o, x); e = Math.max(e, x); s = Math.min(s, y); n = Math.max(n, y); }
  return [o, s, e, n];
}
export const distanza = (a, b) => Math.hypot((b[0] - a[0]) * Math.cos(((a[1] + b[1]) / 2) * RAD), b[1] - a[1]) * 111_320;
const mercatoreX = (lng) => (lng + 180) / 360;
const mercatoreY = (lat) => (1 - Math.asinh(Math.tan(lat * RAD)) / Math.PI) / 2;
const allarga = ([o, s, e, n], quota) => {
  const dx = Math.max(e - o, 0.012) * quota, dy = Math.max(n - s, 0.009) * quota;
  return [o - dx, s - dy, e + dx, n + dy];
};

// --- Libreria e servizi -----------------------------------------------------

let libreria;
function caricaLibreria() {
  libreria ??= Promise.all([
    import("./vendor/maplibre-gl.mjs"),
    new Promise((ok) => document.head.prepend(h("link", { rel: "stylesheet", href: "vendor/maplibre-gl.css", onload: ok, onerror: ok }))),
  ]).then(([ml]) => { ml.setWorkerUrl(new URL("./vendor/maplibre-gl-worker.mjs", import.meta.url).href); return ml; });
  libreria.catch(() => { libreria = null; });
  return libreria;
}

let webgl;
function haWebGL() {
  if (webgl == null) {
    const gl = document.createElement("canvas").getContext("webgl2");
    webgl = Boolean(gl);
    gl?.getExtension("WEBGL_lose_context")?.loseContext();
  }
  return webgl;
}

// Una sola richiesta di prova per servizio: se manca internet la mappa non ritenta a ogni riquadro.
const prove = {};
function prova(nome, richiesta) {
  const nota = prove[nome];
  if (nota && (nota.esito !== null || Date.now() - nota.quando < 120_000)) return nota.promessa;
  const nuova = (prove[nome] = { quando: Date.now(), esito: undefined });
  nuova.promessa = (navigator.onLine ? richiesta() : Promise.reject(new Error(tr("senza rete"))))
    .catch(() => null).then((esito) => (nuova.esito = esito));
  return nuova.promessa;
}
const provaQuote = ([o, s, e, n]) => prova("quote", async () => {
  const x = Math.floor(mercatoreX((o + e) / 2) * 256), y = Math.floor(mercatoreY((s + n) / 2) * 256);
  const r = await fetch(`${QUOTE}/8/${x}/${y}.png`, { signal: AbortSignal.timeout(8000) });
  return r.ok || null;
});
const provaStrade = () => prova("strade", async () => {
  const r = await fetch(STRADE, { signal: AbortSignal.timeout(8000) });
  const indice = await r.json();
  return indice.tiles?.every((t) => t.startsWith("https://tiles.openfreemap.org/")) ? { tiles: indice.tiles, maxzoom: indice.maxzoom ?? 14 } : null;
});

/** Riga con le fonti, da tenere sempre visibile accanto alla mappa. */
export function fonti() {
  const link = (href, testo) => h("a", { href, target: "_blank", rel: "noopener noreferrer" }, testo);
  return h("p.fonti", "© ", link("https://www.openstreetmap.org/copyright", "OpenStreetMap"), " · ", link("https://openmaptiles.org/", "OpenMapTiles"), " · ",
    link("https://openfreemap.org/", "OpenFreeMap"), tr(" · quote "), link("https://github.com/tilezen/joerd/blob/master/docs/attribution.md", "Terrain Tiles"));
}
export const NOTA_MAPPA = tr("Per disegnare lo sfondo l'app chiede ai servizi di mappe solo i riquadri della zona. Percorsi e dati restano su questo computer.");

// --- Stile ------------------------------------------------------------------

const zoom = (...coppie) => ["interpolate", ["exponential", 1.5], ["zoom"], ...coppie];
const NOME = ["coalesce", ["get", `name:${LINGUA}`], ["get", "name:latin"], ["get", "name"]];

function livelliRilievo() {
  const [fondo, piano, piano2, linea, tenue, testo] = ["fondo", "piano", "piano-2", "linea", "testo-3", "testo"].map(token);
  return [
    { id: "tinte", type: "color-relief", source: "ombre", paint: { "color-relief-opacity": 0.9, "color-relief-color": ["interpolate", ["linear"], ["elevation"],
      -10, fondo, 40, piano, 250, piano2, 900, linea, 2200, mescola(linea, tenue, 0.35), 3800, tenue] } },
    { id: "ombreggiatura", type: "hillshade", source: "ombre", paint: { "hillshade-exaggeration": 0.85, "hillshade-illumination-direction": 315, "hillshade-illumination-anchor": "map",
      "hillshade-shadow-color": mescola(fondo, "#000000", 0.7), "hillshade-highlight-color": conAlfa(mescola(tenue, testo, 0.3), 0.6), "hillshade-accent-color": fondo } },
  ];
}

// Schema OpenMapTiles. Le strade si leggono (contrasto sul fondo da 2,3 per le vie a 3,7 per le autostrade) ma restano
// grigie e sotto il 5,6 dei percorsi, che hanno anche colore e alone.
function livelliStrade() {
  const [fondo, piano2, linea, t3, bici, nuoto] = ["fondo", "piano-2", "linea", "testo-3", "bici", "nuoto"].map(token);
  const acqua = mescola(fondo, bici, 0.2), bosco = mescola(fondo, nuoto, 0.22);
  const strada = (id, classi, colore, larghezza, minzoom, altro = {}) => ({
    id, type: "line", source: "strade", "source-layer": "transportation", minzoom,
    filter: ["all", ["match", ["get", "class"], classi, true, false], ["!=", ["get", "brunnel"], "tunnel"]],
    layout: { "line-cap": "round", "line-join": "round" }, paint: { "line-color": colore, "line-width": larghezza, ...altro },
  });
  return [
    { id: "boschi", type: "fill", source: "strade", "source-layer": "landcover", filter: ["match", ["get", "class"], ["wood", "grass"], true, false],
      paint: { "fill-color": bosco, "fill-opacity": ["match", ["get", "class"], "wood", 0.42, 0.18], "fill-antialias": false } },
    { id: "parchi", type: "fill", source: "strade", "source-layer": "landuse", minzoom: 10, filter: ["match", ["get", "class"], ["pitch", "stadium", "cemetery", "track"], true, false],
      paint: { "fill-color": bosco, "fill-opacity": 0.3 } },
    { id: "abitato", type: "fill", source: "strade", "source-layer": "landuse", maxzoom: 15, filter: ["==", ["get", "class"], "residential"], paint: { "fill-color": linea, "fill-opacity": 0.22 } },
    { id: "acqua", type: "fill", source: "strade", "source-layer": "water", filter: ["!=", ["get", "brunnel"], "tunnel"], paint: { "fill-color": acqua } },
    { id: "corsi", type: "line", source: "strade", "source-layer": "waterway", minzoom: 9, filter: ["!=", ["get", "brunnel"], "tunnel"],
      paint: { "line-color": mescola(acqua, bici, 0.18), "line-width": zoom(9, 0.5, 14, ["match", ["get", "class"], ["river", "canal"], 3, 1], 18, 8) } },
    { id: "confini", type: "line", source: "strade", "source-layer": "boundary", maxzoom: 11, filter: ["all", ["<=", ["get", "admin_level"], 4], ["!=", ["get", "maritime"], 1]],
      paint: { "line-color": t3, "line-opacity": 0.3, "line-width": 0.8 } },
    strada("sentieri", ["path", "track"], mescola(linea, t3, 0.62), zoom(12, 0.5, 14, 1.1, 16, 1.9, 19, 4.5), 12, { "line-dasharray": [2, 1.6] }),
    strada("vie", ["minor", "service"], mescola(linea, t3, 0.36), zoom(12, 0.55, 14, 1.7, 16, 4, 18, 11), 12),
    strada("strade-locali", ["tertiary"], mescola(linea, t3, 0.48), zoom(10, 0.6, 14, 2.5, 18, 14), 10),
    strada("strade-medie", ["primary", "secondary"], mescola(linea, t3, 0.56), zoom(8, 0.6, 12, 1.7, 14, 3.1, 18, 17), 8),
    strada("strade-grandi", ["motorway", "trunk"], mescola(linea, t3, 0.7), zoom(5, 0.5, 10, 1.6, 14, 4, 18, 22), 5),
    strada("ferrovie", ["rail"], mescola(linea, t3, 0.3), zoom(11, 0.4, 16, 1.4), 11, { "line-dasharray": [5, 2] }),
    { id: "edifici", type: "fill", source: "strade", "source-layer": "building", minzoom: 14, paint: { "fill-color": mescola(piano2, linea, 0.7), "fill-opacity": ["interpolate", ["linear"], ["zoom"], 14, 0, 15, 0.75] } },
  ];
}
function etichetteStrade() {
  const [fondo, testo, t2, t3, bici] = ["fondo", "testo", "testo-2", "testo-3", "bici"].map(token);
  const scritta = (id, livello, colore, layout, altro = {}) => ({
    id, type: "symbol", source: "strade", "source-layer": livello, ...altro,
    layout: { "text-field": NOME, "text-font": [tr("Archivo")], "text-max-width": 8, ...layout },
    paint: { "text-color": colore, "text-halo-color": conAlfa(fondo, 0.88), "text-halo-width": 1.5, "text-halo-blur": 0.5 },
  });
  const classe = (...nomi) => ["match", ["get", "class"], nomi, true, false];
  return [
    scritta("nomi-vie", "transportation_name", t3, { "symbol-placement": "line", "text-size": zoom(13, 10, 18, 14), "symbol-spacing": 420 }, { minzoom: 14 }),
    scritta("nomi-acqua", "water_name", mescola(bici, t2, 0.5), { "text-size": 12 }, { minzoom: 9, filter: ["==", ["geometry-type"], "Point"] }),
    scritta("cime", "mountain_peak", t2, { "text-size": 11, "text-anchor": "top", "text-offset": [0, 0.3], "symbol-sort-key": ["coalesce", ["get", "rank"], 9],
      "text-field": ["concat", "▲\n", NOME, ["case", ["has", "ele"], ["concat", "\n", ["to-string", ["get", "ele"]], " m"], ""]] }, { minzoom: 11 }),
    scritta("quartieri", "place", t3, { "text-size": zoom(12, 10.5, 16, 14) }, { minzoom: 12, filter: classe("suburb", "quarter", "neighbourhood", "hamlet") }),
    scritta("paesi", "place", t2, { "text-size": zoom(9, 10.5, 14, 15), "symbol-sort-key": ["coalesce", ["get", "rank"], 20] }, { minzoom: 9, filter: classe("town", "village") }),
    scritta("citta", "place", testo, { "text-size": zoom(5, 11, 12, 20), "symbol-sort-key": ["coalesce", ["get", "rank"], 20] }, { minzoom: 4, maxzoom: 15, filter: classe("city") }),
  ];
}

// --- Creazione della mappa --------------------------------------------------

/**
 * Crea la mappa e la restituisce appena può disegnare; rilievo e strade arrivano dopo, se il servizio risponde.
 * null se il browser non ha WebGL. I livelli dei percorsi vanno sotto "sopra-dati" con mappa.addLayer(l, "sopra-dati").
 */
export async function creaMappa(contenitore, { limiti, segnale, opzioni = {}, margine = 60, esagera = 1.5, isolinee = false }) {
  if (!haWebGL()) return null;
  let ml, mappa;
  try {
    ml = await caricaLibreria();
    if (segnale?.aborted) return null;
    mappa = new ml.Map({
      container: contenitore, attributionControl: false, bounds: limiti, fitBoundsOptions: { padding: margine }, maxPitch: 78, maxZoom: 17.5,
      style: { version: 8, sources: {}, layers: [
        { id: "fondo", type: "background", paint: { "background-color": token("fondo") } },
        { id: "sotto-dati", type: "background", layout: { visibility: "none" } },
        { id: "sopra-dati", type: "background", layout: { visibility: "none" } },
      ] },
      locale: {
        "CooperativeGesturesHandler.MacHelpText": tr("Per ingrandire la mappa tieni premuto ⌘ e scorri"),
        "CooperativeGesturesHandler.WindowsHelpText": tr("Per ingrandire la mappa tieni premuto Ctrl e scorri"),
        "CooperativeGesturesHandler.MobileHelpText": tr("Usa due dita per muovere la mappa"),
        "Map.Title": tr("Mappa"),
      },
      ...opzioni,
    });
  } catch (errore) {
    if (segnale?.aborted) return null;
    console.warn(tr("Mappa non disponibile:"), errore.message);
    webgl = false;
    return null;
  }
  // I riquadri mancanti non sono un guasto dell'app: niente errori ripetuti.
  mappa.on("error", () => {});
  let viva = true;
  const libera = () => { if (viva) { viva = false; mappa.remove(); } };
  segnale?.addEventListener("abort", libera, { once: true });
  await new Promise((ok) => { mappa.once("style.load", ok); segnale?.addEventListener("abort", ok, { once: true }); });
  if (!viva) return null;

  const rilievo = provaQuote(limiti).then((ok) => {
    if (!ok || !viva) return false;
    const fonte = { type: "raster-dem", tiles: [`${QUOTE}/{z}/{x}/{y}.png`], encoding: "terrarium", tileSize: 256, maxzoom: 14 };
    mappa.addSource("ombre", fonte);
    mappa.addSource("quote", fonte);
    for (const l of livelliRilievo()) mappa.addLayer(l, mappa.getLayer("boschi") ? "boschi" : "sotto-dati");
    mappa.setTerrain({ source: "quote", exaggeration: esagera });
    const [fondo, piano2, linea] = ["fondo", "piano-2", "linea"].map(token);
    mappa.setSky({ "sky-color": fondo, "horizon-color": mescola(piano2, linea, 0.5), "fog-color": fondo, "sky-horizon-blend": 0.7, "horizon-fog-blend": 0.7, "fog-ground-blend": 0.35 });
    if (isolinee) curveDiLivello(limiti).then((curve) => {
      if (!curve || !viva) return;
      mappa.addSource("isolinee", { type: "geojson", data: curve, tolerance: 0.2 });
      const colore = mescola(token("testo-3"), token("testo"), 0.1);
      mappa.addLayer({ id: "isolinee", type: "line", source: "isolinee", paint: { "line-color": colore, "line-opacity": ["case", ["get", "grande"], 0.42, 0.17], "line-width": ["case", ["get", "grande"], 1.1, 0.8] } }, mappa.getLayer("acqua") ? "acqua" : "sotto-dati");
      mappa.addLayer({ id: "isolinee-quote", type: "symbol", source: "isolinee", minzoom: 12, filter: ["get", "grande"],
        layout: { "symbol-placement": "line", "symbol-spacing": 360, "text-field": ["concat", ["to-string", ["get", "quota"]], " m"], "text-font": [tr("Archivo")], "text-size": 10 },
        paint: { "text-color": token("testo-3"), "text-halo-color": token("fondo"), "text-halo-width": 1.4 } }, "sotto-dati");
    }).catch(() => {});
    return true;
  });
  const strade = provaStrade().then((indice) => {
    if (!indice || !viva) return false;
    mappa.addSource("strade", { type: "vector", ...indice });
    for (const l of livelliStrade()) mappa.addLayer(l, "sotto-dati");
    for (const l of etichetteStrade()) mappa.addLayer(l);
    return true;
  });
  return { ml, mappa, libera, rilievo, strade, get viva() { return viva; } };
}

/** Zoom, nord e altre azioni con lo stile dell'app. */
export function comandiMappa(mappa, ...altri) {
  const bottone = (testo, nome, onclick) => h("button", { type: "button", "aria-label": nome, title: nome, onclick }, testo);
  const durata = movimentoRidotto ? 0 : 400;
  const nord = bottone(h("i.ago"), tr("Orienta a nord, vista dall'alto"), () => mappa.easeTo({ bearing: 0, pitch: mappa.getPitch() > 5 ? 0 : 58, duration: durata * 2 }));
  mappa.on("rotate", () => { nord.firstChild.style.transform = `rotate(${-mappa.getBearing()}deg)`; });
  return h("div.comandi", bottone("+", tr("Ingrandisci"), () => mappa.zoomIn({ duration: durata })), bottone("−", tr("Rimpicciolisci"), () => mappa.zoomOut({ duration: durata })), nord, altri);
}

// --- Volo sul percorso ------------------------------------------------------

/** Primo indice con valore >= x, in una lista crescente. */
export const indiceDi = (lista, x) => {
  let a = 0, b = lista.length - 1;
  while (a < b) { const m = (a + b) >> 1; if (lista[m] < x) a = m + 1; else b = m; }
  return a;
};

/**
 * Per seguire dall'alto una linea di punti [lng, lat] con i metri percorsi in `strada` (crescente).
 * Centro e direzione sono mediati sulla strada vicina (`respiro`, metri): la camera non segue ogni curva.
 */
export function guida(punti, strada, respiro) {
  const lungo = strada.at(-1), entro = (m) => Math.min(lungo, Math.max(0, m));
  const punto = (m) => { const k = Math.max(1, indiceDi(strada, m)), q = Math.min(1, Math.max(0, (m - strada[k - 1]) / (strada[k] - strada[k - 1] || 1))); return punti[k - 1].map((v, j) => v + (punti[k][j] - v) * q); };
  const centro = (m, largo = respiro) => { const p = [-1, -0.5, 0, 0.5, 1].map((x) => punto(entro(m + x * largo * 0.5))); return [0, 1].map((j) => p.reduce((s, q) => s + q[j], 0) / p.length); };
  const direzione = (m, largo = respiro) => { const p = centro(Math.max(0, Math.min(m, lungo - largo) - largo * 0.4), largo), q = centro(Math.min(lungo, m + largo * 1.6), largo); return Math.atan2((q[0] - p[0]) * Math.cos(p[1] * RAD), q[1] - p[1]) / RAD; };
  return { punto, centro, direzione };
}
/** Differenza tra due direzioni, per la via più breve: -180..180. */
export const svolta = (da, a) => ((((a - da + 540) % 360) + 360) % 360) - 180;

// --- Curve di livello, calcolate qui dai riquadri delle quote ---------------

async function leggiQuote(z, x, y) {
  const r = await fetch(`${QUOTE}/${z}/${x}/${y}.png`);
  if (!r.ok) throw new Error(tr("quote assenti"));
  const immagine = await createImageBitmap(await r.blob(), { colorSpaceConversion: "none", premultiplyAlpha: "none" });
  const tela = new OffscreenCanvas(256, 256).getContext("2d", { willReadFrequently: true });
  tela.drawImage(immagine, 0, 0);
  return tela.getImageData(0, 0, 256, 256).data;
}

async function curveDiLivello(limiti) {
  const [o, s, e, n] = allarga(limiti, 1.1);
  let z = 13, x0, x1, y0, y1;
  do {
    const lati = 2 ** z;
    [x0, x1, y0, y1] = [mercatoreX(o), mercatoreX(e), mercatoreY(n), mercatoreY(s)].map((v) => Math.floor(v * lati));
  } while ((x1 - x0 + 1) * (y1 - y0 + 1) > 20 && --z > 5);
  const PASSO = 4, lato = 256 / PASSO, W = (x1 - x0 + 1) * lato, H = (y1 - y0 + 1) * lato;
  const griglia = new Float32Array(W * H);
  await Promise.all(Array.from({ length: x1 - x0 + 1 }, (_, i) => Array.from({ length: y1 - y0 + 1 }, async (_, j) => {
    const px = await leggiQuote(z, x0 + i, y0 + j);
    for (let r = 0; r < lato; r++) for (let c = 0; c < lato; c++) {
      let somma = 0;
      for (let v = 0; v < PASSO; v++) for (let u = 0; u < PASSO; u++) {
        const k = ((r * PASSO + v) * 256 + c * PASSO + u) * 4;
        somma += px[k] * 256 + px[k + 1] + px[k + 2] / 256 - 32768;
      }
      griglia[(j * lato + r) * W + i * lato + c] = somma / PASSO ** 2;
    }
  })).flat());
  let [min, max] = [Infinity, -Infinity];
  for (const q of griglia) { min = Math.min(min, q); max = Math.max(max, q); }
  const salto = [20, 50, 100, 200].find((v) => (max - min) / v < 34) ?? 500;
  const lati = 2 ** z;
  const lngLat = (gx, gy) => [((x0 + (gx + 0.5) / lato) / lati) * 360 - 180, Math.atan(Math.sinh(Math.PI * (1 - (2 * (y0 + (gy + 0.5) / lato)) / lati))) / RAD];
  const curve = [];
  for (let quota = Math.max(salto, Math.ceil(min / salto) * salto); quota < max; quota += salto) {
    // Ogni nodo è l'incrocio della quota con un lato della griglia; i nodi vicini si uniscono in linee.
    const nodi = new Map();
    const nodo = (c, r, verticale) => {
      const id = (r * W + c) * 2 + verticale;
      if (!nodi.has(id)) {
        const a = griglia[r * W + c], b = griglia[verticale ? (r + 1) * W + c : r * W + c + 1], q = (quota - a) / (b - a);
        nodi.set(id, { p: lngLat(verticale ? c : c + q, verticale ? r + q : r), v: [] });
      }
      return nodi.get(id);
    };
    for (let r = 0; r < H - 1; r++) for (let c = 0; c < W - 1; c++) {
      const k = r * W + c, A = griglia[k] >= quota, B = griglia[k + 1] >= quota, C = griglia[k + W + 1] >= quota, D = griglia[k + W] >= quota;
      if (A === B && B === C && C === D) continue;
      const lati = [];
      if (A !== B) lati.push(nodo(c, r, 0));
      if (B !== C) lati.push(nodo(c + 1, r, 1));
      if (C !== D) lati.push(nodo(c, r + 1, 0));
      if (D !== A) lati.push(nodo(c, r, 1));
      for (let i = 0; i + 1 < lati.length; i += 2) { lati[i].v.push(lati[i + 1]); lati[i + 1].v.push(lati[i]); }
    }
    const segui = (inizio) => {
      const linea = [];
      for (let qui = inizio; qui; qui = qui.v.find((v) => !v.fatto)) { qui.fatto = true; linea.push(qui); }
      if (linea.length > 2 && linea.at(-1).v.includes(inizio)) linea.push(inizio);
      return linea.map((x) => x.p);
    };
    const tutti = [...nodi.values()], linee = [];
    for (const gruppo of [tutti.filter((x) => x.v.length === 1), tutti]) for (const x of gruppo) if (!x.fatto) { const l = segui(x); if (l.length > 8) linee.push(l); }
    if (linee.length) curve.push({ type: "Feature", properties: { quota, grande: (quota / salto) % 5 === 0 }, geometry: { type: "MultiLineString", coordinates: linee } });
  }
  return { type: "FeatureCollection", features: curve };
}

// --- Un percorso solo, luminoso e colorabile --------------------------------

/**
 * Percorso di un'attività. Restituisce sempre la stessa interfaccia, con o senza WebGL:
 * colora(valori 0..1 per punto), cursore(indice|null), tratto(a, b)|tratto(null), fatto(quota 0..1|null), entra(), libera().
 */
export async function percorsoLuminoso(contenitore, { lng, lat, colore, segnale, alPassaggio, ogniKm }) {
  const validi = [];
  for (let i = 0; i < lng.length; i++) if (lng[i] != null && lat[i] != null) validi.push(i);
  const punti = validi.map((i) => [lng[i], lat[i]]);
  const strada = [0];
  for (let i = 1; i < punti.length; i++) strada.push(strada[i - 1] + distanza(punti[i - 1], punti[i]));
  const lungo = strada.at(-1) || 1;
  /** Posizione nella lista dei punti validi più vicina all'indice del flusso. */
  const posto = (i) => {
    let a = 0, b = validi.length - 1;
    while (a < b) { const m = (a + b) >> 1; if (validi[m] < i) a = m + 1; else b = m; }
    return a;
  };
  const vicino = (x, y, proietta) => {
    let meglio = null, d = Infinity;
    punti.forEach((p, k) => { const q = proietta(p), dd = (q.x - x) ** 2 + (q.y - y) ** 2; if (dd < d) { d = dd; meglio = k; } });
    return { k: meglio, px: Math.sqrt(d) };
  };
  const dati = { validi, punti, strada, lungo, posto, vicino, limiti: limitiDi(punti), scala: rampa(colore) };
  const base = await creaMappa(contenitore, {
    limiti: dati.limiti, segnale, isolinee: true, margine: marginePer(contenitore),
    opzioni: { cooperativeGestures: true, pitch: movimentoRidotto ? 58 : 0, bearing: 0 },
  });
  if (segnale?.aborted) return null;
  return base ? conMappa(base, dati, { colore, alPassaggio, ogniKm }) : piatto(contenitore, dati, { colore, alPassaggio });
}
const marginePer = (el) => {
  const [w, a] = [el.clientWidth, el.clientHeight];
  return w > 760 ? { top: a * 0.13, bottom: a * 0.25, left: w * 0.1, right: w * 0.1 } : { top: 56, bottom: 60, left: 34, right: 34 };
};

function conMappa(base, dati, { colore, alPassaggio, ogniKm }) {
  const { ml, mappa } = base;
  const { punti, strada, lungo, validi, posto, scala, limiti } = dati;
  const [testo, fondo, accento] = ["testo", "fondo", "accento"].map(token);
  const linea = (coordinate) => ({ type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: coordinate } });
  mappa.addSource("percorso", { type: "geojson", data: linea(punti), lineMetrics: true, tolerance: 0.1 });
  mappa.addSource("tratto", { type: "geojson", data: { type: "FeatureCollection", features: [] }, tolerance: 0.1 });
  const tondo = { "line-cap": "round", "line-join": "round" };
  const strato = (id, source, paint) => mappa.addLayer({ id, type: "line", source, layout: tondo, paint }, "sopra-dati");
  strato("alone", "percorso", { "line-width": zoom(9, 14, 15, 34), "line-blur": zoom(9, 14, 15, 32), "line-opacity": 0.5 });
  strato("bagliore", "percorso", { "line-width": zoom(9, 7, 15, 14), "line-blur": zoom(9, 6, 15, 11), "line-opacity": 0.7 });
  strato("contorno", "percorso", { "line-width": zoom(9, 4, 15, 8.5), "line-color": fondo, "line-opacity": 0.55 });
  strato("filo", "percorso", { "line-width": zoom(9, 2.6, 15, 6) });
  strato("tratto-alone", "tratto", { "line-width": zoom(9, 13, 15, 28), "line-blur": zoom(9, 10, 15, 22), "line-color": accento, "line-opacity": 0.55 });
  strato("tratto", "tratto", { "line-width": zoom(9, 3.6, 15, 7.5), "line-color": accento });

  // Segni dei chilometri
  if (ogniKm?.length) {
    mappa.addSource("km", { type: "geojson", data: { type: "FeatureCollection", features: ogniKm.map(({ n, i }) => ({ type: "Feature", properties: { n: String(n) }, geometry: { type: "Point", coordinates: punti[posto(i)] } })) } });
    mappa.addLayer({ id: "km", type: "symbol", source: "km", minzoom: 10,
      layout: { "text-field": ["get", "n"], "text-font": [tr("Archivo")], "text-size": 12, "text-offset": [0, -0.9], "text-padding": 6 },
      paint: { "text-color": testo, "text-halo-color": fondo, "text-halo-width": 2 } });
  }
  const segno = (classe, dove) => new ml.Marker({ element: h(`div.segno.${classe}`), opacityWhenCovered: "0.35" }).setLngLat(dove).addTo(mappa);
  if (distanza(punti[0], punti.at(-1)) > 60) segno("arrivo", punti.at(-1));
  segno("partenza", punti[0]);
  const cursore = segno("cursore", punti[0]);
  cursore.getElement().hidden = true;

  let tinte = [[0, colore]];
  const gradiente = (fino, dopo = conAlfa(colore, 0)) => {
    const passi = ["step", ["line-progress"], tinte[0][1]];
    let ultimo = 0;
    for (const [q, c] of tinte) if (q > ultimo + 1e-6 && q < fino) { passi.push(q, c); ultimo = q; }
    if (fino < 1) passi.push(Math.max(fino, ultimo + 1e-6), dopo);
    else if (passi.length === 3) passi.push(0.5, tinte[0][1]);
    return passi;
  };
  const stendi = (fino, dopo) => {
    const g = gradiente(fino, dopo);
    for (const id of ["alone", "bagliore", "filo"]) mappa.setPaintProperty(id, "line-gradient", g, { validate: false });
  };

  const alMuovere = (e) => {
    const { k, px } = dati.vicino(e.point.x, e.point.y, (p) => mappa.project(p));
    alPassaggio?.(px < 34 ? validi[k] : null);
  };
  // project() su tutti i punti costa: al massimo una volta per fotogramma.
  let attesa = 0, ultimo;
  mappa.on("mousemove", (e) => { ultimo = e; attesa ||= requestAnimationFrame(() => { attesa = 0; if (base.viva) alMuovere(ultimo); }); });
  mappa.on("click", alMuovere);
  mappa.on("mouseout", () => alPassaggio?.(null));

  let giro = 0;
  const vista = (durata = 1600) => {
    const cam = mappa.cameraForBounds(limiti, { padding: marginePer(mappa.getContainer()), bearing: -18 });
    if (cam) mappa.easeTo({ ...cam, zoom: cam.zoom + (mappa.getContainer().clientWidth > 760 ? 0.45 : 0.1), pitch: 58, duration: movimentoRidotto ? 0 : durata });
  };
  return {
    base, mappa, piatta: false, dati, vista,
    colora(valori) {
      const passo = Math.max(1, Math.floor(validi.length / 260));
      tinte = [];
      for (let k = 0; k < validi.length; k += passo) tinte.push([strada[k] / lungo, valori?.[validi[k]] == null ? (valori ? token("testo-3") : colore) : scala(valori[validi[k]])]);
      if (!giro) stendi(1);
    },
    cursore(i) {
      cursore.getElement().hidden = i == null;
      if (i != null) cursore.setLngLat(punti[posto(i)]);
    },
    sposta(p) { cursore.getElement().hidden = false; cursore.setLngLat(p); },
    tratto(a, b) {
      const pezzo = a == null ? null : punti.slice(posto(a), posto(b) + 1);
      mappa.getSource("tratto").setData(pezzo?.length > 1 ? linea(pezzo) : { type: "FeatureCollection", features: [] });
      for (const [id, o] of [["alone", 0.5], ["bagliore", 0.7], ["filo", 1]]) mappa.setPaintProperty(id, "line-opacity", a == null ? o : o * 0.4);
    },
    /** Accende solo la parte già percorsa; il resto resta appena visibile. */
    fatto(quota) { cancelAnimationFrame(giro); giro = 0; stendi(quota ?? 1, quota == null ? undefined : conAlfa(mescola(colore, testo, 0.3), 0.2)); },
    /** Entrata: il percorso si disegna mentre la vista si inclina. */
    entra() {
      if (movimentoRidotto) return;
      vista(2600);
      const inizio = performance.now();
      const passo = (ora) => {
        if (!base.viva) return;
        const q = Math.min(1, (ora - inizio) / 2200);
        stendi(q >= 1 ? 1 : Math.max(0.002, 1 - (1 - q) ** 2.2));
        giro = q < 1 ? requestAnimationFrame(passo) : 0;
      };
      giro = requestAnimationFrame(passo);
    },
    libera() { cancelAnimationFrame(giro); cancelAnimationFrame(attesa); base.libera(); },
  };
}

/** Ripiego senza WebGL: stesso percorso in SVG su fondo scuro. */
function piatto(contenitore, dati, { colore, alPassaggio }) {
  const ns = "http://www.w3.org/2000/svg";
  const crea = (tag, attributi) => { const el = document.createElementNS(ns, tag); for (const [k, v] of Object.entries(attributi)) el.setAttribute(k, v); return el; };
  const { punti, validi, posto, scala, limiti: [o, s, e, n] } = dati;
  const k = Math.cos(((s + n) / 2) * RAD), W = Math.max((e - o) * k, 1e-4), H = Math.max(n - s, 1e-4), unita = 1000 / Math.max(W, H);
  const xy = punti.map(([x, y]) => [(x - o) * k * unita, (n - y) * unita]);
  const svg = crea("svg", { viewBox: `-90 -110 ${W * unita + 180} ${H * unita + 260}`, class: "piatta", role: "img", "aria-label": tr("Forma del percorso") });
  const tracciato = (da, a) => `M${xy.slice(da, a + 1).map((p) => p.map((v) => v.toFixed(1)).join(",")).join("L")}`;
  const stile = { fill: "none", "stroke-linecap": "round", "stroke-linejoin": "round" };
  const alone = crea("path", { ...stile, d: tracciato(0, xy.length), stroke: colore, "stroke-width": 26, opacity: 0.16 });
  const pezzi = crea("g", { ...stile, "stroke-linecap": "butt", "stroke-width": 7 });
  const tratto = crea("path", { ...stile, stroke: token("accento"), "stroke-width": 9 });
  const punto = crea("circle", { r: 13, fill: token("testo"), stroke: token("fondo"), "stroke-width": 5, visibility: "hidden" });
  svg.append(alone, pezzi, tratto, punto);
  contenitore.replaceChildren(svg);
  const PEZZI = Math.min(240, xy.length - 1), limite = (j) => Math.round((j * (xy.length - 1)) / PEZZI);
  for (let j = 0; j < PEZZI; j++) pezzi.append(crea("path", { d: tracciato(limite(j), limite(j + 1)) }));
  const metti = (p) => { punto.setAttribute("visibility", "visible"); punto.setAttribute("cx", p[0]); punto.setAttribute("cy", p[1]); };
  svg.addEventListener("pointermove", (ev) => {
    const m = svg.getScreenCTM(), x = (ev.clientX - m.e) / m.a, y = (ev.clientY - m.f) / m.d;
    let meglio = 0, d = Infinity;
    xy.forEach((p, i) => { const dd = (p[0] - x) ** 2 + (p[1] - y) ** 2; if (dd < d) { d = dd; meglio = i; } });
    alPassaggio?.(Math.sqrt(d) * m.a < 40 ? validi[meglio] : null);
  });
  svg.addEventListener("pointerleave", () => alPassaggio?.(null));
  return {
    piatta: true, dati, vista() {}, entra() {}, libera() {},
    colora(valori) { [...pezzi.children].forEach((el, j) => { const v = valori?.[validi[limite(j)]]; el.setAttribute("stroke", !valori ? colore : v == null ? token("testo-3") : scala(v)); }); },
    cursore(i) { if (i == null) punto.setAttribute("visibility", "hidden"); else metti(xy[posto(i)]); },
    sposta([x, y]) { metti([(x - o) * k * unita, (n - y) * unita]); },
    tratto(a, b) { tratto.setAttribute("d", a == null ? "" : tracciato(posto(a), posto(b))); pezzi.setAttribute("opacity", a == null ? 1 : 0.4); },
    fatto(q) { [...pezzi.children].forEach((el, j) => el.setAttribute("opacity", q == null || dati.strada[limite(j)] / dati.lungo <= q ? 1 : 0.2)); },
  };
}

/** Mappa di calore senza WebGL: linee sommate su un canvas. Restituisce ridisegna(visibili, scelto). */
export function calorePiatto(contenitore, tracce, limiti, coloreDi, margine) {
  const tela = h("canvas.piatta", { role: "img", "aria-label": tr("Tutti i percorsi") });
  contenitore.replaceChildren(tela);
  return (visibile, scelto) => {
    const scala = devicePixelRatio, w = (tela.width = contenitore.clientWidth * scala), a = (tela.height = contenitore.clientHeight * scala), c = tela.getContext("2d");
    const [o, s, e, n] = allarga(limiti, 0.08), k = Math.cos(((s + n) / 2) * RAD), m = margine(), [sx, su] = [m.left * scala, m.top * scala], lw = w - sx - m.right * scala, la = a - su - m.bottom * scala;
    const u = Math.min(lw / ((e - o) * k), la / (n - s)), dx = sx + (lw - (e - o) * k * u) / 2, dy = su + (la - (n - s) * u) / 2;
    const traccia = (punti) => { c.beginPath(); for (const [x, y] of punti) c.lineTo(dx + (x - o) * k * u, dy + (n - y) * u); c.stroke(); };
    c.lineJoin = "round";
    c.globalAlpha = scelto ? 0.3 : 1;
    for (const [tinta, alfa, spessore] of [[0, 0.05, 9], [0, 0.4, 2], [0.78, 0.05, 1.6]]) tracce.forEach((t, i) => {
      if (visibile(i)) { c.strokeStyle = conAlfa(mescola(coloreDi(t.sport), token("testo"), tinta), alfa); c.lineWidth = spessore * scala; traccia(t.punti); }
    });
    c.globalAlpha = 1;
    if (scelto) { c.strokeStyle = token("accento"); c.lineWidth = 3.5 * scala; traccia(scelto); }
  };
}
