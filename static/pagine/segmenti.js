// Segmenti personali: elenco, dettaglio (#/segmenti/<id>) e creazione (#/segmenti/nuovo/<attività>/<da_m>/<a_m>).
import {
  ASSENTE, SPORT, api, asseX, asseY, avviso, baseGrafico, coloreSport, comeData, conUnita, data, durata, etichettaSport, grafico, h, km, miniatura, numero, perche,
  ritmo, ritmoTesto, scelte, tempo, token, vuoto, mostraAvviso,
} from "../comune.js";
import { NOTA_MAPPA, comandiMappa, distanza, fonti, limitiDi, percorsoLuminoso, rampa } from "../mappe.js";
import { DISFA, LOCALE, tr } from "../lingua.js";

export const titolo = tr("Segmenti");
export const monta = (el, { params, segnale }) => {
  if (params[0] === "nuovo") return params[1] ? crea(el, params, segnale) : scegliAttivita(el, segnale);
  return params[0] ? dettaglio(el, params[0], segnale) : elenco(el, segnale);
};

const NS = "http://www.w3.org/2000/svg";
const svg = (tag, attributi = {}, ...figli) => {
  const el = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attributi)) if (v != null) el.setAttribute(k, v);
  el.append(...figli);
  return el;
};
const stringi = (v, a, b) => Math.min(b, Math.max(a, v));
const minimo = (sport) => (sport === "bici" ? 400 : 200);
const lungo = (m) => (m == null ? ASSENTE : m < 1000 ? `${numero(m)} m` : km(m, m < 9950 ? 2 : 1));
const percento = (p) => (p == null ? ASSENTE : `${numero(p, 1).replace("-", "−")}%`);
const secondi = (s, d = 1) => (s < 59.95 ? `${numero(s, d)} s` : tempo(s));
const piu = (s) => `+${secondi(s)}`;
const passaggi = (n) => (n === 1 ? tr("1 passaggio") : tr`${numero(n)} passaggi`);
const giorno = (iso) => data(iso, { day: "numeric", month: "short", year: "numeric" });
const attendi = (ms, segnale) => new Promise((ok, no) => {
  if (segnale.aborted) return no(new DOMException("", "AbortError"));
  const t = setTimeout(ok, ms);
  segnale.addEventListener("abort", () => { clearTimeout(t); no(new DOMException("", "AbortError")); }, { once: true });
});
const interrotta = (errore) => errore.name === "AbortError";

/** Ripete la richiesta finché l'app non ha confrontato tutte le tracce; `alPasso` riceve ogni risposta. */
async function finoAllaFine(chiedi, alPasso, segnale) {
  for (;;) {
    const r = await chiedi();
    if (segnale.aborted) return;
    alPasso(r);
    if (!r.in_calcolo) return;
    await attendi(900, segnale);
  }
}

// ============================================================ Pendenza e profili

const RIPIDO = 12; // % a cui il colore è al massimo
/** Quanto è accesa una pendenza: 0..1 in salita, null in discesa. Si ferma prima del quasi bianco, che sembrerebbe il grigio della discesa. */
const forza = (p) => (p == null || p < -1 ? null : 0.2 + stringi(p / RIPIDO, 0, 1) * 0.52);
const tinta = (scala, p) => { const f = forza(p); return f == null ? token("testo-3") : scala(f); };

/** Quota interpolata a `m` metri; `quote` è [[m, quota], …] in ordine. */
function quotaA(quote, m) {
  if (!quote.length || m < quote[0][0] || m > quote.at(-1)[0]) return null;
  let a = 0, b = quote.length - 1;
  while (a < b) { const c = (a + b) >> 1; if (quote[c][0] < m) a = c + 1; else b = c; }
  if (!a) return quote[0][1];
  const [x0, y0] = quote[a - 1], [x1, y1] = quote[a];
  return y0 + ((y1 - y0) * (m - x0)) / (x1 - x0 || 1);
}
/** Pendenza media (%) intorno a `m`, su una finestra che cresce con la lunghezza. */
function pendenzaA(quote, m) {
  if (quote.length < 2) return null;
  const [da, a] = [quote[0][0], quote.at(-1)[0]], largo = stringi((a - da) / 50, 50, 300);
  const x0 = Math.max(da, m - largo / 2), x1 = Math.min(a, m + largo / 2);
  return x1 > x0 ? (100 * (quotaA(quote, x1) - quotaA(quote, x0))) / (x1 - x0) : null;
}
let gradienti = 0;
function gradiente(quote, scala, da, a) {
  const g = svg("linearGradient", { id: `pendenza-${++gradienti}`, x1: 0, x2: 1, y1: 0, y2: 0 });
  for (let i = 0; i <= 80; i++) g.append(svg("stop", { offset: i / 80, "stop-color": tinta(scala, pendenzaA(quote, da + ((a - da) * i) / 80)) }));
  return g;
}
/** Intervallo verticale: un falsopiano non deve sembrare una montagna. */
function ampiezza(quote, metri) {
  const q = quote.map((x) => x[1]), min = Math.min(...q), max = Math.max(...q), largo = Math.max(max - min, 15, metri * 0.018);
  const centro = (min + max) / 2;
  return max - min < largo ? [centro - largo / 2, centro + largo / 2] : [min, max];
}

function profilino(seg, larghezza, altezza) {
  const el = svg("svg", { viewBox: `0 0 ${larghezza} ${altezza}`, class: "profilino", preserveAspectRatio: "none", "aria-hidden": "true" });
  const { quota } = seg;
  if (quota.length < 2) return h("span.profilino.senza", tr("Quota non registrata"));
  const [min, max] = ampiezza(quota, seg.distanza_m), L = quota.at(-1)[0], g = gradiente(quota, rampa(coloreSport(seg.sport)), 0, L);
  const punti = quota.map(([m, q]) => `${((larghezza * m) / L).toFixed(1)},${(altezza - 5 - ((altezza - 9) * (q - min)) / (max - min)).toFixed(1)}`).join("L");
  el.append(svg("defs", {}, g), svg("path", { d: `M0,${altezza}L${punti}L${larghezza},${altezza}Z`, fill: `url(#${g.id})`, opacity: 0.62 }),
    svg("path", { d: `M${punti}`, fill: "none", stroke: `url(#${g.id})`, "stroke-width": 2, "vector-effect": "non-scaling-stroke", "stroke-linejoin": "round" }));
  return el;
}

/** La linea del tratto in un riquadro 0..1, nelle proporzioni vere. */
function forma(linea) {
  const [o, s, e, n] = limitiDi(linea), k = Math.cos((((s + n) / 2) * Math.PI) / 180), lato = Math.max((e - o) * k, n - s) || 1;
  return linea.map(([x, y]) => [0.5 + ((x - (o + e) / 2) * k) / lato, 0.5 - (y - (s + n) / 2) / lato]);
}
function sagoma(seg, lato) {
  const punti = forma(seg.linea), el = miniatura(punti, coloreSport(seg.sport), lato), [x, y] = punti[0];
  el.append(svg("circle", { cx: x, cy: y, r: 4 / lato, fill: token("testo") }));
  return h("span.sagoma", { style: { "--colore": coloreSport(seg.sport) } }, el);
}

const legendaPendenza = (sport) => {
  const scala = rampa(coloreSport(sport));
  return h("div.legenda", h("span", h("i.tacca", { style: { background: token("testo-3") } }), tr("discesa")), h("span", tr("piano"), h("i.scala", { style: { background: `linear-gradient(90deg, ${[0, 3, 6, 9, 12].map((p) => tinta(scala, p)).join(",")})` } }), tr`${RIPIDO}% e oltre`));
};

const PASSI = [5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 5000, 10_000, 20_000];

