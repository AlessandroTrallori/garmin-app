// Funzioni condivise da tutte le pagine.
import { inglese, LOCALE, tr } from "./lingua.js";

export const SPORT = {
  corsa: tr("Corsa"), bici: tr("Bici"), nuoto: tr("Nuoto"), cammino: tr("Cammino"), forza: tr("Forza"), altro: tr("Altro"),
};
export const ASSENTE = "—";
const stile = getComputedStyle(document.documentElement);
export const token = (nome) => stile.getPropertyValue(`--${nome}`).trim();
export const coloreSport = (sport) => token(sport in SPORT ? sport : "altro");
export const movimentoRidotto = matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Crea un elemento: h("p.tenue", {onclick}, "testo", figlio). Il testo non è mai interpretato come HTML. */
export function h(selettore, attributi, ...figli) {
  if (attributi instanceof Node || typeof attributi !== "object" || attributi === null || Array.isArray(attributi)) {
    figli.unshift(attributi);
    attributi = {};
  }
  const [tag, ...classi] = selettore.split(".");
  const el = document.createElement(tag || "div");
  if (classi.length) el.className = classi.join(" ");
  for (const [nome, valore] of Object.entries(attributi)) {
    if (valore == null || valore === false) continue;
    if (nome.startsWith("on")) el.addEventListener(nome.slice(2), valore);
    else if (nome === "style") for (const [p, v] of Object.entries(valore)) p.startsWith("--") ? el.style.setProperty(p, v) : (el.style[p] = v);
    else if (nome === "class") el.classList.add(...String(valore).split(" ").filter(Boolean));
    else el.setAttribute(nome, valore === true ? "" : valore);
  }
  el.append(...figli.flat(Infinity).filter((f) => f != null && f !== false).map((f) => (f instanceof Node ? f : String(f))));
  return el;
}

/** Chiama l'API. In caso di errore lancia un Error con un messaggio già leggibile. */
export async function api(percorso, { metodo = "GET", dati, segnale } = {}) {
  let risposta;
  try {
    risposta = await fetch(`/api/${percorso}`, {
      method: metodo,
      signal: segnale,
      headers: { "X-App": "garmin", ...(dati ? { "Content-Type": "application/json" } : {}) },
      body: dati ? JSON.stringify(dati) : undefined,
    });
  } catch (errore) {
    if (errore.name === "AbortError") throw errore;
    throw new Error(tr("L'app è spenta. Riaprila e ricarica questa pagina."));
  }
  const corpo = await risposta.json().catch(() => ({}));
  if (!risposta.ok) throw new Error(corpo.errore ?? tr("Qualcosa è andato storto."));
  return corpo;
}

export function avviso(testo, ms = 6000) {
  const el = h("div", testo);
  mostraAvviso(el);
  setTimeout(() => el.remove(), ms);
}

/** Un solo avviso con un tasto alla volta: annullare una mossa superata da un'altra non avrebbe senso. */
export function mostraAvviso(el) {
  const posto = document.getElementById("avvisi");
  for (const x of [...posto.children]) if (x.textContent === el.textContent) x.remove(); // lo stesso avviso non si accumula
  if (el.querySelector("button")) for (const x of [...posto.children]) if (x.querySelector("button")) x.remove();
  posto.append(el);
}

// --- Formati ---------------------------------------------------------------

export const numero = (v, decimali = 0) =>
  v == null || !Number.isFinite(v) ? ASSENTE : v.toLocaleString(LOCALE, { minimumFractionDigits: decimali, maximumFractionDigits: decimali, useGrouping: "always" }).replace(/^-(?=[0,]+$)/, "");
/** Il numero scritto in un campo. La virgola è il segno dei decimali; in inglese, prima di tre cifre, separa le migliaia (e così il punto in italiano, se `migliaia`). */
export const numeroScritto = (t, migliaia = false) => Number(t.trim().replace(inglese ? /,(?=\d{3}(\D|$))/g : migliaia ? /\.(?=\d{3}$)/ : /$^/, "").replace(",", "."));
export const conUnita = (v, unita, decimali = 0) => (v == null ? ASSENTE : `${numero(v, decimali)} ${unita}`);
export const km = (m, decimali = 2) => (m == null ? ASSENTE : `${numero(m / 1000, decimali)} km`);

