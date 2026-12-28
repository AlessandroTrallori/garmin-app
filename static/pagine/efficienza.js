// Efficienza: quanto si va veloci a parità di battito.
import {
  approfondisci, api, asseX, asseY, baseGrafico, coloreSport, comeData, data, grafico, h, km, numero, perche, ritmoTesto, scelte, SPORT, tempo, token, vuoto,
} from "../comune.js";
import { fumetto } from "./forma.js";
import { LOCALE, tr } from "../lingua.js";

export const titolo = tr("Efficienza");

const GIORNO = 864e5;
// Mai più largo del grafico: su un telefono allargherebbe tutta la pagina.
const FUMETTO = { extraCssText: "max-width: min(340px, 74vw); white-space: normal;" };
const TERRENI = { strada: tr("Strada"), sentiero: tr("Sentiero"), chiuso: tr("Al coperto") };
const ESCLUSE = {
  senza_traccia: tr("senza traccia"), senza_fc: tr("senza battito"), senza_quota: tr("senza quota"), senza_distanza: tr("senza distanza"), breve: tr("sotto i 10 minuti"),
  pochi_minuti: tr("con troppo pochi minuti regolari"), chiuso: tr("al coperto, dove distanza e pendenza sono stimate"), elettrica: tr("con bici elettrica"),
  senza_salita: tr("senza una salita abbastanza lunga"), altro_percorso: tr("su percorsi diversi"), altro_metodo: tr("misurate in altro modo"),
  fc_copiata: tr("con il battito confuso con la cadenza"), illeggibile: tr("con traccia illeggibile"),
};
const uscite = (n) => `${numero(n)} ${n === 1 ? tr("uscita") : tr("uscite")}`;
const secondi = (n) => `${numero(n)} ${n === 1 ? tr("secondo") : tr("secondi")}`;
const segno = (v, d = 0) => `${+v.toFixed(d) > 0 ? "+" : ""}${numero(+v.toFixed(d) || 0, d)}`.replace("-", "−");
const mese = (iso) => data(iso, comeData(iso).getFullYear() === new Date().getFullYear() ? { month: "long" } : { month: "long", year: "numeric" });
const breve = (iso) => data(iso, { day: "numeric", month: "short", ...(comeData(iso).getFullYear() === new Date().getFullYear() ? {} : { year: "2-digit" }) });

// Come si mostra il valore secondo il metodo. `y` è ciò che si disegna: nella corsa i secondi al km, con l'asse capovolto.
const METODI = {
  corsa: {
    testo: (v) => tempo(1000 / v), unita: "/km", y: (v) => 1000 / v, capovolto: true, passi: [5, 10, 15, 30, 60, 120], etichetta: (y) => tempo(y),
    differenza: (v, pct) => 1000 / v - 1000 / (v / (1 + pct / 100)), verbo: tr("vai a"), dopo: "", nome: tr("Passo in piano"), spiega: "velocita_corretta",
  },
  salita: {
    testo: (v) => numero(v * 3.6, 1), unita: tr("km/h"), y: (v) => v * 3.6, passi: [0.5, 1, 2, 5, 10], etichetta: (y) => numero(y, y % 1 ? 1 : 0),
    differenza: (v, pct) => 3.6 * (v - v / (1 + pct / 100)), verbo: tr("sali a"), dopo: tr("su una salita al 6%"), nome: tr("Velocità in salita"), spiega: "velocita_corretta",
  },
  potenza: {
    testo: (v) => numero(v), unita: "W", y: (v) => v, passi: [5, 10, 20, 50, 100], etichetta: (y) => numero(y),
    differenza: (v, pct) => v - v / (1 + pct / 100), verbo: tr("spingi"), dopo: "", nome: tr("Potenza"), spiega: "efficienza",
  },
};

