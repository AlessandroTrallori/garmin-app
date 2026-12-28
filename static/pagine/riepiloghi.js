import { LOCALE, tr } from "../lingua.js";
import {
  api, asseX, asseY, ASSENTE, baseGrafico, coloreSport, comeData, conUnita, data, durata, etichettaSport, grafico, h,
  isoGiorno, km, movimentoRidotto, numero, perche, scelte, SPORT, token, vuoto,
} from "../comune.js";

export const titolo = tr("Riepiloghi");

const PERIODI = {
  settimana: { nome: tr("Settimana"), ora: tr("Questa settimana"), scorso: tr("settimana scorsa"), della: tr("della settimana scorsa"), tutta: tr("la settimana scorsa"), per: tr("per settimana"), finestra: 26 },
  mese: { nome: tr("Mese"), ora: tr("Questo mese"), scorso: tr("mese scorso"), della: tr("del mese scorso"), tutta: tr("il mese scorso"), per: tr("per mese"), finestra: 18 },
  anno: { nome: tr("Anno"), ora: tr("Quest'anno"), scorso: tr("anno scorso"), della: tr("dell'anno scorso"), tutta: tr("l'anno scorso"), per: tr("per anno"), finestra: 15 },
};
const uscite = (n) => (n == null ? ASSENTE : `${numero(n)} ${n === 1 ? tr("uscita") : tr("uscite")}`);
const METRICHE = {
  durata_s: { nome: tr("Tempo"), scala: 3600, unita: " h", testo: durata },
  distanza_m: { nome: tr("Distanza"), scala: 1000, unita: tr(" km"), testo: (v) => km(v, v < 1e5 ? 1 : 0) },
  dislivello_m: { nome: tr("Dislivello"), scala: 1, unita: " m", testo: (v) => conUnita(v, "m") },
  carico: { nome: tr("Carico"), scala: 1, unita: "", testo: (v) => numero(v) },
  n: { nome: tr("Uscite"), scala: 1, unita: "", testo: uscite, intera: true },
};
const COME = { corsa: tr("di corsa"), bici: tr("in bici"), nuoto: tr("a nuoto"), cammino: tr("a piedi"), forza: tr("di forza"), altro: tr("di altri sport") };
const FATTO = { corsa: tr("corso"), bici: tr("pedalato"), nuoto: tr("nuotato"), cammino: tr("camminato") };
const ORDINE = Object.keys(SPORT);
const elenco = (voci) => (voci.length < 2 ? voci.join("") : tr`${voci.slice(0, -1).join(", ")} e ${voci.at(-1)}`);
const intervallo = (p) => {
  const a = comeData(p.inizio), b = comeData(p.fine);
  const stessoAnno = a.getFullYear() === b.getFullYear(), stessoMese = stessoAnno && a.getMonth() === b.getMonth();
  return `${data(p.inizio, { day: "numeric", ...(stessoMese ? {} : { month: "short" }), ...(stessoAnno ? {} : { year: "numeric" }) })} – ${data(p.fine)}`;
};
const nomePeriodo = (p, periodo) => {
  if (periodo === "anno") return p.inizio.slice(0, 4);
  return periodo === "mese" ? data(p.inizio, { month: "long", year: "numeric" }) : intervallo(p);
};
const nomeBreve = (p, periodo) => {
  if (periodo === "anno") return p.inizio.slice(0, 4);
  const d = comeData(p.inizio);
  if (periodo === "mese") return data(p.inizio, { month: "short" }) + (d.getMonth() === 0 ? `\n${d.getFullYear()}` : "");
  return data(p.inizio, { day: "numeric", month: "short" });
};

/** Legge il valore di una metrica, null se il periodo non la contiene. */
const valore = (riga, metrica, sport) => (sport ? riga?.per_sport?.[sport]?.[metrica] : riga?.[metrica]) ?? null;

