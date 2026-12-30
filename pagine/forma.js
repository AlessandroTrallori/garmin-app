// Forma: base, fatica, equilibrio, carico e distribuzione nelle zone.
import { LOCALE, minuscola, tr } from "../lingua.js";
import {
  approfondisci, api, ASSENTE, asseX, asseY, baseGrafico, comeData, data, durata, grafico, h, isoGiorno, misura, numero, perche, rimando,
  scelte, token, vuoto,
} from "../comune.js";

export const titolo = tr("Forma");

const PERIODI = [["90", tr("90 giorni")], ["182", tr("6 mesi")], ["365", tr("1 anno")], ["tutto", tr("Tutto")]];
const FASCE = [
  [25, 60, tr("Riposo lungo"), tr("Ti alleni molto meno del solito: a lungo la base scende.")],
  [5, 25, tr("Freschezza"), tr("Fatica smaltita: adatto a gare e prove.")],
  [-10, 5, tr("In equilibrio"), tr("Ti alleni come al solito.")],
  [-30, -10, tr("Carico intenso"), tr("Più del solito: è la fascia in cui la base cresce.")],
  [-60, -30, tr("Carico molto alto"), tr("Ben sopra le tue abitudini: serve recupero.")],
];
// Stessi confini usati dall'API per `stato`.
const fascia = (tsb) => (tsb > 25 ? 0 : tsb > 5 ? 1 : tsb >= -10 ? 2 : tsb >= -30 ? 3 : 4);
const segno = (v, d = 0) => (v == null ? ASSENTE : `${+v.toFixed(d) > 0 ? "+" : ""}${numero(+v.toFixed(d) || 0, d)}`.replace("-", "−"));

export async function monta(el, { segnale }) {
  const forma = await api("forma", { segnale });
  if (!forma.giorni.length || !forma.copertura?.con_carico) {
    el.append(h("h1", tr("Forma")), vuoto(tr("Ancora nessun carico da mostrare"),
      tr("La forma si calcola dagli allenamenti con la frequenza cardiaca. Scarica le attività con «Aggiorna»: bastano poche settimane per vedere una curva.")),
      h("p.nota-indici", tr("Che cosa vedrai: base"), perche("ctl"), tr(", fatica"), perche("atl"), tr(", equilibrio"), perche("tsb")));
    return null;
  }
  attendiCalcoli(segnale, forma);
  const o = forma.oggi ?? {}, f = o.tsb == null ? -1 : fascia(o.tsb), v = o.variazione_ctl_7g;
  const corpo = h("div.andamento"), zone = h("section.zone");
  let periodo = "182", gruppo;

  const disegna = () => {
    gruppo?.togli();
    gruppo = andamento(corpo, forma, periodo);
  };
  const caricaZone = async () => {
    const mio = periodo;
    zone.classList.add("attesa");
    try {
      const giorni = mio === "tutto" ? giorniTotali(forma) : mio;
      const dati = await api(`zone?giorni=${giorni}`, { segnale });
      if (mio === periodo && !segnale.aborted) mostraZone(zone, dati);
    } catch (errore) {
      if (errore.name !== "AbortError") zone.replaceChildren(h("h2", tr("Zone di frequenza cardiaca")), h("p.tenue", errore.message));
    } finally { if (mio === periodo) zone.classList.remove("attesa"); }
  };

  const cop = forma.copertura, soglia = forma.soglia;
  el.append(
    h("section.cima",
      h("div", h("h1", o.stato ?? tr("Forma")),
        h("p.tenue.frase", f >= 0 && `${FASCE[f][3]} `, v != null && (Math.abs(v) < 0.5 ? tr("La base è stabile da una settimana.") : (v > 0 ? tr`La base è salita di ${numero(Math.abs(v), 1)} punti in 7 giorni.` : tr`La base è scesa di ${numero(Math.abs(v), 1)} punti in 7 giorni.`)))),
      h("div.indici",
        misura(tr("Base (CTL)"), numero(o.ctl, 0), { spiega: "ctl" }),
        misura(tr("Fatica (ATL)"), numero(o.atl, 0), { spiega: "atl" }),
        misura(tr("Equilibrio (TSB)"), segno(o.tsb), { spiega: "tsb" }))),
    h("div.comandi", scelte(PERIODI, periodo, (p) => { periodo = p; disegna(); caricaZone(); }, tr("Periodo"))),
    corpo,
    zone,
    h("div.altro", approfondisci(tr("Come leggere l'equilibrio"), tr("Le cinque fasce, da riposo lungo a carico molto alto"), h("section.fasce",
      h("ol", FASCE.map(([da, a, nome, testo], i) => h("li", { class: i === f ? "qui" : null },
        h("b", nome), h("span.intervallo", i === 0 ? tr`oltre ${segno(da)}` : i === FASCE.length - 1 ? tr`sotto ${segno(a)}` : tr`da ${segno(da)} a ${segno(a)}`), h("span.tenue", testo), i === f && h("span.oggi-qui", tr("Tu, oggi"))))))),
    approfondisci(tr("Su cosa si basano questi numeri"), null, h("section.base-dati",
      h("p.tenue", cop.con_carico === cop.totali ? tr`Il carico è calcolato per tutte le ${numero(cop.totali)} attività` : tr`Il carico è calcolato per ${numero(cop.con_carico)} attività su ${numero(cop.totali)}`,
        cop.con_carico < cop.totali ? tr(": alle altre manca la frequenza cardiaca, quindi base e fatica possono risultare più basse del vero. ") : ". ", perche("carico")),
      h("p.tenue", soglia?.fc ? [tr`Soglia usata: `, h("b", tr`${numero(soglia.fc)} bpm`), soglia.origine ? `, ${dentroFrase(soglia.origine)}. ` : ". "] : tr("La tua soglia non è nota. "), perche("soglia")))),
      rimando(tr("Efficienza"), tr("Se a parità di battito vai più veloce di prima"), "#/efficienza")),
  );
  disegna();
  caricaZone();
  return () => gruppo?.togli();
}
const dentroFrase = (t) => { const x = t.replace(/\.$/, ""); return /^[A-ZÈ][a-zà-ù ]/.test(x) ? minuscola(x) : x; };
const giorniTotali = (forma) => Math.max(90, Math.ceil((Date.now() - comeData(forma.giorni[0].data)) / 864e5) + 1);

