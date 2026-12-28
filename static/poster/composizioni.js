// Le tre composizioni. Ognuna riceve {voci, riassunto, periodo, titolo, sotto, nascosti, carta, formato} e restituisce una Scena.
import { ASSENTE, data, durata, numero, SPORT } from "../comune.js";
import { CARTE, TRATTEGGIO } from "./colori.js";
import { comeData, distanzaGiorni, spostaGiorni } from "./dati.js";
import { cifra, ingombro, Scena, spezzata } from "./scena.js";
import { tr } from "../lingua.js";

export const COMPOSIZIONI = {
  atlante: { nome: tr("Atlante"), breve: tr("Ogni percorso nel suo riquadro, in ordine di data"), disegna: atlante },
  costellazione: { nome: tr("Costellazione"), breve: tr("Tutti i percorsi dallo stesso punto"), disegna: costellazione },
  anello: { nome: tr("Anello"), breve: tr("I giorni in cerchio, con durate e percorsi"), disegna: anello },
};

/** `testo` ingrandisce le scritte piccole dove il foglio è piccolo; `png` sono le larghezze da provare, dalla migliore. */
export const FORMATI = {
  "50x70": { nome: tr("50 × 70 cm"), mm: [500, 700], testo: 1, png: [5906, 4724, 3544, 3400, 2480] },
  a3: { nome: "A3", mm: [297, 420], testo: 1.06, png: [3508, 2480] },
  a4: { nome: "A4", mm: [210, 297], testo: 1.16, png: [2480, 1754] },
  telefono: { nome: tr("Telefono"), px: [1080, 1920], testo: 1.75, png: [1080] },
};

const M = 62; // margine, su una larghezza di 1000
const stringi = (v, a, b) => Math.min(b, Math.max(a, v));
const giornoMese = (g) => data(g, { day: "numeric", month: "short" });
const conDecimale = (m) => numero(m / 1000, 1);

function nuova({ carta, formato }) {
  const { mm, px, testo } = FORMATI[formato], [l, a] = mm ?? px, c = CARTE[carta];
  const s = new Scena(1000, Math.round((1000 * a) / l), c.fondo);
  // Sul telefono l'orologio e i comandi coprono i bordi alto e basso.
  return Object.assign(s, { c, k: testo, telefono: !!px, alto: px ? 120 : M, basso: s.A - (px ? 120 : M) });
}

// --- Pezzi comuni ---------------------------------------------------------------

/** Titolo su una o più righe, il più grande possibile entro larghezza e altezza date. */
function componi(testo, { w, peso, largo, alto, corpoMax, righeMax = 2 }) {
  const parole = testo.split(/\s+/).filter(Boolean);
  let meglio = null;
  for (let n = 1; n <= Math.min(righeMax, parole.length); n++) {
    const righe = dividi(parole, n, (r) => ingombro(r, { w, peso, corpo: 100 }).largo);
    const m = righe.map((r) => ingombro(r, { w, peso, corpo: 100, spazio: -0.015 }));
    const passo = 0.96, alta = (n - 1) * passo + (m[0].su + m.at(-1).giu) / 100;
    const corpo = Math.min(corpoMax, (100 * largo) / Math.max(...m.map((x) => x.largo)), alto / alta);
    if (!meglio || corpo > meglio.corpo * 1.12) meglio = { righe, corpo, passo: passo * corpo, su: (m[0].su * corpo) / 100, giu: (m.at(-1).giu * corpo) / 100, alto: alta * corpo };
  }
  return meglio;
}

/** Divide le parole in n righe consecutive rendendo la più lunga il più corta possibile. */
function dividi(parole, n, misura) {
  if (n === 1) return [parole.join(" ")];
  let meglio = null, costo = Infinity;
  for (let i = 1; i <= parole.length - n + 1; i++) {
    const righe = [parole.slice(0, i).join(" "), ...dividi(parole.slice(i), n - 1, misura)], q = Math.max(...righe.map(misura));
    if (q < costo) { costo = q; meglio = righe; }
  }
  return meglio;
}

function scriviTitolo(s, t, x, y, { w, peso, ancora = "inizio" }) {
  t.righe.forEach((r, i) => s.testo(r, x - (ancora === "inizio" ? t.corpo * 0.045 : 0), y + t.su + i * t.passo, { w, peso, corpo: t.corpo, colore: s.c.testo, spazio: -0.015, ancora, entra: 0 }));
}

/** I numeri principali; con un solo sport la distanza sta qui, altrimenti è divisa nella tabella. */
function numeri(r) {
  const uno = r.sport.length === 1 ? r.sport[0] : null;
  const ore = (v) => [...durata(v).matchAll(/([\d.]+) (h|min)/g)].map((x) => [x[1], x[2]]);
  return [
    [r.n === 1 ? tr("Uscita") : tr("Uscite"), [[numero(r.n)]]],
    uno?.distanza_m && [tr("Distanza"), [[conDecimale(uno.distanza_m), "km"]]],
    r.durata_s && [tr("Tempo"), ore(r.durata_s)],
    r.dislivello_m && [tr("Dislivello"), [[numero(r.dislivello_m), "m"]]],
    [r.giorni === 1 ? tr("Giorno attivo") : tr("Giorni attivi"), [[numero(r.giorni)]]],
    uno?.lunga && r.n > 1 && [uno.lunga.campo === "distanza_m" ? tr("Uscita più lunga") : tr("Durata massima"), uno.lunga.campo === "distanza_m" ? [[conDecimale(uno.lunga.valore), "km"]] : ore(uno.lunga.valore)],
  ].filter(Boolean).map(([etichetta, pezzi]) => ({ etichetta, pezzi }));
}