/** 3725 -> "1:02:05" */
export function tempo(s) {
  if (s == null) return ASSENTE;
  s = Math.round(s);
  const ore = Math.floor(s / 3600), min = Math.floor((s % 3600) / 60), sec = String(s % 60).padStart(2, "0");
  return ore ? `${ore}:${String(min).padStart(2, "0")}:${sec}` : `${min}:${sec}`;
}
/** 3725 -> "1 h 02 min" */
export function durata(s) {
  if (s == null) return ASSENTE;
  const min = Math.round(s / 60), ore = Math.floor(min / 60);
  return ore ? `${numero(ore)} h ${String(min % 60).padStart(2, "0")} min` : `${min} min`;
}
/** Passo o velocità secondo lo sport: {valore, unita} */
export function ritmo(ms, sport) {
  if (!ms) return { valore: ASSENTE, unita: "" };
  if (sport === "corsa" || sport === "cammino") return { valore: tempo(1000 / ms), unita: "/km" };
  if (sport === "nuoto") return { valore: tempo(100 / ms), unita: "/100 m" };
  return { valore: numero(ms * 3.6, 1), unita: tr("km/h") };
}
export const ritmoTesto = (ms, sport) => { const r = ritmo(ms, sport); return `${r.valore} ${r.unita}`.trim(); };

/** Una data "2026-12-27" vale come giorno locale, non UTC. */
export const comeData = (iso) => new Date(iso.length === 10 ? `${iso}T00:00:00` : iso);
export const data = (iso, opzioni = { day: "numeric", month: "short", year: "numeric" }) =>
  iso ? comeData(iso).toLocaleDateString(LOCALE, opzioni) : ASSENTE;
export const ora = (iso) => (iso ? comeData(iso).toLocaleTimeString(LOCALE, { hour: "2-digit", minute: "2-digit" }) : ASSENTE);
export const isoGiorno = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

// --- Mattoni ---------------------------------------------------------------

export const etichettaSport = (sport) => h("span.sport", { style: { "--colore": coloreSport(sport) } }, SPORT[sport] ?? SPORT.altro);

let spiegazioni;
/** Pulsante "?" che apre formula, dati usati e limiti di un indice. */
export function perche(chiave) {
  return h("button.perche", {
    type: "button", "aria-label": tr("Come si calcola"),
    onclick: async (e) => {
      e.preventDefault(); e.stopPropagation();
      try {
        spiegazioni ??= await api("spiegazioni");
      } catch (errore) { return avviso(errore.message); }
      const s = spiegazioni[chiave];
      if (!s) return;
      const finestra = h("dialog", { onclose: () => finestra.remove(), onclick: (ev) => ev.target === finestra && finestra.close() },
        h("h2", s.titolo), h("p.tenue", { style: { marginTop: "8px" } }, s.breve),
        h("dl", [[tr("Formula"), s.formula], [tr("Dati usati"), s.dati], [tr("Limiti"), s.limiti]].map(([t, v]) => h("div", h("dt", t), h("dd", v)))),
        h("button.bottone", { onclick: () => finestra.close() }, tr("Chiudi")));
      document.body.append(finestra);
      finestra.showModal();
    },
  }, "?");
}

/** Ciò che serve solo a chi vuole approfondire: un titolo e una riga che dice che cosa c'è dentro, il resto si apre. */
export const approfondisci = (titolo, sotto, ...dentro) =>
  h("details.approfondisci", h("summary", h("span.titolo-a", titolo), sotto && h("span.tenue", sotto)), h("div.dentro-a", dentro));

/** Porta a una pagina di approfondimento che non sta nel menu. */
export const rimando = (titolo, sotto, href) => h("a.rimando", { href }, h("b", titolo), h("span.tenue", sotto));