export async function monta(el, { params, segnale }) {
  const scelta = {
    periodo: params[0] in PERIODI ? params[0] : "settimana",
    metrica: params[1] in METRICHE ? params[1] : "durata_s",
    sport: params[2] in SPORT ? params[2] : "",
  };
  const { attivita } = await api("attivita", { segnale });
  if (!attivita.length) {
    el.append(h("h1", h("span.forte", tr("Riepiloghi"))), vuoto(tr("Ancora niente da riassumere"), tr("Premi «Aggiorna» in alto: qui troverai settimane, mesi e anni a confronto.")));
    return;
  }
  const presenti = ORDINE.filter((s) => attivita.some((a) => a.sport === s));
  if (scelta.sport && !presenti.includes(scelta.sport)) scelta.sport = "";

  const corpo = h("div.corpo");
  const cambia = (chiave) => (v) => { scelta[chiave] = v; aggiorna(); };
  el.append(
    h("div.filtri",
      scelte(Object.entries(PERIODI).map(([k, p]) => [k, p.nome]), scelta.periodo, cambia("periodo"), tr("Periodo")),
      scelte(Object.entries(METRICHE).map(([k, m]) => [k, m.nome]), scelta.metrica, cambia("metrica"), tr("Metrica")),
      presenti.length > 1 && scelte([["", tr("Tutti gli sport")], ...presenti.map((s) => [s, SPORT[s]])], scelta.sport, cambia("sport"), tr("Sport"))),
    corpo,
    h("a.poster", { href: "#/anno" }, h("b", tr("Fai il poster del tuo anno")), h("span.tenue", tr("Tutti i percorsi su un foglio, da stampare o salvare come immagine."))));

  let giro = 0;
  async function aggiorna() {
    const mio = ++giro;
    history.replaceState(null, "", `#/riepiloghi/${scelta.periodo}/${scelta.metrica}${scelta.sport ? `/${scelta.sport}` : ""}`);
    corpo.classList.add("attesa");
    try {
      const dati = await api(`riepiloghi?periodo=${scelta.periodo}&sport=${scelta.sport}`, { segnale });
      if (mio !== giro) return;
      corpo.replaceChildren();
      disegna(corpo, dati, attivita, { ...scelta }, presenti);
    } catch (errore) {
      if (errore.name === "AbortError" || mio !== giro) return;
      corpo.replaceChildren(vuoto(tr("Il riepilogo non si è caricato"), errore.message, h("button.bottone", { onclick: aggiorna }, tr("Riprova"))));
    } finally {
      if (mio === giro) corpo.classList.remove("attesa");
    }
  }
  await aggiorna();
}

function disegna(corpo, { periodi, confronto, in_calcolo: inCalcolo }, attivita, scelta, presenti) {
  // Chilometri di sport diversi non si sommano: con «tutti» ogni sport ha il suo grafico.
  const separa = scelta.metrica === "distanza_m" && !scelta.sport;
  const sport = scelta.sport ? [scelta.sport]
    : presenti.filter((s) => !separa || attivita.some((a) => a.sport === s && a.distanza_m));

  corpo.append(testa(periodi, confronto, attivita, scelta, sport, separa));
  if (scelta.metrica === "carico" && inCalcolo) corpo.append(h("p.tenue", tr`Il carico di ${numero(inCalcolo)} attività è ancora in calcolo: riapri la pagina fra poco.`));
  if (!periodi.some((p) => p[scelta.metrica])) {
    corpo.append(vuoto(tr("Niente da disegnare qui"), tr`Garmin non ha registrato questa misura${scelta.sport ? tr` per lo sport ${SPORT[scelta.sport].toLowerCase()}` : ""}. Prova con il tempo o le uscite.`));
    return;
  }
  const dettaglio = h("section.dettaglio", { "aria-live": "polite" });
  const mostraDettaglio = (p, i, vai) => dettaglio.replaceChildren(...periodo(p, i, periodi.length, attivita, scelta, vai));
  corpo.append(barre(periodi, scelta, sport, separa, mostraDettaglio), dettaglio);
  corpo.append(anni(attivita, scelta, sport, separa));
}

// --- Frase e confronto -------------------------------------------------------