const stileCifra = { w: 78, peso: 760 };
function pezziMisurati(pezzi, corpo) {
  let x = 0;
  const messi = [];
  pezzi.forEach(([v, unita], i) => {
    if (i) x += corpo * 0.16;
    messi.push({ testo: v, x, ...stileCifra, corpo });
    x += ingombro(v, { ...stileCifra, corpo }).largo;
    if (unita) {
      x += corpo * 0.09;
      messi.push({ testo: unita, x, w: 100, peso: 560, corpo: corpo * 0.42, unita: true });
      x += ingombro(unita, { w: 100, peso: 560, corpo: corpo * 0.42 }).largo;
    }
  });
  return { messi, largo: x };
}

/** Griglia di numeri grandi, distribuita su `alto` se c'è spazio. Con `scrivi` falso misura soltanto. Restituisce l'altezza occupata. */
function cifre(s, voci, x, y, largo, { colonne, corpo, k, centro = false, alto = 0, scrivi = true }) {
  const passo = largo / colonne, aria = 34 * k;
  const etichette = Math.min(15 * k, ...voci.map((v) => (15 * k * (passo - 12)) / ingombro(v.etichetta, { corpo: 15 * k }).largo));
  const giusto = Math.min(corpo, ...voci.map((v) => (corpo * (passo - aria)) / pezziMisurati(v.pezzi, corpo).largo));
  const su = giusto * 0.7, alta = su + etichette * 1.75, righe = Math.ceil(voci.length / colonne), stacco = Math.max(alta + 24 * k, righe > 1 ? (alto - alta) / (righe - 1) : 0);
  if (scrivi) voci.forEach((v, i) => {
    const riga = Math.floor(i / colonne), inRiga = Math.min(colonne, voci.length - riga * colonne);
    const cx = centro ? x + (largo * ((i % colonne) + 0.5)) / inRiga : x + (i % colonne) * passo, cy = y + riga * stacco;
    const { messi, largo: l } = pezziMisurati(v.pezzi, giusto), x0 = centro ? cx - l / 2 : cx;
    for (const m of messi) s.testo(m.testo, x0 + m.x, cy + su, { ...m, colore: m.unita ? s.c.tenue : s.c.testo, entra: 0.75 });
    s.testo(v.etichetta, centro ? cx : cx + giusto * 0.02, cy + su + etichette * 1.55, { corpo: etichette, colore: s.c.tenue, ancora: centro ? "centro" : "inizio", entra: 0.75 });
  });
  return alta + (righe - 1) * stacco;
}

/** Campione del segno di uno sport: la stessa linea usata per i suoi percorsi, o i tratti se non ne ha. */
function campione(s, sport, x, y, lato, conPercorsi) {
  const colore = s.c[sport] ?? s.c.altro;
  if (conPercorsi) return s.tratto(spezzata([[x, y], [x + lato, y]]), { colore, spessore: 3.4, punteggio: TRATTEGGIO[sport] && [0.2, 2.1], entra: 0.8 });
  for (let i = 0; i < 4; i++) s.tratto(spezzata([[x + (i * lato) / 3, y - lato * 0.24], [x + (i * lato) / 3, y + lato * 0.24]]), { colore, spessore: 2.6, entra: 0.8 });
}

/** Una riga per sport: legenda, numeri e uscita più lunga insieme. */
function tabella(s, { riassunto, voci }, x, y, largo, { k, scrivi = true }) {
  const { sport } = riassunto;
  if (sport.length < 2) return 0;
  const corpo = 17 * k, testa = 13 * k, riga = 30 * k;
  // Le uscite più lunghe sono in km dove la distanza c'è, in durata dove manca.
  const colonne = [
    [tr("Uscite"), 0.3, (v) => numero(v.n)], [tr("Distanza"), 0.51, (v) => (v.distanza_m ? `${conDecimale(v.distanza_m)} km` : ASSENTE)],
    [tr("Tempo"), 0.75, (v) => (v.durata_s ? durata(v.durata_s) : ASSENTE)], [tr("Più lunga"), 1, (v) => (v.lunga ? (v.lunga.campo === "distanza_m" ? `${conDecimale(v.lunga.valore)} km` : durata(v.lunga.valore)) : ASSENTE)],
  ];
  if (scrivi) {
    for (const [nome, q] of colonne) s.testo(nome, x + largo * q, y + testa, { corpo: testa, colore: s.c.tenue, ancora: "fine", entra: 0.8 });
    sport.forEach((v, i) => {
      const cima = y + testa * 1.75 + i * riga, base = cima + riga * 0.67;
      s.tratto(spezzata([[x, cima], [x + largo, cima]]), { colore: s.c.linea, spessore: 1, taglio: true, entra: 0.8 });
      campione(s, v.sport, x + 2, base - corpo * 0.34, 24 * k, voci.some((a) => a.sport === v.sport && a.xy));
      s.testo(SPORT[v.sport] ?? SPORT.altro, x + 38 * k, base, { corpo, peso: 620, colore: s.c.testo, entra: 0.8 });
      for (const [, q, valore] of colonne) s.testo(valore(v), x + largo * q, base, { corpo, colore: s.c.testo, ancora: "fine", entra: 0.8 });
    });
  }
  return testa * 1.75 + sport.length * riga;
}

function aCapo(testo, largo, stile) {
  const righe = [];
  for (const parola of testo.split(" ")) {
    const prova = righe.length ? `${righe.at(-1)} ${parola}` : parola;
    if (righe.length && ingombro(prova, stile).largo <= largo) righe[righe.length - 1] = prova; else righe.push(parola);
  }
  return righe;
}