export async function monta(el, { segnale }) {
  const scelta = { sport: "corsa", terreno: null, percorso: null, fc: null };
  const corpo = h("div.corpo"), comandi = h("div.comandi"), nota = h("p.in-calcolo", { role: "status", hidden: true });
  let grafici = [], dati, richiesta = 0, attesa;

  const chiedi = () => {
    const domanda = new URLSearchParams(Object.entries(scelta).filter(([, v]) => v != null));
    return api(`efficienza?${domanda}`, { segnale });
  };
  const pulisci = () => { for (const g of grafici) if (!g.isDisposed()) g.dispose(); grafici = []; };

  function mostra(nuovi) {
    dati = nuovi;
    clearTimeout(attesa);
    pulisci();
    disegnaComandi();
    // Il pulsante premuto viene ricreato: il fuoco della tastiera deve restarci sopra.
    const fuoco = corpo.contains(document.activeElement) ? document.activeElement.dataset.fuoco : null;
    corpo.replaceChildren(...(dati.uscite.length ? pagina() : assenza()));
    grafici = [...corpo.querySelectorAll("[data-grafico]")].map((tela) => tela.disegna()).filter(Boolean);
    if (fuoco) {
      const primo = corpo.querySelector(`[data-fuoco="${fuoco}"]`);
      (primo?.disabled ? corpo.querySelector("[data-fuoco]:not([disabled])") : primo)?.focus({ preventScroll: true });
    }
    nota.hidden = !dati.in_calcolo;
    if (dati.in_calcolo) {
      nota.textContent = dati.in_calcolo === 1 ? tr("Sto leggendo l'ultima traccia: i valori sono provvisori.") : tr`Sto leggendo ancora ${numero(dati.in_calcolo)} tracce: i valori sono provvisori.`;
      attesa = setTimeout(() => aggiorna(true), 1500);
    }
  }

  async function aggiorna(inSilenzio) {
    const mia = ++richiesta;
    if (!inSilenzio) corpo.classList.add("attesa");
    try {
      const nuovi = await chiedi();
      if (mia === richiesta && !segnale.aborted) mostra(nuovi);
    } catch (errore) {
      if (errore.name !== "AbortError" && mia === richiesta) corpo.replaceChildren(vuoto(tr("Il confronto non si è aperto"), errore.message, h("button.bottone", { onclick: () => aggiorna() }, tr("Riprova"))));
    } finally { if (mia === richiesta) corpo.classList.remove("attesa"); }
  }
  const cambia = (nuova) => { Object.assign(scelta, nuova); aggiorna(); };

  function disegnaComandi() {
    if (comandi.contains(document.activeElement) && comandi.dataset.per === chiaveComandi()) return;
    const dentro = comandi.contains(document.activeElement) ? document.activeElement.textContent : null;
    comandi.dataset.per = chiaveComandi();
    comandi.replaceChildren(
      dati.sport_presenti.length > 1 ? scelte(dati.sport_presenti.map((s) => [s, SPORT[s]]), dati.sport, (sport) => cambia({ sport, terreno: null, percorso: null, fc: null }), tr("Sport")) : "",
      dati.terreni.length > 1 ? scelte(dati.terreni.map((t) => [t.chiave, TERRENI[t.chiave]]), dati.terreno, (terreno) => cambia({ terreno, percorso: null, fc: null }), tr("Terreno")) : "",
      dati.scelte_percorso.length > 1 ? h("select.campo.percorso", { "aria-label": tr("Percorso"), onchange: (e) => cambia({ percorso: e.target.value, fc: null }) },
        dati.scelte_percorso.map((p) => h("option", { value: p.id, selected: p.id === dati.percorso?.id }, `${p.nome}, ${uscite(p.uscite)}`))) : "");
    comandi.hidden = !comandi.children.length;
    if (dentro) [...comandi.querySelectorAll("button")].find((b) => b.textContent === dentro)?.focus();
  }
  const chiaveComandi = () => JSON.stringify([dati.sport, dati.sport_presenti, dati.terreni, dati.terreno, dati.scelte_percorso, dati.percorso]);

  const pagina = () => {
    const m = METODI[dati.metodo];
    return [
      cima(dati, m, (fc) => cambia({ fc })),
      h("div.coppia", curva(dati, m, (fc) => cambia({ fc })), nelTempo(dati, m)),
      dati.metodo !== "salita" && tenuta(dati),
      dati.metodo === "salita" && limitiBici(dati),
      tabella(dati, m),
      base(dati),
    ].filter(Boolean);
  };

  const assenza = () => {
    if (dati.in_calcolo) return [h("h1", tr("Efficienza")), h("p.tenue", tr("Sto leggendo le tracce: i primi confronti arrivano tra poco."))];
    const testi = {
      nessuna_attivita: [tr`Ancora nessuna attività di ${SPORT[dati.sport].toLowerCase()}`, tr("Qui si vede quanto cambia la velocità a parità di battito. Scarica le attività con «Aggiorna»: bastano tre corse con la frequenza cardiaca per il primo valore.")],
      nessuna_uscita_utile: [tr("Nessuna uscita utile per ora"), tr("Servono traccia, quota e frequenza cardiaca, con almeno 10 minuti regolari dopo il riscaldamento.")],
      serve_potenza_o_salita: [tr("In bici, senza watt, la velocità non basta"), tr("A parità di battito vento, scia e pendenza spostano la velocità più della forma. Un confronto onesto richiede un misuratore di potenza, oppure salite sopra il 4% lunghe almeno una decina di minuti.")],
      serve_percorso_ripetuto: [tr("Manca una salita ripetuta"), tr("Senza watt si può confrontare solo la stessa strada. Alla seconda uscita sullo stesso percorso in salita il confronto compare qui.")],
    };
    const [t, spiega] = testi[dati.motivo] ?? testi.nessuna_uscita_utile;
    return [h("section.risposta-vuota", h("p.sopra", tr("Efficienza"), perche("efficienza")), h("h1", t), h("p.frase", spiega)), dati.percorsi.length ? limitiBici(dati) : null, base(dati)].filter(Boolean);
  };

  el.append(comandi, nota, corpo);
  let primi = await chiedi();
  if (!primi.sport_presenti.includes("corsa") && primi.sport_presenti.includes("bici")) { scelta.sport = "bici"; primi = await chiedi(); }
  if (segnale.aborted) return null;
  mostra(primi);
  return () => { clearTimeout(attesa); pulisci(); };
}

