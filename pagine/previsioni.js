// Previsioni: il tempo di gara di oggi, con il suo margine.
import { api, approfondisci, asseX, asseY, avviso, baseGrafico, comeData, data, durata, grafico, h, isoGiorno, km, numero, numeroScritto, perche, scelte, tempo, token, vuoto } from "../comune.js";
import { attendiCalcoli, fumetto, linea } from "./forma.js";
import { LOCALE, tr } from "../lingua.js";

export const titolo = tr("Previsioni");

const Z80 = 1.2816;
const SVG = "http://www.w3.org/2000/svg";
const LIVELLI = { buona: tr("Affidabilità buona"), media: tr("Affidabilità media"), bassa: tr("Affidabilità bassa") };
const SCELTE = [["prudente", tr("Prudente")], ["centrale", tr("Centrale")], ["ambiziosa", tr("Ambiziosa")]];
const passo = (sKm) => `${tempo(sKm)} /km`;
const nomeDistanza = (m) => (Math.abs(m - 21097.5) < 60 ? tr("Mezza maratona") : Math.abs(m - 42195) < 100 ? tr("Maratona") : `${numero(m / 1000, m % 1000 ? (m % 100 ? 2 : 1) : 0)} km`);
const suDistanza = (d) => ({ "Mezza maratona": tr("sulla mezza"), Maratona: tr("in maratona") })[d.etichetta] ?? tr`sui ${d.etichetta}`;

function svg(tag, attributi, ...figli) {
  const el = document.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(attributi)) el.setAttribute(k, v);
  el.append(...figli);
  return el;
}

export async function monta(el, { params, segnale }) {
  const dati = await api("previsioni", { segnale });
  if (segnale.aborted) return;
  attendiCalcoli(segnale, dati);
  const ricarica = () => window.dispatchEvent(new HashChangeEvent("hashchange"));

  if (!dati.distanze.length) {
    el.append(h("h1", tr("Previsioni")),
      h("section.manca", h("h2", tr("Ancora nessuna previsione")), h("p.grande", dati.motivo),
        h("p.tenue", tr("Un tempo dato adesso sarebbe inventato. Il modo più rapido per averne uno vero:")), h("p", dati.prova.testo)),
      gare(dati, ricarica));
    return;
  }

  let scelta = dati.distanze.find((d) => Math.round(d.distanza_m) === Math.round(+params[0])) ?? dati.distanze.find((d) => d.distanza_m === 10000) ?? dati.distanze[0];
  const cima = h("section.cima"), passaggiEl = h("section.passaggi"), evoluzioneEl = h("section.evoluzione");
  const tutteEl = h("section.tutte");
  const disegna = () => {
    disegnaCima(cima, scelta, dati, scegli);
    disegnaTutte(tutteEl, scelta, dati, scegli);
    disegnaPassaggi(passaggiEl, scelta);
    disegnaEvoluzione(evoluzioneEl, scelta, dati.storia);
  };
  function scegli(distanza, fuoco) {
    scelta = dati.distanze.find((d) => d.distanza_m === distanza);
    history.replaceState(null, "", `#/previsioni/${Math.round(distanza)}`);
    disegna();
    el.querySelector(fuoco)?.focus({ preventScroll: true });
  }
  el.append(cima, tutteEl, gare(dati, ricarica), passaggiEl,
    h("div.altro", approfondisci(tr("Come è cambiata nel tempo"), tr("La previsione, settimana dopo settimana"), evoluzioneEl), origine(dati),
      approfondisci(tr("Come renderla più precisa"), tr("Un test da fare di corsa"), prova(dati.prova, dati.distanze))));
  disegna();
}

// --- La distanza scelta: numero e curva --------------------------------------------

