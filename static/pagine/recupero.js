// Recupero: sonno, variabilità, battito a riposo e le altre misure, allineate al carico.
import { api, data, durata, h, numero, perche, scelte, token, vuoto } from "../comune.js";
import { attendiCalcoli, cruscotto, isolati, linea } from "./forma.js";

export const titolo = "Sonno e recupero";

const PERIODI = [["30", "30 giorni"], ["90", "90 giorni"], ["182", "6 mesi"], ["365", "1 anno"]];

export async function monta(el, { segnale }) {
  let periodo = "90", gruppo;
  const cima = h("section.cima"), righe = h("section.righe"), mancanti = h("p.tenue.mancanti");
  const comandi = h("div.comandi", scelte(PERIODI, periodo, (p) => { periodo = p; carica(); }, "Periodo"));

  const carica = async () => {
    const mio = periodo;
    el.classList.add("attesa");
    try {
      const dati = await api(`recupero?giorni=${mio}`, { segnale });
      if (mio !== periodo || segnale.aborted) return;
      attendiCalcoli(segnale, dati);
      gruppo?.togli();
      gruppo = mostra(dati);
    } catch (errore) {
      if (errore.name === "AbortError") return;
      if (!gruppo) throw errore;
      mancanti.textContent = errore.message;
    } finally { if (mio === periodo) el.classList.remove("attesa"); }
  };

  const mostra = ({ giorni, medie }) => {
    const pannelli = prepara(giorni, medie ?? {});
    const assenti = pannelli.filter((p) => p.campo !== "carico" && !p.presente), presenti = pannelli.filter((p) => p.presente);
    if (assenti.length === pannelli.length - 1) {
      cima.replaceChildren(h("h1", "Recupero"));
      mancanti.textContent = "";
      righe.replaceChildren(vuoto("Garmin non ha fornito dati su sonno e recupero",
        periodo === "365" ? "Servono un orologio indossato anche di notte e la sincronizzazione con Garmin Connect. Quando i dati ci sono, premi «Aggiorna»."
          : "In questo periodo non c'è nulla: prova con un periodo più lungo, oppure premi «Aggiorna»."));
      return null;
    }
    const letture = leggi(medie ?? {});
    cima.replaceChildren(h("h1", letture.titolo), h("p.tenue.frase", letture.testo, " ", perche("recupero")));
    mancanti.textContent = assenti.length ? `Garmin non ha fornito ${elenco(assenti.map((p) => p.cosa))} in questo periodo.` : "";
    // Le date tornano ogni due pannelli, per non perderle scorrendo.
    presenti.forEach((p, i) => { p.asse = i === presenti.length - 1 || i % 2 === 1; p.altezza += p.asse ? 18 : 0; });
    return cruscotto(righe, giorni.map((g) => g.data), presenti);
  };

  el.append(cima, comandi, righe, mancanti,
    h("p.tenue.piccolo.avvertenza", "Sono confronti con le tue abitudini, non indicazioni mediche. ", h("a", { href: "#/salute/abitudini" }, "Orari del sonno, passi e minuti attivi")));
  await carica();
  return () => gruppo?.togli();
}

const elenco = (voci) => (voci.length < 2 ? voci.join("") : `${voci.slice(0, -1).join(", ")} e ${voci.at(-1)}`);

/** Differenza fra ultimi 7 giorni e 28 precedenti; entro la tolleranza vale "come al solito". */
function scarto(medie, campo, tolleranza) {
  const { ultimi7: a, precedenti28: b } = medie[campo] ?? {};
  if (a == null || b == null) return null;
  return { a, b, d: a - b, verso: Math.abs(a - b) < tolleranza ? 0 : Math.sign(a - b) };
}