// --- La risposta ---------------------------------------------------------------

function cima(d, m, scegli) {
  const { fc, punti } = d.a_battito ?? {}, i = d.battiti.findIndex((b) => b.fc === fc);
  const ultimo = punti?.at(-1), valore = d.adesso?.valore ?? ultimo?.valore;
  const passo = (verso, testo, nome) => {
    const altro = d.battiti[i + verso]?.fc;
    return h("button.passo", { type: "button", "aria-label": nome, "data-fuoco": testo, disabled: altro == null, onclick: () => scegli(altro) }, testo);
  };
  const a = d.adesso;
  return h("section.risposta",
    h("div.valore",
      h("div.domanda", { role: "group", "aria-label": tr("Battito di riferimento") }, h("span", "A"), passo(-1, "−", tr("Cinque battiti in meno")), h("b", { "aria-live": "polite" }, numero(fc)), passo(1, "+", tr("Cinque battiti in più")),
        h("span", tr`battiti ${m.verbo}`), perche("efficienza")),
      h("p.numerone", valore ? m.testo(valore) : "—", valore && h("small", m.unita)),
      h("p.tenue", [m.dopo, a ? tr`mediana di ${uscite(a.uscite)}, ${a.da === a.a ? breve(a.da) : tr`dal ${breve(a.da)} al ${breve(a.a)}`}` : ultimo && tr`uscita del ${breve(ultimo.data)}`].filter(Boolean).join(", "))),
    verdetto(d, m, valore));
}

function verdetto(d, m, valore) {
  const t = d.tendenza, corsa = d.metodo === "corsa";
  const quanto = (x) => (corsa ? secondi(Math.round(Math.abs(x))) : `${numero(Math.abs(x), d.metodo === "salita" ? 1 : 0)} ${m.unita}`);
  if (!t) {
    const { uscite: mancano, giorni } = d.mancano, fatte = 8 - mancano;
    return h("div.verdetto",
      h("h1", mancano || giorni ? tr("Presto per parlare di miglioramenti") : tr("Ancora nessun cambiamento riconoscibile")),
      mancano > 0 && h("div.tappe", { role: "img", "aria-label": tr`${fatte} uscite su 8` }, Array.from({ length: 8 }, (_, k) => h("i", { class: k < fatte ? "fatta" : null }))),
      h("p.frase", mancano ? tr`Un cambiamento vero si distingue dal caso con almeno 8 uscite utili negli ultimi sei mesi, distribuite su 6 settimane: ${mancano === 1 ? tr("ne manca una") : tr`ne mancano ${numero(mancano)}`}. Intanto ogni punto qui sotto è già confrontabile con gli altri.`
        : giorni ? tr`Le uscite bastano, ma sono troppo vicine: ${giorni === 1 ? tr("serve ancora un giorno") : tr`servono ancora ${numero(giorni)} giorni`} tra la prima e l'ultima.`
        : tr("Le uscite sono ancora troppo diverse tra loro per misurare un cambiamento: ne serve qualcuna in più.")));
  }
  const diff = (pct) => m.differenza(valore, pct), [x, a, b] = [t.variazione_pct, t.min_pct, t.max_pct].map(diff);
  const meglio = t.variazione_pct > 0, da = mese(t.da);
  const titoloVerdetto = !t.riconoscibile ? tr("Ancora nessun cambiamento riconoscibile")
    : corsa ? (meglio ? tr`${secondi(Math.round(Math.abs(x)))} al km più veloce di ${da}` : tr`${secondi(Math.round(Math.abs(x)))} al km in più rispetto a ${da}`)
    : tr`${quanto(x)} ${meglio ? tr("in più") : tr("in meno")} rispetto a ${da}`;
  const lato = (v) => (Math.abs(v) < (d.metodo === "salita" ? 0.05 : 0.5) ? "zero" : `${quanto(v)} ${v > 0 ? tr("in più") : tr("in meno")}`);
  const [piccolo, grande] = [a, b].sort((p, q) => Math.abs(p) - Math.abs(q));
  return h("div.verdetto", { class: t.riconoscibile ? (meglio ? "sale" : "scende") : null },
    h("h1", titoloVerdetto),
    h("p.frase", t.riconoscibile
      ? tr`Stima su ${uscite(t.n)}: la differenza vera sta tra ${quanto(piccolo).split(" ")[0]} e ${quanto(grande)}${corsa ? tr(" al km") : ""}, con il 95% di probabilità circa.`
      : lato(a) === "zero" && lato(b) === "zero" ? tr`Con ${uscite(t.n)} da ${da} il valore è stabile: la differenza è troppo piccola per contare.`
      : tr`Con ${uscite(t.n)} da ${da} la differenza può andare da ${lato(corsa ? b : a)} a ${lato(corsa ? a : b)}${corsa ? tr(" al km") : ""}. Lo zero è compreso: può essere solo il caso.`),
    contesto(d).map((testo) => h("p.contesto", testo)));
}