/**
 * Profilo colorato per pendenza. `scelta` ({da, a, minimo}) aggiunge le due maniglie; `alCambio(da, a, fine)` riceve ogni spostamento.
 */
function profilo({ quote, inizio = 0, fine, sport, altezza = 220, alCursore, scelta, alCambio, bordo = 0 }) {
  const scala = rampa(coloreSport(sport)), conQuota = quote.length > 1, SX = conQuota ? 48 : 14, DX = 14, SOTTO = 26, SOPRA = scelta ? 26 : 12;
  let vista = [inizio, fine], larghezza = 0, tratto = scelta && { da: scelta.da, a: scelta.a }, fermo = null;
  const disegno = svg("svg", { "aria-hidden": "true" }), linea = h("i.mirino", { hidden: true }), punto = h("i.punto", { hidden: true }), fumetto = h("div.fumetto", { hidden: true });
  const el = h("div.profilo", { style: { height: `${altezza}px` } }, disegno, linea, punto, fumetto);
  const aPx = (m) => SX + ((m - vista[0]) / (vista[1] - vista[0])) * (larghezza - SX - DX);
  const daPx = (px) => stringi(vista[0] + ((px - SX) / (larghezza - SX - DX)) * (vista[1] - vista[0]), vista[0], vista[1]);
  let y = () => altezza / 2;

  function disegna() {
    larghezza = el.clientWidth;
    if (!larghezza) return;
    const [x0, x1] = vista, dentro = conQuota ? [[x0, quotaA(quote, x0)], ...quote.filter(([m]) => m > x0 && m < x1), [x1, quotaA(quote, x1)]].filter(([, q]) => q != null) : [];
    disegno.setAttribute("viewBox", `0 0 ${larghezza} ${altezza}`);
    disegno.replaceChildren();
    const testo = (x, yy, t, ancora) => svg("text", { x, y: yy, "text-anchor": ancora, class: "tacche" }, t);
    const piede = altezza - SOTTO;
    if (dentro.length > 1) {
      const [min, max] = ampiezza(dentro, x1 - x0), aria = (max - min) * 0.08, basso = min - aria, alto = max + aria;
      y = (q) => SOPRA + (piede - SOPRA) * (1 - (q - basso) / (alto - basso));
      const passo = PASSI.find((p) => (alto - basso) / p <= 4) ?? 1000;
      for (let q = Math.ceil(basso / passo) * passo; q <= alto; q += passo) {
        if (y(q) < SOPRA + 4) continue;
        disegno.append(svg("line", { x1: SX, x2: larghezza - DX, y1: y(q), y2: y(q), stroke: token("piano-2") }), testo(SX - 8, y(q) + 4, `${numero(q)} m`, "end"));
      }
      const g = gradiente(quote, scala, dentro[0][0], dentro.at(-1)[0]), ogni = Math.max(1, Math.floor(dentro.length / larghezza));
      const punti = dentro.filter((_, i) => i % ogni === 0 || i === dentro.length - 1).map(([m, q]) => `${aPx(m).toFixed(1)},${y(q).toFixed(1)}`).join("L");
      disegno.append(svg("defs", {}, g), svg("path", { d: `M${aPx(dentro[0][0])},${piede}L${punti}L${aPx(dentro.at(-1)[0])},${piede}Z`, fill: `url(#${g.id})`, opacity: 0.72 }),
        svg("path", { d: `M${punti}`, fill: "none", stroke: token("testo"), "stroke-width": 2, "stroke-linejoin": "round" }));
    } else {
      y = () => (SOPRA + piede) / 2;
      disegno.append(svg("line", { x1: SX, x2: larghezza - DX, y1: y(), y2: y(), stroke: coloreSport(sport), "stroke-width": 6, "stroke-linecap": "round" }), testo(larghezza / 2, y() + 30, tr("Quota non registrata"), "middle"));
    }
    const passoX = PASSI.find((p) => p >= 50 && (x1 - x0) / p <= larghezza / 78) ?? 50_000;
    for (let m = Math.ceil((x0 - inizio) / passoX) * passoX; m + inizio <= x1; m += passoX) disegno.append(testo(stringi(aPx(m + inizio), SX + 6, larghezza - DX - 8), altezza - 7, x1 - x0 < 1500 && fine < 2000 ? `${numero(m)} m` : numero(m / 1000, passoX < 100 ? 2 : passoX < 1000 ? 1 : 0) + " km", "middle"));
    mettiScelta();
    cursore(fermo);
  }
  function cursore(m, avvisa) {
    fermo = m;
    const via = m == null || m < vista[0] || m > vista[1] || !larghezza;
    linea.hidden = fumetto.hidden = via;
    const q = via ? null : quotaA(quote, m);
    punto.hidden = q == null;
    if (!via) {
      const x = aPx(m), p = pendenzaA(quote, m);
      linea.style.transform = `translateX(${x}px)`;
      if (q != null) punto.style.transform = `translate(${x}px, ${y(q)}px)`;
      fumetto.replaceChildren(h("b", lungo(m - inizio)), ...(q == null ? [] : [h("span", conUnita(q, "m")), h("span", h("i", { style: { background: tinta(scala, p) } }), percento(p))]));
      const destra = x > larghezza / 2;
      fumetto.style.transform = `translate(${x + (destra ? -12 : 12)}px, 0) translateX(${destra ? "-100%" : "0"})`;
    }
    if (avvisa) alCursore?.(m);
  }

  // --- Maniglie
  let mettiScelta = () => {};
  if (scelta) {
    const [min, max] = [inizio + bordo, fine - bordo];
    const fascia = h("div.fascia"), prima = h("i.fuori"), dopo = h("i.fuori");
    const maniglia = (quale, nome) => h("div.maniglia", { role: "slider", tabindex: 0, "aria-label": nome, "aria-orientation": "horizontal", "data-quale": quale }, h("b", quale === "da" ? tr("Inizio") : tr("Fine")));
    const m1 = maniglia("da", tr("Inizio del tratto")), m2 = maniglia("a", tr("Fine del tratto"));
    el.classList.add("con-maniglie");
    el.append(prima, dopo, fascia, m1, m2);
    const cambia = (da, a, fine_) => {
      tratto = { da, a };
      mettiScelta();
      alCambio(da, a, fine_);
    };
    const sposta = (quale, m, fine_) => {
      m = Math.round(m);
      if (quale === "da") cambia(stringi(m, min, tratto.a - scelta.minimo), tratto.a, fine_);
      else if (quale === "a") cambia(tratto.da, stringi(m, tratto.da + scelta.minimo, max), fine_);
      else { const L = tratto.a - tratto.da, da = stringi(m, min, max - L); cambia(da, da + L, fine_); }
    };
    mettiScelta = () => {
      if (!larghezza) return;
      const [a, b] = [aPx(tratto.da), aPx(tratto.a)], [s, d] = [SX, larghezza - DX];
      const [ca, cb] = [stringi(a, s, d), stringi(b, s, d)];
      fascia.style.left = `${ca}px`; fascia.style.width = `${Math.max(0, cb - ca)}px`;
      prima.style.left = `${s}px`; prima.style.width = `${ca - s}px`;
      dopo.style.left = `${cb}px`; dopo.style.width = `${d - cb}px`;
      for (const [m, x, v] of [[m1, a, tratto.da], [m2, b, tratto.a]]) {
        m.style.transform = `translateX(${x}px)`;
        m.hidden = x < s - 1 || x > d + 1;
        m.setAttribute("aria-valuemin", Math.round(min - inizio)); m.setAttribute("aria-valuemax", Math.round(max - inizio)); m.setAttribute("aria-valuenow", Math.round(v - inizio));
        m.setAttribute("aria-valuetext", lungo(v - inizio));
      }
      el.classList.toggle("stretta", cb - ca < 96);
    };
    let preso = null;
    el.addEventListener("pointerdown", (e) => {
      if (e.button) return;
      const x = e.clientX - el.getBoundingClientRect().left, m = daPx(x);
      const [a, b] = [aPx(tratto.da), aPx(tratto.a)];
      // Le due maniglie possono sovrapporsi: vince la più vicina al dito, non quella disegnata sopra.
      const [vicinaA, vicinaB] = [Math.abs(x - a), Math.abs(x - b)], su = Math.min(vicinaA, vicinaB) <= Math.min(18, Math.max(8, (b - a) / 2));
      const quale = su || x < a || x > b ? (vicinaA <= vicinaB ? "da" : "a") : "tutto";
      preso = { quale, scarto: quale === "tutto" ? m - tratto.da : su ? m - tratto[quale] : 0 };
      el.setPointerCapture(e.pointerId);
      el.classList.add("trascina");
      if (quale !== "tutto") { (quale === "da" ? m1 : m2).focus({ preventScroll: true }); if (!su) sposta(quale, m); }
      e.preventDefault();
    });
    el.addEventListener("pointermove", (e) => { if (preso) { const m = daPx(e.clientX - el.getBoundingClientRect().left); sposta(preso.quale, m - preso.scarto); cursore(preso.quale === "tutto" ? null : tratto[preso.quale], true); } });
    const lascia = () => { if (preso) { preso = null; el.classList.remove("trascina"); cursore(null, true); alCambio(tratto.da, tratto.a, true); } };
    el.addEventListener("pointerup", lascia);
    el.addEventListener("pointercancel", lascia);
    for (const m of [m1, m2]) {
      m.addEventListener("keydown", (e) => {
        const passo = { ArrowLeft: -10, ArrowDown: -10, ArrowRight: 10, ArrowUp: 10, PageDown: -500, PageUp: 500 }[e.key], quale = m.dataset.quale;
        if (!passo && e.key !== "Home" && e.key !== "End") return;
        e.preventDefault();
        sposta(quale, e.key === "Home" ? min : e.key === "End" ? max : tratto[quale] + passo * (e.shiftKey ? 10 : 1), true);
        cursore(tratto[quale], true);
      });
      m.addEventListener("blur", () => cursore(null, true));
    }
  } else {
    el.tabIndex = 0;
    el.setAttribute("role", "img");
    el.setAttribute("aria-label", tr("Profilo altimetrico. Frecce per scorrere."));
    el.addEventListener("keydown", (e) => {
      const verso = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
      if (!verso) return;
      e.preventDefault();
      cursore(stringi((fermo ?? inizio) + (verso * (fine - inizio)) / (e.shiftKey ? 10 : 100), inizio, fine), true);
    });
    el.addEventListener("blur", () => cursore(null, true));
  }
  el.addEventListener("pointermove", (e) => { if (!el.classList.contains("trascina")) cursore(daPx(e.clientX - el.getBoundingClientRect().left), true); });
  el.addEventListener("pointerleave", () => { if (!el.classList.contains("trascina")) cursore(null, true); });
  const osserva = new ResizeObserver(() => (el.isConnected ? el.clientWidth !== larghezza && disegna() : osserva.disconnect()));
  osserva.observe(el);
  return { el, cursore, imposta(da, a) { tratto = { da, a }; mettiScelta(); }, guarda(x0, x1) { vista = [Math.max(inizio, x0), Math.min(fine, x1)]; disegna(); } };
}