/** Probabilità di chiudere sotto `t`, con margini diversi a sinistra e a destra. */
function sotto(t, d) {
  const lato = t < d.tempo_s ? d.tempo_s - d.min_s : d.max_s - d.tempo_s, z = ((t - d.tempo_s) / lato) * Z80;
  const x = Math.abs(z) / Math.SQRT2, u = 1 / (1 + 0.3275911 * x);
  const erf = 1 - ((((1.061405429 * u - 1.453152027) * u + 1.421413741) * u - 0.284496736) * u + 0.254829592) * u * Math.exp(-x * x);
  return z < 0 ? (1 - erf) / 2 : (1 + erf) / 2;
}
function inParole(p) {
  if (p < 0.03) return tr("quasi impossibile oggi");
  if (p > 0.97) return tr("quasi certo");
  return tr`circa ${numero(Math.max(5, Math.min(95, Math.round(p * 20) * 5)))} probabilità su 100`;
}
const PASSI_TEMPO = [15, 30, 60, 120, 300, 600, 900, 1800, 3600];
const passoTacche = (ampiezza, quante) => PASSI_TEMPO.find((s) => ampiezza / s <= quante) ?? 3600;

function disegnaCima(el, d, { distanze }, scegli) {
  el.replaceChildren(
    h("div.testo-cima",
      h("h1", h("span.quale", tr`Oggi, ${suDistanza(d)}`), h("span.numerone", tempo(d.tempo_s))),
      h("div.accanto",
        distanze.length > 1 && scelte(distanze.map((x) => [x.distanza_m, x.etichetta]), d.distanza_m, (v) => scegli(v, ".cima .scelte [aria-pressed=true]"), tr("Distanza")),
        h("p.grande", h("strong", tr`${tempo(d.passo_s_km)} al chilometro.`), tr(" Otto volte su dieci il tempo cade tra "), h("strong", tempo(d.min_s)), tr(" e "), h("strong", tempo(d.max_s)), "."),
        h("p.tenue", h("span.unito", tr`${LIVELLI[d.affidabilita]}, più o meno ${numero(d.margine_pct, 0)}% `, perche("margine_previsione")), " ",
          h("span.unito", tr("Come si calcola "), perche("previsione"))),
        d.record_s && h("p.tenue", confrontoRecord(d)))),
    curva(d));
}

function confrontoRecord(d) {
  const scarto = d.record_s - d.tempo_s;
  const quale = [tr`Il tuo tempo migliore ${suDistanza(d)} è `, h("a", { href: `#/attivita/${d.record_id}` }, tempo(d.record_s)), d.record_nota ? ` (${d.record_nota})` : ""];
  if (scarto > 5) return [...quale, tr`, ${tempo(scarto)} in più: probabilmente non era uno sforzo da gara.`];
  if (scarto < -5) return [...quale, tr`, ${tempo(-scarto)} in meno di oggi.`];
  return [...quale, tr(": la previsione si ferma lì.")];
}