function contesto({ contesto: c, tendenza: t }) {
  const frasi = [], g = c?.temperatura, s = c?.salita_m_km;
  if (g && Math.abs(g.adesso - g.prima) >= 5) {
    const freddo = g.adesso < g.prima, meglio = t.variazione_pct > 0;
    const testo = freddo ? tr`Intanto la temperatura media è scesa da ${numero(g.prima)}° a ${numero(g.adesso)}°` : tr`Intanto la temperatura media è salita da ${numero(g.prima)}° a ${numero(g.adesso)}°`;
    frasi.push(`${testo}: ${t.riconoscibile
      ? freddo === meglio ? tr`${freddo ? tr("con il fresco il battito resta più basso") : tr("con il caldo il battito sale")}, quindi una parte della differenza può venire da lì.` : tr("va nel verso opposto, quindi non spiega la differenza.")
      : freddo ? tr("il fresco aiuta il battito, quindi non nasconde un miglioramento.") : tr("il caldo alza il battito e può nascondere un miglioramento.")}`);
  }
  if (s && Math.abs(s.adesso - s.prima) >= 8) {
    frasi.push(tr`I percorsi recenti hanno ${s.adesso > s.prima ? tr("più") : tr("meno")} salita (${numero(s.adesso)} metri ogni km contro ${numero(s.prima)}): la correzione della pendenza è una stima.`);
  }
  return frasi;
}

// --- Grafici -------------------------------------------------------------------

/** Una tela che si disegna quando è già nella pagina. */
function tela(classe, descrizione, disegna) {
  const el = h(`div.grafico.${classe}`, { role: "img", "aria-label": descrizione, "data-grafico": "" });
  el.disegna = () => disegna(el);
  return el;
}

/** Asse dei valori: estremi e passo tondi, con il più veloce sempre in alto. */
function asseValori(m, valori) {
  const basso = Math.min(...valori), alto = Math.max(...valori), margine = Math.max((alto - basso) * 0.08, m.passi[0] / 2);
  const passo = m.passi.find((p) => (alto - basso + 2 * margine) / p <= 6) ?? m.passi.at(-1);
  return asseY({
    type: "value", inverse: !!m.capovolto, min: Math.floor((basso - margine) / passo) * passo, max: Math.ceil((alto + margine) / passo) * passo, interval: passo,
    axisLabel: { color: token("testo-2"), formatter: m.etichetta },
  });
}