// ============================================================ Elenco

async function elenco(el, segnale) {
  const primo = await api("segmenti", { segnale });
  const testa = h("div.testa"), lista = h("div.lista"), proposte = h("section.proposte");
  el.append(testa, lista, proposte);
  let mostrati = primo.segmenti, cerca = null;

  function disegna(r) {
    mostrati = r.segmenti;
    const n = mostrati.reduce((s, x) => s + x.n, 0);
    testa.replaceChildren(
      h("div", h("h1", tr("Segmenti")), mostrati.length
        ? h("p.sommario", tr`${numero(mostrati.length)} ${mostrati.length === 1 ? tr("tratto") : tr("tratti")}, ${passaggi(n)}. Ogni uscita nuova si aggiunge da sola. `, perche("segmenti"))
        : h("p.sommario", tr("Scegli un pezzo di strada: l'app ritrova tutte le volte che ci passi e mette in fila i tempi. "), perche("segmenti"))),
      h("a.bottone.primario", { href: "#/segmenti/nuovo" }, tr("Crea un segmento")));
    lista.replaceChildren(...mostrati.map(riga));
    lista.hidden = !mostrati.length;
    if (r.in_calcolo) testa.firstChild.append(h("p.tenue.piccolo", { role: "status" }, tr`Sto confrontando ancora ${numero(r.in_calcolo)} tracce: i numeri sono provvisori.`));
  }

  async function suggerisci() {
    cerca?.abort();
    const mio = (cerca = new AbortController());
    segnale.addEventListener("abort", () => mio.abort(), { once: true });
    try {
      await finoAllaFine(() => api("segmenti/suggeriti", { segnale: mio.signal }), (r) => {
        if (mio.signal.aborted) return;
        // Finché manca qualche traccia l'elenco cambierebbe sotto le dita: si mostra solo alla fine.
        if (r.in_calcolo) { proposte.replaceChildren(h("p.tenue", { role: "status" }, tr("Cerco le salite e i tratti che ripeti di più…"))); return; }
        mostraProposte(r.suggeriti);
      }, mio.signal);
    } catch (errore) { if (!interrotta(errore)) proposte.replaceChildren(h("p.tenue", errore.message)); }
  }

  async function mostraProposte(voci) {
    if (!voci.length) {
      proposte.replaceChildren();
      if (mostrati.length) return;
      const { attivita } = await api("attivita", { segnale });
      if (segnale.aborted) return;
      const conMappa = attivita.some((a) => a.miniatura);
      proposte.replaceChildren(conMappa
        ? vuoto(tr("Il primo tratto lo scegli tu"), tr("Una salita, un viale, il giro del parco: apri un'uscita, segna inizio e fine e guarda quante volte l'hai già percorso."), h("a.bottone.primario", { href: "#/segmenti/nuovo" }, tr("Scegli un'uscita")))
        : vuoto(attivita.length ? tr("Servono uscite con il GPS") : tr("Ancora nessuna uscita"), attivita.length
          ? tr("I segmenti si riconoscono dal percorso sulla mappa. Appena c'è una traccia GPS, qui compaiono le salite e i tratti da misurare.")
          : tr("Premi Aggiorna in alto a destra per scaricare le attività da Garmin.")));
      return;
    }
    // Senza segmenti la prima proposta diventa la copertina della pagina.
    const [prima, ...altre] = voci, copertina = !mostrati.length;
    proposte.replaceChildren(...(copertina ? [grande(prima)] : []),
      ...((copertina ? altre : voci).length ? [h("h2", copertina ? tr("Altri tratti dalle tue uscite") : tr("Tratti dalle tue uscite")), h("div.carte", (copertina ? altre : voci).map(carta))] : []));
  }
  const bottoni = (p) => [
    h("button.bottone.primario", { type: "button", "aria-label": tr`Aggiungi ${p.nome}`, onclick: (e) => aggiungi(p, e.currentTarget) }, tr("Aggiungi")),
    h("a.bottone", { href: `#/segmenti/nuovo/${p.attivita_id}/${Math.round(p.da_m)}/${Math.round(p.a_m)}`, "aria-label": tr`Modifica ${p.nome} prima di aggiungerlo` }, tr("Modifica"))];
  const misure = (p) => [lungo(p.distanza_m), p.pendenza != null && Math.abs(p.pendenza) >= 1 && percento(p.pendenza)].filter(Boolean).join(p.pendenza < 0 ? tr(" in discesa al ") : tr(" al ")).replace(" −", " ");
  const grande = (p) => h("article.copertina", { style: { "--colore": coloreSport(p.sport) } },
    h("div.racconto", h("p.tenue", etichettaSport(p.sport), h("span", p.motivo)), h("h2", p.nome), h("p.frase", p.n > 1 ? tr`${misure(p)}: ci sono già ${numero(p.n)} tempi da mettere in fila.` : tr`${misure(p)}: il primo tempo c'è già, il prossimo sarà una sfida.`), h("div.azioni", bottoni(p))),
    sagoma(p, 220), profilino(p, 1000, 150));
  const carta = (p) => h("article.carta", sagoma(p, 72), h("div.testo", h("strong", p.nome), h("span.tenue", [misure(p), p.motivo].join(", "))), profilino(p, 300, 46), h("div.azioni", bottoni(p)));

  async function aggiungi(p, bottone) {
    bottone.disabled = true;
    try {
      const { id } = await api("segmenti", { metodo: "POST", dati: { nome: p.nome, attivita_id: p.attivita_id, da_m: p.da_m, a_m: p.a_m } });
      if (segnale.aborted) return;
      disegna(await api("segmenti", { segnale }));
      const nuova = lista.querySelector(`[data-id="${id}"]`);
      nuova?.classList.add("nuova");
      nuova?.focus({ preventScroll: true });
      nuova?.scrollIntoView({ block: "center", behavior: "smooth" });
      avviso(tr("Segmento aggiunto. Aprilo per dargli un altro nome."));
      suggerisci();
    } catch (errore) { if (!interrotta(errore)) { bottone.disabled = false; avviso(errore.message); } }
  }

  disegna(primo);
  proposte.append(h("p.tenue", { role: "status" }, tr("Cerco le salite e i tratti che ripeti di più…")));
  suggerisci();
  if (primo.in_calcolo) finoAllaFine(() => api("segmenti", { segnale }), disegna, segnale).catch((errore) => { if (!interrotta(errore)) avviso(errore.message); });
  return () => cerca?.abort();
}

