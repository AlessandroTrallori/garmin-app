import { tr } from "../lingua.js";
import {
  api, approfondisci, asseX, asseY, ASSENTE, baseGrafico, coloreSport, comeData, data, durata, etichettaSport, grafico, h, isoGiorno, km,
  miniatura, numero, perche, rimando, ritmoTesto, SPORT, tempo, token, vuoto,
} from "../comune.js";

export const titolo = tr("Record");

const SVG = "http://www.w3.org/2000/svg";
const GIORNO = 864e5;
const giorni = (iso) => Math.round((comeData(isoGiorno(new Date())) - comeData(iso.slice(0, 10))) / GIORNO);
function fa(iso) {
  const g = giorni(iso);
  if (g <= 0) return tr("oggi");
  if (g === 1) return tr("ieri");
  if (g < 14) return tr`${g} giorni fa`;
  if (g < 60) return tr`${Math.round(g / 7)} settimane fa`;
  if (g < 730) return tr`${Math.round(g / 30.4)} mesi fa`;
  return tr`${Math.floor(g / 365)} anni fa`;
}
const secondi = (s) => (s < 60 ? `${numero(s)} ${Math.round(s) === 1 ? tr("secondo") : tr("secondi")}` : tempo(s));
const elenco = (voci) => (voci.length < 2 ? voci.join("") : tr`${voci.slice(0, -1).join(", ")} e ${voci.at(-1)}`);

export async function monta(el, contesto) {
  let attesa;
  async function carica() {
    const nuovo = h("div.fogli"), inCalcolo = await disegna(nuovo, contesto);
    if (contesto.segnale.aborted) return;
    el.replaceChildren(nuovo);
    // I record crescono mentre le tracce vengono lette: si riprova finché non ha finito.
    if (inCalcolo) attesa = setTimeout(() => carica().catch(() => {}), 5000);
  }
  await carica();
  return () => clearTimeout(attesa);
}

async function disegna(el, { segnale }) {
  const [dati, { attivita }, previste] = await Promise.all([
    api("record", { segnale }), api("attivita", { segnale }),
    api("previsioni", { segnale }).catch(() => ({ distanze: [] })), // senza previsioni la pagina resta utile
  ]);
  const per = new Map(attivita.map((a) => [a.id, a]));
  const { con_traccia: conTraccia, totali } = dati.copertura;
  const tutti = [...dati.corsa.map((r) => ({ ...r, sport: "corsa" })), ...dati.bici.map((r) => ({ ...r, sport: "bici" }))];
  const curve = Object.entries(dati.curva_potenza).filter(([, c]) => c?.length);

  if (!tutti.length && !dati.primati.length) {
    el.append(h("h1", tr("Record")), totali
      ? vuoto(tr("I record arrivano con le tracce"), tr("Si cercano dentro ogni uscita, metro per metro. Appena le tracce sono scaricate compaiono qui."))
      : vuoto(tr("Il primo record è il più facile"), tr("Premi «Aggiorna» in alto: i tuoi tempi migliori si trovano da soli, dentro ogni uscita.")));
    return dati.in_calcolo;
  }

  const copertura = h("p.tenue.copertura", conTraccia >= totali
    ? tr`Record cercati in tutte le ${numero(totali)} uscite di corsa e bici.`
    : tr`I tempi sono cercati in ${numero(conTraccia)} uscite di corsa e bici su ${numero(totali)}: le altre non hanno una traccia o sono ancora da scaricare.`);

  if (tutti.length) el.append(ultimo(tutti, per));
  else el.append(h("h1", tr("Record")));
  if (dati.in_calcolo) copertura.append(tr` Sto ancora leggendo ${numero(dati.in_calcolo)} tracce: i record si aggiornano da soli.`);
  el.append(copertura);
  const inizio = attivita.length ? attivita.at(-1).inizio : tutti[0]?.data;
  for (const [sport, nome] of [["corsa", tr("Corsa")], ["bici", tr("Bici")]]) {
    if (dati[sport].length) el.append(distanze(sport, nome, dati[sport], inizio, per, sport === "corsa" && inGara(previste.distanze)));
  }
  if (dati.primati.length) el.append(primati(dati.primati, per));
  el.append(h("div.altro", curve.length > 0 && potenza(curve, per), rimando(tr("Previsioni di gara"), tr("Che tempo faresti oggi, i passaggi al chilometro e le tue gare"), "#/previsioni")));
  return dati.in_calcolo;
}