function curva(d, m, scegli) {
  const nomi = { recente: tr("Ultime 6 settimane"), prima: tr("Prima") }, colori = { recente: token("accento"), prima: token("testo-3") };
  const presenti = ["recente", "prima"].filter((p) => d.curva.some((c) => c.periodi[p]));
  const testa = h("header", h("div", h("h2", tr`${m.nome} a ogni battito `, perche(m.spiega)), h("p.tenue.piccolo", tr`Più in alto vuol dire più ${d.metodo === "potenza" ? tr("potenza") : tr("veloce")} con lo stesso battito.`)),
    h("ul.legenda", presenti.map((p) => h("li", h("i", { style: { background: colori[p] } }), nomi[p]))));
  if (!presenti.length) return h("section.pannello", testa, h("p.tenue", tr("Negli ultimi sei mesi nessun battito ha almeno 5 minuti utili. La curva riparte con le prossime uscite.")));
  const minuti = Object.fromEntries(presenti.map((p) => [p, d.curva.reduce((s, c) => s + (c.periodi[p]?.minuti ?? 0), 0)]));
  const disegna = (el) => {
    const b = baseGrafico(), fcMin = d.curva[0].fc, fcMax = d.curva.at(-1).fc, fitto = fcMax - fcMin <= 25;
    const valori = d.curva.flatMap((c) => Object.values(c.periodi).map((p) => m.y(p.valore)));
    const maxMinuti = Math.max(...d.curva.flatMap((c) => Object.values(c.periodi).map((p) => p.minuti)));
    const comuni = d.curva.map((c) => (c.periodi.recente && c.periodi.prima ? [c.fc, m.y(c.periodi.recente.valore), m.y(c.periodi.prima.valore)] : null));
    const pezzi = comuni.slice(1).map((q, i) => [comuni[i], q]).filter(([p, q]) => p && q && q[0] - p[0] === 5).flatMap(([p, q]) => spicchi(p, q, m.capovolto));
    const riga = (periodo) => ({
      name: nomi[periodo], type: "line", z: periodo === "recente" ? 4 : 3, color: colori[periodo], lineStyle: { width: periodo === "recente" ? 3 : 2, color: colori[periodo], cap: "round", join: "round" },
      itemStyle: { color: colori[periodo], borderColor: token("fondo"), borderWidth: 2 }, symbol: "circle", showAllSymbol: true, connectNulls: false,
      symbolSize: (_, { dataIndex }) => 8 + 8 * Math.sqrt((d.curva[dataIndex].periodi[periodo]?.minuti ?? 0) / maxMinuti),
      data: d.curva.map((c) => [c.fc, c.periodi[periodo] ? m.y(c.periodi[periodo].valore) : null]),
    });
    const g = grafico(el, {
      ...b, grid: { ...b.grid, top: 26, bottom: 24 },
      tooltip: { ...b.tooltip, ...FUMETTO, renderMode: "html", formatter: (righe) => {
        const c = d.curva.find((x) => x.fc === righe[0].axisValue) ?? d.curva[righe[0].dataIndex], { recente: r, prima: p } = c.periodi;
        const diff = r && p ? m.y(r.valore) - m.y(p.valore) : null;
        return fumetto(tr`${c.fc} battiti`, [
          ...presenti.filter((q) => c.periodi[q]).map((q) => [tr`${nomi[q].toLowerCase()}, ${numero(c.periodi[q].minuti)} min in ${uscite(c.periodi[q].uscite)}`, `${m.testo(c.periodi[q].valore)}\u00a0${m.unita}`, colori[q]]),
          ...(diff != null ? [[tr("differenza"), `${segno(diff, d.metodo === "salita" ? 1 : 0)} ${d.metodo === "corsa" ? tr("s/km") : m.unita}`]] : [])]);
      } },
      xAxis: asseX({ type: "value", min: fitto ? fcMin - 5 : 10 * Math.floor((fcMin - 2) / 10), max: fitto ? fcMax + 5 : 10 * Math.ceil((fcMax + 2) / 10), interval: fitto ? 5 : 10, name: tr("battiti al minuto"), nameLocation: "middle", nameGap: 28, nameTextStyle: { color: token("testo-2") }, axisLabel: { color: token("testo-2"), showMinLabel: false, showMaxLabel: false } }),
      yAxis: asseValori(m, valori),
      series: [
        { type: "custom", silent: true, z: 1, data: pezzi, tooltip: { show: false }, encode: { x: [0, 2], y: [1, 3] }, renderItem: (params, chiamata) => {
          const p = pezzi[params.dataIndex];
          return { type: "polygon", shape: { points: p.punti.map((x) => chiamata.coord(x)) }, style: { fill: p.meglio ? token("accento") : token("testo-3"), opacity: 0.18 } };
        } },
        ...["prima", "recente"].filter((p) => presenti.includes(p)).map(riga),
        { type: "line", data: [], silent: true, markLine: { silent: true, symbol: "none", animation: false, lineStyle: { color: token("testo-2"), type: [6, 4], width: 1.5 },
          label: { formatter: `${d.a_battito?.fc} bpm`, color: token("testo-2"), position: m.capovolto ? "start" : "end", distance: 4 }, data: d.a_battito ? [{ xAxis: d.a_battito.fc }] : [] } },
      ],
    });
    g.getZr().on("click", (e) => {
      if (!g.containPixel("grid", [e.offsetX, e.offsetY])) return;
      const x = g.convertFromPixel({ xAxisIndex: 0 }, e.offsetX), vicino = [...d.battiti].sort((p, q) => Math.abs(p.fc - x) - Math.abs(q.fc - x))[0];
      if (vicino && Math.abs(vicino.fc - x) <= 5 && vicino.fc !== d.a_battito?.fc) scegli(vicino.fc);
    });
    return g;
  };
  return h("section.pannello", testa, tela("alto", tr`${m.nome} a ogni battito, ultime 6 settimane e periodo precedente`, disegna),
    h("p.tenue.piccolo", tr`Punti più grandi: più minuti di base (${presenti.map((p) => `${nomi[p].toLowerCase()} ${numero(minuti[p])}`).join(", ")}). `,
      presenti.length === 2 ? tr("«Prima» arriva fino a sei mesi fa. La curva descrive: il verdetto viene dalla tendenza. ") : tr`Il confronto compare quando anche «${nomi[presenti[0] === "prima" ? tr("recente") : tr("prima")].toLowerCase()}» ha abbastanza minuti. `,
      tr("Tocca un battito per usarlo come riferimento.")));
}