function curva(d) {
  const giu = d.tempo_s - d.min_s, su = d.max_s - d.tempo_s;
  let da = d.min_s - 0.95 * giu, a = d.max_s + 0.95 * su;
  const conRecord = d.record_s && d.record_s > da && d.record_s < d.tempo_s * 1.25;
  if (conRecord) a = Math.max(a, d.record_s + 0.25 * su);
  const x = (t) => (100 * (t - da)) / (a - da);
  const alto = (t) => Math.exp(-0.5 * (((t - d.tempo_s) / (t < d.tempo_s ? giu : su)) * Z80) ** 2);
  const contorno = (t0, t1) => Array.from({ length: 81 }, (_, i) => { const t = t0 + ((t1 - t0) * i) / 80; return `${x(t).toFixed(2)},${(98 - 94 * alto(t)).toFixed(2)}`; });
  const area = (t0, t1) => `M${x(t0)},100L${contorno(t0, t1).join("L")}L${x(t1)},100Z`;
  const disegno = svg("svg", { viewBox: "0 0 100 100", preserveAspectRatio: "none", "aria-hidden": "true" },
    svg("path", { class: "coda", d: area(da, a) }), svg("path", { class: "cuore", d: area(d.min_s, d.max_s) }),
    svg("path", { class: "bordo", d: `M${contorno(da, a).join("L")}`, "vector-effect": "non-scaling-stroke" }));
  const segno = (classe, t, ...testo) => h(`div.segno.${classe}`, { style: { left: `${x(t)}%` } }, testo.length > 0 && h("span", testo));
  const cursore = h("div.cursore", { hidden: true }, h("span"));
  const lettura = h("p.lettura-curva");
  const base = tr("Scorri sulla curva per vedere quanto è probabile un tempo.");
  lettura.textContent = base;
  let fermo = d.tempo_s;
  const leggi = (t) => {
    fermo = Math.max(da, Math.min(a, Math.round(t)));
    const p = x(fermo);
    cursore.hidden = false;
    cursore.style.left = `${p}%`;
    cursore.classList.toggle("a-destra", p > 80);
    cursore.classList.toggle("a-sinistra", p < 20);
    cursore.firstElementChild.textContent = tempo(fermo);
    lettura.replaceChildren(h("strong", tr`${tempo(fermo)} o meno: `), inParole(sotto(fermo, d)), tr`, a ${passo(fermo / (d.distanza_m / 1000))}`);
    pista.setAttribute("aria-valuenow", Math.round(fermo));
    pista.setAttribute("aria-valuetext", lettura.textContent);
  };
  const chiudi = () => { cursore.hidden = true; lettura.textContent = base; };
  const pista = h("div.pista", {
    role: "slider", tabindex: "0", "aria-label": tr("Probabilità di ogni tempo"), "aria-valuemin": Math.round(da), "aria-valuemax": Math.round(a),
    "aria-valuenow": d.tempo_s, "aria-valuetext": tr`${tempo(d.tempo_s)}, il tempo previsto`,
    onpointermove: (e) => { const r = pista.getBoundingClientRect(); leggi(da + ((e.clientX - r.left) / r.width) * (a - da)); },
    onpointerdown: (e) => { const r = pista.getBoundingClientRect(); leggi(da + ((e.clientX - r.left) / r.width) * (a - da)); },
    onpointerleave: (e) => { if (e.pointerType === "mouse") chiudi(); }, onblur: chiudi,
    onkeydown: (e) => {
      const verso = { ArrowLeft: -1, ArrowDown: -1, ArrowRight: 1, ArrowUp: 1 }[e.key];
      if (!verso) return;
      e.preventDefault();
      leggi(fermo + verso * (d.distanza_m > 15000 ? 15 : 5) * (e.shiftKey ? 6 : 1));
    },
  }, disegno, segno("centro", d.tempo_s), segno("estremo.inizio", d.min_s), segno("estremo.fine", d.max_s),
    conRecord && segno(`record${x(d.record_s) > 70 ? ".a-destra" : x(d.record_s) < 30 ? ".a-sinistra" : ""}`, d.record_s, h("b", tempo(d.record_s)), h("small", tr(" il tuo migliore"))), cursore);
  const intervallo = passoTacche(a - da, innerWidth < 600 ? 4 : 9), tacche = [];
  for (let t = Math.ceil(da / intervallo) * intervallo; t < a; t += intervallo) if (x(t) > 3 && x(t) < 97) tacche.push(t);
  return h("div.curva", pista, h("div.tacche", { "aria-hidden": "true" }, tacche.map((t) => h("span", { style: { left: `${x(t)}%` } }, tempo(t)))), lettura);
}

// --- Tutte le distanze ----------------------------------------------------------------

function disegnaTutte(el, scelta, { distanze, non_ancora: future }, scegli) {
  const passi = distanze.flatMap((d) => [d.min_s, d.max_s].map((s) => s / (d.distanza_m / 1000)));
  const min = Math.floor((Math.min(...passi) - 4) / 10) * 10, max = Math.ceil((Math.max(...passi) + 4) / 10) * 10;
  const x = (s) => (100 * (s - min)) / (max - min);
  const intervallo = [10, 15, 30, 60, 120].find((s) => (max - min) / s <= 6) ?? 300, tacche = [];
  for (let s = Math.ceil(min / intervallo) * intervallo; s <= max; s += intervallo) tacche.push(s);
  el.replaceChildren(
    h("header", h("h2", tr("Tutte le distanze")), h("p.tenue", tr("Il passo per arrivare a ogni traguardo, con il suo margine."))),
    h("div.traguardi",
      h("div.asse", { "aria-hidden": "true" }, h("div", tacche.map((s) => h("span", { style: { left: `${x(s)}%` } }, tempo(s))), h("small", "/km"))),
      distanze.map((d) => {
        const alKm = (s) => s / (d.distanza_m / 1000), attiva = d === scelta;
        return h("button.riga-distanza", {
          type: "button", "aria-pressed": String(attiva), "data-distanza": Math.round(d.distanza_m), onclick: () => scegli(d.distanza_m, `[data-distanza="${Math.round(d.distanza_m)}"]`),
          "aria-label": tr`${d.etichetta}: ${tempo(d.tempo_s)}, tra ${tempo(d.min_s)} e ${tempo(d.max_s)}, ${passo(d.passo_s_km)}`,
        }, h("span.nome", d.etichetta), h("span.numero", tempo(d.tempo_s)),
          h("span.binario", tacche.map((s) => h("i.griglia-v", { style: { left: `${x(s)}%` } })),
            h("i.fascia", { style: { left: `${x(alKm(d.min_s))}%`, right: `${100 - x(alKm(d.max_s))}%` } }),
            h("i.punto", { style: { left: `${x(d.passo_s_km)}%` } })),
          h("span.tra", h("b", passo(d.passo_s_km)), h("small", `${tempo(d.min_s)} – ${tempo(d.max_s)}`)));
      }),
      future.map((d) => h("div.riga-distanza.ancora", h("span.nome", d.etichetta), h("p.tenue", d.motivo)))));
}