function andamento(el, forma, periodo) {
  const passati = periodo === "tutto" ? forma.giorni : forma.giorni.slice(-periodo);
  const futuri = (forma.proiezione ?? []).filter((p) => p.data > passati.at(-1).data);
  const date = [...passati, ...futuri].map((g) => g.data), n = passati.length, vuoti = futuri.map(() => null);
  const oggi = n - 1;
  const passata = (campo) => [...passati.map((g) => g[campo]), ...vuoti];
  // La parte tratteggiata riparte dall'ultimo valore vero, così le due linee si toccano.
  const futura = (campo) => [...Array(Math.max(0, n - 1)).fill(null), passati.at(-1)[campo], ...futuri.map((g) => g[campo])];
  const tratteggio = (nome, campo, colore) => ({
    ...linea(nome, futura(campo), colore), lineStyle: { width: 2, color: colore, type: [5, 5], opacity: 0.75 }, proiezione: true,
  });
  const verticaleOggi = futuri.length ? {
    silent: true, symbol: "none", animation: false, label: { show: true, formatter: tr("Oggi"), color: token("testo-2"), position: "end", distance: 4, fontSize: 12 },
    lineStyle: { color: token("testo-3"), type: "solid", width: 1 }, data: [{ xAxis: oggi }],
  } : undefined;
  const base = token("accento"), fatica = token("z5"), neutro = token("testo");
  const tsbTutti = [...passati, ...futuri].map((g) => g.tsb).filter((x) => x != null);
  const basso = Math.floor((Math.min(-32, ...tsbTutti) - 4) / 10) * 10, alto = Math.ceil((Math.max(28, ...tsbTutti) + 4) / 10) * 10;
  const tinte = [["accento", 0.1], ["accento", 0.05], ["testo", 0], ["z4", 0.08], ["z4", 0.2]];

  // A destra c'è posto per i nomi delle fasce solo sugli schermi larghi; altrove li spiega l'elenco sotto.
  const destra = el.clientWidth > 800 ? 128 : 10;
  return cruscotto(el, date, [
    {
      nome: tr("Base e fatica"), destra, altezza: 330, oggi,
      serie: [
        { ...linea(tr("Base"), passata("ctl"), base), areaStyle: { color: base, opacity: 0.1 }, markLine: verticaleOggi },
        tratteggio(tr("Base, se riposi"), "ctl", base),
        linea(tr("Fatica"), passata("atl"), fatica),
        tratteggio(tr("Fatica, se riposi"), "atl", fatica),
      ],
      voci: [[tr("Base"), "ctl", base], [tr("Fatica"), "atl", fatica]], formato: (x) => numero(x, 0),
      nota: futuri.length ? tr`Tratteggio: ${futuri.length} giorni di solo riposo` : null,
    },
    {
      nome: tr("Equilibrio"), destra, altezza: 230, oggi,
      serie: [
        { ...linea(tr("Equilibrio"), passata("tsb"), neutro),
          markLine: { silent: true, symbol: "none", animation: false, label: { show: false }, lineStyle: { color: token("testo-3"), type: "solid", width: 1 }, data: [{ yAxis: 0 }] },
          markArea: { silent: true, animation: false, data: FASCE.map(([da, a, nome], i) => [
            { yAxis: Math.max(basso, i === 4 ? basso : da), itemStyle: { color: token(tinte[i][0]), opacity: tinte[i][1] },
              label: { show: destra > 10, formatter: nome, position: "right", distance: 10, color: token("testo-2"), fontSize: 12, opacity: 1 } },
            { yAxis: i === 0 ? alto : a }]) } },
        tratteggio(tr("Equilibrio, se riposi"), "tsb", neutro),
      ],
      voci: [[tr("Equilibrio"), "tsb", neutro]], formato: (x) => segno(x), y: { min: basso, max: alto, interval: alto - basso > 100 ? 40 : 20 },
    },
    {
      nome: tr("Carico giornaliero"), destra, spiega: "carico", altezza: 150, oggi, asse: true,
      serie: [{ name: tr("Carico"), type: "bar", data: passata("carico"), itemStyle: { color: token("testo-3"), borderRadius: [3, 3, 0, 0] }, emphasis: { itemStyle: { color: token("testo") } }, barMaxWidth: 14 }],
      voci: [[tr("Carico"), "carico", token("testo-3")]], formato: (x) => numero(x, 0),
    },
  ]);
}