// --- Il più recente ---------------------------------------------------------------

function ultimo(tutti, per) {
  const giorno = tutti.map((r) => r.data).sort().at(-1);
  const freschi = tutti.filter((r) => r.data === giorno).sort((a, b) => b.distanza_m - a.distanza_m);
  const r = freschi[0], a = per.get(r.attivita_id), prima = r.storia.at(-2);
  const altri = freschi.slice(1).filter((x) => x.attivita_id === r.attivita_id).map((x) => x.etichetta);
  return h("section.ultimo", { style: { "--colore": coloreSport(r.sport) } },
    h("div.racconto",
      h("h1", h("span.quale", `${r.etichetta} ${r.sport === "bici" ? tr("in bici") : tr("di corsa")}`), h("span.numerone", tempo(r.tempo_s))),
      h("p.grande", prima
        ? [h("strong", tr`${secondi(prima.tempo_s - r.tempo_s)} in meno`), tr` del record precedente, ${data(prima.data, { day: "numeric", month: "long", year: "numeric" })}.`]
        : tr("Il primo tempo su questa distanza: da qui si può solo scendere.")),
      h("p.tenue", tr`Il tuo record più recente, ${fa(r.data)}, a ${ritmoTesto(r.distanza_m / r.tempo_s, r.sport)}.`,
        altri.length > 0 && tr` Nella stessa uscita anche ${elenco(altri)}.`),
      h("a.bottone", { href: `#/attivita/${r.attivita_id}` }, tr`Apri «${a?.nome ?? tr("l'uscita")}»`)),
    a?.miniatura && h("a.sagoma", { href: `#/attivita/${r.attivita_id}`, tabindex: "-1", "aria-hidden": "true" }, sagoma(a.miniatura, coloreSport(r.sport))));
}

/** La miniatura in grande, con una linea che si può disegnare in animazione. */
function sagoma(punti, colore) {
  const svg = miniatura(punti, colore, 340), linea = svg.firstElementChild;
  linea?.removeAttribute("vector-effect");
  linea?.setAttribute("pathLength", "1");
  return svg;
}

// --- Distanze ------------------------------------------------------------------------

function distanze(sport, nome, righe, inizio, per, coda) {
  const da = comeData(inizio.slice(0, 10)).getTime(), a = Math.max(comeData(isoGiorno(new Date())).getTime(), da + GIORNO);
  const x = (iso) => (100 * (comeData(iso.slice(0, 10)).getTime() - da)) / (a - da);
  const recente = [...righe].sort((p, q) => q.data.localeCompare(p.data))[0].data;
  return h("section.distanze", { style: { "--colore": coloreSport(sport) } },
    h("header", h("h2", nome), perche("record")),
    h("div.testata-righe", { "aria-hidden": "true" }, h("span", tr("Distanza")), h("span", tr("Tempo")), h("span", sport === "bici" ? tr("Velocità") : tr("Passo")),
      h("span.assi", h("span", data(inizio, { month: "short", year: "numeric" })), h("span", tr("Come è sceso il tempo")), h("span", tr("oggi"))), h("span", tr("Data"))),
    h("ol", righe.map((r) => h("li", { class: r.data === recente && giorni(r.data) < 60 ? "fresco" : null },
      h("a.riga", { href: `#/attivita/${r.attivita_id}`, "aria-label": tr`${r.etichetta}: ${tempo(r.tempo_s)}, ${ritmoTesto(r.distanza_m / r.tempo_s, sport)}, ${data(r.data)}. Apri l'attività.` },
        h("span.distanza", r.etichetta), h("span.numero", tempo(r.tempo_s)), h("span.ritmo", ritmoTesto(r.distanza_m / r.tempo_s, sport)),
        h("span.quando", data(r.data), h("small", r.storia.length > 1 ? tr`−${tempo(r.storia[0].tempo_s - r.tempo_s)} dal primo` : tr("mai migliorato")))),
      gradini(r, sport, x, per)))), coda);
}