function testa(periodi, confronto, attivita, scelta, sport, separa) {
  const P = PERIODI[scelta.periodo], M = METRICHE[scelta.metrica], { giorni } = confronto;
  const precedenteIntero = periodi.at(-2);
  // Il confronto dell'API è complessivo: per i singoli sport si sommano le attività degli stessi giorni.
  const conta = (f, s) => (separa
    ? attivita.reduce((t, a) => t + (a.sport === s && a.inizio.slice(0, 10) >= f.inizio && a.inizio.slice(0, 10) <= f.fine ? a[scelta.metrica] ?? 0 : 0), 0)
    : f[scelta.metrica] ?? 0);
  const righe = (separa ? sport : [scelta.sport || null]).map((s) => ({
    sport: s, ora: conta(confronto.attuale, s), prima: conta(confronto.precedente, s),
    intero: valore(precedenteIntero, scelta.metrica, separa ? s : null) ?? 0,
  })).filter((r) => !separa || r.ora || r.prima || r.intero);

  const forte = (t) => h("span.forte", t);
  let frase, seguito;
  if (!confronto.attuale?.n) {
    frase = [tr`${P.ora} ancora niente${scelta.sport ? ` ${COME[scelta.sport]}` : ""}.`];
  } else if (!righe.some((r) => r.ora)) {
    frase = [`${P.ora} ${{ distanza_m: tr("nessun chilometro registrato"), dislivello_m: tr("nessuna salita registrata"), carico: tr("nessun carico calcolabile") }[scelta.metrica] ?? tr("nessun dato")}${scelta.sport ? ` ${COME[scelta.sport]}` : ""}.`];
  } else if (separa) {
    const fatti = righe.filter((r) => r.ora).sort((a, b) => b.ora - a.ora);
    frase = [tr`${P.ora} hai fatto `, fatti.map((r, i) => [i ? (i === fatti.length - 1 ? tr(" e ") : ", ") : "", forte(M.testo(r.ora)), ` ${COME[r.sport]}`]), "."];
  } else {
    const v = forte(M.testo(righe[0].ora)), s = scelta.sport;
    const come = s ? ` ${COME[s]}` : "";
    frase = {
      durata_s: s in FATTO ? [tr`${P.ora} hai ${FATTO[s]} per `, v, "."] : [tr`${P.ora} hai fatto `, v, s ? come : tr(" di allenamento"), "."],
      distanza_m: s in FATTO ? [tr`${P.ora} hai ${FATTO[s]} per `, v, "."] : [tr`${P.ora} hai fatto `, v, come, "."],
      dislivello_m: [tr`${P.ora} hai superato `, v, tr(" di salita"), come, "."],
      carico: [tr`${P.ora} hai accumulato un carico di `, v, come, "."],
      n: [tr`${P.ora} hai fatto `, v, come, "."],
    }[scelta.metrica];
  }
  const stessi = giorni === 1 ? tr`al primo giorno ${P.della}` : tr`ai primi ${numero(giorni)} giorni ${P.della}`;
  if (!separa) {
    const r = righe[0], diff = r.ora - r.prima;
    const quota = r.prima ? Math.round((100 * Math.abs(diff)) / r.prima) : 0;
    if (!r.prima && !r.ora) seguito = tr`Niente nemmeno ${giorni === 1 ? tr("il primo giorno") : tr`nei primi ${giorni} giorni`} ${P.della}.`;
    else if (!r.prima) seguito = tr`${giorni === 1 ? tr("Il primo giorno") : tr`Nei primi ${giorni} giorni`} ${P.della} non c'era ancora nulla.`;
    else if (M.testo(r.ora) === M.testo(r.prima)) seguito = tr`Lo stesso rispetto ${stessi}.`;
    else seguito = [h("strong", diff > 0 ? tr`${M.testo(diff)} in più` : tr`${M.testo(-diff)} in meno`), tr` rispetto ${stessi}${quota && quota < 300 ? ` (${diff > 0 ? "+" : "−"}${quota}%)` : ""}.`];
  } else {
    const parti = righe.filter((r) => M.testo(r.ora) !== M.testo(r.prima)).sort((a, b) => b.ora - a.ora)
      .map((r) => tr`${M.testo(Math.abs(r.ora - r.prima))} in ${r.ora > r.prima ? tr("più") : tr("meno")} ${COME[r.sport]}`);
    seguito = parti.length ? tr`Rispetto ${stessi}: ${elenco(parti)}.` : tr`Lo stesso rispetto ${stessi}.`;
  }

  // Se lo storico comincia dentro il periodo precedente il confronto è monco: va detto.
  const primo = attivita.at(-1).inizio.slice(0, 10), nota = scelta.periodo !== "settimana" && periodi.length === 2 && comeData(primo) - comeData(confronto.precedente.inizio) > 7 * 864e5
    ? h("p.tenue", tr`Attenzione: le attività scaricate partono dal ${data(primo, { day: "numeric", month: "long", year: "numeric" })}, quindi ${scelta.periodo === "anno" ? tr("l'anno scorso") : tr("il mese scorso")} è incompleto.`) : null;

  const barra = (r, chiave, testo, max, classe) => h("div.riga-confronto",
    h("span.chi", testo), h("span.quanto", M.testo(r[chiave])),
    h("span.pista", chiave === "prima" && r.intero > r.prima && h("i.resto", { style: { width: `${(100 * r.intero) / max}%` } }),
      r[chiave] > 0 && h(`i.${classe}`, { style: { width: `${(100 * r[chiave]) / max}%`, ...(r.sport && chiave === "ora" ? { "--colore": coloreSport(r.sport) } : {}) } })));
  const mostrabili = righe.filter((r) => r.ora || r.prima || r.intero);
  const cap = P.scorso[0].toUpperCase() + P.scorso.slice(1);
  return h("section.testa",
    h("div.frase", h("h1", frase), h("p.seguito", seguito), nota),
    mostrabili.length > 0 && h("div.confronto",
      mostrabili.map((r) => {
        const max = Math.max(r.ora, r.prima, r.intero);
        return h("div.gruppo", separa && etichettaSport(r.sport), barra(r, "ora", P.ora, max, "ora"),
          barra(r, "prima", `${cap}, ${giorni === 1 ? tr("primo giorno") : tr`primi ${giorni} giorni`}`, max, "prima"));
      }),
      mostrabili.some((r) => r.intero > r.prima) && h("p.tenue.piccolo",
        separa ? tr`La parte più scura è il resto ${P.della}.` : tr`In tutto ${P.tutta}: ${M.testo(mostrabili[0].intero)}.`)));
}