/** Area tra due segmenti, divisa dove le linee si incrociano: [{punti, meglio}]. */
function spicchi([x0, r0, p0], [x1, r1, p1], capovolto) {
  const meglio = (r, p) => (capovolto ? r < p : r > p), d0 = r0 - p0, d1 = r1 - p1;
  const pezzo = (punti, m) => Object.assign([punti[0][0], punti[0][1], punti[1][0], punti[1][1]], { punti, meglio: m });
  if (d0 * d1 >= 0) return [pezzo([[x0, r0], [x1, r1], [x1, p1], [x0, p0]], d0 ? meglio(r0, p0) : meglio(r1, p1))];
  const q = d0 / (d0 - d1), xi = x0 + q * (x1 - x0), yi = r0 + q * (r1 - r0);
  return [pezzo([[x0, r0], [xi, yi], [x0, p0]], meglio(r0, p0)), pezzo([[xi, yi], [x1, r1], [x1, p1]], meglio(r1, p1))];
}

function nelTempo(d, m) {
  const { fc, punti } = d.a_battito ?? { punti: [] }, t = d.tendenza, perId = new Map(d.uscite.map((u) => [u.id, u]));
  const recente = (p) => new Date().setHours(0, 0, 0, 0) - comeData(p.data).getTime() < 41.5 * GIORNO; // stesse sei settimane della curva
  const verdi = punti.some(recente);
  const testa = h("header", h("div", h("h2", tr`Ogni uscita a ${numero(fc)} battiti`),
    h("p.tenue.piccolo", verdi ? tr("Verde: ultime 6 settimane. ") : "", t ? tr`Linea: tendenza degli ultimi sei mesi. Fascia: dove può stare davvero${t.riconoscibile ? "." : tr(", compreso il caso «nessun cambiamento».")}` : d.mancano.uscite || d.mancano.giorni ? tr("Con poche uscite nessuna linea: sarebbe inventata.") : tr("Nessuna linea: con uscite così diverse sarebbe inventata."))));
  if (!punti.length) return h("section.pannello", testa, h("p.tenue", tr`Nessuna uscita ha almeno 5 minuti utili vicino a ${numero(fc)} battiti.`));
  const disegna = (el) => {
    const b = baseGrafico(), x = (iso) => comeData(iso).getTime(), colore = token("accento");
    const valori = [...punti.map((p) => m.y(p.valore)), ...(t ? t.fascia.flatMap((f) => [m.y(f.min), m.y(f.max)]) : [])];
    const primo = x(punti[0].data), ultimo = x(punti.at(-1).data), aria = Math.max(3 * GIORNO, (ultimo - primo) * 0.03);
    const bordo = t ? [...t.fascia.map((f) => [x(f.data), m.y(f.max)]), ...[...t.fascia].reverse().map((f) => [x(f.data), m.y(f.min)])] : [];
    const comune = { type: "scatter", data: punti.map((p) => [x(p.data), m.y(p.valore)]), cursor: "pointer" };
    const g = grafico(el, {
      ...b, grid: { ...b.grid, top: 26, bottom: 24 },
      tooltip: { ...b.tooltip, ...FUMETTO, trigger: "item", renderMode: "html", formatter: ({ dataIndex }) => {
        const p = punti[dataIndex], u = perId.get(p.id);
        return fumetto(`${u.nome}, ${data(p.data)}`, [[tr`a ${fc} battiti`, `${m.testo(p.valore)}\u00a0${m.unita}`, recente(p) ? colore : token("testo-3")], [tr("battito medio"), `${numero(u.fc_media)}`],
          u.temperatura != null && [tr("temperatura all'orologio"), `${numero(u.temperatura)}°`], [tr`vicino a ${fc} battiti`, `${numero(p.n)} min`]].filter(Boolean));
      } },
      xAxis: asseX({ type: "time", min: primo - aria, max: ultimo + aria, splitNumber: 4, axisLabel: { color: token("testo-2"), hideOverlap: true, formatter: (v) => {
        const g_ = new Date(v);
        return ultimo - primo > 200 * GIORNO ? g_.toLocaleDateString(LOCALE, { month: "short", year: "2-digit" }) : g_.toLocaleDateString(LOCALE, { day: "numeric", month: "short" });
      }, ...(ultimo - primo > 200 * GIORNO ? {} : { showMinLabel: false, showMaxLabel: false }) } , minInterval: ultimo - primo > 200 * GIORNO ? 30 * GIORNO : GIORNO }),
      yAxis: asseValori(m, valori),
      series: [
        ...(t ? [
          { type: "custom", silent: true, z: 1, data: [bordo[0]], tooltip: { show: false }, renderItem: (_, chiamata) => ({ type: "polygon", shape: { points: bordo.map((p) => chiamata.coord(p)) }, style: { fill: token("testo"), opacity: 0.1 } }) },
          { type: "line", silent: true, z: 2, showSymbol: false, tooltip: { show: false }, data: t.fascia.map((f) => [x(f.data), m.y(f.valore)]), color: token("testo"), lineStyle: { width: 2, color: token("testo"), type: t.riconoscibile ? "solid" : [6, 4], opacity: t.riconoscibile ? 1 : 0.6 } },
        ] : []),
        { ...comune, z: 4, symbolSize: punti.length > 60 ? 9 : 12, itemStyle: { color: ({ dataIndex }) => (recente(punti[dataIndex]) ? colore : token("testo-3")), opacity: 1, borderColor: token("fondo"), borderWidth: 2 }, silent: true },
        // Bersaglio largo e invisibile: i punti si prendono anche con il dito.
        { ...comune, z: 5, symbolSize: 26, itemStyle: { color: "transparent" }, emphasis: { itemStyle: { color: colore, opacity: 0.25 } } },
      ],
    });
    // Con il dito il primo tocco mostra i dati, il secondo sullo stesso punto apre l'uscita.
    const tocco = matchMedia("(hover: none)").matches;
    let toccato = null;
    g.on("click", ({ dataIndex }) => {
      const { id } = punti[dataIndex];
      if (tocco && toccato !== id) { toccato = id; return; }
      location.hash = `#/attivita/${id}`;
    });
    return g;
  };
  return h("section.pannello", testa, tela("alto", tr`${m.nome} a ${fc} battiti in ${uscite(punti.length)}. I valori sono anche nella tabella.`, disegna),
    h("p.tenue.piccolo", tr("Ogni giorno il battito oscilla di qualche colpo per sonno, caldo e stanchezza: conta l'insieme, non il singolo punto. ")
      + (matchMedia("(hover: none)").matches ? tr("Tocca un punto per i dettagli, di nuovo per aprire l'uscita.") : tr("Un clic su un punto apre l'uscita."))));
}

