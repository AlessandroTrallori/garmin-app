// Elenco delle attività (#/attivita) e pagina di una singola attività (#/attivita/<id>).
import {
  ASSENTE, SPORT, api, asseX, asseY, avviso, baseGrafico, coloreSport, comeData, conUnita, data, durata, etichettaSport, grafico, h, km,
  miniatura, misura, movimentoRidotto, numero, ora, perche, ritmo, ritmoTesto, scelte, tempo, token, vuoto,
} from "../comune.js";
import { racconta } from "./diario.js";
import { NOTA_MAPPA, comandiMappa, distanza, fonti, guida, indiceDi, percorsoLuminoso, rampa, svolta } from "../mappe.js";
import { verdetto } from "./verdetto.js";
import { LOCALE, tr } from "../lingua.js";

export const titolo = tr("Attività");
export const monta = (el, { params, segnale }) => (params[0] ? dettaglio(el, params[0], segnale) : elenco(el, segnale));

const maiuscola = (s) => s.charAt(0).toUpperCase() + s.slice(1);
const numerino = (valore, unita, classe = "") => h(`span.dato${classe}`, valore, valore !== ASSENTE && unita && h("small", unita));
const unDecimale = (m) => numero(m / 1000, m < 99_950 ? 1 : 0);

// ============================================================ Elenco

const FILTRI = "attivita.filtri", POSIZIONE = "attivita.posizione", BLOCCO = 50;
const INIZIALI = { testo: "", sport: "", periodo: "", da: "", a: "", ordine: "recenti", record: false };
const ORDINI = {
  recenti: [tr("Più recenti"), (r) => comeData(r.inizio).getTime()], lunghe: [tr("Più lunghe"), (r) => r.distanza_m], durature: [tr("Più tempo"), (r) => r.durata_s],
  veloci: [tr("Più veloci"), (r) => r.velocita_ms], salita: [tr("Più dislivello"), (r) => r.dislivello_m], carico: [tr("Più carico"), (r) => r.carico],
};
const semplice = (s) => (s ?? "").normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();