/** Note di lettura in fondo al foglio, appoggiate a `base`. Restituisce la quota della prima riga. */
function note(s, frasi, base, { centro = false } = {}) {
  const corpo = 11.5 * s.k, testo = frasi.filter(Boolean).join(" ");
  let largo = centro ? 760 : 1000 - 2 * M, righe = aCapo(testo, largo, { corpo });
  // Al centro le righe si pareggiano: si stringe finché il testo non chiede una riga in più.
  while (centro && righe.length > 1) {
    const prova = aCapo(testo, (largo -= 12), { corpo });
    if (prova.length > righe.length) break;
    righe = prova;
  }
  righe.forEach((r, i) => s.testo(r, centro ? 500 : M, base - (righe.length - 1 - i) * corpo * 1.4, { corpo, colore: s.c.tenue, ancora: centro ? "centro" : "inizio", entra: 0.9 }));
  return base - (righe.length - 1) * corpo * 1.4 - corpo;
}

const nascosti = (voci) => tr`Inizio e fine ${voci.filter((v) => v.xy).length === 1 ? tr("del percorso") : tr("dei percorsi")} non sono disegnati.`;

/** Tratti da 10 minuti, sei per riga: il segno di chi non ha un percorso. `lato` è lo spazio disponibile. */
function tacche(s, voce, cx, cy, lato, stile) {
  const n = Math.max(0.35, (voce.durata_s ?? 0) / 600), righe = Math.ceil(n / 6);
  const alta = Math.min(lato / (righe * 1.32), lato / 2.4), passo = Math.min(lato / 6, alta * 0.42);
  const colonne = Math.min(6, Math.ceil(n)), x0 = cx - ((colonne - 1) * passo) / 2, y0 = cy - ((righe - 1) * alta * 1.32) / 2;
  for (let i = 0; i < Math.ceil(n); i++) {
    // L'ultimo tratto è alto quanto la parte di 10 minuti che resta.
    const quota = Math.max(0.12, Math.min(1, n - i)), x = x0 + (i % 6) * passo, giu = y0 + Math.floor(i / 6) * alta * 1.32 + alta / 2;
    s.tratto(spezzata([[x, giu], [x, giu - alta * quota]]), { ...stile, spessore: Math.max(stile.spessore, passo * 0.2) });
  }
  return righe * alta * 1.32;
}

/** [x0, y0, x1, y1] */
function riquadro(xy) {
  const r = [Infinity, Infinity, -Infinity, -Infinity];
  for (const [x, y] of xy) { r[0] = Math.min(r[0], x); r[1] = Math.min(r[1], y); r[2] = Math.max(r[2], x); r[3] = Math.max(r[3], y); }
  return r;
}

const linea = (s, voce, spessore, altro) => ({ colore: s.c[voce.sport] ?? s.c.altro, spessore, punteggio: TRATTEGGIO[voce.sport], ...altro });

// --- 1. Atlante -------------------------------------------------------------------

function atlante(p) {
  const s = nuova(p), { voci, riassunto } = p, largo = 1000 - 2 * M;
  const senza = voci.some((v) => !v.xy), con = voci.some((v) => v.xy);

  // Testata: titolo largo a sinistra, periodo sotto.
  const t = componi(p.titolo, { w: 122, peso: 800, largo, alto: s.telefono ? 214 : 210, corpoMax: 330 });
  scriviTitolo(s, t, M, s.alto, { w: 122, peso: 800 });
  const ySotto = s.alto + t.alto + 34 * s.k ** 0.7;
  sottotitolo(s, p, M, ySotto, 20 * s.k ** 0.8);

  // Piede, dal basso: note, tabella, numeri.
  const yNote = note(s, [
    con && (voci.length > 1 ? tr("Ogni percorso riempie il suo riquadro, con il nord in alto: le grandezze non si confrontano.") : tr("Nord in alto.")),
    senza && tr("Un tratto vale 10 minuti senza percorso, una riga un'ora."), p.nascosti && con && nascosti(voci),
  ], s.basso);
  const kt = s.telefono ? 1.55 : s.k, altaTab = tabella(s, p, 0, 0, largo, { k: kt, scrivi: false });
  const yTab = yNote - 24 * s.k - altaTab;
  tabella(s, p, M, yTab, largo, { k: kt });
  const elenco = numeri(riassunto), colonne = s.telefono ? Math.min(elenco.length, elenco.length === 4 ? 2 : 3) : elenco.length;
  const opz = { colonne: Math.max(colonne, s.telefono ? 2 : 4), corpo: s.telefono ? 84 : 66, k: s.telefono ? 1.6 : s.k };
  const altaCifre = cifre(s, elenco, 0, 0, largo, { ...opz, scrivi: false });
  const yCifre = yTab - (altaTab ? 34 * s.k : 0) - altaCifre;
  cifre(s, elenco, M, yCifre, largo, opz);

  // La griglia prende tutto il resto.
  const y0 = ySotto + 30 * s.k, y1 = yCifre - 40 * s.k, alto = y1 - y0, n = voci.length;
  let scelta = null;
  for (let c = 1; c <= n; c++) {
    const r = Math.ceil(n / c), cw = largo / c, ch = alto / r, lato = Math.min(cw * 0.86, (ch - (n > 260 ? 0 : 15 * s.k)) * 0.86);
    const voto = lato * (1 - (0.22 * (c * r - n)) / c);
    if (lato > 0 && (!scelta || voto > scelta.voto)) scelta = { c, r, cw, ch, voto };
  }
  const { c, cw, ch } = scelta;
  // Didascalie tutte uguali: data e quantità, o solo la data dove lo spazio non basta per tutte.
  const quando = (v) => giornoMese(v.giorno), quanto = (v) => (v.distanza_m ? `${conDecimale(v.distanza_m)} km` : v.durata_s ? durata(v.durata_s) : ""), grassetto = { peso: 620, w: 78 };
  const spazioX = cw * (c === 1 ? 1 : 0.95), voluto = stringi(Math.min(cw * 0.088, ch * 0.088), 8.4 * s.k, n === 1 ? 24 * s.k : 15 * s.k);
  const perEsteso = Math.max(...voci.map((v) => ingombro(`${quando(v)}  `, { corpo: 1, ...grassetto }).largo + ingombro(quanto(v), { corpo: 1, w: 78 }).largo));
  const soloData = Math.max(...voci.map((v) => ingombro(quando(v), { corpo: 1, ...grassetto }).largo));
  const intere = spazioX / perEsteso >= 7 * s.k, corpo = Math.min(voluto, spazioX / (intere ? perEsteso : soloData)), didascalia = ch > corpo * 5 && corpo >= 6 * s.k;
  const maxLato = Math.min(cw, ch) * 0.84, spessore = stringi(maxLato * 0.017, 1.25, 6);
  voci.forEach((v, i) => {
    const x = M + (i % c) * cw, entra = n > 1 ? (0.7 * i) / (n - 1) : 0;
    // In un riquadro molto alto disegno e didascalia restano vicini, al centro.
    const sottoY = didascalia ? corpo * 2.3 : 0, usata = Math.min(ch, cw * 1.12 + sottoY), y = y0 + Math.floor(i / c) * ch + (ch - usata) / 2;
    const spazioY = usata - sottoY, boxL = cw * (c === 1 ? 1 : 0.86), boxA = spazioY * 0.92, cx = x + boxL / 2, cy = y + spazioY / 2;
    if (v.xy) {
      const [a, b, cc, d] = riquadro(v.xy), g = Math.min((boxL - spessore) / (cc - a || 1), (boxA - spessore) / (d - b || 1));
      s.tratto(spezzata(v.xy.map(([px, py]) => [cx + (px - (a + cc) / 2) * g, cy + (py - (b + d) / 2) * g])), linea(s, v, spessore, { entra }));
    } else tacche(s, v, cx, cy, Math.min(boxL, boxA) * 0.72, { colore: s.c[v.sport] ?? s.c.altro, spessore, entra });
    if (!didascalia) return;
    const base = y + usata - corpo * 0.75, l1 = ingombro(quando(v), { corpo, ...grassetto }).largo, l2 = intere && quanto(v) ? corpo * 0.5 + ingombro(quanto(v), { corpo, w: 78 }).largo : 0;
    s.testo(quando(v), cx - (l1 + l2) / 2, base, { corpo, ...grassetto, colore: s.c.testo, entra });
    if (l2) s.testo(quanto(v), cx + (l1 + l2) / 2, base, { corpo, w: 78, colore: s.c.tenue, ancora: "fine", entra });
  });
  return s;
}