// --- Tenuta del battito ------------------------------------------------------------

function tenuta(d) {
  const righe = d.uscite.filter((u) => u.disaccoppiamento != null).slice(-10).reverse();
  const testa = h("h2", tr("Quanto tiene il battito "), perche("disaccoppiamento"));
  if (!righe.length) return h("section.tenuta", testa, h("p.tenue", tr("Serve un'uscita di almeno 40 minuti circa, continua e a ritmo regolare: qui si vedrà se il battito resta legato al passo fino alla fine.")));
  const buone = righe.filter((u) => u.disaccoppiamento < 5).length, n = righe.length;
  const massimo = Math.max(12, ...righe.map((u) => u.disaccoppiamento)), minimo = Math.min(0, ...righe.map((u) => u.disaccoppiamento)), ampiezza = massimo - minimo;
  const posto = (v) => `${(100 * (v - minimo)) / ampiezza}%`;
  const frase = n === 1 ? (buone ? tr("Nell'ultima uscita continua il battito ha tenuto fino alla fine.") : tr("Nell'ultima uscita continua il battito si è staccato dal passo nella seconda metà."))
    : buone === n ? tr`Il battito tiene: in tutte le ultime ${n} uscite continue la seconda metà vale quasi come la prima.`
    : buone === 0 ? tr`Nelle ultime ${n} uscite continue il battito sale nella seconda metà a parità di passo.`
    : tr`In ${buone} delle ultime ${n} uscite continue il battito tiene fino alla fine.`;
  return h("section.tenuta", { style: { "--colore": coloreSport(d.sport) } }, h("div.lettura", testa, h("p.frase", frase),
    h("p.tenue", tr`${d.metodo === "potenza" ? tr("Quanti watt") : tr("Quanta strada")} in meno per ogni battito, dalla prima alla seconda metà. Sotto il 5% la tenuta è buona, oltre il 10% lo sforzo era alto per la base attuale, oppure faceva caldo.`)),
    h("div.barre",
      h("div.scala", { "aria-hidden": "true" }, h("span"), h("div", [0, 5, 10].map((v) => h("i", { style: { left: posto(v) } }, `${v}%`))), h("span")),
      righe.map((u) => h("a.riga", { href: `#/attivita/${u.id}`, "aria-label": `${u.nome}, ${data(u.data)}: ${segno(u.disaccoppiamento, 1)}%` },
        h("span.chi", h("b", breve(u.data)), h("span.tenue", u.nome)),
        h("span.pista", [0, 5, 10].map((v) => h("i.tacca", { style: { left: posto(v) } })),
          h("i.barra", { class: u.disaccoppiamento < 0 ? "sotto" : null, style: { left: posto(Math.min(0, u.disaccoppiamento)), width: `max(3px, ${(100 * Math.abs(u.disaccoppiamento)) / ampiezza}%)` } })),
        h("span.quanto", `${segno(u.disaccoppiamento, 1)}%`)))));
}

