// Una scena è un elenco di tratti e testi in unità proprie. La stessa scena diventa SVG (anteprima e stampa)
// o canvas (file PNG): per questo l'immagine salvata coincide con quella vista.
import { tr } from "../lingua.js";

const NS = "http://www.w3.org/2000/svg";
const LARGHEZZE = [62, 78, 100, 122];

/**
 * Safari non sa cambiare la larghezza dei caratteri su canvas. Una famiglia per ogni larghezza, tutte dallo stesso
 * file variabile, funziona ovunque: il browser usa la larghezza dichiarata, qualunque sia quella richiesta.
 */
let caratteri;
export function caricaCaratteri() {
  caratteri ??= Promise.all(LARGHEZZE.map(async (w) => {
    const f = new FontFace(`Archivo poster ${w}`, 'url("font/archivo.woff2") format("woff2")', { weight: "100 900", stretch: `${w}%` });
    await f.load();
    document.fonts.add(f);
  })).catch((errore) => { caratteri = null; throw errore; });
  return caratteri;
}

const famiglia = (w) => `"Archivo poster ${w}", Archivo, system-ui, sans-serif`;
const metro = document.createElement("canvas").getContext("2d");
if ("textRendering" in metro) metro.textRendering = "geometricPrecision";
const grafemi = (s) => (Intl.Segmenter ? [...new Intl.Segmenter("it").segment(s)].map((g) => g.segment) : [...s]);

/** Ingombro vero di un testo: larghezza, sopra e sotto la linea di base. */
export function ingombro(testo, { w = 100, peso = 400, corpo = 16, spazio = 0 }) {
  metro.font = `${peso} 200px ${famiglia(w)}`;
  const m = metro.measureText(testo), k = corpo / 200;
  return { largo: m.width * k + spazio * corpo * Math.max(0, grafemi(testo).length - 1), su: m.actualBoundingBoxAscent * k, giu: m.actualBoundingBoxDescent * k };
}

export class Scena {
  constructor(L, A, fondo) { Object.assign(this, { L, A, fondo, nodi: [] }); }

  /** `entra` (0..1) è il momento in cui compare nell'animazione. */
  tratto(d, { colore, spessore = 1, opacita = 1, riempi = false, punteggio = null, taglio = false, entra = null }) {
    this.nodi.push({ tipo: "tratto", d, colore, spessore, opacita, riempi, punteggio, taglio, entra });
  }

  cerchio(x, y, r, stile) {
    const [a, b, c] = [x - r, x + r, y].map(cifra);
    this.tratto(`M${a} ${c}A${cifra(r)} ${cifra(r)} 0 1 1 ${b} ${c}A${cifra(r)} ${cifra(r)} 0 1 1 ${a} ${c}Z`, stile);
  }

  testo(testo, x, y, { w = 100, peso = 400, corpo = 16, colore, ancora = "inizio", spazio = 0, ruota = 0, entra = null }) {
    const { largo } = ingombro(testo, { w, peso, corpo, spazio });
    this.nodi.push({ tipo: "testo", testo, x, y, dx: ancora === "fine" ? -largo : ancora === "centro" ? -largo / 2 : 0, largo, w, peso, corpo, colore, spazio, ruota, entra });
    return largo;
  }
}

export const cifra = (v) => +v.toFixed(2);
export const spezzata = (punti) => `M${punti.map(([x, y]) => `${cifra(x)} ${cifra(y)}`).join("L")}`;

// --- SVG ---------------------------------------------------------------------

function nodo(tag, attributi, stile) {
  const el = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attributi)) if (v != null) el.setAttribute(k, v);
  if (stile) Object.assign(el.style, stile);
  return el;
}

export function inSvg(scena, { anima = false } = {}) {
  const svg = nodo("svg", { viewBox: `0 0 ${scena.L} ${scena.A}`, xmlns: NS });
  svg.append(nodo("rect", { width: scena.L, height: scena.A, fill: scena.fondo }));
  for (const n of scena.nodi) {
    let el;
    if (n.tipo === "tratto") {
      el = nodo("path", n.riempi ? { d: n.d, fill: n.colore } : {
        d: n.d, fill: "none", stroke: n.colore, "stroke-width": cifra(n.spessore), "stroke-linejoin": "round",
        "stroke-linecap": n.taglio ? "butt" : "round", "stroke-dasharray": n.punteggio?.map((v) => cifra(v * n.spessore)).join(" "),
      });
      if (n.opacita < 1) el.setAttribute("opacity", n.opacita);
    } else {
      el = nodo("text", { x: cifra(n.dx), y: 0, fill: n.colore, transform: `translate(${cifra(n.x)} ${cifra(n.y)})${n.ruota ? ` rotate(${cifra(n.ruota)})` : ""}` }, {
        font: `normal ${n.peso} ${cifra(n.corpo)}px ${famiglia(n.w)}`, fontVariantNumeric: "normal", letterSpacing: n.spazio ? `${cifra(n.spazio * n.corpo)}px` : "normal",
        textRendering: "geometricPrecision", whiteSpace: "pre",
      });
      el.textContent = n.testo;
    }
    if (anima && n.entra != null) {
      const disegna = n.tipo === "tratto" && !n.riempi && !n.punteggio;
      el.classList.add(disegna ? "disegna" : "affiora");
      if (disegna) el.setAttribute("pathLength", 1);
      el.style.setProperty("--entra", cifra(n.entra));
    }
    svg.append(el);
  }
  return svg;
}