function sottotitolo(s, p, x, y, corpo, ancora = "inizio", largo = 1000 - 2 * M) {
  const stile = { corpo, peso: 560, colore: s.c.testo, ancora, entra: 0.1 };
  const { largo: l } = ingombro(p.sotto, stile);
  s.testo(p.sotto, x, y, { ...stile, corpo: Math.min(corpo, (corpo * largo) / l) });
}

// --- 2. Costellazione ----------------------------------------------------------------

function costellazione(p) {
  const s = nuova(p), { voci, riassunto } = p, largo = 1000 - 2 * M;
  const conGps = voci.filter((v) => v.xy), senza = voci.filter((v) => !v.xy && v.durata_s);
  const yNote = note(s, [
    conGps.length > 1 && tr("Tutti i percorsi partono dallo stesso punto, con il nord in alto. I più lunghi sono rimpiccioliti di più, per dare spazio ai brevi."),
    conGps.length === 1 && tr("Nord in alto."),
    senza.length > 0 && tr("Un cerchio è un'attività senza percorso: più è ampio, più è durata."), p.nascosti && conGps.length > 0 && nascosti(voci),
  ], s.basso);
  const kt = s.telefono ? 1.55 : s.k, altaTab = tabella(s, p, 0, 0, largo, { k: kt, scrivi: false });
  const yTab = yNote - 24 * s.k - altaTab;
  tabella(s, p, M, yTab, largo, { k: kt });

  // Titolo stretto e altissimo a sinistra, numeri a destra (sul telefono sotto).
  const elenco = numeri(riassunto), fondoTitolo = yTab - (altaTab ? 40 : 12) * s.k;
  let cima;
  if (s.telefono) {
    const opz = { colonne: elenco.length > 4 ? 3 : elenco.length, corpo: 84, k: 1.6 }, alta = cifre(s, elenco, 0, 0, largo, { ...opz, scrivi: false });
    const yCifre = fondoTitolo - alta;
    cifre(s, elenco, M, yCifre, largo, opz);
    const t = componi(p.titolo, { w: 62, peso: 820, largo, alto: 170, corpoMax: 236 });
    const yS = yCifre - 44;
    sottotitolo(s, p, M, yS, 34);
    cima = yS - 58 - t.alto;
    scriviTitolo(s, t, M, cima, { w: 62, peso: 820 });
  } else {
    const xNumeri = 560, largoNumeri = 1000 - M - xNumeri, opz = { colonne: 2, corpo: 72, k: s.k };
    const alta = cifre(s, elenco, 0, 0, largoNumeri, { ...opz, scrivi: false });
    const t = componi(p.titolo, { w: 62, peso: 820, largo: xNumeri - M - 44, alto: 218, corpoMax: 330, righeMax: 3 });
    const corpoS = 19 * s.k, altoSinistra = t.alto + corpoS * 2.1;
    cima = fondoTitolo - Math.max(alta, altoSinistra);
    scriviTitolo(s, t, M, cima, { w: 62, peso: 820 });
    sottotitolo(s, p, M, cima + t.alto + corpoS * 1.9, corpoS, "inizio", xNumeri - M - 30);
    cifre(s, elenco, xNumeri, cima, largoNumeri, { ...opz, alto: altoSinistra });
  }

  // Il cielo: distanze compresse (esponente 0,6), forme intatte.
  const area = [M, s.alto, 1000 - M, cima - 46 * s.k];
  const estensione = (xy) => Math.max(...xy.map(([x, y]) => Math.hypot(x, y)));
  const massima = Math.max(0, ...conGps.map((v) => estensione(v.xy)));
  const linee = conGps.map((v) => { const e = estensione(v.xy), g = (e / massima) ** 0.6 / e; return { v, punti: v.xy.map(([x, y]) => [x * g, y * g]) }; });
  const piuLunga = Math.max(0, ...senza.map((v) => v.durata_s));
  const anelli = senza.map((v) => ({ v, r: linee.length ? (0.2 * v.durata_s) / 3600 : Math.sqrt(v.durata_s / piuLunga) })).map((a) => ({ ...a, r: linee.length ? Math.min(0.45, a.r) : a.r }));
  const raggio = Math.max(0.02, ...anelli.map((a) => a.r)), r = [-raggio, -raggio, raggio, raggio];
  for (const { punti } of linee) { const q = riquadro(punti); for (const i of [0, 1]) { r[i] = Math.min(r[i], q[i]); r[i + 2] = Math.max(r[i + 2], q[i + 2]); } }
  const n = voci.length, spessore = stringi(8.6 / Math.max(1, n) ** 0.33, 1, 5);
  const etichette = linee.length > 1 && linee.length <= 16;
  const g = Math.min((area[2] - area[0] - 12) / (r[2] - r[0]), (area[3] - area[1] - 12) / (r[3] - r[1])) * (etichette ? 0.95 : 1);
  const cx = (area[0] + area[2] - (r[0] + r[2]) * g) / 2, cy = (area[1] + area[3] - (r[1] + r[3]) * g) / 2;

  for (const a of anelli) s.cerchio(cx, cy, a.r * g, { colore: s.c[a.v.sport] ?? s.c.altro, spessore: stringi(spessore * 0.8, 1, 3), opacita: anelli.length > 8 ? 0.6 : 1, entra: 0.05 });
  linee.forEach((l, i) => {
    l.px = l.punti.map(([x, y]) => [cx + x * g, cy + y * g]);
    s.tratto(spezzata(l.px), linea(s, l.v, spessore, { opacita: n > 40 ? 0.82 : 1, entra: linee.length > 1 ? (0.7 * i) / (linee.length - 1) : 0 }));
  });
  if (linee.length || anelli.length) {
    s.cerchio(cx, cy, spessore * 1.6 + 5.5, { colore: s.c.fondo, riempi: true, entra: 0 });
    s.cerchio(cx, cy, spessore * 1.1 + 3, { colore: s.c.testo, riempi: true, entra: 0 });
  }
  if (etichette) nomina(s, linee, anelli.map((a) => a.r * g), area, cx, cy);
  return s;
}