function riga(s) {
  const { migliore: m, ultimo: u } = s;
  return h("a.riga", { href: `#/segmenti/${s.id}`, "data-id": s.id, style: { "--colore": coloreSport(s.sport) } },
    sagoma(s, 76),
    h("span.chi", h("strong", s.nome), h("span.tenue", etichettaSport(s.sport), h("span", lungo(s.distanza_m)), s.pendenza != null && h("span", percento(s.pendenza)))),
    profilino(s, 220, 50),
    h("span.dato.migliore", h("small", tr("Migliore")), h("b", m ? tempo(m.tempo_s) : ASSENTE), h("small", m ? giorno(m.data) : "")),
    h("span.dato.ultimo", h("small", tr("Ultimo")), h("b", !u ? ASSENTE : s.n > 1 && u.posizione === 1 ? h("span.primo", tr("Il migliore")) : s.n > 1 ? piu(u.distacco_s) : tempo(u.tempo_s)), h("small", u ? `${giorno(u.data)}${s.n > 1 ? tr`, ${u.posizione}º su ${numero(s.n)}` : ""}` : "")),
    h("span.dato.volte", puntini(s), h("small", passaggi(s.n))));
}

/** I tempi dal primo all'ultimo passaggio: più in alto, più veloce. */
function puntini(s) {
  const W = 120, H = 34, ultimi = s.storia.slice(-60), tempi = ultimi.map((x) => x[1]), min = Math.min(...tempi), max = Math.max(...tempi);
  const el = svg("svg", { viewBox: `0 0 ${W} ${H}`, class: "puntini", "aria-hidden": "true" });
  ultimi.forEach(([, t], i) => {
    const primo = t === s.migliore.tempo_s;
    el.append(svg("circle", { cx: ultimi.length > 1 ? 5 + ((W - 10) * i) / (ultimi.length - 1) : W / 2, cy: max > min ? 5 + ((H - 10) * (t - min)) / (max - min) : H / 2, r: primo ? 4 : ultimi.length > 24 ? 1.8 : 2.6, fill: primo ? token("accento") : coloreSport(s.sport) }));
  });
  return el;
}

// ============================================================ Dettaglio

/** Punti fitti lungo la linea semplificata, con i metri dal traguardo di partenza. */
function infittisci(linea, L) {
  const strada = [0];
  for (let i = 1; i < linea.length; i++) strada.push(strada[i - 1] + distanza(linea[i - 1], linea[i]));
  const totale = strada.at(-1) || 1, N = 240, lng = [], lat = [], metri = [];
  for (let k = 0, i = 1; k <= N; k++) {
    const d = (totale * k) / N;
    while (i < linea.length - 1 && strada[i] < d) i++;
    const q = stringi((d - strada[i - 1]) / (strada[i] - strada[i - 1] || 1), 0, 1);
    lng.push(linea[i - 1][0] + q * (linea[i][0] - linea[i - 1][0])); lat.push(linea[i - 1][1] + q * (linea[i][1] - linea[i - 1][1]));
    metri.push((L * k) / N);
  }
  return { lng, lat, metri };
}