// --- Zone ------------------------------------------------------------------

const NOMI_ZONE = [tr("Molto facile"), tr("Facile"), tr("Media"), tr("Dura"), tr("Massima")];

function mostraZone(el, { zone, metodo, settimane, polarizzazione }) {
  const totale = (zone ?? []).reduce((t, z) => t + z.secondi, 0);
  const testa = h("h2", tr("Zone di frequenza cardiaca "), perche("zone"));
  if (!totale) {
    el.replaceChildren(testa, h("p.tenue", tr("In questo periodo nessuna attività ha la frequenza cardiaca secondo per secondo.")));
    return;
  }
  const massimo = Math.max(...zone.map((z) => z.secondi)), tela = h("div.grafico", { role: "img", "aria-label": tr("Ore per settimana in ogni zona") });
  const p = polarizzazione, quote = p && [[tr("Facile"), p.facile, "z2"], [tr("Media"), p.media, "z3"], [tr("Dura"), p.dura, "z5"]];
  el.replaceChildren(
    h("header", testa, metodo && h("p.tenue.piccolo", tr`Limiti: ${dentroFrase(metodo)}`)),
    quote && h("div.polare",
      h("p.lettura-polare", tr`${percento(p.facile)} del tempo è facile`, perche("polarizzazione")),
      h("div.barra-tre", { role: "img", "aria-label": quote.map(([n, q]) => `${n} ${percento(q)}`).join(", ") },
        quote.filter(([, q]) => q > 0).map(([, q, c]) => h("i", { style: { flexGrow: String(q), background: `var(--${c})` } }))),
      h("ul.nomi-tre", quote.map(([n, q, c]) => h("li", h("i", { style: { background: `var(--${c})` } }), n, " ", h("b", percento(q)))))),
    h("div.zone-coppia",
      h("table.zone-tabella", h("tbody", [...zone].reverse().map((z) => h("tr",
        h("th", { scope: "row" }, `Z${z.zona} `, h("span.tenue", NOMI_ZONE[z.zona - 1])),
        h("td.limiti", z.da != null ? (z.a != null ? `${numero(z.da)}–${numero(z.a)}` : tr`da ${numero(z.da)}`) : "", h("span.tenue", tr(" bpm"))),
        h("td.lunga", h("i", { style: { width: `${(100 * z.secondi) / massimo}%`, background: `var(--z${z.zona})` } })),
        h("td.quanto", durata(z.secondi)))))),
      settimane?.length > 1 && h("div.per-settimana", h("h3", tr("Ore per settimana")), tela)),
  );
  if (!(settimane?.length > 1)) return;
  const b = baseGrafico();
  grafico(tela, {
    ...b, grid: { ...b.grid, top: 12 },
    tooltip: { ...b.tooltip, renderMode: "html", axisPointer: { type: "shadow", shadowStyle: { color: token("testo"), opacity: 0.05 } },
      formatter: (righe) => fumetto(tr`Settimana del ${data(settimane[righe[0].dataIndex].inizio, { day: "numeric", month: "short" })}`,
        [...righe].reverse().map((r) => [tr`Zona ${r.seriesIndex + 1}`, durata(settimane[r.dataIndex].secondi[r.seriesIndex]), r.color])) },
    xAxis: asseX({ type: "category", data: settimane.map((s) => data(s.inizio, { day: "numeric", month: "short" })) }),
    yAxis: asseY({ type: "value", axisLabel: { color: token("testo-2"), formatter: (x) => `${numero(x, x % 1 ? 1 : 0)} h` } }),
    series: [1, 2, 3, 4, 5].map((z, i) => ({
      name: tr`Zona ${z}`, type: "bar", stack: "zone", barMaxWidth: 24, data: settimane.map((s) => (s.secondi[i] ? s.secondi[i] / 3600 : null)),
      itemStyle: { color: token(`z${z}`), borderColor: token("fondo"), borderWidth: settimane.length > 60 ? 0 : 1, borderRadius: 3 },
    })),
  });
}
const percento = (q) => `${numero(q * 100)}%`;