// --- Barre nel tempo -----------------------------------------------------------

function fumetto(intestazione, righe) {
  return h("div.fumetto-g", h("div.capo", intestazione),
    righe.map(([colore, valoreTesto, nome]) => h("div.voce", h("i", { style: { background: colore ?? "transparent" } }), h("strong", valoreTesto), h("span", nome))));
}
const tooltipDom = (base, altro) => ({ ...base.tooltip, renderMode: "html", ...altro });

function barre(periodi, scelta, sport, separa, mostraDettaglio) {
  const P = PERIODI[scelta.periodo], M = METRICHE[scelta.metrica];
  const stretto = matchMedia("(max-width: 760px)").matches;
  const n = Math.min(periodi.length, stretto ? Math.ceil(P.finestra / 2) : P.finestra);
  let fine = periodi.length, scelto = periodi.length - 1;
  const pannelli = separa ? sport : [null];
  const altezza = separa ? pannelli.length * 150 + 34 : 330;
  const area = h("div.grafico.barre", { style: { height: `${altezza}px` }, tabindex: "0", role: "group", "aria-label": tr`${M.nome} ${P.per}. Frecce sinistra e destra per cambiare periodo.` });
  const indietro = h("button.freccia", { type: "button", "aria-label": tr("Periodi precedenti"), onclick: () => scorri(-1) }, "‹");
  const avanti = h("button.freccia", { type: "button", "aria-label": tr("Periodi successivi"), onclick: () => scorri(1) }, "›");
  const arco = h("span.tenue.piccolo.arco");
  let g;

  function opzioni() {
    const base = baseGrafico(), vista = periodi.slice(fine - n, fine);
    const alto = 150;
    const griglie = pannelli.map((_, i) => ({ ...base.grid, right: 6, ...(separa ? { left: 62, outerBoundsMode: "none", top: i * alto + 30, height: alto - 46, bottom: "auto" } : { top: 14 }) }));
    const serieDi = (p, i) => (p ? [p] : sport).map((s) => ({
      name: SPORT[s], type: "bar", stack: `p${i}`, xAxisIndex: i, yAxisIndex: i, barMaxWidth: 24, barCategoryGap: "28%", cursor: "pointer",
      itemStyle: { color: coloreSport(s), borderColor: token("piano"), borderWidth: p || scelta.sport ? 0 : 1 },
      emphasis: { focus: "none", itemStyle: { opacity: 1 } },
      data: vista.map((r) => {
        const v = valore(r, scelta.metrica, s);
        const cima = p || scelta.sport || [...sport].reverse().find((x) => valore(r, scelta.metrica, x)) === s;
        return { value: v ? v / M.scala : null, itemStyle: { borderRadius: cima ? [4, 4, 0, 0] : 0 } };
      }),
    }));
    const serie = pannelli.flatMap(serieDi);
    const j = scelto - (fine - n);
    // Una fascia dietro la barra dice quale periodo è aperto sotto.
    if (j >= 0 && j < n) pannelli.forEach((_, i) => {
      serie.find((x) => x.xAxisIndex === i).markArea = { silent: true, animation: false, z: 0, itemStyle: { color: token("linea"), opacity: 0.55 }, data: [[{ xAxis: j }, { xAxis: j }]] };
    });
    return {
      ...base, grid: griglie,
      title: separa ? pannelli.map((p, i) => ({ text: SPORT[p], left: 0, top: i * alto, textStyle: { color: token("testo"), fontFamily: tr("Archivo"), fontSize: 13, fontWeight: 620 } })) : undefined,
      axisPointer: { link: [{ xAxisIndex: "all" }] },
      tooltip: tooltipDom(base, {
        axisPointer: { type: "shadow", z: 0, shadowStyle: { color: token("piano-2"), opacity: 0.8 } },
        formatter: (ps) => {
          const r = vista[ps[0].dataIndex];
          const righe = sport.map((s) => [coloreSport(s), valore(r, scelta.metrica, s), SPORT[s]]).filter((x) => x[1]).map(([c, v, t]) => [c, M.testo(v), t]).reverse();
          if (!righe.length) righe.push([null, r.n ? ASSENTE : tr("Riposo"), ""]);
          else if (!separa && righe.length > 1) righe.push([null, M.testo(r[scelta.metrica]), tr("in tutto")]);
          return fumetto(nomePeriodo(r, scelta.periodo), righe);
        },
      }),
      xAxis: pannelli.map((_, i) => asseX({ type: "category", gridIndex: i, data: vista.map((r) => nomeBreve(r, scelta.periodo)), axisLabel: { show: i === pannelli.length - 1, color: token("testo-2"), hideOverlap: true, lineHeight: 15 } })),
      yAxis: pannelli.map((_, i) => asseY({ type: "value", gridIndex: i, splitNumber: separa ? 2 : 4, minInterval: M.intera ? 1 : undefined, axisLabel: { color: token("testo-2"), formatter: (v) => `${numero(v, v % 1 ? 1 : 0)}${M.unita}` } })),
      series: serie,
    };
  }
  function disegnaBarre(animato) {
    const o = opzioni();
    if (!animato) o.animation = false;
    g.setOption(o, { notMerge: true });
    indietro.disabled = fine - n <= 0;
    avanti.disabled = fine >= periodi.length;
    const a = periodi[fine - n], b = periodi[fine - 1];
    arco.textContent = scelta.periodo === "anno" ? "" : `${data(a.inizio, { month: "short", year: "numeric" })} – ${data(b.fine, { month: "short", year: "numeric" })}`;
  }
  const scorri = (verso) => { fine = Math.max(n, Math.min(periodi.length, fine + verso * Math.max(1, n - 2))); disegnaBarre(!movimentoRidotto); };
  function vai(i) {
    scelto = Math.max(0, Math.min(periodi.length - 1, i));
    if (scelto >= fine) fine = scelto + 1;
    if (scelto < fine - n) fine = scelto + n;
    disegnaBarre(false);
    mostraDettaglio(periodi[scelto], scelto, vai);
  }
  area.addEventListener("keydown", (e) => {
    const passo = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
    if (passo) { e.preventDefault(); vai(scelto + passo); }
  });

  const sezione = h("section.scheda",
    h("header", h("h2", `${M.nome} ${P.per}`), scelta.metrica === "carico" && perche("carico"),
      !separa && sport.length > 1 && h("span.legenda", sport.map(etichettaSport)),
      h("span.scorri", arco, periodi.length > n && [indietro, avanti])),
    area,
    tabella(periodi, scelta, sport, separa));
  // Il grafico va creato quando l'area ha già una larghezza.
  queueMicrotask(() => {
    g = grafico(area, {});
    g.getZr().on("click", (e) => {
      for (let i = 0; i < pannelli.length; i++) {
        if (!g.containPixel({ gridIndex: i }, [e.offsetX, e.offsetY])) continue;
        const j = Math.round(g.convertFromPixel({ xAxisIndex: i }, e.offsetX));
        if (j >= 0 && j < n) vai(fine - n + j);
      }
    });
    disegnaBarre(true);
    mostraDettaglio(periodi[scelto], scelto, vai);
  });
  return sezione;
}