// --- Canvas e PNG --------------------------------------------------------------

export function suCanvas(scena, canvas, larghezza) {
  const k = larghezza / scena.L;
  canvas.width = Math.round(larghezza);
  canvas.height = Math.round(scena.A * k);
  const c = canvas.getContext("2d");
  if (!c) return null;
  c.fillStyle = scena.fondo;
  c.fillRect(0, 0, canvas.width, canvas.height);
  if ("textRendering" in c) c.textRendering = "geometricPrecision";
  c.lineJoin = "round";
  for (const n of scena.nodi) {
    c.setTransform(k, 0, 0, k, 0, 0);
    if (n.tipo === "tratto") {
      const p = new Path2D(n.d);
      c.globalAlpha = n.opacita;
      if (n.riempi) { c.fillStyle = n.colore; c.fill(p); continue; }
      c.strokeStyle = n.colore;
      c.lineWidth = n.spessore;
      c.lineCap = n.taglio ? "butt" : "round";
      c.setLineDash((n.punteggio ?? []).map((v) => v * n.spessore));
      c.stroke(p);
    } else {
      c.globalAlpha = 1;
      c.translate(n.x, n.y);
      if (n.ruota) c.rotate((n.ruota * Math.PI) / 180);
      c.fillStyle = n.colore;
      c.font = `${n.peso} ${n.corpo}px ${famiglia(n.w)}`;
      const spazio = n.spazio * n.corpo;
      if (!spazio) { c.fillText(n.testo, n.dx, 0); continue; }
      if ("letterSpacing" in c) {
        c.letterSpacing = `${spazio}px`;
        c.fillText(n.testo, n.dx, 0);
        c.letterSpacing = "0px";
        continue;
      }
      let prima = "";
      for (const g of grafemi(n.testo)) {
        prima += g;
        c.fillText(g, n.dx + ingombro(prima, n).largo - ingombro(g, n).largo, 0);
      }
    }
  }
  return c;
}

/** PNG alla prima larghezza che il browser regge davvero. Risolve in {file, larghezza, altezza}. */
export async function inPng(scena, larghezze, larghezzaMm) {
  for (const larghezza of larghezze) {
    const canvas = document.createElement("canvas");
    try {
      const c = suCanvas(scena, canvas, larghezza);
      // Oltre i limiti Safari non dà errori: lascia la superficie trasparente.
      if (!c || c.getImageData(canvas.width - 1, canvas.height - 1, 1, 1).data[3] !== 255) continue;
      const file = await new Promise((ok) => canvas.toBlob(ok, "image/png"));
      if (!file?.size) continue;
      const { width, height } = canvas;
      return { file: larghezzaMm ? await conMisura(file, width / (larghezzaMm / 1000)) : file, larghezza: width, altezza: height };
    } catch (errore) {
      console.warn(tr("Poster: provo una misura più piccola"), errore.message);
    } finally { canvas.width = canvas.height = 0; }
  }
  throw new Error(tr("Il browser non ha abbastanza memoria per questa immagine. Chiudi qualche finestra e riprova, oppure usa «Stampa o PDF»."));
}

/** Scrive nel PNG solo la misura di stampa (blocco pHYs), così si apre già a 50 × 70 cm. */
async function conMisura(file, puntiAlMetro) {
  const blocco = new Uint8Array(21), vista = new DataView(blocco.buffer);
  vista.setUint32(0, 9);
  blocco.set([112, 72, 89, 115], 4); // "pHYs"
  vista.setUint32(8, Math.round(puntiAlMetro));
  vista.setUint32(12, Math.round(puntiAlMetro));
  blocco[16] = 1;
  let crc = ~0;
  for (let i = 4; i < 17; i++) {
    crc ^= blocco[i];
    for (let b = 0; b < 8; b++) crc = (crc >>> 1) ^ (crc & 1 ? 0xedb88320 : 0);
  }
  vista.setUint32(17, ~crc >>> 0);
  // Firma (8 byte) + IHDR (25): la misura va subito dopo. Se il browser ne ha già scritta una, si lascia la sua.
  const testa = new Uint8Array(await file.slice(33, 41).arrayBuffer());
  if (String.fromCharCode(...testa.slice(4)) === "pHYs") return file;
  return new Blob([file.slice(0, 33), blocco, file.slice(33)], { type: "image/png" });
}