/** Con pochi percorsi ognuno ha data e distanza accanto al punto più lontano, se non copre altro. */
function nomina(s, linee, raggi, area, cx, cy) {
  const corpo = 12.5 * s.k, prese = [];
  const punti = linee.flatMap((l) => l.px.flatMap((p, i) => {
    const q = l.px[i + 1];
    if (!q) return [p];
    const m = Math.ceil(Math.hypot(q[0] - p[0], q[1] - p[1]) / 5) || 1;
    return Array.from({ length: m }, (_, j) => [p[0] + ((q[0] - p[0]) * j) / m, p[1] + ((q[1] - p[1]) * j) / m]);
  }));
  for (const q of raggi) for (let i = 0, n = Math.ceil(q * 1.2); i < n; i++) punti.push([cx + q * Math.cos((i / n) * 2 * Math.PI), cy + q * Math.sin((i / n) * 2 * Math.PI)]);
  const libero = (x0, y0, x1, y1) => x0 >= 24 && x1 <= 976 && y0 >= area[1] - 20 && y1 <= area[3] + 14
    && !prese.some((b) => x0 < b[2] + 6 && x1 > b[0] - 6 && y0 < b[3] + 3 && y1 > b[1] - 3)
    && !punti.some(([x, y]) => x > x0 - 4 && x < x1 + 4 && y > y0 - 3 && y < y1 + 3);
  for (const l of [...linee].sort((a, b) => (b.v.distanza_m ?? 0) - (a.v.distanza_m ?? 0))) {
    const quando = giornoMese(l.v.giorno), quanto = l.v.distanza_m ? `${conDecimale(l.v.distanza_m)} km` : "";
    const d1 = ingombro(`${quando}  `, { corpo, peso: 620, w: 78 }).largo, largo = d1 + ingombro(quanto, { corpo, w: 78 }).largo;
    // Prima i punti più lontani dal centro; accanto a ciascuno, prima verso l'esterno.
    const candidati = l.px.map((p) => [Math.hypot(p[0] - cx, p[1] - cy), p]).sort((a, b) => b[0] - a[0]).filter((_, i) => i % 4 === 0).slice(0, 40);
    let posto;
    for (const [, [x, y]] of candidati) {
      const fuori = x < cx ? -1 : 1, sotto = y < cy ? -1 : 1, d = 9 + corpo * 0.2;
      posto = [[fuori > 0 ? x + d : x - d - largo, y + corpo * 0.35], [x - largo / 2, sotto > 0 ? y + d + corpo : y - d], [fuori < 0 ? x + d : x - d - largo, y + corpo * 0.35]]
        .find(([tx, ty]) => libero(tx, ty - corpo * 0.8, tx + largo, ty + corpo * 0.25));
      if (posto) break;
    }
    if (!posto) continue;
    const [x, y] = posto;
    prese.push([x, y - corpo * 0.8, x + largo, y + corpo * 0.25]);
    s.testo(quando, x, y, { corpo, peso: 620, w: 78, colore: s.c.testo, entra: 0.85 });
    if (quanto) s.testo(quanto, x + d1, y, { corpo, w: 78, colore: s.c.tenue, entra: 0.85 });
  }
}