function tabella(periodi, scelta, sport, separa) {
  const M = METRICHE[scelta.metrica];
  const el = h("details.tabella", { ontoggle: () => {
    if (!el.open || el.children.length > 1) return;
    el.append(h("div.scorrevole", { tabindex: "0", role: "region", "aria-label": tr("Tabella dei periodi") }, h("table",
      h("thead", h("tr", h("th", tr("Periodo")), sport.map((s) => h("th", SPORT[s])), !separa && sport.length > 1 && h("th", tr("In tutto")))),
      h("tbody", [...periodi].reverse().filter((p) => p.n).map((p) => h("tr", h("td", nomePeriodo(p, scelta.periodo)),
        sport.map((s) => h("td", valore(p, scelta.metrica, s) ? M.testo(valore(p, scelta.metrica, s)) : ASSENTE)),
        !separa && sport.length > 1 && h("td", M.testo(p[scelta.metrica]))))))));
  } }, h("summary", tr("Vedi i numeri in tabella")));
  return el;
}

// --- Dettaglio del periodo -------------------------------------------------------

function periodo(p, i, quanti, attivita, scelta, vai) {
  const passo = (d, testo, segno) => h("button.freccia", { type: "button", "aria-label": testo, disabled: i + d < 0 || i + d >= quanti, onclick: () => {
    vai(i + d);
    const nuovi = document.querySelectorAll(".p-riepiloghi .dettaglio .freccia");
    const b = nuovi[d < 0 ? 0 : 1];
    (b?.disabled ? nuovi[d < 0 ? 1 : 0] : b)?.focus();
  } }, segno);
  const dentro = attivita.filter((a) => { const g = a.inizio.slice(0, 10); return g >= p.inizio.slice(0, 10) && g <= p.fine.slice(0, 10) && (!scelta.sport || a.sport === scelta.sport); });
  const testata = h("header.capo-periodo", h("div", h("h2", nomePeriodo(p, scelta.periodo)),
    h("p.tenue", i === quanti - 1 ? tr("Periodo in corso") : scelta.periodo === "settimana" ? tr("Settimana scelta") : tr("Periodo scelto"))),
  h("div.passi", passo(-1, tr("Periodo precedente"), "‹"), passo(1, tr("Periodo successivo"), "›")));
  if (!p.n) return [testata, h("p.niente", tr`Nessuna uscita${scelta.sport ? ` ${COME[scelta.sport]}` : ""} in questo periodo.`)];

  const righe = ORDINE.filter((s) => p.per_sport?.[s]?.n).map((s) => [s, p.per_sport[s]]).sort((a, b) => b[1].durata_s - a[1].durata_s);
  const totale = righe.reduce((t, [, r]) => t + (r.durata_s ?? 0), 0);
  const composizione = h("div.composizione",
    h("div.grande", h("span.numero", durata(p.durata_s)), h("span.tenue", tr` in ${uscite(p.n)}`)),
    righe.length > 1 && h("div.fetta", { "aria-hidden": "true" }, righe.map(([s, r]) => h("i", { style: { flexGrow: String((r.durata_s ?? 0) / totale), background: coloreSport(s) } }))),
    h("div.scorrevole", h("table", h("thead", h("tr", [tr("Sport"), tr("Tempo"), tr("Distanza"), tr("Salita"), tr("Carico")].map((t) => h("th", t)))),
      h("tbody", righe.map(([s, r]) => h("tr", h("td", etichettaSport(s)), h("td", durata(r.durata_s)), h("td", r.distanza_m ? km(r.distanza_m, 1) : ASSENTE),
        h("td", conUnita(r.dislivello_m || null, "m")), h("td", numero(r.carico))))))));

  const LIMITE = 7;
  const lista = h("ul.uscite");
  const riga = (a) => h("li", h("a", { href: `#/attivita/${a.id}`, style: { "--colore": coloreSport(a.sport) } },
    h("span.giorno", data(a.inizio, scelta.periodo === "anno" ? { day: "numeric", month: "short" } : { weekday: "short", day: "numeric" })),
    h("span.nome", a.nome), h("span.valore", a.distanza_m && scelta.metrica !== "durata_s" ? km(a.distanza_m, 1) : durata(a.durata_s))));
  const chiave = scelta.metrica === "n" ? "durata_s" : scelta.metrica;
  const ordinate = dentro.length > LIMITE ? [...dentro].sort((a, b) => (b[chiave] ?? 0) - (a[chiave] ?? 0)) : [...dentro].reverse();
  lista.append(...ordinate.slice(0, LIMITE).map(riga));
  const ANCHE = { durata_s: tr("più lunghe"), distanza_m: tr("con più chilometri"), dislivello_m: tr("con più salita"), carico: tr("più impegnative"), n: tr("più lunghe") };
  const titoloLista = h("h3", dentro.length > LIMITE ? tr`Le ${LIMITE} ${ANCHE[scelta.metrica]}` : tr("Uscite"));
  const altre = dentro.length > LIMITE && h("button.bottone", { type: "button", onclick: () => {
    titoloLista.textContent = tr("Tutte le uscite");
    lista.replaceChildren(...[...dentro].reverse().map(riga)); altre.remove(); lista.querySelector("a").focus();
  } }, tr`Vedi tutte e ${numero(dentro.length)}`);
  return [testata, h("div.due", composizione, h("div", titoloLista, lista, altre))];
}