// --- Passaggi --------------------------------------------------------------------------

// Colonne piene, mai un arrivo da solo: 5 km su una riga, 10 km su due colonne, mezza e maratona su quattro.
const quanteRighe = (n) => (innerWidth < 700 ? Math.ceil(n / 2) : n <= 5 ? 1 : n <= 10 ? Math.ceil(n / 2) : Math.ceil(n / 4));
let strategia = "centrale";
const tempoScelto = (d) => ({ prudente: (d.tempo_s + d.max_s) / 2, centrale: d.tempo_s, ambiziosa: (d.tempo_s + d.min_s) / 2 })[strategia];

function disegnaPassaggi(el, d) {
  const corpo = h("div");
  const riempi = () => {
    const totale = Math.round(tempoScelto(d)), lunghi = d.distanza_m / 1000, righe = [];
    for (let k = 1; k < lunghi - 0.01; k++) righe.push([numero(k), (totale * k) / lunghi, k % 5 === 0]);
    const testo = {
      prudente: tr("A metà tra la previsione e il lato lento del margine: per arrivare in fondo con qualcosa da spendere."),
      centrale: tr("Il passo della previsione. Parti regolare: i secondi guadagnati nel primo chilometro si pagano dopo."),
      ambiziosa: tr("A metà tra la previsione e il lato veloce del margine: solo se la giornata è buona e il passo riesce facile fino a metà."),
    }[strategia];
    corpo.replaceChildren(
      h("div.obiettivo-passo", h("span.numero", tempo(totale / lunghi), h("small", "/km")), h("p.tenue", testo)),
      h("ol.km", { style: { "--righe": quanteRighe(righe.length + 1) } },
        righe.map(([k, t, forte]) => h("li", { class: forte ? "forte" : null }, h("span", tr`${k} km`), h("b", tempo(t)))),
        h("li.traguardo", h("span", tr("Arrivo")), h("b", tempo(totale)))));
  };
  el.replaceChildren(
    h("header", h("h2", tr`Passaggi ${suDistanza(d)}`), perche("passaggi_gara"),
      scelte(SCELTE, strategia, (v) => { strategia = v; riempi(); }, tr("Strategia"))), corpo);
  riempi();
}

// --- Evoluzione ---------------------------------------------------------------------------