// --- Grafici allineati con cursore comune (usati anche da Recupero) ---------

export const linea = (name, dati, colore, altro = {}) => ({
  name, type: "line", data: dati, showSymbol: false, symbol: "circle", symbolSize: 9, connectNulls: false,
  color: colore, lineStyle: { width: 2, color: colore, cap: "round", join: "round" },
  itemStyle: { color: colore, borderColor: token("fondo"), borderWidth: 2 }, emphasis: { disabled: false, lineStyle: { width: 2 } }, ...altro,
});

/** Giorni con misura ma senza vicini: una linea non li mostrerebbe. */
export const isolati = (dati, colore) => ({
  name: "isolati", type: "scatter", symbolSize: 6, itemStyle: { color: colore }, nascosta: true,
  data: dati.map((v, i) => (v != null && dati[i - 1] == null && dati[i + 1] == null ? v : null)),
});

/** Dopo un grande scaricamento l'API risponde con ciò che è pronto: alla fine dei calcoli si riapre la pagina. */
export function attendiCalcoli(segnale, ...risposte) {
  const mancano = Math.max(0, ...risposte.map((r) => r?.in_calcolo ?? 0));
  if (!mancano) return;
  const nota = h("p", { role: "status", style: { position: "fixed", left: "18px", bottom: "18px", zIndex: "20", background: "var(--piano-2)", padding: "9px 14px", borderRadius: "10px", fontSize: "13px" } });
  const scrivi = (n) => { nota.textContent = n === 1 ? tr("Sto analizzando l'ultima traccia…") : tr`Sto analizzando ancora ${numero(n)} tracce…`; };
  scrivi(mancano);
  document.body.append(nota);
  segnale.addEventListener("abort", () => nota.remove(), { once: true });
  const controlla = async () => {
    if (segnale.aborted) return;
    try {
      const { in_calcolo: n } = await api("forma", { segnale });
      if (!n) return void window.dispatchEvent(new HashChangeEvent("hashchange"));
      scrivi(n);
      setTimeout(controlla, 2000);
    } catch { nota.remove(); }
  };
  setTimeout(controlla, 1500);
}

export function fumetto(testata, righe) {
  return h("div", { style: { display: "grid", gap: "5px", minWidth: "150px" } },
    h("div", { style: { color: "var(--testo-2)" } }, testata),
    righe.map(([nome, valore, colore]) => h("div", { style: { display: "flex", alignItems: "center", gap: "8px" } },
      colore && h("i", { style: { width: "12px", height: "3px", borderRadius: "2px", background: colore, flex: "none" } }),
      h("b", { style: { fontWeight: "650" } }, valore), h("span", { style: { color: "var(--testo-2)" } }, nome))));
}

const etichettaGiorno = (iso, lungo) => data(iso, lungo ? { month: "short", year: "2-digit" } : { day: "numeric", month: "short" });