function leggi(medie) {
  const sonno = scarto(medie, "sonno_s", 900), hrv = scarto(medie, "hrv_ms", 3), fc = scarto(medie, "fc_riposo", 1.5), carico = scarto(medie, "carico", 5);
  const buoni = (hrv?.verso > 0) + (fc?.verso < 0) + (sonno?.verso > 0), cattivi = (hrv?.verso < 0) + (fc?.verso > 0) + (sonno?.verso < 0);
  if (![sonno, hrv, fc].some(Boolean)) return { titolo: "Recupero", testo: "Servono almeno un paio di settimane di misure per confrontarti con le tue abitudini." };
  const testa = cattivi && !buoni ? "In questi 7 giorni recuperi meno del solito" : buoni && !cattivi ? "In questi 7 giorni recuperi bene" : buoni ? "Segnali misti" : "Tutto come al solito";
  const frasi = [];
  if (sonno) frasi.push(sonno.verso ? `dormi ${durata(Math.abs(sonno.d))} ${sonno.verso > 0 ? "in più" : "in meno"} a notte` : "dormi quanto al solito");
  if (hrv) frasi.push(hrv.verso ? `la variabilità del battito è ${hrv.verso > 0 ? "più alta" : "più bassa"} di ${numero(Math.abs(hrv.d))} ms` : "la variabilità del battito è stabile");
  if (fc) frasi.push(fc.verso ? `il battito a riposo è ${fc.verso > 0 ? "salito" : "sceso"} di ${numero(Math.abs(fc.d), 1)}` : "il battito a riposo è stabile");
  let testo = `Negli ultimi 7 giorni, rispetto alle 4 settimane prima, ${elenco(frasi)}.`;
  if (carico?.verso) testo += ` Intanto il carico di allenamento è ${carico.verso > 0 ? "aumentato" : "diminuito"}.`;
  return { titolo: testa, testo };
}

function prepara(giorni, medie) {
  const col = (campo, f = (v) => v) => giorni.map((g) => (g[campo] == null ? null : f(g[campo], g)));
  const c = (campo) => giorni.some((g) => g[campo] != null);
  const verde = token("nuoto"), azzurro = token("bici"), testo = token("testo"), tenue = token("testo-3");
  const tinta = (colore, quota) => mescola(colore, token("fondo"), quota);
  const barra = (name, dati, colore, altro = {}) => ({ name, type: "bar", data: dati, barMaxWidth: 16, itemStyle: { color: colore, borderRadius: [3, 3, 0, 0] }, ...altro });
  const stretto = innerWidth / giorni.length < 9; // barre troppo sottili per lo stacco fra le fasi
  const pila = (name, campo, colore) => barra(name, col(campo, (s) => s / 3600), colore, { stack: "sonno", itemStyle: { color: colore, borderColor: token("fondo"), borderWidth: stretto ? 0 : 1, borderRadius: 2 } });
  const ore = (v) => durata(v * 3600);
  const haFasi = c("profondo_s") || c("leggero_s") || c("rem_s");
  // Le misure rare (peso, VO2max) sono punti uniti da una linea: gli intervalli non sono misure.
  const rada = (name, campo, colore) => linea(name, col(campo), colore, { showSymbol: true, showAllSymbol: true, connectNulls: true, symbolSize: giorni.length > 200 ? 6 : 8, lineStyle: { width: 1.5, color: colore, opacity: 0.6 } });
  const intorno = { scale: true };

  const elenchi = [
    { campo: "carico", nome: "Carico di allenamento", spiega: "carico", cosa: "il carico", altezza: 96, unita: "al giorno", media: (v) => numero(v), tolleranza: 5,
      serie: [barra("Carico", col("carico"), tenue)], formato: (v) => numero(v), presente: true },
    { campo: "sonno_s", nome: "Sonno", cosa: "il sonno", altezza: 190, media: durata, tolleranza: 900,
      serie: haFasi ? [pila("Profondo", "profondo_s", verde), pila("Leggero", "leggero_s", tinta(verde, 0.45)), pila("REM", "rem_s", azzurro), pila("Sveglio", "sveglio_s", tenue)]
        : [barra("Sonno", col("sonno_s", (s) => s / 3600), verde)],
      voci: haFasi ? [["Profondo", "", verde], ["Leggero", "", tinta(verde, 0.45)], ["REM", "", azzurro], ["Sveglio", "", tenue]] : null,
      formato: ore, etichettaY: (v) => `${numero(v)} h`, y: { interval: 4 },
      altre: (i) => [["Totale dormito", durata(giorni[i].sonno_s)], ["Punteggio", numero(giorni[i].punteggio_sonno)]].filter(([, v]) => v !== "—") },
    { campo: "hrv_ms", nome: "Variabilità (HRV)", spiega: "recupero", cosa: "la variabilità del battito", altezza: 170, unita: "ms", media: (v) => numero(v), tolleranza: 3,
      serie: [
        { name: "min", type: "line", stack: "banda", data: col("hrv_base_min"), showSymbol: false, lineStyle: { opacity: 0 }, nascosta: true },
        { name: "banda", type: "line", stack: "banda", data: col("hrv_base_max", (v, g) => (g.hrv_base_min == null ? null : v - g.hrv_base_min)), showSymbol: false, lineStyle: { opacity: 0 }, areaStyle: { color: verde, opacity: 0.16 }, nascosta: true },
        linea("HRV", col("hrv_ms"), verde), isolati(col("hrv_ms"), verde)],
      formato: (v) => `${numero(v)} ms`, y: intorno, didascalia: c("hrv_base_min") ? "Fascia: il tuo intervallo abituale secondo Garmin" : null,
      altre: (i) => (giorni[i].hrv_base_min != null ? [["Intervallo abituale", `${numero(giorni[i].hrv_base_min)}–${numero(giorni[i].hrv_base_max)} ms`]] : []) },
    { campo: "fc_riposo", nome: "Battito a riposo", cosa: "il battito a riposo", altezza: 130, unita: "bpm", media: (v) => numero(v, 1), tolleranza: 1.5,
      serie: [linea("Battito a riposo", col("fc_riposo"), token("z5")), isolati(col("fc_riposo"), token("z5"))], formato: (v) => `${numero(v)} bpm`, y: { ...intorno, minInterval: 1 } },
    { campo: "bb_max", nome: "Body Battery", cosa: "la Body Battery", altezza: 130, media: (v) => numero(v), tolleranza: 5, mediaNome: "massimo del giorno",
      serie: [barra("min", col("bb_min"), "transparent", { stack: "bb", nascosta: true }),
        barra("Minimo e massimo", col("bb_max", (v, g) => (g.bb_min == null ? v : { value: v - g.bb_min, max: v })), azzurro, { stack: "bb", barMaxWidth: 6, itemStyle: { color: azzurro, borderRadius: 3 } })],
      formato: (_, __, i) => `${numero(giorni[i].bb_min)}–${numero(giorni[i].bb_max)}`, y: { min: 0, max: 100, interval: 50 } },
    { campo: "stress", nome: "Stress medio", cosa: "lo stress", altezza: 120, media: (v) => numero(v), tolleranza: 3, unita: "su 100",
      serie: [linea("Stress", col("stress"), testo), isolati(col("stress"), testo)], formato: (v) => numero(v), y: intorno },
    { campo: "vo2max", nome: "VO₂max stimato", cosa: "il VO₂max", altezza: 120, media: (v) => numero(v, 1), tolleranza: 0.5,
      serie: [rada("VO₂max", "vo2max", azzurro)], formato: (v) => numero(v, 1), y: intorno },
    { campo: "peso_kg", nome: "Peso", cosa: "il peso", altezza: 120, unita: "kg", media: (v) => numero(v, 1), tolleranza: 0.4,
      serie: [rada("Peso", "peso_kg", testo)], formato: (v) => `${numero(v, 1)} kg`, y: intorno },
  ];
  return elenchi.map((p) => ({
    presente: c(p.campo), sopra: 12, ...p,
    conData: true,
    voci: p.voci ?? [[p.nome, "", ""]],
    riga: (tela, letto) => riga(p, tela, letto, medie, giorni),
  }));
}