/** Riquadro con un numero: misura("Distanza", "42,1", {unita, nota, spiega}) */
export const misura = (etichetta, valore, { unita, nota, spiega } = {}) =>
  h("div.misura", h("span.etichetta", etichetta, spiega && perche(spiega)),
    h("span.numero", valore, unita && valore !== ASSENTE && h("small", unita)), nota && h("span.delta", nota));

/** Interruttore a pulsanti: scelte([["mese","Mese"]], "mese", valore => …) */
export function scelte(voci, attiva, alCambio, etichetta) {
  const el = h("div.scelte", { role: "group", "aria-label": etichetta });
  for (const [valore, testo] of voci) {
    el.append(h("button", {
      type: "button", "aria-pressed": String(valore === attiva),
      onclick: (e) => {
        for (const b of el.children) b.setAttribute("aria-pressed", String(b === e.currentTarget));
        alCambio(valore);
      },
    }, testo));
  }
  return el;
}

/** Come replaceChildren, ma salta ciò che manca e apre gli elenchi. */
export const riempi = (el, ...figli) => el.replaceChildren(...figli.flat(2).filter((x) => x != null && x !== false));
export const vuoto = (titolo, testo, ...azioni) => h("div.vuoto", h("h2", titolo), h("p", testo), azioni);

/** Miniatura SVG di un percorso (campo `miniatura` dell'API). */
export function miniatura(punti, colore, lato = 64) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "-0.06 -0.06 1.12 1.12");
  svg.setAttribute("width", lato); svg.setAttribute("height", lato);
  svg.setAttribute("aria-hidden", "true");
  if (punti?.length) {
    const linea = document.createElementNS(ns, "polyline");
    linea.setAttribute("points", punti.map((p) => p.join(",")).join(" "));
    linea.setAttribute("fill", "none"); linea.setAttribute("stroke", colore);
    linea.setAttribute("stroke-width", "2"); linea.setAttribute("vector-effect", "non-scaling-stroke");
    linea.setAttribute("stroke-linejoin", "round"); linea.setAttribute("stroke-linecap", "round");
    svg.append(linea);
  }
  return svg;
}

// --- Grafici (ECharts) -----------------------------------------------------

/** Opzioni di base coerenti: assi discreti, tooltip leggibile. Unire con ...baseGrafico(). */
export function baseGrafico() {
  const testo = { color: token("testo-2"), fontFamily: tr("Archivo"), fontSize: 12 };
  return {
    animation: !movimentoRidotto, animationDuration: 700, animationEasing: "cubicOut",
    textStyle: testo,
    grid: { left: 8, right: 14, top: 18, bottom: 6, outerBoundsMode: "same", outerBoundsContain: "axisLabel" },
    tooltip: {
      trigger: "axis", confine: true, renderMode: "richText",
      backgroundColor: token("piano-2"), borderColor: token("linea"), padding: [9, 12],
      textStyle: { ...testo, color: token("testo"), fontSize: 13 },
      axisPointer: { type: "line", lineStyle: { color: token("testo-3"), type: "solid", width: 1 } },
    },
  };
}
export const asseX = (altro = {}) => ({
  axisLine: { lineStyle: { color: token("linea") } }, axisTick: { show: false }, splitLine: { show: false },
  axisLabel: { color: token("testo-2"), hideOverlap: true }, ...altro,
});
export const asseY = (altro = {}) => ({
  axisLine: { show: false }, axisTick: { show: false }, splitNumber: 4,
  splitLine: { lineStyle: { color: token("piano-2") } }, axisLabel: { color: token("testo-2") }, ...altro,
});
/** Crea il grafico e lo adatta alla larghezza. Si elimina da solo quando l'elemento esce dalla pagina. */
export function grafico(el, opzioni) {
  const g = echarts.init(el, null, { renderer: "canvas" });
  g.setOption(opzioni);
  const osservatore = new ResizeObserver(() => {
    if (!el.isConnected) { osservatore.disconnect(); g.dispose(); } else g.resize();
  });
  osservatore.observe(el);
  return g;
}