function disegnaEvoluzione(el, d, storia) {
  const chiave = String(d.distanza_m), punti = storia.filter((p) => p.tempi[chiave]);
  const testa = h("header", h("h2", tr`Come è cambiata ${suDistanza(d)}`), h("p.tenue", tr("Ogni punto usa solo le corse fatte fino a quel giorno. Più in alto, più veloce.")));
  if (punti.length < 3) {
    el.replaceChildren(testa, h("p", tr("Servono almeno tre settimane di previsioni per disegnare un andamento: riguarda tra poco.")));
    return;
  }
  const primo = punti[0], ultimo = punti.at(-1), scarto = primo.tempi[chiave] - ultimo.tempi[chiave];
  // Un cambiamento più piccolo di un terzo del margine (metà fascia) può essere un caso.
  const conta = Math.abs(scarto) > 0.17 * (ultimo.margini[chiave][1] - ultimo.margini[chiave][0]);
  const frase = conta ? tr`${durataBreve(Math.abs(scarto))} ${scarto > 0 ? tr("in meno") : tr("in più")} rispetto al ${data(primo.data, { day: "numeric", month: "long", year: "numeric" })}.` : tr`Stabile dal ${data(primo.data, { day: "numeric", month: "long", year: "numeric" })}: le differenze sono dentro il margine.`;
  const tela = h("div.grafico", { role: "img", "aria-label": tr`Previsione da ${tempo(primo.tempi[chiave])} a ${tempo(ultimo.tempi[chiave])}. ${frase}` });
  el.replaceChildren(testa, h("p.grande", frase), tela);
  const valori = punti.flatMap((p) => p.margini[chiave]), ampiezza = Math.max(...valori) - Math.min(...valori);
  const intervallo = [30, 60, 120, 300, 600, 900, 1800, 3600].find((s) => ampiezza / s <= 5) ?? 7200;
  const b = baseGrafico(), colore = token("corsa");
  // Una settimana senza dati sufficienti interrompe la linea.
  const settimane = [];
  punti.forEach((p, i) => {
    if (i && (comeData(p.data) - comeData(punti[i - 1].data)) / 864e5 > 8) settimane.push(null);
    settimane.push(p);
  });
  const dataBuco = (i) => isoGiorno(new Date(comeData(settimane[i - 1].data).getTime() + 864e5));
  const serie = (f) => settimane.map((p, i) => (p ? [p.data, f(p)] : [dataBuco(i), null]));
  grafico(tela, {
    ...b,
    tooltip: { ...b.tooltip, renderMode: "html", formatter: (righe) => {
      const p = settimane[righe[0].dataIndex];
      return p ? fumetto(data(p.data), [[tr("previsione"), tempo(p.tempi[chiave]), colore], [tr("margine"), `${tempo(p.margini[chiave][0])} – ${tempo(p.margini[chiave][1])}`]]) : "";
    } },
    xAxis: asseX({ type: "time", minInterval: 28 * 864e5, axisLabel: { color: token("testo-2"), hideOverlap: true, formatter: (v) => new Date(v).toLocaleDateString(LOCALE, { day: "numeric", month: "short" }) } }),
    yAxis: asseY({ type: "value", inverse: true, min: Math.floor((Math.min(...valori) - 1) / intervallo) * intervallo, max: Math.ceil((Math.max(...valori) + 1) / intervallo) * intervallo, interval: intervallo,
      axisLabel: { color: token("testo-2"), formatter: (v) => tempo(v) } }),
    series: [
      { type: "line", stack: "margine", silent: true, symbol: "none", lineStyle: { opacity: 0 }, data: serie((p) => p.margini[chiave][0]), tooltip: { show: false } },
      { type: "line", stack: "margine", silent: true, symbol: "none", lineStyle: { opacity: 0 }, areaStyle: { color: colore, opacity: 0.18 }, data: serie((p) => p.margini[chiave][1] - p.margini[chiave][0]) },
      { ...linea(tr("Previsione"), serie((p) => p.tempi[chiave]), colore), lineStyle: { width: 2.5, color: colore },
        markPoint: { silent: true, symbol: "circle", symbolSize: 11, itemStyle: { color: colore, borderColor: token("fondo"), borderWidth: 2 }, label: { show: false }, data: [{ coord: [ultimo.data, ultimo.tempi[chiave]] }] } },
    ],
  });
}

// --- Da dove viene la stima ------------------------------------------------------------------

function descrivi(f) {
  const fc = f.fc_media ? tr` a ${numero(f.fc_media)} battiti` : "";
  if (f.tipo === "passo_fc") return tr`${km(f.distanza_m, 0)} regolari in piano${fc}: passo e battito`;
  const quanto = f.impegno == null ? tr("impegno sconosciuto, senza battito") : f.impegno >= 0.97 ? tr("sforzo da gara") : f.impegno >= 0.9 ? tr("sforzo impegnativo") : tr("sforzo tranquillo, tempo corretto");
  return tr`${km(f.distanza_m, f.distanza_m % 1000 ? 1 : 0)} in ${tempo(f.tempo_s)}${fc}: ${quanto}`;
}