// --- Anno su anno -----------------------------------------------------------------

/** Posizione nell'anno (0..365) su un calendario bisestile, così le date coincidono fra anni. */
const giornoAnno = (iso) => Math.round((Date.UTC(2024, +iso.slice(5, 7) - 1, +iso.slice(8, 10)) - Date.UTC(2024, 0, 1)) / 864e5);
const MESI = Array.from({ length: 12 }, (_, m) => Math.round((Date.UTC(2024, m, 1) - Date.UTC(2024, 0, 1)) / 864e5));
const dataDi = (g) => new Date(2024, 0, 1 + g).toLocaleDateString(LOCALE, { day: "numeric", month: "long" });

function anni(attivita, scelta, sport, separa) {
  const M = METRICHE[scelta.metrica], oggi = isoGiorno(new Date()), annoOra = +oggi.slice(0, 4), gOggi = giornoAnno(oggi);
  const primo = attivita.at(-1).inizio.slice(0, 10);
  const griglia = h("div.anni");
  for (const s of separa ? sport : [scelta.sport || null]) {
    const per = new Map();
    for (const a of attivita) {
      if (s && a.sport !== s) continue;
      const v = scelta.metrica === "n" ? 1 : a[scelta.metrica];
      if (!v) continue;
      const anno = +a.inizio.slice(0, 4);
      if (!per.has(anno)) per.set(anno, new Float64Array(366));
      per.get(anno)[giornoAnno(a.inizio)] += v;
    }
    if (!per.size) continue;
    const linee = [...per.keys()].sort().slice(-6).map((anno) => {
      let t = 0;
      const somma = Array.from(per.get(anno), (v) => (t += v));
      const da = anno === +primo.slice(0, 4) ? giornoAnno(primo) : 0;
      return { anno, somma, da, a: anno === annoOra ? gOggi : 365, corrente: anno === annoOra };
    });
    const ora = linee.find((l) => l.corrente), prima = linee.find((l) => l.anno === annoOra - 1);
    let frase;
    if (ora && prima && prima.da < 15) {
      const d = ora.somma[gOggi] - prima.somma[gOggi];
      frase = [tr`Al ${dataDi(gOggi)}: `, h("strong", M.testo(ora.somma[gOggi])), Math.abs(d) / M.scala < 0.05 ? tr`, come nel ${prima.anno}.` : tr`, ${M.testo(Math.abs(d))} in ${d > 0 ? tr("più") : tr("meno")} del ${prima.anno} alla stessa data.`];
    } else if (ora) frase = [tr("Da gennaio: "), h("strong", M.testo(ora.somma[gOggi])), "."];
    else frase = [tr`Nel ${annoOra} ancora niente.`];
    const area = h("div.grafico", { role: "img", "aria-label": frase.map((x) => x.textContent ?? x).join("") });
    griglia.append(h("div", separa && h("h3", etichettaSport(s)), h("p.tenue", frase), area));
    queueMicrotask(() => {
      const base = baseGrafico();
      const vecchi = linee.filter((l) => !l.corrente);
      const tinta = (l) => (l.corrente ? token("accento") : vecchi.at(-1) === l ? token("testo-2") : token("testo-3"));
      grafico(area, {
        ...base, grid: { ...base.grid, right: 46, top: 14 },
        tooltip: tooltipDom(base, { formatter: (ps) => {
          const g = Math.round(ps[0].axisValue);
          return fumetto(dataDi(g), [...linee].reverse().filter((l) => g >= l.da && g <= l.a).map((l) => [tinta(l), M.testo(l.somma[g]), String(l.anno)]));
        } }),
        xAxis: asseX({ type: "value", min: 0, max: 365, axisLabel: { color: token("testo-2"), customValues: MESI, hideOverlap: true, align: "left", formatter: (v) => new Date(2024, 0, 1 + v).toLocaleDateString(LOCALE, { month: "short" }) } }),
        yAxis: asseY({ type: "value", minInterval: M.intera ? 1 : undefined, axisLabel: { color: token("testo-2"), formatter: (v) => `${numero(v)}${M.unita}` } }),
        series: linee.map((l) => ({
          name: String(l.anno), type: "line", step: "end", showSymbol: false, symbol: "circle", symbolSize: 9, z: l.corrente ? 5 : 2,
          lineStyle: { width: l.corrente ? 3 : 1.6, color: tinta(l), join: "round", cap: "round" }, itemStyle: { color: tinta(l) },
          areaStyle: l.corrente ? { color: token("accento"), opacity: 0.07 } : undefined, emphasis: { disabled: true },
          endLabel: { show: true, formatter: String(l.anno), color: l.corrente ? token("testo") : token("testo-2"), fontWeight: l.corrente ? 700 : 500, fontSize: 13, distance: 8 },
          labelLayout: { moveOverlap: "shiftY" },
          data: l.somma.slice(l.da, l.a + 1).map((v, k) => [l.da + k, v / M.scala]),
        })),
      });
    });
  }
  return h("section.scheda.annate", h("header", h("h2", tr("Anno su anno"))), griglia,
    giornoAnno(primo) > 14 && h("p.tenue.piccolo", tr`Il ${primo.slice(0, 4)} parte dal ${data(primo, { day: "numeric", month: "long" })}: prima non ci sono attività scaricate.`));
}
