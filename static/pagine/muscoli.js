// Muscoli: l'ologramma del corpo con le zone che lavorano di più.
import { api, avviso, coloreSport, data, h, movimentoRidotto, numero, perche, scelte, SPORT, vuoto } from "../comune.js";
import { ologramma } from "../ologramma.js";
import { attendiCalcoli } from "./forma.js";

export const titolo = "Muscoli";

const PERIODI = [["7", "7 giorni"], ["28", "4 settimane"], ["90", "3 mesi"], ["tutto", "Sempre"]];
const NEL_PERIODO = { 7: "negli ultimi 7 giorni", 28: "nelle ultime 4 settimane", 90: "negli ultimi 3 mesi", tutto: "da quando ci sono dati" };
const maiuscola = (t) => t[0].toUpperCase() + t.slice(1);
const quando = (g) => (g === 0 ? "oggi" : g === 1 ? "ieri" : `${numero(g)} giorni fa`);
const SVG = "http://www.w3.org/2000/svg";

export async function monta(el, { segnale }) {
  let periodo = "28", sport = "", dati, scelto = null, olo = null, turno = 0;
  const chiedi = () => api(`muscoli?giorni=${periodo}${sport ? `&sport=${sport}` : ""}`, { segnale });
  dati = await chiedi();
  if (!dati.totale_attivita) {
    el.append(h("h1", "Muscoli"), vuoto("Ancora nessun allenamento", "Scarica le attività con «Aggiorna»: qui vedrai quali parti del corpo lavorano di più."), h("p.tenue", "Come si calcola ", perche("muscoli")));
    return null;
  }
  // Con pochi dati recenti si parte da un periodo che ha qualcosa da mostrare.
  while (!dati.ordine.length && periodo !== "tutto") { periodo = PERIODI[PERIODI.findIndex(([p]) => p === periodo) + 1][0]; dati = await chiedi(); }
  attendiCalcoli(segnale, dati);

  const palco = h("div.palco", { "aria-hidden": "true" }), fili = document.createElementNS(SVG, "svg"), targhe = h("div.targhe");
  fili.setAttribute("class", "fili");
  const testa = h("div.testa"), filtri = h("div.filtri"), elenco = h("div.elenco"), dettaglio = h("section.dettaglio", { "aria-live": "polite" }), sotto = h("div.sotto");
  const viste = h("div.viste", [["Fronte", () => olo?.volta(-0.3)], ["Retro", () => olo?.volta(Math.PI + 0.3)], ["Fai girare", () => olo?.gira(scelto ?? primo())]].map(([t, f]) => h("button.bottone", { type: "button", onclick: f }, t)));
  el.append(testa, h("div.scena", h("div.olo", palco, fili, targhe, viste), h("div.lato", filtri, dettaglio, elenco)), sotto);

  const indice = (m) => dati.muscoli.findIndex((x) => x.chiave === m);
  const primo = () => (dati.ordine.length ? indice(dati.ordine[0]) : null);

  // --- Etichette attaccate al corpo: compaiono solo da fermo. ---
  function etichette(fermo) {
    const mostra = fermo && olo && dati.ordine.length;
    fili.classList.toggle("acceso", !!mostra); targhe.classList.toggle("acceso", !!mostra);
    if (!mostra) return;
    const L = palco.clientWidth, A = palco.clientHeight, voluti = [...new Set([scelto, ...dati.ordine.map(indice)].filter((i) => i != null))].slice(0, scelto == null ? 5 : 6);
    const lati = { s: [], d: [] };
    for (const i of voluti.filter((x) => dati.muscoli[x].uso > 0.05 || x === scelto)) {
      const punti = olo.proietta(i).filter((p) => p.verso > 0.12);
      if (!punti.length || lati.s.length + lati.d.length >= (L < 520 ? 2 : 4)) continue;
      // Ogni etichetta va dal lato più libero, e punta al muscolo di quel lato se si vede.
      const lato = lati.s.length < lati.d.length ? "s" : lati.d.length < lati.s.length ? "d" : punti[0].x < L / 2 ? "s" : "d";
      lati[lato].push({ i, ...(punti.find((p) => (p.x < L / 2) === (lato === "s")) ?? punti[0]) });
    }
    for (const l of Object.values(lati)) l.sort((x, y) => x.y - y.y);
    const linee = [], nodi = [];
    for (const lato of ["s", "d"]) {
      let y0 = 26;
      for (const v of lati[lato]) {
        const m = dati.muscoli[v.i], y = Math.min(A - 84, Math.max(y0, v.y - 34)); y0 = y + 62;
        const x = lato === "s" ? Math.max(118, L * 0.2) : L - Math.max(118, L * 0.2), yt = y + 15;
        linee.push([v.x, v.y, x + (lato === "s" ? 26 : -26), yt, x, yt, v.i === (scelto ?? primo())]);
        nodi.push(h("button", { type: "button", tabindex: -1, class: `${lato}${v.i === (scelto ?? primo()) ? " prima" : ""}`, style: { top: `${y}px`, [lato === "s" ? "right" : "left"]: `${lato === "s" ? L - x + 8 : x + 8}px` }, onclick: () => scegli(v.i) },
          h("b", m.nome), h("span", numero(m.uso * 100))));
      }
    }
    fili.setAttribute("viewBox", `0 0 ${L} ${A}`);
    fili.replaceChildren(...linee.flatMap(([x1, y1, x2, y2, x3, y3, forte]) => {
      const p = document.createElementNS(SVG, "path"), c = document.createElementNS(SVG, "circle");
      p.setAttribute("d", `M${x1} ${y1}L${x2} ${y2}L${x3} ${y3}`); c.setAttribute("cx", x1); c.setAttribute("cy", y1); c.setAttribute("r", 3.5);
      if (forte) { p.setAttribute("class", "forte"); c.setAttribute("class", "forte"); }
      return [p, c];
    }));
    targhe.replaceChildren(...nodi);
  }

  function scegli(i, gira = true) {
    scelto = i === scelto && gira ? null : i;
    olo?.scegli(scelto);
    if (gira && scelto != null) olo?.guarda(scelto);
    scriviElenco(); scriviDettaglio();
    if (olo && (scelto == null || movimentoRidotto)) etichette(true);
  }

  function scriviTesta() {
    const p = primo(), m = p != null && dati.muscoli[p], per = NEL_PERIODO[periodo], conSport = sport ? ` (${SPORT[sport].toLowerCase()})` : "";
    testa.replaceChildren(h("h1", m ? m.nome : "Muscoli"),
      h("p.tenue.frase", m ? [`La zona più usata ${per}${conSport}: `, m.dove, ". ", perche("muscoli")] : `Niente da mostrare ${per}${conSport}.`));
  }
  function scriviFiltri() {
    const presenti = dati.sport_presenti;
    filtri.replaceChildren(scelte(PERIODI, periodo, (p) => cambia({ periodo: p }), "Periodo"),
      ...(presenti.length > 1 || sport ? [scelte([["", "Tutto"], ...[...new Set([...presenti, ...(sport ? [sport] : [])])].map((s) => [s, SPORT[s]])], sport, (s) => cambia({ sport: s }), "Sport")] : []));
  }
  function scriviElenco() {
    if (!dati.ordine.length) { elenco.replaceChildren(h("p.tenue", "Scegli un periodo più lungo, oppure un altro sport.")); return; }
    const usati = dati.ordine.map(indice).filter((i) => dati.muscoli[i].uso > 0);
    elenco.replaceChildren(h("h2", "Classifica"), h("ol", usati.map((i) => {
      const m = dati.muscoli[i], voci = Object.entries(m.per_sport);
      return h("li", h("button", { type: "button", "aria-pressed": String(i === scelto), onclick: () => scegli(i) },
        h("span.nome", m.nome),
        h("span.barra", h("i", { style: { width: `${Math.max(1.5, m.uso * 100)}%` } }, voci.map(([s, q]) => h("em", { style: { flexGrow: String(q), background: coloreSport(s) }, title: `${SPORT[s]} ${numero(q * 100)}%` })))),
        h("span.valore", numero(m.uso * 100))));
    })), h("p.legenda", dati.sport_presenti.filter((s) => !sport || s === sport).map((s) => h("span.sport", { style: { "--colore": coloreSport(s) } }, SPORT[s]))));
  }
  function scriviDettaglio() {
    const i = scelto ?? primo();
    if (i == null) { dettaglio.replaceChildren(); return; }
    const m = dati.muscoli[i], u = m.ultima, sportPrimo = Object.entries(m.per_sport)[0];
    dettaglio.replaceChildren(
      h("h2", m.nome, h("small", maiuscola(m.dove))), h("p.tenue", m.azione),
      h("dl",
        sportPrimo && h("div", h("dt", "Viene soprattutto da"), h("dd", `${SPORT[sportPrimo[0]]}, ${numero(sportPrimo[1] * 100)}%`)),
        h("div", h("dt", "Ultimo lavoro"), h("dd", u ? h("a", { href: `#/attivita/${u.id}`, title: `${u.nome}, ${data(u.data)}` }, maiuscola(quando(u.giorni_fa))) : "Nessuno in questo periodo")),
        m.variazione != null && h("div", h("dt", "Rispetto al periodo prima"), h("dd", Math.abs(m.variazione) < 0.05 ? "Quasi uguale" : `${m.variazione > 0 ? "+" : "−"}${numero(Math.abs(m.variazione) * 100)}%`)),
        m.esercizi.length > 0 && h("div.largo", h("dt", "Esercizi"), h("dd", m.esercizi.map((e) => `${e.nome} (${e.serie} serie)`).join(", ")))));
  }
  function scriviSotto() {
    const c = dati.copertura, poco = dati.poco_usati.map((m) => dati.muscoli[indice(m)]), serveForza = !sport && dati.ultima_forza && !dati.sport_presenti.includes("forza");
    const mancano = [
      c.senza_esercizi && `${numero(c.senza_esercizi)} ${c.senza_esercizi === 1 ? "seduta di forza non ha" : "sedute di forza non hanno"} l'elenco degli esercizi: non so quali muscoli abbiano lavorato.`,
      c.serie_ignote && `${numero(c.serie_ignote)} serie su ${numero(c.serie)} ${c.serie_ignote === 1 ? "ha un esercizio non riconosciuto" : "hanno un esercizio non riconosciuto"} dall'orologio e ${c.serie_ignote === 1 ? "resta" : "restano"} fuori. Puoi dare un nome agli esercizi in Garmin Connect e poi premere «Aggiorna».`,
      c.sport_non_previsto && `${numero(c.sport_non_previsto)} attività di altro tipo non ${c.sport_non_previsto === 1 ? "è conteggiata" : "sono conteggiate"}.`,
      c.senza_intensita && `${numero(c.senza_intensita)} attività senza frequenza cardiaca ${c.senza_intensita === 1 ? "vale" : "valgono"} come facili.`,
    ].filter(Boolean);
    sotto.replaceChildren(
      dati.ordine.length > 0 && h("section.gruppi", h("h2", "Come si divide il lavoro"), h("div.tre", dati.gruppi.map((g) => h("div", h("span.numero", numero(g.quota * 100), h("small", "%")), h("span.tenue", g.nome))))),
      dati.ordine.length > 0 && h("section", h("h2", "Poco usati"),
        h("p.tenue", poco.length ? `${poco.map((m, i) => (i ? m.nome.toLowerCase() : m.nome)).join(", ")}: meno di un ottavo della zona più usata.` : "Nessuna zona è rimasta ferma."),
        serveForza && h("p.tenue", `La forza più recente con esercizi riconosciuti è del ${data(dati.ultima_forza)}: per vederla scegli un periodo più lungo.`),
        poco.length > 0 && h("p", h("a", { href: "#/coach/scelte" }, "Aggiungi la forza al tuo piano"))),
      h("section", h("h2", "Su cosa si basa ", perche("muscoli")),
        h("p.tenue", `È una stima da ${numero(c.usate)} attività su ${numero(c.attivita)}: Garmin non misura i muscoli uno per uno. ${mancano.join(" ")}`)));
  }
  function scriviTutto() { scriviTesta(); scriviFiltri(); scriviElenco(); scriviDettaglio(); scriviSotto(); }

  async function cambia(nuovo) {
    const mio = ++turno, prima = { periodo, sport };
    ({ periodo, sport } = { periodo, sport, ...nuovo });
    try {
      let nuovi = await chiedi();
      if (mio !== turno) return;
      if (sport && !nuovi.sport_presenti.includes(sport) && nuovo.periodo) { sport = ""; nuovi = await chiedi(); if (mio !== turno) return; }
      dati = nuovi; scelto = null;
      scriviTutto();
      olo?.scegli(null); olo?.usa(dati.muscoli.map((m) => m.uso)); if (primo() != null) olo?.guarda(primo());
    } catch (errore) { if (errore.name !== "AbortError" && mio === turno) { ({ periodo, sport } = prima); scriviFiltri(); avviso(errore.message); } }
  }

  scriviTutto();
  try {
    olo = await ologramma(palco, { alClic: (i) => (i == null ? scelto != null && scegli(scelto) : scegli(i)), alQuadro: etichette });
    if (segnale.aborted) { olo.chiudi(); return null; }
    olo.usa(dati.muscoli.map((m) => m.uso));
    olo.entra(primo());
  } catch (errore) {
    console.warn(errore);
    palco.closest(".olo").replaceChildren(h("p.tenue.senza", "Qui il corpo in 3D non si può mostrare: serve un browser con la grafica WebGL 2 attiva. La classifica accanto ha gli stessi dati."));
  }
  return () => olo?.chiudi();
}