function origine({ distanze, metodo: m, verifica: v }) {
  const fonti = distanze[0].fonti, resto = Math.max(0, 1 - fonti.reduce((t, f) => t + f.peso, 0)), massimo = Math.max(...fonti.map((f) => f.peso), 0.01);
  const barra = (q) => h("span.peso", h("i", { style: { width: `${(100 * Math.min(q, massimo)) / massimo}%` } }));
  const percento = (q) => `${numero(100 * q)}%`;
  const note = [
    m.sforzi_duri ? tr`Negli ultimi quattro mesi ${m.sforzi_duri === 1 ? tr("c'è uno sforzo impegnativo") : tr`ci sono ${m.sforzi_duri} sforzi impegnativi`}: è l'informazione che conta di più.`
      : tr("Negli ultimi quattro mesi non ci sono sforzi vicini al massimo: la previsione legge il margine rimasto nelle corse tranquille, per questo è larga."),
    m.origine === "personale" ? tr`Il passo cala con la distanza secondo i tuoi dati (esponente ${numero(m.esponente, 3)}).` : tr`Il passo cala con la distanza come nella media di chi corre (esponente ${numero(m.esponente, 2)}).`,
    m.soglia_fc && tr`Soglia usata: ${numero(m.soglia_fc)} battiti, ${m.soglia_origine}.`,
    v && (v.n === 1 ? tr`Prova all'indietro: l'unico sforzo impegnativo del passato era ${v.dentro ? tr("dentro") : tr("fuori dal")} margine, con un errore del ${numero(v.errore_medio_pct, 1)}%.`
      : tr`Prova all'indietro: ${v.dentro} sforzi impegnativi su ${v.n} erano dentro il margine previsto il giorno prima, con un errore medio del ${numero(v.errore_medio_pct, 1)}%.`),
  ].filter(Boolean);
  return approfondisci(tr("Da quali corse viene"), tr("Le uscite che pesano di più, e quanto fidarsi"), h("section.origine",
    h("ul", fonti.map((f) => h("li", h("a", { href: `#/attivita/${f.attivita_id}` },
      h("span.quale-corsa", h("b", f.nome), h("small", data(f.data))), h("span.tenue.che", f.limite ? tr`${descrivi(f)}. Già corso, quindi fa da limite` : descrivi(f)), barra(f.peso), h("span.quota", percento(f.peso)))))),
    resto > 0.02 && h("p.tenue.resto", tr`Le altre corse pesano insieme per il ${percento(resto)}. Le più vecchie contano sempre meno.`),
    h("ul.note", note.map((t) => h("li", t))), h("p.tenue", tr("Come si calcola "), perche("previsione"))));
}

// --- Test ----------------------------------------------------------------------------------------

function prova(p, distanze) {
  const massimo = p.effetto ? Math.max(...p.effetto.map((e) => e.prima_pct)) : 1;
  return h("section.prova", h("div", h("h2", p.consigliata ? tr`Un test di ${numero(p.distanza_m / 1000)} km stringerebbe il margine` : tr("Test")), h("p", p.testo)),
    p.consigliata && p.effetto && h("div.effetto", p.effetto.map((e) => h("div",
      h("span.nome", distanze.find((d) => d.distanza_m === e.distanza_m).etichetta),
      h("span.larghezze", h("i.prima", { style: { width: `${(100 * e.prima_pct) / massimo}%` } }), h("i.dopo", { style: { width: `${(100 * e.dopo_pct) / massimo}%` } })),
      h("span.tenue", tr`da ±${numero(e.prima_pct, 1)}% a `, h("b", `±${numero(e.dopo_pct, 1)}%`))))));
}

// --- Gare --------------------------------------------------------------------------------------------

const mancano = (g) => (g === 0 ? tr("oggi") : g === 1 ? tr("domani") : tr`tra ${numero(g)} giorni`);