// --- Bici senza potenza ---------------------------------------------------------------

function limitiBici(d) {
  return h("section.limiti", d.uscite.length > 0 && h("div.lettura", h("h2", tr("Quanto fidarsi")),
    h("p.tenue", tr("Senza un misuratore di potenza la velocità in bici dipende da vento, scia e strada più che dalla forma. Per questo qui contano solo i tratti in salita oltre il 4%, sullo stesso percorso, dove domina la gravità. Il vento resta fuori dal calcolo: un colpo d'aria sposta il valore anche del 10%."))),
  d.percorsi.map((p) => h("div.giro",
    h("header", h("h2", p.nome), h("span.tenue", [km(p.distanza_m, 1), p.dislivello_m != null && tr`${numero(p.dislivello_m)} m di salita`, `${uscite(p.uscite.length)}`].filter(Boolean).join(", "))),
    h("p.tenue.piccolo", tr("Velocità media e battito, giro per giro. Nessun verdetto: il vento di quel giorno non è noto.")),
    h("table", h("thead", h("tr", [tr("Data"), tr("Velocità"), tr("Battito"), tr("Tempo")].map((t) => h("th", { scope: "col" }, t)))),
      h("tbody", [...p.uscite].reverse().slice(0, 6).map((u) => h("tr", h("td", h("a", { href: `#/attivita/${u.id}` }, data(u.data))), h("td", ritmoTesto(u.velocita_ms, "bici")), h("td", numero(u.fc_media)), h("td", tempo(u.tempo_s)))))))));
}

// --- Tabella e dati usati ------------------------------------------------------------------

function tabella(d, m) {
  const righe = [...d.uscite].reverse(), fc = d.a_battito?.fc, corpo = h("tbody"), corsa = d.metodo === "corsa";
  const metti = (elenco) => corpo.replaceChildren(...elenco.map((u) => h("tr",
    h("td", h("a", { href: `#/attivita/${u.id}` }, h("b", breve(u.data)), " ", h("span.tenue", u.nome))),
    h("td", u.a_battito ? m.testo(u.a_battito) : "—"), h("td", m.testo(u.valore)), h("td", numero(u.fc_media)),
    h("td.largo", numero(u.ef, 2)), h("td.largo", u.temperatura == null ? "—" : `${numero(u.temperatura)}°`), h("td.largo", numero(u.minuti_utili)))));
  metti(righe.slice(0, 8));
  const altre = righe.length > 8 && h("button.bottone", { type: "button", onclick: (e) => { metti(righe); e.currentTarget.remove(); } }, tr`Mostra tutte (${numero(righe.length)})`);
  return approfondisci(tr("Le uscite, una per una"), tr("Tutti i numeri in una tabella"), h("section.elenco",
    h("div.tabella", h("table", h("thead", h("tr", h("th", { scope: "col" }, tr("Uscita")), h("th", { scope: "col" }, tr`A ${numero(fc)} battiti (${m.unita})`),
      h("th", { scope: "col" }, d.metodo === "potenza" ? tr("Media (W)") : tr`Media ${corsa ? tr("in piano") : tr("in salita")} (${m.unita})`), h("th", { scope: "col" }, tr("Battito medio")),
      h("th.largo", { scope: "col" }, d.metodo === "potenza" ? tr("Watt per battito") : tr("Metri per battito")), h("th.largo", { scope: "col" }, tr("Temperatura")), h("th.largo", { scope: "col" }, tr("Minuti utili")))), corpo)), altre));
}

function base(d) {
  const fuori = d.escluse.map((e) => `${numero(e.n)} ${ESCLUSE[e.motivo] ?? tr("non utilizzabili")}`), n = d.uscite.length, altre = d.terreni.filter((t) => t.chiave !== d.terreno);
  if (!n && !fuori.length) return null;
  return approfondisci(tr("Su cosa si basano questi numeri"), null, h("section.base-dati",
    n > 0 && h("p.tenue", tr`${uscite(n)} con ${numero(d.uscite.reduce((s, u) => s + u.minuti_utili, 0))} minuti utili: fuori riscaldamento, soste, camminata e pendenze estreme. `, perche("efficienza")),
    fuori.length > 0 && h("p.tenue", tr`Uscite non contate: ${fuori.join("; ")}.`),
    altre.length > 0 && h("p.tenue", tr`Strada, sentiero e coperto restano separati, perché a parità di battito il fondo cambia la velocità. Puoi scegliere il terreno in alto.`)));
}