async function elenco(el, segnale) {
  const { attivita } = await api("attivita", { segnale });
  if (!attivita.length) {
    el.append(h("h1", tr("Attività")), vuoto(tr("Ancora nessuna attività"), tr("Premi Aggiorna in alto a destra per scaricarle da Garmin.")));
    return null;
  }
  for (const r of attivita) r.cerca = semplice(`${r.nome} ${r.tipo} ${SPORT[r.sport]} ${data(r.inizio, { day: "numeric", month: "long", year: "numeric" })}`);
  let f = { ...INIZIALI, ...JSON.parse(sessionStorage.getItem(FILTRI) ?? "{}") };
  const posizione = JSON.parse(sessionStorage.getItem(POSIZIONE) ?? "null");
  sessionStorage.removeItem(POSIZIONE);

  const sommario = h("p.sommario"), lista = h("div.lista"), sentinella = h("div.sentinella");
  const barra = h("div.filtri", { role: "search" });
  const anni = [...new Set(attivita.map((r) => r.inizio.slice(0, 4)))];
  const sportPresenti = Object.keys(SPORT).filter((s) => attivita.some((r) => r.sport === s));
  const cambia = (nuovi) => { f = { ...f, ...nuovi }; sessionStorage.setItem(FILTRI, JSON.stringify(f)); azzera.hidden = !filtrato(); mostra(); };
  const filtrato = () => Object.keys(INIZIALI).some((k) => k !== "ordine" && f[k] !== INIZIALI[k]);
  const tendina = (nome, voci, chiave) => h("select.campo", { "aria-label": nome, onchange: (e) => cambia({ [chiave]: e.target.value }) },
    voci.map(([v, t]) => h("option", { value: v, selected: f[chiave] === v }, t)));
  const cifra = (nome, chiave, segnaposto) => h("input.campo.cifra", { type: "number", min: 0, step: "any", inputmode: "decimal", placeholder: segnaposto, "aria-label": nome, value: f[chiave], oninput: (e) => cambia({ [chiave]: e.target.value }) });
  const azzera = h("button.bottone", { type: "button", onclick: () => { cambia({ ...INIZIALI, ordine: f.ordine }); disegnaFiltri(); } }, tr("Azzera i filtri"));
  let aperti = !!(f.da || f.a || f.record || f.ordine !== INIZIALI.ordine); // un filtro attivo non resta nascosto
  const altri = h("button.bottone", { type: "button", "aria-expanded": String(aperti), onclick: () => { aperti = !aperti; altri.setAttribute("aria-expanded", String(aperti)); barra.querySelector(".altri-filtri").hidden = !aperti; } }, tr("Altri filtri"));
  function disegnaFiltri() {
    azzera.hidden = !filtrato();
    barra.replaceChildren(
      h("input.campo.cerca", { type: "search", placeholder: tr("Cerca per nome o data"), "aria-label": tr("Cerca per nome o data"), value: f.testo, oninput: (e) => cambia({ testo: e.target.value }) }),
      sportPresenti.length > 1 ? scelte([["", tr("Tutti")], ...sportPresenti.map((s) => [s, SPORT[s]])], f.sport, (sport) => cambia({ sport }), tr("Sport")) : "",
      tendina(tr("Periodo"), [["", tr("Da sempre")], ["30", tr("Ultimi 30 giorni")], ["90", tr("Ultimi 90 giorni")], ["365", tr("Ultimi 12 mesi")], ...anni.map((x) => [`a${x}`, tr`Anno ${x}`])], "periodo"),
      altri, h("div.altri-filtri", { hidden: !aperti }, h("span.intervallo", tr("Da"), cifra(tr("Distanza minima in chilometri"), "da", "0"), tr("a"), cifra(tr("Distanza massima in chilometri"), "a", "∞"), tr("km")),
      h("button.bottone.solo-record", { type: "button", "aria-pressed": String(f.record), onclick: (e) => { cambia({ record: !f.record }); e.currentTarget.setAttribute("aria-pressed", String(f.record)); } }, h("i.stella"), tr("Con un record")),
      tendina(tr("Ordine"), Object.entries(ORDINI).map(([k, [t]]) => [k, t]), "ordine")), azzera);
  }

  let voci = [], disegnate = 0, sezione = null, tetto = 1;
  function scegli() {
    const parole = semplice(f.testo).split(/\s+/).filter(Boolean), da = parseFloat(f.da) * 1000, a = parseFloat(f.a) * 1000;
    const limite = /^\d+$/.test(f.periodo) ? Date.now() - f.periodo * 86_400_000 : null, anno = f.periodo.startsWith("a") ? f.periodo.slice(1) : null;
    const [, chiave] = ORDINI[f.ordine];
    return attivita.filter((r) => (!f.sport || r.sport === f.sport) && (!f.record || r.record) && (!anno || r.inizio.startsWith(anno))
      && (limite == null || comeData(r.inizio) >= limite) && (Number.isNaN(da) || (r.distanza_m ?? -1) >= da) && (Number.isNaN(a) || (r.distanza_m ?? Infinity) <= a)
      && parole.every((p) => r.cerca.includes(p)) && (f.ordine === "recenti" || chiave(r) != null))
      .sort((x, y) => chiave(y) - chiave(x));
  }
  const somma = (righe, campo) => righe.reduce((s, r) => s + (r[campo] ?? 0), 0);
  const totali = (righe) => [
    numerino(numero(righe.length), righe.length === 1 ? tr("uscita") : tr("uscite")), somma(righe, "distanza_m") > 0 && numerino(numero(somma(righe, "distanza_m") / 1000), "km"),
    numerino(numero(somma(righe, "durata_s") / 3600, righe.length < 40 ? 1 : 0), tr("ore")), somma(righe, "dislivello_m") > 0 && numerino(numero(somma(righe, "dislivello_m")), tr("m di salita")),
  ];

  function mostra(quante = BLOCCO) {
    const scelte = scegli();
    sommario.replaceChildren(...totali(scelte).filter(Boolean));
    voci = [];
    const perMese = f.ordine === "recenti" ? Map.groupBy(scelte, (r) => r.inizio.slice(0, 7)) : new Map([["", scelte]]);
    for (const [mese, righe] of perMese) righe.forEach((r, i) => voci.push({ r, mese, righe, prima: i === 0, posto: i + 1 }));
    const giorni = new Map();
    for (const r of scelte) giorni.set(r.inizio.slice(0, 10), (giorni.get(r.inizio.slice(0, 10)) ?? 0) + (r.durata_s ?? 0));
    tetto = [...giorni.values()].sort((x, y) => x - y)[Math.floor(giorni.size * 0.97)] || 1;
    disegnate = 0; sezione = null;
    lista.replaceChildren();
    if (!voci.length) lista.append(vuoto(tr("Nessuna attività con questi filtri"), tr("Prova ad allargare il periodo o la distanza.")));
    aggiungi(quante);
  }
  function aggiungi(quante) {
    const pezzo = document.createDocumentFragment();
    for (const v of voci.slice(disegnate, disegnate + quante)) {
      if (v.prima) {
        sezione = h("div.righe");
        pezzo.append(h("section.mese", v.mese && h("header", h("h2", maiuscola(data(`${v.mese}-01`, { month: "long", year: "numeric" }))), striscia(v.mese, v.righe, tetto), h("p.totali", totali(v.righe))), sezione));
      }
      sezione.append(riga(v.r, v.mese ? null : v.posto));
    }
    disegnate += quante;
    lista.append(pezzo);
    sentinella.hidden = disegnate >= voci.length;
  }

  disegnaFiltri();
  el.append(h("div.testa-elenco", h("h1", tr("Attività")), sommario), barra, lista, sentinella);
  mostra(posizione?.n ?? BLOCCO);
  if (posizione) window.scrollTo(0, posizione.y);
  const osserva = new IntersectionObserver((e) => { if (e.some((x) => x.isIntersecting) && disegnate < voci.length) { aggiungi(BLOCCO); osserva.unobserve(sentinella); osserva.observe(sentinella); } }, { rootMargin: "1400px" });
  osserva.observe(sentinella);
  return () => {
    osserva.disconnect();
    if (/^#\/attivita\/./.test(location.hash)) sessionStorage.setItem(POSIZIONE, JSON.stringify({ y: window.scrollY, n: Math.max(BLOCCO, Math.min(disegnate, voci.length)) }));
  };
}

/** Un mese in una striscia: una barra al giorno, alta quanto il tempo di allenamento. */
function striscia(mese, righe, tetto) {
  const [anno, m] = mese.split("-").map(Number), giorni = new Date(anno, m, 0).getDate();
  const el = h("div.striscia", { "aria-hidden": "true" });
  for (let g = 1; g <= giorni; g++) {
    const oggi = righe.filter((r) => +r.inizio.slice(8, 10) === g).sort((x, y) => y.durata_s - x.durata_s);
    const s = oggi.reduce((t, r) => t + (r.durata_s ?? 0), 0);
    el.append(h("i", s > 0 && { title: `${g}: ${oggi.map((r) => r.nome).join(", ")}, ${durata(s)}`, style: { height: `${Math.max(14, Math.min(100, (100 * s) / tetto))}%`, background: coloreSport(oggi[0].sport) } }));
  }
  return el;
}

function riga(r, posto) {
  const colore = coloreSport(r.sport), passo = ritmo(r.velocita_ms, r.sport);
  return h("a.riga", { href: `#/attivita/${r.id}`, style: { "--colore": colore } },
    h("span.forma", r.miniatura?.length ? miniatura(r.miniatura, colore, 72) : h("i.senza-traccia"), posto && h("b.posto", posto)),
    h("span.chi", h("strong", r.nome ?? SPORT[r.sport], r.record && h("span.segno-record", h("i.stella"), tr("Record"))),
      h("span.tenue.piccolo", `${maiuscola(data(r.inizio, { weekday: "short", day: "numeric", month: "short", ...(posto ? { year: "numeric" } : {}) }))}, ${ora(r.inizio)}`)),
    h("span.dati", r.distanza_m ? numerino(unDecimale(r.distanza_m), "km", ".grande") : numerino(numero(r.durata_s / 60), "min", ".grande"),
      r.distanza_m ? numerino(tempo(r.durata_s)) : h("span.dato.salta-stretto"), r.distanza_m && r.velocita_ms ? numerino(passo.valore, passo.unita) : h("span.dato.salta-stretto"),
      r.fc_media ? numerino(numero(r.fc_media), "bpm") : h("span.dato.salta-stretto"), r.dislivello_m ? numerino(numero(r.dislivello_m), tr("m su"), ".salita") : h("span.dato.salta-stretto")));
}

// ============================================================ Dettaglio

const indiceVicino = (lista, x) => { const i = indiceDi(lista, x); return i && Math.abs(lista[i - 1] - x) < Math.abs(lista[i] - x) ? i - 1 : i; };
const riempi = (lista) => { let u = lista.find((v) => v != null) ?? 0; return lista.map((v) => (u = v ?? u)); };
export const quantile = (lista, q) => { const o = lista.filter((v) => v != null).sort((a, b) => a - b); return o[Math.round(q * (o.length - 1))]; };

/** Media mobile centrata su una finestra di secondi. */
function liscia(valori, t, finestra) {
  let a = 0, b = 0, somma = 0, n = 0;
  return valori.map((v, i) => {
    while (b < t.length && t[b] <= t[i] + finestra / 2) { if (valori[b] != null) { somma += valori[b]; n++; } b++; }
    while (t[a] < t[i] - finestra / 2) { if (valori[a] != null) { somma -= valori[a]; n--; } a++; }
    return v == null || !n ? null : somma / n;
  });
}

export const aPasso = (sport) => ["corsa", "cammino", "nuoto"].includes(sport);
const LISCIO = 20;

/** Le grandezze disponibili, nell'ordine dei grafici. `v` sono i valori disegnati, `forza` quelli per i colori (alto = acceso). */
function preparaSerie(a, F, t) {
  const c = coloreSport(a.sport), serie = [], pieno = (k) => F[k]?.some((v) => v != null);
  const interi = (v) => numero(v);
  if (pieno("quota")) serie.push({ k: "quota", nome: tr("Quota"), unita: "m", v: F.quota, scrivi: interi, colore: token("testo-2"), area: true, minimo: 30, sintesi: (v) => tr`da ${numero(Math.min(...v))} a ${numero(Math.max(...v))} m` });
  if (pieno("velocita")) {
    const v = liscia(F.velocita, t, LISCIO), base = a.sport === "nuoto" ? 100 : 1000;
    const media = a.velocita_ms ? tr`media ${ritmoTesto(a.velocita_ms, a.sport)}` : "";
    const nota = tr`media mobile di ${LISCIO} s`;
    if (aPasso(a.sport)) {
      const fermo = a.sport === "nuoto" ? 0.2 : 0.6;
      serie.push({ k: "ritmo", nome: tr("Passo"), unita: base === 100 ? "/100 m" : "/km", v: v.map((x) => (x > fermo ? base / x : null)), forza: v, scrivi: tempo, colore: c, inverso: true, minimo: 40, sintesi: () => `${media}, ${nota}` });
    } else serie.push({ k: "ritmo", nome: tr("Velocità"), unita: tr("km/h"), v: v.map((x) => (x == null ? null : x * 3.6)), scrivi: (x) => numero(x, 1), colore: c, minimo: 6, sintesi: () => `${media}, ${nota}` });
  }
  const media = (campo, k, unita) => (v) => tr`media ${numero(a[campo] ?? mediaPesata(F[k], t, 0, t.length - 1))}, massimo ${numero(Math.max(...v))} ${unita}`;
  if (pieno("fc")) serie.push({ k: "fc", nome: tr("Frequenza cardiaca"), breve: tr("FC"), unita: tr("bpm"), v: F.fc, scrivi: interi, colore: c, minimo: 30, sintesi: media("fc_media", "fc", "bpm") });
  if (pieno("cadenza")) serie.push({ k: "cadenza", nome: tr("Cadenza"), unita: a.sport === "bici" ? tr("rpm") : tr("passi/min"), v: liscia(F.cadenza, t, 10), scrivi: interi, colore: c, minimo: 20, sintesi: () => tr`media ${numero(a.cadenza ?? mediaPesata(F.cadenza, t, 0, t.length - 1))}, media mobile di 10 s` });
  if (pieno("potenza")) serie.push({ k: "potenza", nome: tr("Potenza"), unita: "W", v: liscia(F.potenza, t, LISCIO), scrivi: interi, colore: c, minimo: 60, sintesi: () => tr`media ${numero(a.potenza_w ?? mediaPesata(F.potenza, t, 0, t.length - 1))} W, media mobile di ${LISCIO} s` });
  return serie;
}
function mediaPesata(v, t, a, b) {
  let s = 0, w = 0;
  for (let i = a + 1; i <= b; i++) if (v[i] != null) { const d = t[i] - t[i - 1]; s += v[i] * d; w += d; }
  return w ? s / w : null;
}
function salitaTra(q, a, b) { // conta solo i saliscendi oltre 2 m, per non sommare il rumore
  let su = 0, base = null;
  for (let i = a; i <= b; i++) { if (q[i] == null) continue; base ??= q[i]; if (q[i] > base + 2) { su += q[i] - base; base = q[i]; } else if (q[i] < base) base = q[i]; }
  return su;
}

async function dettaglio(el, id, segnale) {
  const a = await api(`attivita/${encodeURIComponent(id)}`, { segnale });
  document.title = tr`${a.nome ?? SPORT[a.sport]} · Oltrepasso`;
  const colore = coloreSport(a.sport), F = a.flussi ?? {}, t = F.t ?? [];
  const conTraccia = t.length > 2, gps = conTraccia && (F.lat?.filter((v) => v != null).length ?? 0) > 2;
  const dist = conTraccia && F.dist?.some((v) => v > 0) ? riempi(F.dist) : null;
  const serie = conTraccia ? preparaSerie(a, F, t) : [];
  el.style.setProperty("--colore", colore);
  const smonta = [aTuttaLarghezza(el)];
  // Una sola domanda per tutti gli agganci: senza avversari il pulsante non compare.
  const avversario = gps ? api(`sfida/avversari/${a.id}`, { segnale }).then((r) => r.avversari[0] ?? null).catch(() => null) : Promise.resolve(null);

  const collega = (nome, dove, classe) => (dove ? h(`a.bottone.${classe}`, { href: `#/attivita/${dove}` }, nome) : "");
  const navigazione = h("nav.passaggi", { "aria-label": tr("Altre attività") }, h("a.bottone", { href: "#/attivita" }, tr("Tutte le attività")), h("span.spazio"),
    collega(tr("Precedente"), a.precedente, "vicina"), collega(tr("Successiva"), a.successiva, "vicina"));
  const quando = `${maiuscola(data(a.inizio, { weekday: "long", day: "numeric", month: "long", year: "numeric" }))}, ${ora(a.inizio)}`;
  const intestazione = h("div.chi-e", h("h1", a.nome ?? SPORT[a.sport]), h("p", etichettaSport(a.sport), h("span", [quando, a.luogo].filter(Boolean).join(", ")), a.record && h("span.segno-record", h("i.stella"), tr("Record"))), comeAndata(a, segnale));

  const passo = ritmo(a.velocita_ms, a.sport);
  const cifre = [
    a.distanza_m && numeroEroe(numero(a.distanza_m / 1000, 2), "km", tr("Distanza")), numeroEroe(tempo(a.durata_s), "", tr("Tempo")),
    a.distanza_m && a.velocita_ms && numeroEroe(passo.valore, passo.unita, aPasso(a.sport) ? tr("Passo medio") : tr("Velocità media")), a.fc_media && numeroEroe(numero(a.fc_media), "bpm", tr("FC media")),
    a.dislivello_m && numeroEroe(numero(a.dislivello_m), "m", tr("Dislivello")), a.potenza_w && numeroEroe(numero(a.potenza_w), "W", tr("Potenza media")), a.carico && numeroEroe(numero(a.carico), "", tr("Carico"), "carico"),
  ].filter(Boolean);

  // Cursore e tratto passano da qui: mappa, grafici e parziali restano sempre d'accordo.
  let percorso, pannello;
  const legami = {
    cursore(i, da) { if (da !== "mappa") percorso?.cursore(i); if (da !== "grafici") pannello?.cursore(i, true); },
    tratto(x, y) { percorso?.tratto(x, y); pannello?.tratto(x, y); segnaTratto(x, y); },
  };
  const segnaTratto = (x, y) => { for (const r of el.querySelectorAll("[data-da]")) r.classList.toggle("scelta", x != null && +r.dataset.da === x && +r.dataset.a === y); };
  const versoTratto = (x, y) => { legami.tratto(x, y); };

  let palco;
  if (gps) {
    palco = h("div.palco");
    const tela = h("div.tela"), comandi = h("div.angolo"), legenda = h("div.legenda");
    palco.append(tela, h("div.velo"), navigazione, h("div.piede", intestazione, comandi), h("div.fonti-riga", fonti()));
    el.append(palco, h("div.cifre", cifre));
    const colori = serie.filter((s) => ["ritmo", "fc", "quota", "potenza"].includes(s.k)).map((s) => [s.k, { ritmo: s.nome, fc: tr("FC"), quota: tr("Quota"), potenza: tr("Potenza") }[s.k]]);
    const scala = rampa(colore);
    const colora = (k) => {
      const s = serie.find((x) => x.k === k);
      if (!s) { percorso.colora(null); return legenda.replaceChildren(); }
      const forza = s.forza ?? s.v, min = quantile(forza, 0.04), max = quantile(forza, 0.96), larghezza = max - min || 1;
      percorso.colora(forza.map((v) => (v == null ? null : (v - min) / larghezza)));
      const scritto = (v) => (s.inverso ? ritmoTesto(v, a.sport) : `${s.scrivi(v)} ${s.unita}`);
      legenda.replaceChildren(h("span", scritto(min)), h("i", { style: { background: `linear-gradient(90deg, ${[0, 0.25, 0.5, 0.75, 1].map(scala).join(",")})` } }), h("span", scritto(max)));
    };
    // La mappa arriva dopo il resto: la pagina è già leggibile mentre si carica.
    percorsoLuminoso(tela, { lng: F.lng, lat: F.lat, colore, segnale, ogniKm: dist && segniKm(dist), alPassaggio: (i) => legami.cursore(i, "mappa") }).then((p) => {
      if (!p) return;
      percorso = p;
      const primo = colori.some(([k]) => k === "ritmo") ? "ritmo" : colori[0]?.[0];
      colora(primo);
      p.entra();
      if (p.mappa) palco.append(comandiMappa(p.mappa));
      else palco.classList.add("senza-webgl");
      const riviviTasto = h("button.bottone.primario.rivivi", { type: "button", onclick: () => rivivi({ a, el, palco, tela, percorso, serie, t, dist }) }, h("i.triangolo"), tr("Rivivi"));
      const voli = h("div.voli", riviviTasto);
      comandi.append(colori.length > 1 ? scelte(colori, primo, colora, tr("Colora il percorso per")) : "", legenda, voli);
      avversario.then((x) => { if (x && !segnale.aborted) voli.prepend(tastoSfida(a, x, ".sfida")); });
    }).catch((errore) => { if (!segnale.aborted) { console.warn(errore); tela.append(h("p.tenue.nota-tela", tr("La mappa non si è aperta. Il resto della pagina funziona."))); } });
    smonta.push(() => percorso?.libera(), () => palco.fine?.());
  } else {
    el.append(h("div.palco.senza", navigazione, fondale(serie.find((s) => s.k === "fc"), t, colore), h("div.piede", intestazione), h("div.cifre", cifre)));
  }

  const corpo = h("div.corpo");
  el.append(corpo);
  if (!conTraccia) corpo.append(h("p.avviso-traccia", a.distanza_m
    ? tr("Di questa attività ci sono solo i totali: la traccia non è ancora stata scaricata, oppure Garmin non ce l'ha. Premi Aggiorna in alto per riprovare.")
    : tr("Di questa attività Garmin ha registrato solo i totali.")));

  const esito = h("section.scheda.verdetto", { hidden: true });
  corpo.append(esito);
  verdetto(esito, a, segnale);

  if (serie.length) {
    pannello = grafici({ a, serie, t, dist, F, segnale, legami, gps });
    corpo.append(pannello.el);
  }
  const griglia = h("div.griglia");
  corpo.append(griglia);
  const tratti = parziali(a, t, dist, versoTratto, legami);
  const lato = h("div.lato", { class: tratti ? "c5" : "c6" });
  if (a.zone_fc?.some((z) => z.secondi > 0)) lato.append(zone(a.zone_fc));
  if (a.migliori?.length) lato.append(migliori(a, t, dist, versoTratto));
  const altri = altriNumeri(a);
  const pieno = tratti && tratti.querySelectorAll(".parziale").length <= (a.migliori?.length ?? 0) + (a.zone_fc ? 7 : 1);
  if (altri && !pieno) lato.append(altri);
  // Gli altri numeri riempiono la colonna più corta.
  if (tratti) griglia.append(h("div.lato.c7", tratti, pieno && altri));
  if (lato.children.length) griglia.append(lato);
  if (!tratti) lato.classList.replace("c6", "intero");
  if (!tratti && lato.children.length > 1) lato.classList.add("affianca");
  const segmenti = h("section.scheda.segmenti-qui", { hidden: true }), confronto = h("section.scheda.confronto", { hidden: true });
  griglia.append(segmenti, confronto);
  if (gps && dist) segmentiQui(segmenti, a, dist, versoTratto, segnale);
  if (a.percorso) stessoPercorso(confronto, a, segnale, avversario); else if (!gps) stessoSport(confronto, a, segnale);
  if (gps) {
    const visti = F.lat.flatMap((v, i) => (v != null && F.lng[i] != null ? [[F.lng[i], v]] : [])), salto = Math.max(...visti.slice(1).map((p, i) => distanza(visti[i], p)));
    corpo.append(h("p.tenue.piccolo.nota-mappa", salto > 300 && tr("Dove il GPS non ha registrato, la mappa unisce i punti con una linea dritta. "), NOTA_MAPPA));
  }
  return () => smonta.forEach((f) => f());
}

const numeroEroe = (valore, unita, nome, spiega) => h("div.cifra-eroe", h("span.numero", valore, unita && h("small", unita)), h("span.etichetta", nome, spiega && perche(spiega)));

/** Il palco occupa tutta la finestra anche se main è più stretto; esclude la barra di scorrimento. */
function aTuttaLarghezza(el) {
  const misuraLargo = () => el.style.setProperty("--largo", `${document.documentElement.clientWidth}px`);
  misuraLargo();
  const o = new ResizeObserver(misuraLargo);
  o.observe(document.documentElement);
  return () => o.disconnect();
}

function segniKm(dist) {
  const totale = dist.at(-1) / 1000, ogni = totale > 60 ? 10 : totale > 25 ? 5 : totale > 12 ? 2 : 1, segni = [];
  for (let n = ogni; n < totale; n += ogni) segni.push({ n, i: indiceDi(dist, n * 1000) });
  return segni;
}

/** Senza mappa, il battito diventa il paesaggio della pagina. */
function fondale(s, t, colore) {
  const ns = "http://www.w3.org/2000/svg", svg = document.createElementNS(ns, "svg");
  svg.setAttribute("class", "fondale"); svg.setAttribute("viewBox", "0 0 1000 100"); svg.setAttribute("preserveAspectRatio", "none"); svg.setAttribute("aria-hidden", "true");
  if (!s) return svg;
  const min = quantile(s.v, 0.01), max = quantile(s.v, 1), punti = s.v.map((v, i) => (v == null ? null : `${((1000 * t[i]) / t.at(-1)).toFixed(1)},${(96 - (86 * (v - min)) / (max - min || 1)).toFixed(1)}`)).filter(Boolean);
  for (const [d, attributi] of [[`M0,100L${punti.join("L")}L1000,100Z`, { fill: colore, opacity: 0.13 }], [`M${punti.join("L")}`, { fill: "none", stroke: colore, "stroke-width": 1.5, "vector-effect": "non-scaling-stroke", opacity: 0.32 }]]) {
    const p = document.createElementNS(ns, "path");
    p.setAttribute("d", d);
    for (const [k, v] of Object.entries(attributi)) p.setAttribute(k, v);
    svg.append(p);
  }
  return svg;
}

// --- Grafici allineati ------------------------------------------------------

const passoTondo = (ampiezza, tempi) => (tempi ? [5, 10, 15, 20, 30, 60, 120, 300, 600] : [1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000]).find((p) => ampiezza / p <= 4.2) ?? ampiezza / 3;

function grafici({ a, serie, t, dist, F, segnale, legami, gps }) {
  const SX = 50, DX = 14, TESTA = 30, ALTO = innerWidth < 760 ? 74 : 92, STACCO = 14;
  const altezza = serie.length * (TESTA + ALTO + STACCO) + 22;
  let asse = dist ? "distanza" : "tempo", X = dist ?? t, vista = null, tratto = null, scegliTratto = false;
  const scriviX = (x) => (asse === "distanza" ? km(x) : tempo(x));
  const cima = (j) => j * (TESTA + ALTO + STACCO) + TESTA;

  const tela = h("div", { style: { height: `${altezza}px` } });
  const linea = h("i.cursore-x", { hidden: true }), punti = serie.map((s) => h("i.punto", { hidden: true, style: { background: s.colore } }));
  const fascia = h("i.fascia", { hidden: true }), fumetto = h("div.fumetto", { hidden: true, role: "status" });
  const strato = h("div.strato", { tabindex: 0, role: "application", "aria-label": tr("Grafici dell'attività. Frecce per scorrere, Maiusc e frecce per scegliere un tratto, Esc per toglierlo."), style: { left: `${SX}px`, right: `${DX}px` } }, fascia, linea, punti, fumetto);
  const pila = h("div.pila", tela, serie.map((s, j) => h("p.nome-serie", { style: { top: `${cima(j) - TESTA + 4}px` } }, h("strong", s.nome), h("span", s.sintesi(s.v.filter((v) => v != null))))), strato);
  const riepilogo = h("div.riepilogo-tratto");
  const dito = h("button.bottone.solo-dito", { type: "button", "aria-pressed": "false", onclick: () => { scegliTratto = !scegliTratto; dito.setAttribute("aria-pressed", String(scegliTratto)); } }, tr("Scegli un tratto"));

  for (const s of serie) {
    let min = s.inverso || s.k === "ritmo" ? quantile(s.v, 0.003) : Math.min(...s.v.filter((v) => v != null)), max = s.inverso || s.k === "ritmo" ? quantile(s.v, s.inverso ? 0.98 : 1) : Math.max(...s.v.filter((v) => v != null));
    if (max - min < s.minimo) { const c = (max + min) / 2; min = Math.max(0, c - s.minimo / 2); max = c + s.minimo / 2; }
    s.passo = passoTondo(max - min, s.inverso);
    s.min = s.k === "quota" ? min - (max - min) * 0.06 : min - (max - min) * 0.05; s.max = max + (max - min) * 0.06;
    s.tacche = [];
    for (let v = Math.ceil(s.min / s.passo) * s.passo; v <= s.max; v += s.passo) s.tacche.push(v);
  }
  const estremi = () => vista ?? [X[0], X.at(-1)];
  const opzioni = () => {
    const [x0, x1] = estremi(), ampiezza = x1 - x0;
    const passoX = asse === "distanza" ? [100, 200, 500, 1000, 2000, 5000, 10_000, 20_000, 50_000].find((p) => ampiezza / p <= (innerWidth < 760 ? 5 : 11)) : [30, 60, 120, 300, 600, 900, 1800, 3600, 7200].find((p) => ampiezza / p <= (innerWidth < 760 ? 5 : 10));
    const taccheX = [];
    for (let v = Math.ceil(x0 / passoX - 1e-9) * passoX; v <= x1; v += passoX) taccheX.push(v || 0);
    return {
      ...baseGrafico(), tooltip: { show: false }, animation: false,
      grid: serie.map((_, j) => ({ left: SX, right: DX, top: cima(j), height: ALTO, outerBoundsMode: "none" })),
      xAxis: serie.map((_, j) => asseX({ type: "value", gridIndex: j, min: x0, max: x1, axisLine: { show: j === serie.length - 1, onZero: false, lineStyle: { color: token("linea") } },
        axisLabel: { show: j === serie.length - 1, color: token("testo-2"), customValues: taccheX, hideOverlap: true, formatter: (v) => (asse === "distanza" ? `${numero(Math.abs(v) / 1000, passoX < 1000 ? 1 : 0)} km` : tempo(v)) } })),
      yAxis: serie.map((s, j) => asseY({ type: "value", gridIndex: j, min: s.min, max: s.max, inverse: Boolean(s.inverso), axisLabel: { color: token("testo-2"), customValues: s.tacche, formatter: s.scrivi },
        splitLine: { show: true, lineStyle: { color: token("piano-2") } }, axisTick: { show: false, customValues: s.tacche } })),
      series: serie.map((s, j) => ({ type: "line", xAxisIndex: j, yAxisIndex: j, data: X.map((x, i) => [x, s.v[i]]), showSymbol: false, silent: true, clip: true, lineStyle: { color: s.colore, width: 2, join: "round", cap: "round" },
        areaStyle: s.inverso ? undefined : { color: s.colore, opacity: s.area ? 0.14 : 0.08, origin: "start" } })),
    };
  };
  let g = null;
  const disegna = () => { g?.setOption(opzioni(), { notMerge: true }); mostraTratto(); };
  requestAnimationFrame(() => { if (!segnale.aborted) { g = grafico(tela, opzioni()); mostraTratto(); } });

  const largo = () => strato.clientWidth || 1;
  const aPx = (x) => { const [x0, x1] = estremi(); return ((x - x0) / (x1 - x0)) * largo(); };
  const daPx = (px) => { const [x0, x1] = estremi(); return x0 + (Math.min(1, Math.max(0, px / largo()))) * (x1 - x0); };

  let attuale = null;
  function cursore(i, fuori) {
    attuale = i;
    const px = i == null ? -1 : aPx(X[i]), nascosto = i == null || px < -1 || px > largo() + 1;
    linea.hidden = fumetto.hidden = nascosto;
    for (const p of punti) p.hidden = nascosto;
    if (nascosto) return;
    linea.style.transform = `translateX(${px}px)`;
    serie.forEach((s, j) => {
      const v = s.v[i], q = (v - s.min) / (s.max - s.min), dentro = v != null && q >= -0.02 && q <= 1.02;
      punti[j].hidden = !dentro;
      if (dentro) punti[j].style.transform = `translate(${px}px, ${cima(j) + ALTO * (s.inverso ? q : 1 - q)}px)`;
    });
    fumetto.replaceChildren(h("b", [dist && km(dist[i]), tempo(t[i])].filter(Boolean).join(" · ")),
      ...serie.map((s) => h("span", h("i", { style: { background: s.colore } }), h("strong", s.v[i] == null ? ASSENTE : `${s.scrivi(s.v[i])} ${s.unita}`), s.breve ?? s.nome)));
    const destra = px > largo() / 2;
    fumetto.style.transform = `translate(${px + (destra ? -14 : 14)}px, 0) translateX(${destra ? "-100%" : "0"})`;
    if (!fuori) legami.cursore(i, "grafici");
  }
  function mostraTratto() {
    fascia.hidden = !tratto || Boolean(vista);
    if (tratto) {
      const [x, y] = tratto.map((i) => Math.min(largo(), Math.max(0, aPx(X[i]))));
      fascia.style.left = `${x}px`; fascia.style.width = `${Math.max(1, y - x)}px`;
    }
    riepilogo.replaceChildren(...(tratto ? medieTratto(...tratto) : [h("p.tenue", h("span.con-mouse", tr("Trascina sui grafici per misurare un tratto.")), h("span.con-dito", tr("Premi «Scegli un tratto» e trascina sui grafici.")))]));
  }
  function medieTratto(x, y) {
    const s = t[y] - t[x], m = dist && dist[y] - dist[x], r = m > 0 && s > 0 ? ritmo(m / s, a.sport) : null;
    const uno = (v, unita, nome) => v != null && Number.isFinite(v) && h("span.valore-tratto", h("strong", numero(v), h("small", unita)), nome);
    return [
      h("div.valori", h("span.valore-tratto", h("strong", dist ? numero(m / 1000, 2) : tempo(s), dist && h("small", tr("km"))), dist ? tr`da ${numero(dist[x] / 1000, 2)} a ${numero(dist[y] / 1000, 2)}` : tr("durata")),
        dist && h("span.valore-tratto", h("strong", tempo(s)), tr("tempo")), r && h("span.valore-tratto", h("strong", r.valore, h("small", r.unita)), aPasso(a.sport) ? tr("passo medio") : tr("velocità media")),
        F.fc && uno(mediaPesata(F.fc, t, x, y), "bpm", tr("FC media")), F.quota && uno(salitaTra(F.quota, x, y), "m", tr("salita")), F.potenza && uno(mediaPesata(F.potenza, t, x, y), "W", tr("potenza media")), F.cadenza && uno(mediaPesata(F.cadenza, t, x, y), a.sport === "bici" ? tr("rpm") : tr("passi/min"), tr("cadenza media"))),
      h("div.azioni", gps && m >= (a.sport === "bici" ? 400 : 200) && h("a.bottone", { href: `#/segmenti/nuovo/${a.id}/${Math.round(dist[x])}/${Math.round(dist[y])}` }, tr("Crea segmento")), h("button.bottone", { type: "button", onclick: () => { vista = vista ? null : [X[x], X[y]]; disegna(); } }, vista ? tr("Vedi tutto") : tr("Ingrandisci")), h("button.bottone", { type: "button", onclick: () => { vista = null; legami.tratto(null); disegna(); } }, tr("Togli"))),
    ];
  }

  // Puntatore: passa per leggere, trascina per scegliere. Col dito trascinare legge, salvo «Scegli un tratto».
  let inizio = null, mosso = false;
  const indiceEvento = (e) => indiceVicino(X, daPx(e.clientX - strato.getBoundingClientRect().left));
  strato.addEventListener("pointerdown", (e) => {
    if (e.button || (e.target.closest("button"))) return;
    strato.setPointerCapture(e.pointerId);
    if (e.pointerType === "mouse" || scegliTratto) { inizio = { i: indiceEvento(e), x: e.clientX }; mosso = false; }
    cursore(indiceEvento(e));
  });
  strato.addEventListener("pointermove", (e) => {
    const i = indiceEvento(e);
    cursore(i);
    if (inizio && (mosso ||= Math.abs(e.clientX - inizio.x) > 5) && i !== inizio.i) legami.tratto(Math.min(i, inizio.i), Math.max(i, inizio.i));
  });
  const fine = (e) => {
    if (inizio && !mosso && e.type === "pointerup" && tratto) { legami.tratto(null); if (vista) { vista = null; disegna(); } }
    inizio = null;
    if (e.pointerType !== "mouse") { scegliTratto = false; dito.setAttribute("aria-pressed", "false"); }
  };
  strato.addEventListener("pointerup", fine);
  strato.addEventListener("pointercancel", fine);
  strato.addEventListener("pointerleave", () => { if (!inizio) { cursore(null); legami.cursore(null, "grafici"); } });
  strato.addEventListener("blur", () => cursore(null));
  let perno = null;
  strato.addEventListener("keydown", (e) => {
    const verso = { ArrowLeft: -1, ArrowRight: 1, PageDown: -10, PageUp: 10 }[e.key];
    if (e.key === "Escape") { perno = null; vista = null; legami.tratto(null); return disegna(); }
    if (!verso) return;
    e.preventDefault();
    const prima = attuale ?? 0, i = Math.min(X.length - 1, Math.max(0, prima + verso * Math.ceil(X.length / 200)));
    if (e.shiftKey) { perno ??= prima; if (perno !== i) legami.tratto(Math.min(perno, i), Math.max(perno, i)); } else perno = null;
    cursore(i);
  });
  const osserva = new ResizeObserver(() => (strato.isConnected ? mostraTratto() : osserva.disconnect()));
  osserva.observe(strato);

  const el = h("section.scheda.grafici", h("header", h("h2", tr("Come è andata")), dito,
    dist && scelte([["distanza", tr("Distanza")], ["tempo", tr("Tempo")]], asse, (v) => { asse = v; X = v === "distanza" ? dist : t; vista = null; disegna(); }, tr("Asse orizzontale"))), riepilogo, pila);
  mostraTratto();
  return { el, cursore, tratto(x, y) { tratto = x == null ? null : [x, y]; mostraTratto(); } };
}

// --- Parziali, zone, migliori ----------------------------------------------

function parziali(a, t, dist, scegli, legami) {
  const lunghezza = a.distanza_m ?? 0, passoKm = lunghezza > 70_000 ? 10 : lunghezza > 25_000 ? 5 : 1;
  const raggruppa = (lista, n) => {
    if (n === 1) return lista;
    const gruppi = [];
    for (let i = 0; i < lista.length; i += n) {
      const g = lista.slice(i, i + n), s = (k) => g.reduce((x, r) => x + (r[k] ?? 0), 0), tempoFc = g.reduce((x, r) => x + (r.fc_media ? r.tempo_s : 0), 0);
      gruppi.push({ n: g[0].n, distanza_m: s("distanza_m"), tempo_s: s("tempo_s"), dislivello_m: g.some((r) => r.dislivello_m != null) ? s("dislivello_m") : null, fc_media: tempoFc ? g.reduce((x, r) => x + (r.fc_media ?? 0) * r.tempo_s, 0) / tempoFc : null });
    }
    return gruppi;
  };
  let metri = 0;
  const chilometri = raggruppa(a.km ?? [], passoKm).map((r) => {
    const da = metri; metri += r.distanza_m;
    const intero = r.distanza_m > passoKm * 950;
    return { ...r, etichetta: intero ? numero(Math.round(metri / 1000)) : numero(metri / 1000, 1), posti: dist && [indiceVicino(dist, da), indiceVicino(dist, metri)] };
  });
  const giri = (a.giri ?? []).map((g) => ({ ...g, etichetta: numero(g.n), posti: t.length && g.inizio_s != null ? [indiceVicino(t, g.inizio_s), indiceVicino(t, g.inizio_s + g.tempo_s)] : null }));
  const viste = [chilometri.length > 1 && ["km", passoKm === 1 ? tr("Chilometri") : tr`Ogni ${passoKm} km`, chilometri], giri.length > 1 && ["giri", tr("Giri"), giri]].filter(Boolean);
  if (!viste.length) return null;

  const corpo = h("div.parziali");
  const disegna = (nome) => {
    const righe = viste.find(([k]) => k === nome)[2].filter((r) => r.tempo_s > 0), conMetri = righe.filter((r) => r.distanza_m > 0);
    const media = conMetri.reduce((x, r) => x + r.distanza_m, 0) / conMetri.reduce((x, r) => x + r.tempo_s, 0);
    const scarto = (r) => (r.distanza_m > 0 ? r.distanza_m / r.tempo_s / media - 1 : 0), pieni = righe.filter((r) => r.distanza_m > 200);
    const massimo = Math.max(0.03, ...pieni.map((r) => Math.abs(scarto(r)))), migliore = pieni.length > 2 ? pieni.reduce((m, r) => (scarto(r) > scarto(m) ? r : m)) : null;
    const conSalita = righe.some((r) => r.dislivello_m != null), conFc = righe.some((r) => r.fc_media), conDistanza = nome === "giri" && conMetri.length;
    corpo.replaceChildren(h("div.intesta", h("span", nome === "giri" ? tr("Giro") : tr("km")), h("span", conMetri.length ? (aPasso(a.sport) ? tr("Passo") : tr("Velocità")) : tr("Tempo")),
      h("span.asse", h("span", tr("più lento")), h("span", tr`media ${ritmoTesto(media, a.sport)}`), h("span", tr("più veloce"))), h("span", conFc ? tr("FC") : ""), h("span.fine", conDistanza ? tr("Distanza") : conSalita ? tr("Salita") : "")),
      ...righe.map((r) => {
        const s = scarto(r), quota = Math.min(1, Math.abs(s) / massimo) * 50, v = ritmo(r.distanza_m / r.tempo_s, a.sport);
        const barra = h("span.barra", h("i", { style: { width: `${quota}%`, [s >= 0 ? "left" : "right"]: "50%", background: s >= 0 ? "var(--colore)" : "var(--testo-3)" }, class: s >= 0 ? "veloce" : "lento" }));
        return h(r.posti ? "button.parziale" : "div.parziale", r.posti && { type: "button", "data-da": r.posti[0], "data-a": r.posti[1], title: tr`${km(r.distanza_m)} in ${tempo(r.tempo_s)}, ${ritmoTesto(r.distanza_m / r.tempo_s, a.sport)}`,
          onclick: (e) => (e.currentTarget.classList.contains("scelta") ? scegli(null) : scegli(...r.posti)), onmouseenter: () => legami.cursore(r.posti[1]), onmouseleave: () => legami.cursore(null) },
          h("span.tenue", r.etichetta), h("strong", r.distanza_m > 0 ? v.valore : tempo(r.tempo_s), r === migliore && h("i.stella", { title: tr("Il più veloce"), role: "img", "aria-label": tr("Il più veloce") })), barra, h("span", r.fc_media ? numero(r.fc_media) : conFc ? ASSENTE : ""),
          h("span.fine.tenue", conDistanza ? km(r.distanza_m) : conSalita ? conUnita(r.dislivello_m, "m") : ""));
      }));
  };
  disegna(viste[0][0]);
  return h("section.scheda", h("header", h("h2", tr("Parziali")), viste.length > 1 ? scelte(viste.map(([k, n]) => [k, n]), viste[0][0], disegna, tr("Tipo di parziali")) : ""), corpo);
}

function zone(lista) {
  const totale = lista.reduce((s, z) => s + z.secondi, 0), massimo = Math.max(...lista.map((z) => z.secondi));
  return h("section.scheda", h("header", h("h2", tr("Zone di frequenza")), perche("zone")), h("div.zone", [...lista].reverse().map((z) =>
    h("div.zona", h("span", h("strong", `Z${z.zona}`), h("small", z.a ? `${numero(z.da)}–${numero(z.a)}` : tr`da ${numero(z.da)}`)),
      h("span.binario", h("i", { style: { width: `${(100 * z.secondi) / massimo}%`, background: `var(--z${z.zona})` } })), h("span", h("strong", tempo(z.secondi)), h("small", `${numero((100 * z.secondi) / totale)}%`))))));
}

function migliori(a, t, dist, scegli) {
  // Il tempo ufficiale viene dall'API; qui si cerca solo dove mostrarlo sulla traccia.
  const dove = (metri) => {
    if (!dist) return null;
    let meglio = null, minimo = Infinity, i = 0;
    for (let j = 0; j < dist.length; j++) { while (dist[j] - dist[i + 1] >= metri) i++; if (dist[j] - dist[i] >= metri && t[j] - t[i] < minimo) { minimo = t[j] - t[i]; meglio = [i, j]; } }
    return meglio;
  };
  return h("section.scheda", h("header", h("h2", tr("Migliori tempi in questa uscita")), perche("record")), h("div.migliori", a.migliori.map((m) => {
    const posti = dove(m.distanza_m);
    return h("button.migliore", { type: "button", disabled: !posti, "data-da": posti?.[0], "data-a": posti?.[1], title: posti ? tr("Mostra dove") : null, onclick: (e) => (e.currentTarget.classList.contains("scelta") ? scegli(null) : scegli(...posti)) },
      h("span.tenue", m.etichetta), h("strong", tempo(m.tempo_s)), h("span.piccolo", ritmoTesto(m.distanza_m / m.tempo_s, a.sport)), m.posizione === 1 ? h("span.segno-record", h("i.stella"), tr("Record")) : m.posizione ? h("span.tenue.piccolo", tr`${m.posizione}º di sempre`) : h("span"));
  })));
}

function altriNumeri(a) {
  const gradi = a.temperatura_min != null && (a.temperatura_max == null || Math.round(a.temperatura_min) === Math.round(a.temperatura_max) ? [numero(a.temperatura_min), "°C"] : [`${numero(a.temperatura_min)}–${numero(a.temperatura_max)}`, "°C"]);
  const voci = [
    a.fc_max && [tr("FC massima"), numero(a.fc_max), "bpm"], a.cadenza && [tr("Cadenza media"), numero(a.cadenza), a.sport === "bici" ? tr("rpm") : tr("passi/min")], a.potenza_norm_w && [tr("Potenza normalizzata"), numero(a.potenza_norm_w), "W"],
    a.calorie && [tr("Calorie"), numero(a.calorie), "kcal"], a.tempo_movimento_s && Math.abs(a.tempo_movimento_s - a.durata_s) > 5 && [tr("In movimento"), tempo(a.tempo_movimento_s)], a.quota_max_m != null && [tr("Quota massima"), numero(a.quota_max_m), "m"],
    a.effetto_aerobico != null && [tr("Effetto aerobico"), numero(a.effetto_aerobico, 1), tr("su 5")], a.effetto_anaerobico != null && [tr("Effetto anaerobico"), numero(a.effetto_anaerobico, 1), tr("su 5")], a.vo2max && [tr("VO₂ max stimato"), numero(a.vo2max)], gradi && [tr("Temperatura"), ...gradi],
  ].filter(Boolean);
  return voci.length ? h("section.scheda", h("header", h("h2", tr("Altri numeri"))), h("div.altri", voci.map(([n, v, unita]) => misura(n, v, { unita })))) : null;
}

// --- Confronti --------------------------------------------------------------

function graficoUscite(dove, uscite, attuale, { tipo, valore, scrivi, inverso, colore }) {
  const valori = uscite.map(valore), min = Math.min(...valori), max = Math.max(...valori), aria = (max - min) * 0.08 || max * 0.05;
  const passo = inverso ? [5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600].find((p) => (max - min + 2 * aria) / p <= 4) : [600, 900, 1200, 1800, 3600, 7200].find((p) => max / p <= 4);
  const g = grafico(dove, {
    ...baseGrafico(), grid: { left: 54, right: 16, top: 16, bottom: 28, outerBoundsMode: "none" },
    tooltip: { ...baseGrafico().tooltip, trigger: "item", formatter: ({ dataIndex: i }) => `${scrivi(valori[i])}\n${data(uscite[i].data ?? uscite[i].inizio)}${uscite[i].fc_media ? tr`\nFC ${numero(uscite[i].fc_media)} bpm` : ""}` },
    xAxis: tipo === "bar" ? asseX({ type: "category", data: uscite.map((u) => data(u.inizio, { day: "numeric", month: "short" })) }) : asseX({ type: "time", axisLabel: { color: token("testo-2"), hideOverlap: true, formatter: (v) => new Date(v).toLocaleDateString(LOCALE, Math.abs(comeData(uscite.at(-1).data) - comeData(uscite[0].data)) < 180 * 864e5 ? { day: "numeric", month: "short" } : { month: "short", year: "2-digit" }) } }),
    yAxis: asseY({ type: "value", inverse: inverso, min: inverso ? Math.floor((min - aria) / passo) * passo : 0, max: inverso ? Math.ceil((max + aria) / passo) * passo : Math.ceil((max * 1.05) / passo) * passo, interval: passo, axisLabel: { color: token("testo-2"), formatter: scrivi } }),
    series: [{
      type: tipo, data: uscite.map((u, i) => ({ value: tipo === "bar" ? valori[i] : [comeData(u.data).getTime(), valori[i]], itemStyle: { color: String(u.id) === String(attuale) ? token("accento") : colore, borderColor: token("piano"), borderWidth: tipo === "bar" ? 0 : 2, borderRadius: tipo === "bar" ? [4, 4, 0, 0] : 0, opacity: tipo === "bar" && String(u.id) !== String(attuale) ? 0.5 : 1 }, symbolSize: String(u.id) === String(attuale) ? 16 : 10 })),
      symbol: "circle", barMaxWidth: 24, cursor: "pointer", lineStyle: { color: colore, width: 2, opacity: 0.45 },
    }],
  });
  g.on("click", ({ dataIndex }) => { location.hash = `#/attivita/${uscite[dataIndex].id}`; });
}

async function stessoPercorso(scheda, a, segnale) {
  let trovato;
  try { trovato = (await api("percorsi", { segnale })).percorsi.find((p) => p.id === a.percorso.id); } catch (errore) { if (!segnale.aborted) avviso(errore.message); return; }
  const uscite = trovato?.uscite.filter((u) => u.tempo_s > 0).sort((x, y) => (x.data < y.data ? -1 : 1)) ?? [];
  if (uscite.length < 2) return;
  const veloci = [...uscite].sort((x, y) => x.tempo_s - y.tempo_s), questa = uscite.find((u) => String(u.id) === String(a.id)), posto = veloci.indexOf(questa) + 1, migliore = veloci[0];
  const frase = !questa ? tr`${uscite.length} uscite su questo percorso.` : posto === 1 ? tr`È la tua uscita più veloce delle ${uscite.length} fatte qui: ${tempo(veloci[1].tempo_s - questa.tempo_s)} meglio della seconda.`
    : tr`${posto}ª più veloce su ${uscite.length}, a ${tempo(questa.tempo_s - migliore.tempo_s)} dalla migliore.`;
  const dove = h("div.grafico");
  scheda.replaceChildren(h("header", h("h2", tr("Altre volte su questo percorso")), perche("percorsi")), h("p.frase", frase), h("div.fianco", dove,
    h("div.classifica", [...new Set([...veloci.slice(0, 5), questa])].filter(Boolean).map((u) => h("a", { href: `#/attivita/${u.id}`, "aria-current": u === questa ? "true" : null }, h("span.tenue", `${veloci.indexOf(u) + 1}ª`), h("strong", tempo(u.tempo_s)), h("span.tenue", data(u.data)), h("span.tenue", questa && u !== questa ? `${u.tempo_s < questa.tempo_s ? "−" : "+"}${tempo(Math.abs(u.tempo_s - questa.tempo_s))}` : tr("questa")))))),
    h("p.tenue.piccolo", tr("Tempo totale di ogni uscita, più veloce in alto. Premi un punto per aprirla.")));
  scheda.hidden = false;
  graficoUscite(dove, uscite, a.id, { tipo: "line", valore: (u) => u.tempo_s, scrivi: tempo, inverso: true, colore: coloreSport(a.sport) });
}

/** Il diario accanto al titolo: se la seduta è già raccontata si legge, altrimenti si racconta. */
function comeAndata(a, segnale) {
  const el = h("div.come-andata");
  const scrivi = (voce) => el.replaceChildren(...(voce ? [h("span.tenue", voce.testo)] : []), h("button.bottone", { type: "button", onclick: () => racconta(a, (esito) => { scrivi(esito?.voce); avviso(esito ? esito.effetto : tr("Racconto cancellato.")); }) }, voce ? tr("Modifica") : tr("Racconta com'è andata")));
  api(`diario/${a.id}`, { segnale }).then(({ voce }) => scrivi(voce)).catch(() => {});
  return el;
}

const tastoSfida = (a, x, classe = "") => h(`a.bottone${classe}`, { href: `#/sfida/${a.id}/${x.id}`, title: tr`Contro l'uscita del ${data(x.data)}` }, tr("Sfida"));

/** I segmenti salvati che questa uscita attraversa, ognuno con il suo passaggio migliore. */
async function segmentiQui(scheda, a, dist, scegli, segnale) {
  let elenco;
  try { ({ segmenti: elenco } = await api(`segmenti?attivita=${a.id}`, { segnale })); } catch { return; }
  const righe = (elenco ?? []).filter((s) => s.qui?.length).map((s) => ({ s, q: s.qui.reduce((m, x) => (x.tempo_s < m.tempo_s ? x : m)) }));
  if (!righe.length || segnale.aborted) return;
  scheda.replaceChildren(h("header", h("h2", tr("Segmenti in questa uscita")), h("a.bottone", { href: "#/segmenti" }, tr("Tutti i segmenti"))), h("div.passaggi-qui", righe.map(({ s, q }) => {
    const posti = [indiceVicino(dist, q.da_m), indiceVicino(dist, q.a_m)];
    return h("div.passaggio",
      h("button.migliore", { type: "button", "data-da": posti[0], "data-a": posti[1], title: tr("Mostra dove"), onclick: (e) => (e.currentTarget.classList.contains("scelta") ? scegli(null) : scegli(...posti)) },
        h("span.nome-segmento", s.nome, h("small", [km(s.distanza_m), s.pendenza != null && Math.abs(s.pendenza) >= 1 && `${numero(s.pendenza, 1)}%`, s.qui.length > 1 && tr`${s.qui.length} passaggi`].filter(Boolean).join(", "))),
        h("strong", tempo(q.tempo_s)), h("span.piccolo", ritmoTesto(s.distanza_m / q.tempo_s, a.sport)),
        q.posizione === 1 && s.n > 1 ? h("span.segno-record", h("i.stella"), tr("Migliore")) : h("span.tenue.piccolo", s.n > 1 && q.posizione ? tr`${q.posizione}º su ${s.n}` : "")),
      h("a.bottone", { href: `#/segmenti/${s.id}`, "aria-label": tr`Apri il segmento ${s.nome}` }, tr("Apri")));
  })));
  scheda.hidden = false;
}

async function stessoSport(scheda, a, segnale) {
  let simili;
  try { simili = (await api("attivita", { segnale })).attivita.filter((r) => r.sport === a.sport && r.durata_s > 0).reverse(); } catch (errore) { if (!segnale.aborted) avviso(errore.message); return; }
  const qui = simili.findIndex((r) => String(r.id) === String(a.id));
  if (simili.length < 3 || qui < 0) return;
  const inizio = Math.max(0, Math.min(qui - 12, simili.length - 24)), gruppo = simili.slice(inizio, inizio + 24), dove = h("div.grafico");
  const media = gruppo.reduce((s, r) => s + r.durata_s, 0) / gruppo.length, diff = a.durata_s - media;
  scheda.replaceChildren(h("header", h("h2", tr("Accanto alle altre"))), h("p.frase", Math.abs(diff) < 90 ? tr("Durata in linea con la media di quelle qui sotto.") : tr`${durata(Math.abs(diff))} ${diff > 0 ? tr("più lunga") : tr("più corta")} della media di quelle qui sotto.`), dove,
    h("p.tenue.piccolo", tr`Durata delle attività vicine di tipo ${SPORT[a.sport].toLowerCase()}. Premi una barra per aprirla.`));
  scheda.hidden = false;
  graficoUscite(dove, gruppo, a.id, { tipo: "bar", valore: (r) => r.durata_s, scrivi: (s) => (s ? tempo(s) : "0"), colore: coloreSport(a.sport) });
}

// --- Rivivi -----------------------------------------------------------------

function rivivi({ a, el, palco, tela, percorso, serie, t, dist }) {
  if (palco.classList.contains("vivo")) return;
  const { punti, strada, lungo, validi } = percorso.dati, mappa = percorso.mappa, piu = (f) => serie.find((s) => s.k === f);
  // Orologio del volo: le soste contano poco, così non si resta fermi.
  const passi = t.slice(1).map((x, i) => x - t[i]), tetto = Math.max(12, 3 * quantile(passi, 0.5)), orologio = [0];
  validi.forEach((v, k) => { if (k) orologio.push(orologio[k - 1] + Math.min(t[v] - t[validi[k - 1]], tetto)); });
  const fine = orologio.at(-1), durataVolo = Math.min(100, Math.max(45, lungo / 220));
  let ora = 0, va = !movimentoRidotto, velocita = 1, prima = null, giro = 0, bussola = null, ultimoFilo = -1, ultimoTesto = -1, vivo = true, partita = false;

  const interpola = (o) => { const k = Math.max(1, indiceDi(orologio, o)), q = Math.min(1, Math.max(0, (o - orologio[k - 1]) / (orologio[k] - orologio[k - 1] || 1))); return { k, q }; };
  const respiro = Math.min(lungo * 0.05, a.sport === "bici" ? 700 : 260), { centro, direzione } = guida(punti, strada, respiro);
  const zoomVolo = a.sport === "bici" ? 13.4 : 14.5;

  const valori = [[tr("Percorso"), (i) => (dist ? [numero(dist[i] / 1000, 2), "km"] : [ASSENTE])], [tr("Tempo"), (i) => [tempo(t[i])]], ...["ritmo", "fc", "quota", "potenza"].map(piu).filter(Boolean).map((s) => [s.breve ?? s.nome, (i) => (s.v[i] == null ? [ASSENTE] : [s.scrivi(s.v[i]), s.unita])])]
    .map(([nome, leggi]) => { const v = h("span.numero"); return { leggi, v, el: h("div.valore", v, h("span", nome)) }; });
  const profilo = profiloQuota(piu("quota"), validi, orologio);
  const cursore = h("input", { type: "range", min: 0, max: 1000, value: 0, step: 1, "aria-label": tr("Punto del percorso"), oninput: () => { ora = (cursore.value / 1000) * fine; bussola = null; aggiorna(0, true); } });
  const tasto = h("button.bottone.primario.gioca", { type: "button", onclick: () => { if (ora >= fine) { ora = 0; bussola = null; } va = !va; stato(); } });
  const stato = () => { tasto.textContent = va ? tr("Pausa") : ora >= fine ? tr("Da capo") : tr("Vai"); };
  const cruscotto = h("div.cruscotto", h("div.valori-volo", valori.map((x) => x.el)), h("div.profilo", profilo.el, cursore),
    h("div.tasti", tasto, scelte([[1, "1×"], [2, "2×"], [4, "4×"]], 1, (v) => { velocita = v; }, tr("Velocità")), h("span.spazio"), h("button.bottone", { type: "button", onclick: () => esci() }, tr("Chiudi"))));

  function aggiorna(dt, subito) {
    const { k, q } = interpola(ora), p = punti[k - 1].map((v, j) => v + (punti[k][j] - v) * q), m = strada[k - 1] + (strada[k] - strada[k - 1]) * q, i = validi[q > 0.5 ? k : k - 1], quota = ora / fine;
    percorso.sposta(p);
    if (mappa && !movimentoRidotto) {
      const verso = direzione(m);
      if (bussola == null) bussola = verso;
      else bussola += svolta(bussola, verso) * (1 - Math.exp(-dt * velocita * 0.9));
      mappa.jumpTo({ center: centro(m), bearing: bussola, pitch: 64, zoom: zoomVolo });
    }
    const adesso = performance.now();
    if (subito || adesso - ultimoFilo > 90) { percorso.fatto(m / lungo); ultimoFilo = adesso; }
    if (subito || adesso - ultimoTesto > 120) { for (const x of valori) { const [v, unita] = x.leggi(i); x.v.replaceChildren(v, unita ? h("small", unita) : ""); } ultimoTesto = adesso; }
    profilo.fino(quota);
    if (document.activeElement !== cursore || va) cursore.value = Math.round(quota * 1000);
  }
  function fotogramma(adesso) {
    if (!vivo) return;
    const dt = Math.min(0.1, (adesso - (prima ?? adesso)) / 1000);
    prima = adesso;
    if (va && partita) {
      ora = Math.min(fine, ora + (dt * velocita * fine) / durataVolo);
      aggiorna(dt);
      if (ora >= fine) { va = false; stato(); aggiorna(0, true); percorso.vista(3000); }
    }
    giro = requestAnimationFrame(fotogramma);
  }
  const tastiera = (e) => { if (e.key === "Escape") esci(); else if (e.key === " " && !e.target.closest("button")) { e.preventDefault(); tasto.click(); } };
  function esci() {
    if (!vivo) return;
    vivo = false;
    cancelAnimationFrame(giro);
    document.removeEventListener("keydown", tastiera);
    document.documentElement.style.overflow = "";
    cruscotto.remove();
    palco.classList.remove("vivo");
    palco.fine = null;
    if (percorso.base && !percorso.base.viva) return;
    mappa?.stop();
    mappa?.cooperativeGestures.enable();
    mappa?.resize();
    percorso.fatto(null);
    percorso.cursore(null);
    percorso.vista(1200);
    palco.querySelector(".rivivi")?.focus();
  }

  palco.fine = () => { vivo = false; cancelAnimationFrame(giro); document.removeEventListener("keydown", tastiera); document.documentElement.style.overflow = ""; };
  palco.classList.add("vivo");
  palco.append(cruscotto);
  document.documentElement.style.overflow = "hidden";
  document.addEventListener("keydown", tastiera);
  mappa?.cooperativeGestures.disable();
  mappa?.resize();
  stato();
  aggiornaInizio();
  tasto.focus();
  giro = requestAnimationFrame(fotogramma);

  function aggiornaInizio() {
    if (!mappa || movimentoRidotto) { percorso.vista(0); partita = true; return aggiorna(0, true); }
    // Prima ci si avvicina alla partenza, poi si vola.
    for (const x of valori) x.v.replaceChildren(...x.leggi(validi[0]).slice(0, 1));
    percorso.sposta(punti[0]);
    percorso.fatto(0);
    bussola = direzione(0);
    mappa.flyTo({ center: centro(0), zoom: zoomVolo, pitch: 64, bearing: bussola, duration: 2600, essential: true });
    setTimeout(() => { partita = true; }, 2650);
  }
}

function profiloQuota(s, validi, orologio) {
  const ns = "http://www.w3.org/2000/svg", svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 1000 60"); svg.setAttribute("preserveAspectRatio", "none"); svg.setAttribute("aria-hidden", "true");
  const el = h("div.sagoma", svg, h("i"));
  if (s) {
    const q = validi.map((i) => s.v[i]), min = quantile(q, 0), max = Math.max(quantile(q, 1), min + 30), fine = orologio.at(-1);
    const d = `M0,60L${q.map((v, k) => (v == null ? null : `${((1000 * orologio[k]) / fine).toFixed(1)},${(56 - (50 * (v - min)) / (max - min)).toFixed(1)}`)).filter(Boolean).join("L")}L1000,60Z`;
    for (const classe of ["tutto", "percorso"]) { const p = document.createElementNS(ns, "path"); p.setAttribute("d", d); p.setAttribute("class", classe); svg.append(p); }
  }
  return { el, fino(x) { el.style.setProperty("--fatto", `${x * 100}%`); } };
}