/** Dai record agli arrivi di gara: gli stessi traguardi, con il tempo previsto oggi. */
function inGara(previste) {
  if (!previste.length) return null;
  return h("div.in-gara", h("p", h("strong", tr("E in gara, oggi?")), h("span.tenue", tr(" Molti di questi tempi vengono da allenamenti."))),
    h("ul", previste.map((d) => h("li", h("a", { href: `#/previsioni/${Math.round(d.distanza_m)}`, "aria-label": tr`${d.etichetta}: previsti ${tempo(d.tempo_s)}, tra ${tempo(d.min_s)} e ${tempo(d.max_s)}` },
      h("span.tenue", d.etichetta), h("b", tempo(d.tempo_s)), h("small", `${tempo(d.min_s)} – ${tempo(d.max_s)}`))))));
}

function gradini(r, sport, x, per) {
  const s = r.storia, tempi = s.map((p) => p.tempo_s), min = Math.min(...tempi), max = Math.max(...tempi);
  const y = (t) => (max === min ? 50 : 14 + (72 * (max - t)) / (max - min));
  let d = `M${x(s[0].data)},${y(s[0].tempo_s)}`;
  for (const p of s.slice(1)) d += `H${x(p.data)}V${y(p.tempo_s)}`;
  d += "H100";
  const svg = document.createElementNS(SVG, "svg");
  svg.setAttribute("viewBox", "0 0 100 100"); svg.setAttribute("preserveAspectRatio", "none"); svg.setAttribute("aria-hidden", "true");
  const linea = document.createElementNS(SVG, "path");
  linea.setAttribute("d", d); linea.setAttribute("vector-effect", "non-scaling-stroke");
  svg.append(linea);
  return h("div.gradini", svg, s.map((p, i) => {
    const px = x(p.data);
    return h("a.punto", {
      href: `#/attivita/${p.attivita_id}`, tabindex: i === s.length - 1 ? "-1" : null,
      class: `${i === s.length - 1 ? "attuale" : ""} ${px > 75 ? "a-destra" : px < 25 ? "a-sinistra" : ""}`,
      style: { left: `${px}%`, top: `${y(p.tempo_s)}%` },
      "aria-label": `${tempo(p.tempo_s)}, ${data(p.data)}`,
    }, h("span.nota", h("strong", tempo(p.tempo_s)), h("span", `${data(p.data)}${per.get(p.attivita_id) ? `, ${per.get(p.attivita_id).nome}` : ""}`),
      i > 0 && h("span", tr`${secondi(s[i - 1].tempo_s - p.tempo_s)} in meno`)));
  }));
}

// --- Potenza ---------------------------------------------------------------------------

const TACCHE = [5, 15, 60, 300, 1200, 3600, 14400];
const nomeDurata = (s) => (s < 60 ? `${s} s` : s < 3600 ? `${numero(s / 60, s % 60 ? 1 : 0)} min` : `${numero(s / 3600, s % 3600 ? 1 : 0)} h`);