function gare({ gare: future, gare_passate: passate }, ricarica) {
  const togli = (g) => {
    let sicuro = false;
    return h("button.togli", {
      type: "button", "aria-label": tr`Togli ${g.nome}`,
      onclick: async (e) => {
        const b = e.currentTarget;
        if (!sicuro) { sicuro = true; b.textContent = tr("Confermi?"); setTimeout(() => { sicuro = false; b.textContent = tr("Togli"); }, 4000); return; }
        b.disabled = true;
        try { await api(`gare/${g.id}`, { metodo: "DELETE" }); ricarica(); } catch (errore) { avviso(errore.message); b.disabled = false; }
      },
    }, tr("Togli"));
  };
  return h("section.gare",
    h("header", h("h2", tr("Le tue gare")), perche("previsione_gara"), h("button.bottone", { type: "button", onclick: () => modulo(ricarica) }, tr("Aggiungi una gara"))),
    future.length ? h("div.elenco-gare", future.map((g) => h("article",
      h("div.chi", h("h3", g.nome), h("p.tenue", `${data(g.data, { weekday: "short", day: "numeric", month: "long", year: "numeric" })}, ${mancano(g.giorni_mancanti)}`),
        h("p.tenue", nomeDistanza(g.distanza_m), g.dislivello_m ? tr` con ${numero(g.dislivello_m)} m di salita` : ""), togli(g)),
      g.tempo_s == null ? h("p.motivo", g.motivo) : h("div.esito", h("div.tempo-gara", h("span.numero", tempo(g.tempo_s)), h("span.tenue", passo(g.passo_s_km))), fasciaGara(g), h("p", giudizio(g)))))) :
      h("p.tenue", tr("Nessuna gara in programma. Aggiungine una: la previsione tiene conto di distanza, salita e giorni che mancano, e la confronta con il tempo che vorresti.")),
    passate.length > 0 && h("details.passate", h("summary", tr`Già corse (${numero(passate.length)})`), h("ul", passate.map((g) => h("li",
      h("span", h("b", g.nome), h("small.tenue", ` ${data(g.data)}, ${nomeDistanza(g.distanza_m)}`)),
      g.attivita_id ? h("a", { href: `#/attivita/${g.attivita_id}` }, tempo(g.risultato_s)) : h("span.tenue", tr("nessuna corsa trovata")), togli(g))))));
}

function giudizio(g) {
  const salita = g.salita_s > 5 ? tr` La salita costa circa ${durataBreve(g.salita_s)}.` : "";
  if (g.tempo_obiettivo_s == null) return tr`Tra ${tempo(g.min_s)} e ${tempo(g.max_s)}.${salita}`;
  const s = Math.abs(g.differenza_s), vuoi = tr`Obiettivo ${tempo(g.tempo_obiettivo_s)}: `;
  if (g.giudizio === "alla_portata") return tr`${vuoi}alla portata${s >= 1 ? tr`, con ${durataBreve(s)} di vantaggio` : ""}.${salita}`;
  if (g.giudizio === "ambizioso") return tr`${vuoi}mancano ${durataBreve(s)}, ma è dentro il margine.${salita}`;
  return tr`${vuoi}mancano ${durataBreve(s)}, oggi è oltre il margine.${salita}`;
}
const durataBreve = (s) => (s < 60 ? `${numero(s)} ${Math.round(s) === 1 ? tr("secondo") : tr("secondi")}` : s < 3600 ? `${Math.floor(Math.round(s) / 60)} min ${Math.round(s) % 60 ? `${Math.round(s) % 60} s` : ""}`.trim() : durata(s));

function fasciaGara(g) {
  const tutti = [g.min_s, g.max_s, g.tempo_obiettivo_s].filter((v) => v != null), aria = 0.12 * (g.max_s - g.min_s);
  // Un obiettivo lontanissimo schiaccerebbe la fascia: si ferma al bordo.
  const da = Math.max(Math.min(...tutti), g.min_s - 1.5 * (g.max_s - g.min_s)) - aria, a = Math.min(Math.max(...tutti), g.max_s + 1.5 * (g.max_s - g.min_s)) + aria;
  const x = (t) => Math.max(0, Math.min(100, (100 * (t - da)) / (a - da))), o = g.tempo_obiettivo_s;
  return h("div.fascia-gara", { role: "img", "aria-label": tr`Previsione ${tempo(g.tempo_s)}, tra ${tempo(g.min_s)} e ${tempo(g.max_s)}${o ? tr`, obiettivo ${tempo(o)}` : ""}` },
    h("i.fascia", { style: { left: `${x(g.min_s)}%`, right: `${100 - x(g.max_s)}%` } }), h("i.punto", { style: { left: `${x(g.tempo_s)}%` } }),
    o != null && h("i.bandiera", { class: x(o) > 75 ? "a-destra" : x(o) < 25 ? "a-sinistra" : null, style: { left: `${x(o)}%` } }, h("span", tr("obiettivo"))),
    h("small", { style: { left: `${x(g.min_s)}%` } }, tempo(g.min_s)), h("small", { style: { left: `${x(g.max_s)}%` } }, tempo(g.max_s)));
}