/** Pannelli uno sotto l'altro sullo stesso asse di date. Restituisce {togli}. */
export function cruscotto(el, date, pannelli) {
  const id = `g${Math.random().toString(36).slice(2)}`, lungo = date.length > 120, grafici = [], letture = [];
  el.replaceChildren();
  for (const p of pannelli) {
    const letto = h("span.letto"), tela = h("div.tela", { style: { height: `${p.altezza}px` }, role: "img", "aria-label": p.descrizione ?? p.nome });
    const leggi = (i) => {
      const fuori = i == null, j = fuori ? p.oggi ?? date.length - 1 : i;
      letto.replaceChildren(p.conData ? h("span.tenue", data(date[j], { day: "numeric", month: "short" })) : "", ...p.voci.map(([nome, , colore], k) => {
        const serie = p.serie.filter((s) => !s.nascosta && !s.proiezione)[k], futura = p.serie.filter((s) => s.proiezione)[k];
        const v = serie?.data[j] ?? futura?.data[j];
        return h("span.voce", p.voci.length > 1 && [h("i", { style: { background: colore } }), h("span.tenue", nome)], h("b", v == null ? ASSENTE : p.formato(v?.value ?? v, nome, j)));
      }));
    };
    leggi();
    letture.push(leggi);
    el.append(p.riga ? p.riga(tela, letto) : h("section.pannello",
      h("header", h("h2", p.nome, p.spiega && [" ", perche(p.spiega)]), letto, p.nota && h("span.tenue.piccolo.nota", p.nota)), tela));
    const b = baseGrafico();
    const g = grafico(tela, {
      ...b, animationDuration: 500,
      grid: { left: 40, right: p.destra ?? 10, top: p.sopra ?? 20, bottom: p.asse ? 26 : 8, outerBoundsMode: "none" },
      tooltip: {
        ...b.tooltip, renderMode: "html", showContent: false,
        formatter: (righe) => {
          const visti = new Set();
          return fumetto(data(date[righe[0].dataIndex], { weekday: "short", day: "numeric", month: "long", year: "numeric" }),
            righe.map((r) => {
              const s = p.serie[r.seriesIndex], v = r.value?.value ?? r.value, breve = r.seriesName.split(",")[0];
              // Nel punto di oggi la linea vera e quella tratteggiata coincidono: una sola riga.
              if (s.nascosta || v == null || visti.has(breve)) return null;
              visti.add(breve);
              return [r.seriesName, p.formato(v, r.seriesName, r.dataIndex), r.color];
            }).filter(Boolean).concat(p.altre?.(righe[0].dataIndex) ?? []));
        },
      },
      xAxis: asseX({
        type: "category", data: date, boundaryGap: true,
        axisLabel: { show: !!p.asse, color: token("testo-2"), hideOverlap: true, formatter: (x) => etichettaGiorno(x, lungo),
          interval: (_, x) => (lungo ? x.endsWith("-01") : date.length > 45 ? /-(01|15)$/.test(x) : comeData(x).getDay() === 1) },
      }),
      yAxis: asseY({ type: "value", splitNumber: p.altezza < 170 ? 2 : 4, axisLabel: { color: token("testo-2"), formatter: p.etichettaY ?? ((v) => v.toLocaleString(LOCALE).replace("-", "−")) }, ...p.y }),
      series: p.serie.map(({ nascosta, proiezione, ...s }) => ({ ...s, silent: nascosta || undefined })),
    });
    g.group = id;
    g.on("updateAxisPointer", (e) => { const i = e.axesInfo?.[0]?.value; if (i != null) leggi(i); });
    // Il cursore corre su tutti i pannelli, il fumetto solo su quello toccato.
    tela.addEventListener("pointerenter", () => { for (const altro of grafici) altro.setOption({ tooltip: { showContent: altro === g } }); });
    // Da tastiera: le frecce spostano il cursore di un giorno, con Maiusc di sette.
    let fermo = p.oggi ?? date.length - 1;
    tela.tabIndex = 0;
    tela.addEventListener("keydown", (e) => {
      const verso = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
      if (!verso) return;
      e.preventDefault();
      fermo = Math.min(date.length - 1, Math.max(0, fermo + verso * (e.shiftKey ? 7 : 1)));
      for (const altro of grafici) altro.setOption({ tooltip: { showContent: altro === g } });
      g.dispatchAction({ type: "showTip", x: g.convertToPixel({ xAxisIndex: 0 }, fermo), y: p.altezza / 2 });
      letture.forEach((f) => f(fermo));
    });
    tela.addEventListener("blur", () => { g.dispatchAction({ type: "hideTip" }); letture.forEach((f) => f()); });
    g.getZr().on("globalout", () => letture.forEach((f) => f()));
    grafici.push(g);
  }
  echarts.connect(id);
  return { togli() { echarts.disconnect(id); for (const g of grafici) if (!g.isDisposed()) g.dispose(); } };
}