function potenza(curve, per) {
  const chiavi = [60, 300, 1200, 3600];
  const riquadri = curve.map(([sport, punti]) => {
    const area = h("div.grafico", { role: "img", "aria-label": tr`Curva di potenza, ${SPORT[sport].toLowerCase()}: ${punti.map((p) => `${nomeDurata(p.durata_s)} ${numero(p.potenza_w)} watt`).join(", ")}` });
    const colore = coloreSport(sport);
    queueMicrotask(() => {
      const base = baseGrafico(), min = Math.log10(punti[0].durata_s), max = Math.log10(punti.at(-1).durata_s);
      const g = grafico(area, {
        ...base,
        tooltip: { ...base.tooltip, renderMode: "html", formatter: ([p]) => {
          const q = punti[p.dataIndex], a = per.get(q.attivita_id);
          return h("div.fumetto-r", h("strong", `${numero(q.potenza_w)} W`), h("span", tr`per ${nomeDurata(q.durata_s)}`), h("span", `${data(q.data)}${a ? `, ${a.nome}` : ""}`));
        } },
        xAxis: asseX({ type: "value", min, max, axisLabel: { color: token("testo-2"), customValues: TACCHE.filter((t) => t >= punti[0].durata_s && t <= punti.at(-1).durata_s).map(Math.log10), formatter: (v) => nomeDurata(Math.round(10 ** v)) } }),
        yAxis: asseY({ type: "value", scale: true, axisLabel: { color: token("testo-2"), formatter: (v) => `${numero(v)} W` } }),
        series: [{ type: "line", smooth: 0.25, smoothMonotone: "x", symbol: "circle", symbolSize: 8, cursor: "pointer", triggerLineEvent: false,
          lineStyle: { width: 2.5, color: colore }, itemStyle: { color: colore, borderColor: token("fondo"), borderWidth: 2 },
          data: punti.map((p) => [Math.log10(p.durata_s), p.potenza_w]) }],
      });
      g.on("click", (e) => { if (e.dataIndex != null) location.hash = `#/attivita/${punti[e.dataIndex].attivita_id}`; });
    });
    return h("div.curva", h("h3", etichettaSport(sport)), area,
      h("dl.watt", chiavi.map((k) => punti.find((p) => p.durata_s === k)).filter(Boolean).map((p) => h("div",
        h("dt", nomeDurata(p.durata_s)), h("dd", h("a", { href: `#/attivita/${p.attivita_id}` }, `${numero(p.potenza_w)} W`))))));
  });
  return approfondisci(tr("La potenza che sai tenere"), tr("I watt più alti, da cinque secondi in su"), h("section",
    h("p.tenue.spiega", curve.length > 1
      ? tr("La media più alta mai tenuta per ogni durata. I watt della corsa e della bici si misurano in modo diverso: non confrontarli fra loro.")
      : tr`La media più alta mai tenuta per ogni durata, solo ${curve[0][0] === "bici" ? tr("in bici") : tr("di corsa")}. I watt della corsa e della bici si misurano in modo diverso e non sono confrontabili.`, " ", perche("curva_potenza")),
    h("div.curve", riquadri)));
}

// --- Primati -------------------------------------------------------------------------------

function misuraPrimato(p) {
  if (p.valore == null) return [ASSENTE, ""];
  if (p.unita === "s") return [durata(p.valore), ""];
  if (p.unita === "m" && !/disliv|salita|quota|climb|elevation/i.test(p.etichetta)) return [km(p.valore, p.valore < 1e5 ? 1 : 0).replace(" km", ""), "km"];
  return [numero(p.valore, Number.isInteger(p.valore) || p.valore >= 100 ? 0 : 1), p.unita];
}
function primati(voci, per) {
  return h("section", h("header", h("h2", tr("Le uscite da ricordare"))),
    h("ul.primati", voci.map((p) => {
      const [v, unita] = misuraPrimato(p), a = per.get(p.attivita_id);
      const dentro = [h("span.titolo-primato", h("span.sport", { style: { "--colore": coloreSport(p.sport) } }, p.etichetta)),
        h("span.numero", v, unita && h("small", unita)), h("span.tenue", [a?.nome, p.data && data(p.data)].filter(Boolean).join(", "))];
      return h("li", p.attivita_id ? h("a", { href: `#/attivita/${p.attivita_id}` }, dentro) : h("div", dentro));
    })));
}