/** "45:00", "1:45:00" o "1:45": con due numeri si capisce dalla distanza se sono minuti o ore. */
export function leggiTempo(testo, metri) {
  if (!testo.trim()) return null;
  const parti = testo.trim().split(/[:.]/).map((x) => (/^\d{1,3}$/.test(x) ? +x : NaN));
  if (parti.some(Number.isNaN) || parti.length > 3 || parti.slice(1).some((x) => x > 59)) return NaN;
  if (parti.length === 1) return parti[0] * 60;
  if (parti.length === 3) return parti[0] * 3600 + parti[1] * 60 + parti[2];
  const minuti = parti[0] * 60 + parti[1];
  return minuti < 0.12 * metri ? minuti * 60 : minuti;
}

function modulo(ricarica) {
  const campo = (etichetta, ingresso, aiuto) => h("label", h("span", etichetta), ingresso, aiuto && h("small.tenue", aiuto));
  const nome = h("input.campo", { required: true, maxlength: "120", placeholder: tr("Corsa di primavera") });
  const quando = h("input.campo", { type: "date", required: true, min: isoGiorno(new Date()) });
  const altra = h("input.campo", { inputmode: "decimal", placeholder: "12,5", "aria-label": tr("Distanza in chilometri") }), altraEtichetta = campo(tr("Chilometri"), altra);
  altraEtichetta.hidden = true;
  const distanza = h("select.campo", { onchange: () => { altraEtichetta.hidden = distanza.value !== "altra"; altra.required = !altraEtichetta.hidden; } },
    [["5000", tr("5 km")], ["10000", tr("10 km")], ["21097.5", tr("Mezza maratona")], ["42195", tr("Maratona")], ["altra", tr("Un'altra distanza")]].map(([v, t]) => h("option", { value: v, selected: v === "10000" }, t)));
  const salita = h("input.campo", { inputmode: "numeric", placeholder: tr("Se la conosci") });
  const obiettivo = h("input.campo", { inputmode: "text", placeholder: tr("45:00 oppure 1:45:00") });
  const errore = h("p.errore", { role: "alert" }), invia = h("button.bottone.primario", { type: "submit" }, tr("Salva"));
  const inNumero = (t) => (t.trim() ? numeroScritto(t, true) : null);
  const finestra = h("dialog.finestra-gara", { "aria-label": tr("Aggiungi una gara"), onclose: () => finestra.remove(), onclick: (e) => e.target === finestra && finestra.close() },
    h("h2", tr("Aggiungi una gara")),
    h("form", {
      onsubmit: async (e) => {
        e.preventDefault();
        errore.textContent = "";
        const metri = distanza.value === "altra" ? (altra.value.trim() ? numeroScritto(altra.value) * 1000 : NaN) : +distanza.value;
        const s = leggiTempo(obiettivo.value, metri), m = inNumero(salita.value);
        if (Number.isNaN(metri)) return void (errore.textContent = tr("Scrivi la distanza in chilometri, per esempio 12,5."));
        if (Number.isNaN(m)) return void (errore.textContent = tr("Scrivi il dislivello in metri, per esempio 150."));
        if (Number.isNaN(s)) return void (errore.textContent = tr("Scrivi il tempo come 45:00 oppure 1:45:00."));
        invia.disabled = true;
        try {
          await api("gare", { metodo: "POST", dati: { nome: nome.value, data: quando.value, distanza_m: metri, dislivello_m: m, tempo_obiettivo_s: s } });
          finestra.close();
          ricarica();
        } catch (x) { errore.textContent = x.message; } finally { invia.disabled = false; }
      },
    }, campo(tr("Nome"), nome), campo(tr("Data"), quando), campo(tr("Distanza"), distanza), altraEtichetta,
      campo(tr("Salita totale, in metri (facoltativo)"), salita), campo(tr("Tempo che vorresti (facoltativo)"), obiettivo), errore,
      h("div.azioni", invia, h("button.bottone", { type: "button", onclick: () => finestra.close() }, tr("Annulla")))));
  document.body.append(finestra);
  finestra.showModal();
}