async function dettaglio(el, id, segnale) {
  let s;
  try { s = await api(`segmenti/${encodeURIComponent(id)}`, { segnale }); } catch (errore) {
    if (interrotta(errore) || errore.message !== tr("Non trovato.")) throw errore;
    el.append(h("h1", tr("Segmenti")), vuoto(tr("Questo segmento non c'è più"), tr("Forse è stato eliminato."), h("a.bottone.primario", { href: "#/segmenti" }, tr("Tutti i segmenti"))));
    return null;
  }
  const colore = coloreSport(s.sport), fitti = infittisci(s.linea, s.distanza_m), pulizie = [larghezzaPiena(el)];
  el.style.setProperty("--colore", colore);
  document.title = tr`${s.nome} · I miei allenamenti`;

  const nome = h("div.nome"), tela = h("div.tela"), palco = h("div.palco", tela, h("div.velo"));
  const primato = h("div.primato"), cifre = h("div.cifre"), corpo = h("div.corpo"), stato = h("p.tenue.piccolo", { role: "status", hidden: true });
  function mostraNome() {
    nome.replaceChildren(h("h1", s.nome), h("p", etichettaSport(s.sport), h("span", tr("Preso da "), h("a", { href: `#/attivita/${s.attivita_id}` }, tr("questa uscita")))),
      h("div.azioni", h("button.bottone", { type: "button", onclick: rinomina }, tr("Rinomina")), h("button.bottone", { type: "button", onclick: togli }, tr("Elimina"))));
  }
  function rinomina() {
    const campo = h("input.campo", { value: s.nome, maxlength: 80, required: true, "aria-label": tr("Nome del segmento") });
    const annulla = () => { mostraNome(); nome.querySelector("button").focus(); };
    nome.replaceChildren(h("form", {
      onsubmit: async (e) => {
        e.preventDefault();
        try {
          s.nome = (await api(`segmenti/${s.id}`, { metodo: "PATCH", dati: { nome: campo.value } })).nome;
          document.title = tr`${s.nome} · I miei allenamenti`;
          annulla();
        } catch (errore) { avviso(errore.message); campo.focus(); }
      },
      onkeydown: (e) => { if (e.key === "Escape") annulla(); },
    }, campo, h("button.bottone.primario", { type: "submit" }, tr("Salva")), h("button.bottone", { type: "button", onclick: annulla }, tr("Annulla"))));
    campo.focus(); campo.select();
  }
  async function togli(e) {
    e.currentTarget.disabled = true;
    try {
      await api(`segmenti/${s.id}`, { metodo: "DELETE" });
      conAnnulla(s);
      location.hash = "#/segmenti";
    } catch (errore) { avviso(errore.message); mostraNome(); }
  }

  let percorso, disegnato = "";
  const lungoTratto = profilo({ quote: s.quota, fine: s.distanza_m, sport: s.sport, altezza: s.quota.length < 2 ? 120 : innerWidth < 760 ? 170 : 230,
    alCursore: (m) => percorso?.cursore(m == null ? null : Math.round((240 * m) / s.distanza_m)) });
  function mostraTempi() {
    const m = s.passaggi[0], ripetuti = s.passaggi.length > 1;
    const cifra = (valore, unita, etichetta) => h("div.cifra", h("span.numero", valore, unita && valore !== ASSENTE && h("small", unita)), h("span.etichetta", etichetta));
    const [d, unita] = s.distanza_m < 1000 ? [numero(s.distanza_m), "m"] : [numero(s.distanza_m / 1000, 2), "km"], r = ritmo(m?.velocita_ms, s.sport);
    primato.replaceChildren(...(m ? [h("span.etichetta", ripetuti ? tr("Il tuo tempo migliore") : tr("Il primo tempo")), h("span.numerone", tempo(m.tempo_s)), h("span", h("a", { href: `#/attivita/${m.attivita_id}` }, giorno(m.data)), `, ${r.valore} ${r.unita}`)] : []));
    const ripida = s.quota.length > 1 ? Math.max(...fitti.metri.map((x) => pendenzaA(s.quota, x))) : null;
    cifre.replaceChildren(cifra(d, unita, tr("Lunghezza")), cifra(s.pendenza == null ? ASSENTE : numero(s.pendenza, 1).replace("-", "−"), "%", tr("Pendenza media")),
      ...(ripida >= 2 ? [cifra(numero(ripida, 0), "%", tr("Punto più ripido"))] : []), cifra(s.dislivello_m == null ? ASSENTE : numero(s.dislivello_m), "m", tr("Salita")), cifra(numero(s.n), "", s.n === 1 ? tr("Passaggio") : tr("Passaggi")));
    stato.hidden = !s.in_calcolo;
    stato.textContent = tr`Sto confrontando ancora ${numero(s.in_calcolo)} tracce: la classifica è provvisoria.`;
    // Durante i calcoli si ridisegna solo se è arrivato qualcosa di nuovo.
    const impronta = s.passaggi.map((p) => [p.attivita_id, p.tempo_s]).join();
    if (impronta === disegnato && corpo.children.length) return;
    disegnato = impronta;
    corpo.replaceChildren(...(ripetuti ? [andamento(s, colore)] : []), classifica(s));
  }
  mostraNome(); mostraTempi();
  palco.append(h("nav.sopra", { "aria-label": tr("Segmenti") }, h("a.bottone", { href: "#/segmenti" }, tr("Tutti i segmenti"))), h("div.piede", nome, primato), h("div.fonti-riga", fonti()));
  el.append(palco, cifre, stato, h("section.scheda", h("header", h("h2", tr("Profilo")), s.quota.length > 1 && legendaPendenza(s.sport)), lungoTratto.el), corpo, h("p.tenue.piccolo.nota", NOTA_MAPPA));

  percorsoLuminoso(tela, { lng: fitti.lng, lat: fitti.lat, colore, segnale, alPassaggio: (i) => lungoTratto.cursore(i == null ? null : fitti.metri[i]) }).then((p) => {
    if (!p) return;
    if (segnale.aborted) return p.libera();
    percorso = p;
    p.colora(s.quota.length > 1 ? fitti.metri.map((m) => forza(pendenzaA(s.quota, m))) : null);
    p.entra();
    if (p.mappa) palco.append(comandiMappa(p.mappa)); else palco.classList.add("senza-webgl");
  }).catch((errore) => { if (!segnale.aborted) { console.warn(errore); tela.append(h("p.tenue.nota-tela", tr("La mappa non si è aperta. Il resto della pagina funziona."))); } });
  if (s.in_calcolo) finoAllaFine(() => api(`segmenti/${s.id}`, { segnale }), (r) => { s = { ...r, nome: s.nome }; mostraTempi(); }, segnale).catch((errore) => { if (!interrotta(errore)) avviso(errore.message); });
  return () => { percorso?.libera(); pulizie.forEach((f) => f()); };
}

/** Avviso con «Annulla»: resta visibile anche dopo il cambio di pagina. */
function conAnnulla(s) {
  const el = h("div", { style: { display: "flex", alignItems: "center", gap: "16px" } }, h("span", tr`«${s.nome}» eliminato.`), h("button.bottone", {
    type: "button", onclick: async (e) => {
      e.currentTarget.disabled = true;
      clearTimeout(scadenza);
      try {
        const { id } = await api("segmenti", { metodo: "POST", dati: { ripristina: s.id, nome: s.nome, attivita_id: s.attivita_id, da_m: s.da_m, a_m: s.a_m } });
        el.remove();
        location.hash = `#/segmenti/${id}`;
      } catch (errore) { el.remove(); avviso(errore.message); }
    },
  }, DISFA));
  mostraAvviso(el);
  const scadenza = setTimeout(() => el.remove(), 12_000);
}

function andamento(s, colore) {
  const tela = h("div.andamento", { role: "img", "aria-label": tr("Tempo di ogni passaggio nel tempo; gli stessi valori sono nella classifica qui sotto.") });
  const uscite = [...s.passaggi].sort((a, b) => (a.inizio === b.inizio ? a.inizio_s - b.inizio_s : a.inizio < b.inizio ? -1 : 1)), primo = s.passaggi[0];
  const v = uscite.map((p) => p.tempo_s), min = Math.min(...v), max = Math.max(...v), aria = Math.max((max - min) * 0.12, min * 0.01, 2);
  const passo = [2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600].find((p) => (max - min + 2 * aria) / p <= 5) ?? 7200;
  const basso = Math.floor((min - aria) / passo) * passo, alto = Math.ceil((max + aria) / passo) * passo, tempi = uscite.map((p) => comeData(p.inizio).getTime() + p.inizio_s * 1000);
  const prima = uscite[0], ampio = Math.max(tempi.at(-1) - tempi[0], 60_000), x0 = tempi[0] - ampio * 0.02, x1 = tempi.at(-1) + ampio * 0.02;
  const sotto = primo === prima ? tr("Il primo passaggio è ancora il più veloce.") : tr`Dal primo passaggio al migliore: ${secondi(prima.tempo_s - primo.tempo_s, prima.tempo_s - primo.tempo_s < 10 ? 1 : 0)} in meno.`;
  requestAnimationFrame(() => {
    if (!tela.isConnected) return;
    const b = baseGrafico(), g = grafico(tela, {
      ...b, grid: { left: 54, right: 20, top: 16, bottom: 26, outerBoundsMode: "none" },
      tooltip: { ...b.tooltip, trigger: "item", formatter: ({ dataIndex: i }) => { const p = uscite[i]; return [`${tempo(p.tempo_s)}${p === primo ? tr(", il migliore") : `, ${piu(p.tempo_s - primo.tempo_s)}`}`, p.nome, giorno(p.data), p.fc_media && `FC ${numero(p.fc_media)} bpm`].filter(Boolean).join("\n"); } },
      xAxis: asseX({ type: "value", min: x0, max: x1, axisLabel: { color: token("testo-2"), hideOverlap: true, ...tacche(x0, x1, tela.clientWidth) } }),
      yAxis: asseY({ type: "value", inverse: true, min: basso, max: alto, interval: passo, axisLabel: { color: token("testo-2"), formatter: tempo } }),
      series: [{ type: "line", symbol: "circle", cursor: "pointer", lineStyle: { color: colore, width: 2, opacity: 0.4 }, data: uscite.map((p, i) => ({ value: [tempi[i], p.tempo_s], symbolSize: p === primo ? 16 : 10,
        itemStyle: { color: p === primo ? token("accento") : colore, borderColor: token("piano"), borderWidth: 2 } })) }],
    });
    g.on("click", ({ dataIndex }) => { location.hash = `#/attivita/${uscite[dataIndex].attivita_id}`; });
  });
  return h("section.scheda", h("header", h("h2", tr("I tempi, uno dopo l'altro")), h("span.tenue.piccolo", tr("Più in alto, più veloce"))), h("p.tenue.sotto", h("i.pallino"), sotto), tela);
}

