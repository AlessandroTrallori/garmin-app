// Previsto e svolto: il verdetto in cima all'attività, e il test della soglia.
import { api, avviso, conUnita, data, durata, h, numero, perche, riempi, ritmoTesto, SPORT, tempo } from "../comune.js";
import { finestra } from "./diario.js";
import { tr } from "../lingua.js";

const ORIGINE = { calendario: tr("Confronto con la seduta che avevi in calendario."), orologio: tr("Confronto con la seduta mandata all'orologio."), proposta: tr("Confronto con la seduta che il coach proponeva quel giorno.") };
const GIUDIZIO = { giusto: tr("giusto"), sopra: tr("sopra"), sotto: tr("sotto") };

/** Riempie `el` se c'è una seduta con cui confrontare l'attività; altrimenti resta nascosto. */
export async function verdetto(el, a, segnale) {
  let v;
  try { v = (await api(`verdetto/${a.id}`, { segnale })).verdetto; } catch (errore) { if (errore.name !== "AbortError") console.warn(errore.message); return; }
  if (!v || segnale.aborted) return;
  el.hidden = false;
  el.dataset.esito = v.esito;
  const duri = v.parti.filter((p) => p.duro);
  riempi(el, 
    h("header", h("h2", v.titolo), perche("verdetto")),
    h("p.frase", v.frase),
    v.effetto && h("p.effetto", v.effetto),
    v.nota && h("p.tenue", v.nota),
    v.soglia && esitoTest(v.soglia, () => verdetto(el, a, segnale)),
    h("details", h("summary", tr("Previsto e svolto")),
      h("p.tenue", tr`${v.seduta.titolo}: ${durata(v.previsto_s)} previsti, ${durata(v.fatto_s)} fatti. `, ORIGINE[v.origine]),
      duri.length > 0 && h("div.scorre", h("table.previsto", h("thead", h("tr", [tr("Tratto"), tr("Durata"), tr("Battito previsto"), tr("Battito medio"), tr("Ritmo")].map((t) => h("th", { scope: "col" }, t)))),
        h("tbody", duri.map((p, i) => h("tr", h("th", { scope: "row" }, duri.length > 1 ? String(i + 1) : tr("Unico")),
          h("td", p.fatto_s === p.previsto_s ? tempo(p.fatto_s) : tr`${tempo(p.fatto_s)} di ${tempo(p.previsto_s)}`),
          h("td", p.fc_da ? `${numero(p.fc_da)}–${numero(p.fc_a)}` : "—"),
          h("td", { class: p.giudizio }, conUnita(p.fc, "bpm"), p.giudizio && h("span.piccolo", ` ${GIUDIZIO[p.giudizio]}`)),
          h("td", p.velocita_ms ? ritmoTesto(p.velocita_ms, a.sport) : "—"))))))));
}

/** Il risultato del test con il tasto per usarlo. `dopo` ridisegna. */
export function esitoTest(x, dopo) {
  const note = [...x.problemi, ...x.note].map((t) => h("p.tenue", t));
  if (!x.fc) return h("div.esito-test", h("p", h("b", tr("Il test non dà un valore valido."))), note);
  if (x.usata) return h("div.esito-test", h("p", h("b", tr`Soglia misurata: ${x.fc} bpm.`), " ", tr("Il coach la sta usando.")), note);
  return h("div.esito-test", h("p", h("b", tr`Soglia misurata: ${x.fc} bpm.`), " ", x.attuale ? tr`Adesso il coach usa ${x.attuale}.` : tr("Adesso il coach non ne ha una.")), note,
    h("button.bottone.primario", { type: "button", onclick: async (e) => {
      e.currentTarget.disabled = true;
      try { await api("coach/soglia", { metodo: "POST", dati: { attivita_id: x.attivita_id } }); avviso(tr("Fatto: carico, sedute a soglia e ritmo gara usano il valore nuovo.")); dopo(); } catch (errore) { avviso(errore.message); e.target.disabled = false; }
    } }, tr("Usa questo valore")));
}

/** Il riquadro «Soglia» del coach. `ricarica` rilegge il piano. */
export async function soglia(el, ricarica, segnale) {
  let r;
  try { r = await api("coach/soglia", { segnale }); } catch (errore) { if (errore.name !== "AbortError") console.warn(errore.message); return; }
  if (segnale.aborted) return;
  const quando = (g) => data(g, { weekday: "long", day: "numeric", month: "long" });
  const rifai = async () => { await ricarica(); };
  riempi(el, h("h2", tr("La tua soglia"), perche("soglia")),
    r.risultato && esitoTest(r.risultato, rifai),
    r.sport.length ? r.sport.map((x) => h("div.voce-soglia", h("p", h("b", SPORT[x.sport]), " ", x.fc ? h("span.numero", conUnita(x.fc, "bpm")) : tr("non disponibile"), h("span.tenue", ` ${x.origine}`)),
      h("div.azioni",
        !r.test && !x.ostacolo && h("button.bottone", { type: "button", onclick: () => proponi(x.sport) }, x.misurata ? tr("Rifai il test") : tr("Misurala con un test")),
        x.misurata && h("button.bottone", { type: "button", onclick: async () => { try { await api("coach/soglia", { metodo: "DELETE", dati: { sport: x.sport } }); await rifai(); } catch (errore) { avviso(errore.message); } } }, tr("Torna al valore di prima"))),
      !r.test && x.ostacolo && h("p.tenue.piccolo", x.ostacolo))) : h("p.tenue", tr("Il test si fa di corsa o in bici.")),
    r.test && h("p", tr`Test in calendario per ${quando(r.test.data)}. Lo trovi nella settimana, da mandare all'orologio come le altre sedute.`));
  function proponi(sport) {
    finestra(tr("Test della soglia"), [
      h("p", tr("30 minuti da soli, al ritmo più alto che riesci a tenere costante. La soglia è il battito medio degli ultimi 20.")),
      h("p", tr`Il primo giorno adatto è ${quando(r.giorno)}: lontano da gare e altre sedute intense. Quella settimana il test prende il posto di una seduta intensa.`),
      h("p.tenue", tr("È uno sforzo quasi massimo. Se hai dolore, sintomi o una condizione da far valutare, senti prima un medico."))],
    tr("Metti in calendario"), async () => { await api("coach/soglia/test", { metodo: "POST", dati: { sport } }); avviso(tr("Test messo in calendario.")); await rifai(); });
  }
}