function riga(p, tela, letto, medie, giorni) {
  const s = scarto(medie, p.campo, p.tolleranza), ultimo = giorni.findLast((g) => g[p.campo] != null), rara = p.campo === "vo2max" || p.campo === "peso_kg";
  const cifra = rara && ultimo ? ultimo[p.campo] : medie[p.campo]?.ultimi7;
  const quando = rara && ultimo ? `misurato il ${data(ultimo.data, { day: "numeric", month: "long" })}` : `${p.mediaNome ? `${p.mediaNome}, ` : ""}media di 7 giorni`;
  return h("div.riga",
    h("div.fianco", h("h2", p.nome, p.spiega && [" ", perche(p.spiega)]),
      h("p.valore", h("span.numero", cifra == null ? "—" : p.media(cifra), p.unita && cifra != null && h("small", p.unita)), h("span.tenue.piccolo", quando)),
      h("p.tenue.piccolo", !s ? "Servono più giorni per un confronto." : s.verso === 0 ? `In linea con le 4 settimane prima (${p.media(s.b)}).`
        : `${p.media(Math.abs(s.d))}${["ms", "bpm", "kg"].includes(p.unita) ? ` ${p.unita}` : ""} in ${s.verso > 0 ? "più" : "meno"} delle 4 settimane prima.`)),
    h("div.grafo", p.voci && h("div.sopra", letto), tela, p.didascalia && h("p.tenue.piccolo", p.didascalia)));
}

/** Miscela due colori esadecimali del tema (il canvas non legge color-mix). */
function mescola(a, b, quota) {
  const n = (x) => [1, 3, 5].map((i) => parseInt(x.slice(i, i + 2), 16)), [A, B] = [n(a), n(b)];
  return `rgb(${A.map((v, i) => Math.round(v * quota + B[i] * (1 - quota))).join(",")})`;
}