/** Date tonde e a distanza regolare per l'asse dei tempi: ore, giorni o mesi secondo quanto è lungo lo storico. */
function tacche(x0, x1, largo) {
  const giorni = (x1 - x0) / 864e5, quante = Math.max(3, Math.floor(largo / 95)), valori = [];
  if (giorni < 3) {
    const passo = (x1 - x0) / Math.min(4, quante);
    for (let k = 0.5; x0 + k * passo < x1; k++) valori.push(x0 + k * passo);
    return { customValues: valori, formatter: (x) => new Date(x).toLocaleTimeString(LOCALE, { hour: "2-digit", minute: "2-digit" }) };
  }
  if (giorni < 62) {
    const passo = [1, 2, 7, 14].find((p) => giorni / p <= quante) ?? 28, g = new Date(x0);
    g.setHours(0, 0, 0, 0);
    for (g.setDate(g.getDate() + 1); g < x1; g.setDate(g.getDate() + passo)) valori.push(+g);
    return { customValues: valori, formatter: (x) => new Date(x).toLocaleDateString(LOCALE, { day: "numeric", month: "short" }) };
  }
  const passo = [1, 2, 3, 6, 12].find((p) => giorni / 30.4 / p <= quante) ?? 24, g = new Date(x0);
  for (g.setHours(0, 0, 0, 0), g.setMonth(g.getMonth() + 1, 1); g < x1; g.setMonth(g.getMonth() + 1)) if (g.getMonth() % Math.min(passo, 12) === 0 && (passo < 24 || g.getFullYear() % 2 === 0)) valori.push(+g);
  return { customValues: valori, formatter: (x) => new Date(x).toLocaleDateString(LOCALE, { month: "short", year: "2-digit" }) };
}

const VISIBILI = 12;
function classifica(s) {
  const righe = s.passaggi, primo = righe[0], uscite = [...new Map(righe.map((p) => [p.attivita_id, p])).values()], tetto = Math.max(1, righe.at(-1)?.tempo_s - primo?.tempo_s);
  if (!righe.length) return h("section.scheda", h("h2", tr("Classifica")), h("p.tenue", s.in_calcolo ? tr("Sto cercando i passaggi…") : tr("Nessuna delle uscite scaricate passa da qui.")));
  const conFc = righe.some((p) => p.fc_media), conPotenza = righe.some((p) => p.potenza_w), corpo = h("div.passaggi");
  let contro = primo.attivita_id, tutti = false;
  // Più passaggi nella stessa uscita: si distinguono con il numero, in ordine di tempo.
  const giri = Map.groupBy(righe, (p) => p.attivita_id);
  for (const g of giri.values()) [...g].sort((a, b) => a.inizio_s - b.inizio_s).forEach((p, i) => { p.giro = g.length > 1 ? i + 1 : null; });
  const disegna = () => corpo.replaceChildren(...(tutti ? righe : righe.slice(0, VISIBILI)).map((p) => {
    const scarto = p.tempo_s - primo.tempo_s;
    return h("div.passaggio", { class: p.posizione === 1 ? "primo" : "" },
      h("a.vai", { href: `#/attivita/${p.attivita_id}` },
        h("span.posto", `${p.posizione}`), h("b.tempo", tempo(p.tempo_s)),
        h("span.scarto", h("i", { style: { width: `calc((100% - 70px) * ${(scarto / tetto).toFixed(3)})` } }), h("span", scarto > 0 ? piu(scarto) : "")),
        h("span.quando", h("span", giorno(p.data)), h("small", p.giro ? tr`${p.nome}, passaggio ${p.giro}` : p.nome)),
        h("span.num", ritmoTesto(p.velocita_ms, s.sport)), conFc && h("span.num", conUnita(p.fc_media, "bpm")), conPotenza && h("span.num", conUnita(p.potenza_w, "W"))),
      uscite.length > 1 && (p.attivita_id === contro ? h("span.riferimento", tr("Riferimento")) : h("a.bottone", { href: `#/sfida/${contro}/${p.attivita_id}`, "aria-label": tr`Sfida: ${giorno(p.data)}, ${tempo(p.tempo_s)}` }, tr("Sfida"))));
  }));
  const altri = righe.length > VISIBILI && h("button.bottone.altri", { type: "button", onclick: (e) => { tutti = !tutti; e.currentTarget.textContent = tutti ? tr("Mostra meno") : tr`Mostra tutti i ${numero(righe.length)}`; disegna(); } }, tr`Mostra tutti i ${numero(righe.length)}`);
  disegna();
  return h("section.scheda.classifica", { class: [conFc && "con-fc", conPotenza && "con-potenza", uscite.length < 2 && "sola"].filter(Boolean).join(" ") },
    h("header", h("h2", tr("Classifica")), perche("segmenti"), uscite.length > 1 && h("label.contro", tr("Sfida contro"), h("select.campo", { onchange: (e) => { contro = +e.target.value; disegna(); } },
      uscite.sort((a, b) => a.posizione - b.posizione).map((p) => h("option", { value: p.attivita_id }, `${tempo(giri.get(p.attivita_id)[0].tempo_s)}, ${giorno(p.data)}${p.attivita_id === primo.attivita_id ? tr(" (migliore)") : ""}`))))),
    corpo, altri, uscite.length < 2 && h("p.tenue.piccolo", righe.length > 1 ? tr("Tutti i passaggi sono della stessa uscita: per una sfida ne serve un'altra.") : tr("Per ora c'è un solo passaggio: dalla prossima volta qui si vedono i distacchi.")));
}

function larghezzaPiena(el) {
  const misura = () => el.style.setProperty("--largo", `${document.documentElement.clientWidth}px`);
  misura();
  const o = new ResizeObserver(misura);
  o.observe(document.documentElement);
  return () => o.disconnect();
}

// ============================================================ Creazione: scelta dell'uscita

async function scegliAttivita(el, segnale) {
  const { attivita } = await api("attivita", { segnale }), adatte = attivita.filter((a) => a.miniatura && a.distanza_m >= minimo(a.sport));
  el.append(h("a.indietro", { href: "#/segmenti" }, tr("Tutti i segmenti")), h("h1", tr("Da quale uscita?")));
  if (!adatte.length) {
    el.append(vuoto(tr("Servono uscite con il GPS"), attivita.length ? tr("Nessuna delle uscite scaricate ha un percorso sulla mappa.") : tr("Premi Aggiorna in alto a destra per scaricare le attività da Garmin.")));
    return null;
  }
  const semplice = (t) => t.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase(), griglia = h("div.uscite"), sport = Object.keys(SPORT).filter((x) => adatte.some((a) => a.sport === x));
  for (const a of adatte) a.cerca = semplice(`${a.nome} ${data(a.inizio, { day: "numeric", month: "long", year: "numeric" })}`);
  let testo = "", quale = "", quante = 24;
  const altre = h("button.bottone.altri", { type: "button", onclick: () => { quante += 24; disegna(); } }, tr("Mostra altre uscite"));
  function disegna() {
    const parole = semplice(testo).split(/\s+/).filter(Boolean), scelte_ = adatte.filter((a) => (!quale || a.sport === quale) && parole.every((p) => a.cerca.includes(p)));
    griglia.replaceChildren(...(scelte_.length ? scelte_.slice(0, quante).map((a) => h("a.uscita", { href: `#/segmenti/nuovo/${a.id}`, style: { "--colore": coloreSport(a.sport) } },
      h("span.sagoma", miniatura(a.miniatura, coloreSport(a.sport), 64)), h("span.testo", h("strong", a.nome), h("span.tenue", giorno(a.inizio)), h("span.tenue", `${km(a.distanza_m, 1)}${a.dislivello_m ? tr`, ${numero(a.dislivello_m)} m di salita` : ""}`)))) : [h("p.tenue", tr("Nessuna uscita con questi filtri."))]));
    altre.hidden = scelte_.length <= quante;
  }
  el.append(h("p.sommario", tr("Poi segni inizio e fine del tratto sulla mappa o sul profilo.")),
    h("div.filtri", { role: "search" }, h("input.campo", { type: "search", placeholder: tr("Cerca per nome o data"), "aria-label": tr("Cerca per nome o data"), oninput: (e) => { testo = e.target.value; quante = 24; disegna(); } }),
      sport.length > 1 && scelte([["", tr("Tutti")], ...sport.map((x) => [x, SPORT[x]])], "", (v) => { quale = v; quante = 24; disegna(); }, tr("Sport"))), griglia, altre);
  disegna();
  return null;
}