// --- 3. Anello ----------------------------------------------------------------------------

/** I giorni del giro: tutto il periodo, o solo i mesi con attività se il resto sarebbe quasi vuoto. */
function finestra(voci, p) {
  const primoDelMese = (g) => `${g.slice(0, 8)}01`;
  const fineMese = (g) => { const d = comeData(g); return spostaGiorni(primoDelMese(g), new Date(d.getFullYear(), d.getMonth() + 1, 0).getDate() - 1); };
  const da = primoDelMese(voci[0].giorno), a = [p.fine, fineMese(p.a)].sort()[0];
  const stretta = { da: da < p.da ? p.da : da, a };
  // «Tutto» comincia dalla prima attività: si allinea al mese, così il giro ha mesi interi.
  if (p.chiave === "tutto") return { da, a: fineMese(p.a) };
  return distanzaGiorni(stretta.da, stretta.a) < 245 ? stretta : { da: p.da, a: p.fine };
}

function anello(p) {
  const s = nuova(p), { voci, riassunto } = p, largo = 1000 - 2 * M, giro = finestra(voci, p.periodo);
  const giorni = distanzaGiorni(giro.da, giro.a) + 1, perSettimane = giorni > 750, passoGiorni = perSettimane ? 7 : 1, passi = Math.ceil(giorni / passoGiorni);
  const angolo = (i) => (i / passi) * Math.PI * 2 - Math.PI / 2; // da mezzogiorno, in senso orario
  const indice = (g) => Math.floor(distanzaGiorni(giro.da, g) / passoGiorni);

  const barre = new Map();
  for (const v of voci) barre.set(indice(v.giorno), [...(barre.get(indice(v.giorno)) ?? []), v]);
  const somma = (l) => l.reduce((t, v) => t + (v.durata_s ?? 0), 0), massimo = Math.max(1, ...[...barre.values()].map(somma));
  const conPercorso = voci.some((v) => v.xy), senza = voci.some((v) => !v.xy);

  const meseAnno = (g) => data(g, { month: "long", year: "numeric" });
  const yNote = note(s, [
    giro.da.slice(0, 7) === giro.a.slice(0, 7) ? tr`Un giro è ${meseAnno(giro.a)}, in senso orario.` : tr`Un giro va da ${giro.da.slice(0, 4) === giro.a.slice(0, 4) ? data(giro.da, { month: "long" }) : meseAnno(giro.da)} a ${meseAnno(giro.a)}, in senso orario.`, voci.length > 1 && tr`Le barre sono la durata di ogni ${perSettimane ? tr("settimana") : tr("giorno")}: la più lunga ${durata(massimo)}.`,
    conPercorso && voci.length > 1 && tr("I percorsi hanno tutti la stessa grandezza, con il nord in alto."), senza && tr("Un tratto vale 10 minuti senza percorso, una riga un'ora."), p.nascosti && conPercorso && nascosti(voci),
  ], s.basso, { centro: true });
  const kt = s.telefono ? 1.55 : s.k, largoTab = s.telefono ? largo : 720, altaTab = tabella(s, p, 0, 0, largoTab, { k: kt, scrivi: false });
  const yTab = yNote - 22 * s.k - altaTab;
  tabella(s, p, 500 - largoTab / 2, yTab, largoTab, { k: kt });
  const elenco = numeri(riassunto);
  const opz = { colonne: s.telefono ? (elenco.length === 4 ? 2 : 3) : elenco.length, corpo: s.telefono ? 84 : 62, k: s.telefono ? 1.6 : s.k, centro: true };
  const largoCifre = s.telefono ? largo : Math.min(largo, elenco.length * 200), altaCifre = cifre(s, elenco, 0, 0, largoCifre, { ...opz, scrivi: false });
  const yCifre = yTab - (altaTab ? 30 * s.k : 0) - altaCifre;
  cifre(s, elenco, 500 - largoCifre / 2, yCifre, largoCifre, opz);

  const spazio = yCifre - 34 * s.k - (s.telefono ? s.alto - 10 : 40), R = Math.min(462, spazio / 2), cx = 500, cy = (s.telefono ? s.alto - 10 : 40) + spazio / 2;
  const pochi = voci.length <= 4, base = R * (pochi ? 0.53 : 0.6), dentro = R * (pochi ? 0.38 : 0.43), polare = (r, a) => [cx + r * Math.cos(a), cy + r * Math.sin(a)];

  // Il cerchio dei giorni: pieno fino a oggi, tenue per i giorni che mancano.
  const fatti = Math.min(passi, indice(p.periodo.a) + 1);
  const arco = (r, da, a) => { const [x0, y0] = polare(r, da), [x1, y1] = polare(r, a); return `M${cifra(x0)} ${cifra(y0)}A${cifra(r)} ${cifra(r)} 0 ${a - da > Math.PI ? 1 : 0} 1 ${cifra(x1)} ${cifra(y1)}`; };
  for (let i = 0; i < passi; i++) {
    if (barre.has(i)) continue;
    const [x, y] = polare(base - 3, angolo(i + 0.5));
    s.cerchio(x, y, stringi((base * 2 * Math.PI) / passi / 6, 0.7, 2.2), { colore: i < fatti ? s.c.tenue : s.c.linea, riempi: true, entra: (0.6 * i) / passi });
  }
  const spicchio = (base * Math.PI * 2) / passi, spessa = stringi(spicchio * 0.7, 1.4, 17);
  for (const [i, gruppo] of barre) {
    let r = base;
    const a = angolo(i + 0.5);
    for (const v of gruppo) {
      const lunga = Math.max(1.5, ((base - dentro) * (v.durata_s ?? 0)) / massimo), stacco = r < base ? 1.2 : 0;
      s.tratto(spezzata([polare(r - stacco, a), polare(r - Math.max(lunga, stacco + 0.5), a)]), { colore: s.c[v.sport] ?? s.c.altro, spessore: spessa, taglio: true, entra: (0.6 * i) / passi });
      r -= lunga;
    }
  }

  // Mesi lungo il bordo interno; con molti anni solo i trimestri o gli anni.
  const corpoMese = 12.5 * s.k ** 0.75, rMese = dentro - 9 - corpoMese * 0.4, mesi = [];
  for (let g = giro.da; g <= giro.a;) {
    const d = comeData(g), dopo = new Date(d.getFullYear(), d.getMonth() + 1, 1), fine = [spostaGiorni(g, new Date(d.getFullYear(), d.getMonth() + 1, 0).getDate() - d.getDate()), giro.a].sort()[0];
    mesi.push({ da: g, a: fine });
    g = spostaGiorni(fine, 1);
    if (!(dopo > d)) break;
  }
  const gruppi = mesi.length <= 18 ? mesi.map((m) => ({ ...m, nome: data(m.da, { month: mesi.length <= 6 ? "long" : "short" }) }))
    : [...new Set(mesi.map((m) => m.da.slice(0, 4)))].map((anno) => { const suoi = mesi.filter((m) => m.da.startsWith(anno)); return { da: suoi[0].da, a: suoi.at(-1).a, nome: anno }; });
  for (const m of gruppi) {
    const a0 = angolo(distanzaGiorni(giro.da, m.da) / passoGiorni), a1 = angolo((distanzaGiorni(giro.da, m.a) + 1) / passoGiorni), a = (a0 + a1) / 2;
    if (gruppi.length > 1) s.tratto(spezzata([polare(rMese - corpoMese * 0.35, a0), polare(base - 9, a0)]), { colore: s.c.linea, spessore: 1.4, taglio: true, entra: 0 });
    if (ingombro(m.nome, { corpo: corpoMese, w: 78 }).largo > (a1 - a0) * rMese * 0.92) continue;
    scriviInCurva(s, m.nome, cx, cy, rMese, a, { corpo: corpoMese, w: 78, peso: 560, colore: s.c.tenue, entra: 0.1 });
  }

  // Titolo e periodo al centro.
  const utile = rMese - corpoMese, corpoS = Math.min(17 * s.k ** 0.7, utile * 0.12);
  const t = componi(p.titolo, { w: 62, peso: 820, largo: utile * 1.52, alto: utile * 0.86, corpoMax: utile * 1.2, righeMax: 3 });
  const stileS = { corpo: corpoS, peso: 560 }, dueDate = p.sotto.split(/ (?=al(?: |l')\d)/);
  // Se ci sta, si va a capo tra una data e l'altra.
  const righeS = dueDate.every((r) => ingombro(r, stileS).largo <= utile * 1.6) ? dueDate : dividi(p.sotto.split(" "), aCapo(p.sotto, utile * 1.35, stileS).length, (r) => ingombro(r, stileS).largo), altoTutto = t.alto + corpoS * (0.9 + 1.3 * righeS.length), yT = cy - altoTutto / 2;
  scriviTitolo(s, t, cx, yT, { w: 62, peso: 820, ancora: "centro" });
  righeS.forEach((r, i) => s.testo(r, cx, yT + t.alto + corpoS * (1.8 + 1.3 * i), { corpo: corpoS, peso: 560, colore: s.c.tenue, ancora: "centro", entra: 0.1 }));

  corona(s, voci.map((v) => ({ v, a: angolo(indice(v.giorno) + 0.5), i: indice(v.giorno) })), { cx, cy, base, dentro: base + 12, fuori: R, passi });
  return s;
}

/** Testo seguendo il cerchio, lettera per lettera; nella metà bassa si gira per restare leggibile. */
function scriviInCurva(s, testo, cx, cy, r, a, stile) {
  const sotto = Math.sin(a) > 0.05, verso = sotto ? -1 : 1, tutto = ingombro(testo, stile).largo, lettere = [...testo], rr = r + (sotto ? 1 : -1) * stile.corpo * 0.34;
  let fatto = 0, prima = "";
  for (const l of lettere) {
    const largo = ingombro(l, stile).largo;
    prima += l;
    const fine = ingombro(prima, stile).largo;
    fatto = fine - largo / 2;
    const b = a + (verso * (fatto - tutto / 2)) / r;
    s.testo(l, cx + rr * Math.cos(b), cy + rr * Math.sin(b), { ...stile, ancora: "centro", ruota: (b * 180) / Math.PI + (sotto ? -90 : 90) });
  }
}

/** I percorsi attorno all'anello, ciascuno vicino al suo giorno e senza sovrapporsi agli altri. */
function corona(s, elenco, { cx, cy, base, dentro, fuori, passi }) {
  const n = elenco.length, fascia = fuori - dentro;
  for (const e of elenco) {
    if (e.v.xy) {
      const [x0, y0, x1, y1] = riquadro(e.v.xy), mx = (x0 + x1) / 2, my = (y0 + y1) / 2, r = Math.max(...e.v.xy.map(([x, y]) => Math.hypot(x - mx, y - my)));
      e.forma = e.v.xy.map(([x, y]) => [(x - mx) / r, (y - my) / r]);
      e.peso = 1;
    } else e.peso = 0.62;
  }
  let raggio = Math.min(fascia / 2, Math.sqrt((0.62 * (fuori ** 2 - dentro ** 2)) / Math.max(1, elenco.reduce((t, e) => t + e.peso ** 2, 0))));
  for (let prova = 0; prova < 24; prova++, raggio *= 0.94) {
    const sovrapposti = disponi(elenco, raggio, dentro, fuori) > 0.06;
    // Se un disegno finisce lontano dal suo giorno il filo attraverserebbe l'anello: meglio più piccoli e vicini.
    const lontano = Math.max(...elenco.map((e) => Math.acos(stringi((e.x * Math.cos(e.a) + e.y * Math.sin(e.a)) / Math.hypot(e.x, e.y), -1, 1))));
    if (!sovrapposti && lontano < (n > 60 ? 0.6 : 0.42)) break;
  }
  sciogli(elenco, base);

  const spessore = stringi(raggio * 0.045, 0.95, 3.6);
  const ordine = (e) => (0.7 * e.i) / passi;
  for (const e of elenco) {
    const x = cx + e.x, y = cy + e.y, colore = s.c[e.v.sport] ?? s.c.altro;
    e.px = e.forma?.map(([a, b]) => [x + a * (raggio - spessore / 2), y + b * (raggio - spessore / 2)]);
    // Il filo lega ogni disegno al suo giorno.
    const da = [cx + (base + 3) * Math.cos(e.a), cy + (base + 3) * Math.sin(e.a)], r = raggio * e.peso;
    const a = e.px ? e.px.reduce((m, q) => (Math.hypot(q[0] - da[0], q[1] - da[1]) < Math.hypot(m[0] - da[0], m[1] - da[1]) ? q : m)) : [x + ((da[0] - x) * r * 0.7) / Math.hypot(da[0] - x, da[1] - y), y + ((da[1] - y) * r * 0.7) / Math.hypot(da[0] - x, da[1] - y)];
    s.tratto(spezzata([da, a]), { colore, spessore: Math.max(0.7, spessore * 0.4), opacita: 0.4, entra: ordine(e) });
  }
  for (const e of elenco) {
    if (e.px) s.tratto(spezzata(e.px), linea(s, e.v, spessore, { entra: ordine(e) }));
    else tacche(s, e.v, cx + e.x, cy + e.y, raggio * 0.95, { colore: s.c[e.v.sport] ?? s.c.altro, spessore, entra: ordine(e) });
  }
}

/** Scambia i posti finché i fili si accorciano: fili più corti non si incrociano. */
function sciogli(elenco, base) {
  const filo = (e, p) => Math.hypot(p.x - base * Math.cos(e.a), p.y - base * Math.sin(e.a));
  for (let giro = 0, mosso = true; mosso && giro < 12; giro++) {
    mosso = false;
    for (let i = 0; i < elenco.length; i++) for (let j = i + 1; j < elenco.length; j++) {
      const e = elenco[i], f = elenco[j];
      if (e.peso !== f.peso || filo(e, f) + filo(f, e) > filo(e, e) + filo(f, f) - 0.01) continue;
      [e.x, e.y, f.x, f.y] = [f.x, f.y, e.x, e.y];
      mosso = true;
    }
  }
}

/** Dischi che si respingono dentro la fascia, richiamati dal loro angolo. Restituisce la sovrapposizione massima, in raggi. */
function disponi(elenco, raggio, dentro, fuori) {
  const n = elenco.length, file = Math.max(1, Math.floor((fuori - dentro) / (2 * raggio)));
  elenco.forEach((e, i) => {
    const r = raggio * e.peso, q = file === 1 ? (dentro + fuori) / 2 : dentro + raggio + ((i % file) * (fuori - dentro - 2 * raggio)) / (file - 1);
    e.k = i; e.r = r; e.x = q * Math.cos(e.a + i * 1e-4); e.y = q * Math.sin(e.a + i * 1e-4);
  });
  const giri = n > 400 ? 120 : 420, lato = raggio * 2;
  let peggio = 0;
  for (let giro = 0; giro < giri; giro++) {
    const celle = new Map(), richiamo = 0.02 * (1 - giro / giri);
    for (const e of elenco) {
      const m = Math.hypot(e.x, e.y) || 1, tx = m * Math.cos(e.a), ty = m * Math.sin(e.a);
      e.x += (tx - e.x) * richiamo; e.y += (ty - e.y) * richiamo;
      const c = Math.floor(e.x / lato) + 1000 * Math.floor(e.y / lato);
      if (celle.has(c)) celle.get(c).push(e); else celle.set(c, [e]);
      e.c = c;
    }
    peggio = 0;
    for (const e of elenco) for (const dc of [0, 1, 999, 1000, 1001]) for (const f of celle.get(e.c + dc) ?? []) {
      if (f === e || (dc === 0 && f.k < e.k)) continue;
      const dx = f.x - e.x || 1e-3, dy = f.y - e.y || 1e-3, d = Math.hypot(dx, dy), manca = e.r + f.r + raggio * 0.06 - d;
      if (manca <= 0) continue;
      peggio = Math.max(peggio, manca / raggio);
      const q = manca / 2 / d;
      e.x -= dx * q; e.y -= dy * q; f.x += dx * q; f.y += dy * q;
    }
    for (const e of elenco) {
      const m = Math.hypot(e.x, e.y) || 1, g = stringi(m, dentro + e.r, fuori - e.r) / m;
      e.x *= g; e.y *= g;
    }
    if (peggio < 0.01 && giro > giri * 0.7) break;
  }
  return peggio;
}