// ============================================================ Creazione: inizio e fine

const BORDO = 30; // m esclusi a inizio e fine attività, come nell'API

async function crea(el, [, id, da0, a0], segnale) {
  const a = await api(`attivita/${encodeURIComponent(id)}`, { segnale });
  const F = a.flussi ?? {}, indici = (F.lat ?? []).flatMap((v, i) => (v != null && F.lng?.[i] != null ? [i] : [])), colore = coloreSport(a.sport);
  el.style.setProperty("--colore", colore);
  const senza = (titolo_, testo) => { el.append(h("a.indietro", { href: "#/segmenti/nuovo" }, tr("Scegli un'altra uscita")), h("h1", tr("Nuovo segmento")), vuoto(titolo_, testo, h("a.bottone.primario", { href: "#/segmenti/nuovo" }, tr("Scegli un'altra uscita")))); return null; };
  if (indici.length < 3) return senza(tr("Qui manca il percorso"), tr("Questa attività non ha una traccia GPS: per un segmento serve un'uscita con la mappa."));

  // Metri percorsi in ogni punto con GPS; senza il flusso distanza si misurano sulla linea.
  const lng = indici.map((i) => F.lng[i]), lat = indici.map((i) => F.lat[i]), metri = [];
  let passo = 0;
  indici.forEach((i, k) => {
    if (F.dist?.some((v) => v != null)) passo = Math.max(passo, F.dist[i] ?? passo);
    else if (k) passo += distanza([lng[k - 1], lat[k - 1]], [lng[k], lat[k]]);
    metri.push(passo);
  });
  const inizio = metri[0], fine = metri.at(-1), MIN = minimo(a.sport);
  if (fine - inizio < MIN + 2 * BORDO) return senza(tr("Uscita troppo corta"), tr`Un segmento misura almeno ${MIN} m, senza contare i primi e gli ultimi ${BORDO} m dell'attività.`);
  const quote = quoteLisce(indici.map((i, k) => [metri[k], F.quota?.[i]]).filter(([, q]) => q != null), fine - inizio);

  const valido = (v) => (v != null && v !== "" && Number.isFinite(+v) ? +v : null), centro = (inizio + fine) / 2, meta = stringi((fine - inizio) / 6, MIN / 2 + 1, a.sport === "bici" ? 1500 : 500);
  let da = valido(da0) ?? centro - meta, aa = valido(a0) ?? centro + meta;
  if (aa < da) [da, aa] = [aa, da];
  da = Math.round(stringi(da, inizio + BORDO, fine - BORDO - MIN)); aa = Math.round(stringi(aa, da + MIN, fine - BORDO));

  const indiceVicino = (m) => { let x = 0, y = metri.length - 1; while (x < y) { const c = (x + y) >> 1; if (metri[c] < m) x = c + 1; else y = c; } return x && m - metri[x - 1] < metri[x] - m ? x - 1 : x; };
  const puntoA = (m) => { const i = Math.max(1, indiceVicino(m)), j = metri[i] < m && i < metri.length - 1 ? i + 1 : i, q = stringi((m - metri[j - 1]) / (metri[j] - metri[j - 1] || 1), 0, 1); return [lng[j - 1] + q * (lng[j] - lng[j - 1]), lat[j - 1] + q * (lat[j] - lat[j - 1])]; };

  const misure = h("p.misure"), risultato = h("div.risultato", { "aria-live": "polite" }), tela = h("div.tela"), riquadro = h("div.mappa", tela, h("div.fonti-riga", fonti()));
  let nomeToccato = false, percorso, segni, ingrandito = false, richiesta = 0, interruttore;
  const nomeProposto = () => { const p = quote.length > 1 ? (100 * (quotaA(quote, aa) - quotaA(quote, da))) / (aa - da) : 0; return tr`${(a.nome ?? SPORT[a.sport]).slice(0, 50)}, ${p >= 3 ? tr("salita ") : ""}dal km ${numero((da - inizio) / 1000, 1)}`; };
  const campo = h("input.campo", { maxlength: 80, required: true, id: "nome-segmento", value: nomeProposto(), oninput: () => { nomeToccato = true; } });
  const salva = h("button.bottone.primario", { type: "submit", disabled: true }, tr("Salva il segmento"));
  const p = profilo({ quote, inizio, fine, sport: a.sport, altezza: innerWidth < 760 ? 180 : 210, bordo: BORDO, scelta: { da, a: aa, minimo: MIN },
    alCursore: (m) => percorso?.cursore(m == null ? null : indiceVicino(m)), alCambio: (x, y, finito) => cambia(x, y, "profilo", finito) });
  const cambiaZoom = () => { ingrandito = !ingrandito; zoom.textContent = ingrandito ? tr("Vedi tutta l'uscita") : tr("Ingrandisci il tratto"); guarda(); };
  const zoom = h("button.bottone", { type: "button", onclick: cambiaZoom }, tr("Ingrandisci il tratto"));
  let vista = [inizio, fine];
  const guarda = () => { const m = Math.max((aa - da) * 0.35, 150); vista = ingrandito ? [Math.max(inizio, da - m), Math.min(fine, aa + m)] : [inizio, fine]; p.guarda(...vista); };
  // Ingrandito: si reinquadra solo quando una maniglia arriva al bordo o il tratto è diventato piccolo.
  const riguarda = () => { const L = vista[1] - vista[0], orlo = L * 0.06; if ((da < vista[0] + orlo && vista[0] > inizio) || (aa > vista[1] - orlo && vista[1] < fine) || aa - da < L * 0.25) guarda(); };

  function cambia(x, y, chi, finito = true) {
    const nuovo = x !== da || y !== aa;
    da = x; aa = y;
    if (chi !== "profilo") p.imposta(da, aa);
    segni?.forEach((s, k) => { if (chi !== `segno${k}`) s.setLngLat(puntoA(k ? aa : da)); });
    percorso?.tratto(indiceVicino(da), indiceVicino(aa));
    mostraMisure();
    if (!nomeToccato) campo.value = nomeProposto();
    if (ingrandito && finito) riguarda();
    if (nuovo) { salva.disabled = true; risultato.classList.add("attesa"); cerca(finito ? 250 : 600); }
  }
  function mostraMisure() {
    const q0 = quotaA(quote, da), q1 = quotaA(quote, aa);
    misure.replaceChildren(...[[lungo(aa - da), "lunghezza"], q0 != null && q1 != null && [percento((100 * (q1 - q0)) / (aa - da)), tr("pendenza media")], [`${numero((da - inizio) / 1000, 2)} – ${numero((aa - inizio) / 1000, 2)}`, tr("dal km al km")]].filter(Boolean).map(([v, n]) => h("span", h("b", v), h("small", n))));
  }

  // --- Anteprima: una sola ricerca in corso, e vale solo l'ultima.
  let ritardo;
  function cerca(ms) {
    clearTimeout(ritardo);
    interruttore?.abort();
    const mio = ++richiesta, dopo = async () => {
      interruttore = new AbortController();
      const s = interruttore.signal;
      try {
        await finoAllaFine(() => api("segmenti/anteprima", { metodo: "POST", dati: { attivita_id: a.id, da_m: da, a_m: aa }, segnale: s }), (r) => { if (mio === richiesta) mostraAnteprima(r); }, s);
      } catch (errore) {
        if (interrotta(errore) || mio !== richiesta || segnale.aborted) return;
        risultato.classList.remove("attesa");
        risultato.replaceChildren(h("p.errore", errore.message));
      }
    };
    ritardo = setTimeout(dopo, ms);
  }
  function mostraAnteprima(r) {
    risultato.classList.remove("attesa");
    salva.disabled = false;
    const altri = r.passaggi.slice(0, 6), tetto = Math.max(1, altri.at(-1)?.tempo_s - r.passaggi[0]?.tempo_s);
    risultato.replaceChildren(h("p.quanti", h("span.numero", numero(r.n)), h("span", r.n === 1 ? tr("passaggio trovato") : tr("passaggi trovati"), perche("segmenti"))),
      r.in_calcolo ? h("p.tenue.piccolo", tr`Sto confrontando ancora ${numero(r.in_calcolo)} tracce…`) : "",
      r.n ? h("ol.primi", altri.map((x) => h("li", h("b", tempo(x.tempo_s)), h("span.barra", h("i", { style: { width: `${(100 * (x.tempo_s - r.passaggi[0].tempo_s)) / tetto}%` } })), h("span.tenue", giorno(x.data))))) : "",
      r.n > altri.length ? h("p.tenue.piccolo", tr`I ${altri.length} più veloci. Gli altri li trovi nella classifica.`) : r.n === 1 ? h("p.tenue.piccolo", tr("Per ora solo questa uscita: le prossime si aggiungono da sole.")) : r.n ? "" : h("p.tenue.piccolo", tr("In questo tratto la traccia è troppo irregolare per misurare un tempo. Prova a spostare inizio o fine.")));
  }

  const istruzioni = h("p.tenue.piccolo", tr("Trascina le due maniglie qui o sulla mappa. Da tastiera: frecce per 10 m, con Maiusc 100 m."));
  const modulo = h("form.modulo", {
    onsubmit: async (e) => {
      e.preventDefault();
      salva.disabled = true;
      try {
        const { id: nuovo } = await api("segmenti", { metodo: "POST", dati: { nome: campo.value, attivita_id: a.id, da_m: da, a_m: aa } });
        location.hash = `#/segmenti/${nuovo}`;
      } catch (errore) { salva.disabled = false; avviso(errore.message); }
    },
  }, h("label", { for: "nome-segmento" }, tr("Nome")), campo, salva);
  el.append(h("div.testa", h("div", h("a.indietro", { href: "#/segmenti/nuovo" }, tr("Scegli un'altra uscita")), h("h1", tr("Nuovo segmento")), h("p.sommario", etichettaSport(a.sport), h("span", `${a.nome ?? SPORT[a.sport]}, ${giorno(a.inizio)}`)))),
    h("div.banco", riquadro, h("aside.scheda.lato", misure, risultato, modulo),
      h("section.scheda.taglio", h("header", h("h2", tr("Inizio e fine")), zoom), p.el, istruzioni)),
    h("p.tenue.piccolo.nota", NOTA_MAPPA));
  mostraMisure();
  // In un'uscita lunga il tratto sarebbe largo pochi pixel: si parte già da vicino.
  if (((aa - da) / (fine - inizio)) * p.el.clientWidth < 80) cambiaZoom();
  risultato.append(h("p.tenue", tr("Cerco i passaggi…")));
  cerca(0);

  percorsoLuminoso(tela, { lng, lat, colore, segnale, alPassaggio: (i) => p.cursore(i == null ? null : metri[i]) }).then((q) => {
    if (!q) return;
    if (segnale.aborted) return q.libera();
    percorso = q;
    q.colora(null);
    q.tratto(indiceVicino(da), indiceVicino(aa));
    if (!q.mappa) { riquadro.classList.add("senza-webgl"); istruzioni.textContent = tr("Trascina le due maniglie. Da tastiera: frecce per 10 m, con Maiusc 100 m."); return; }
    const { ml } = q.base, limiti = () => limitiDi([puntoA(da), ...lng.map((x, i) => [x, lat[i]]).filter((_, i) => metri[i] > da && metri[i] < aa), puntoA(aa)]);
    const inquadra = (l, durataMs, largo) => { const [o, s, e, n] = l, dx = Math.max(e - o, 0.002) * largo, dy = Math.max(n - s, 0.0015) * largo, cam = q.mappa.cameraForBounds([o - dx, s - dy, e + dx, n + dy], { padding: 30 }); if (cam) q.mappa.easeTo({ ...cam, pitch: 40, duration: matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : durataMs }); };
    riquadro.append(comandiMappa(q.mappa, h("button.vicino", { type: "button", title: tr("Inquadra il tratto"), "aria-label": tr("Inquadra il tratto"), onclick: () => inquadra(limiti(), 900, 0.25) }, h("i.cornice"))));
    // Dove la strada si ripete si resta sul passaggio più vicino a quello di partenza.
    const aggancia = (dove, prima) => { let meglio = prima, costo = Infinity; for (let i = 0; i < metri.length; i++) { const c = distanza([lng[i], lat[i]], dove) + 0.03 * Math.abs(metri[i] - prima); if (c < costo) { costo = c; meglio = metri[i]; } } return Math.round(meglio); };
    segni = [tr("Inizio"), tr("Fine")].map((nome, k) => {
      const segno = new ml.Marker({ element: h("div.traguardo", { class: k ? "arrivo" : "partenza", "aria-hidden": "true" }, h("b", nome)), draggable: true, anchor: "bottom" }).setLngLat(puntoA(k ? aa : da)).addTo(q.mappa);
      const muovi = (finito) => {
        const m = aggancia(segno.getLngLat().toArray(), k ? aa : da);
        if (k) cambia(da, stringi(m, da + MIN, fine - BORDO), "segno1", finito); else cambia(stringi(m, inizio + BORDO, aa - MIN), aa, "segno0", finito);
        segno.setLngLat(puntoA(k ? aa : da));
      };
      segno.on("drag", () => muovi(false));
      segno.on("dragend", () => muovi(true));
      return segno;
    });
    inquadra(da0 != null ? limiti() : q.dati.limiti, 1200, da0 != null ? 0.5 : 0.05);
  }).catch((errore) => { if (!segnale.aborted) { console.warn(errore); tela.append(h("p.tenue.nota-tela", tr("La mappa non si è aperta: scegli inizio e fine sul profilo."))); } });
  return () => { clearTimeout(ritardo); interruttore?.abort(); percorso?.libera(); };
}

/** Quote su una griglia regolare, mediate per togliere il tremolio del sensore. */
function quoteLisce(quote, totale) {
  if (quote.length < 2) return [];
  const N = Math.min(600, Math.max(40, Math.round(totale / 25))), da = quote[0][0], a = quote.at(-1)[0], griglia = Array.from({ length: N + 1 }, (_, k) => quotaA(quote, da + ((a - da) * k) / N) ?? quote[0][1]);
  const r = Math.max(1, Math.round((30 * N) / (a - da)));
  return griglia.map((_, k) => { const p = griglia.slice(Math.max(0, k - r), k + r + 1); return [da + ((a - da) * k) / N, p.reduce((s, v) => s + v, 0) / p.length]; });
}
