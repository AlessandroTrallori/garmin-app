// Coach: la decisione di oggi, poi la settimana come una partitura (cinque righe = cinque zone).
import {
  approfondisci, api, avviso, coloreSport, comeData, data, h, isoGiorno, km, numero, perche, scelte, SPORT, tempo,
} from "../comune.js";
import { conoscenza } from "./conoscenza.js";
import { campiDolore, finestra, racconta, scala } from "./diario.js";
import { attendiCalcoli } from "./forma.js";

export const titolo = "Coach";

// Il numero resta sulla stessa riga della sua unità.
export const unito = (t) => t.replace(/(\d) (?=(h|min)\b)/g, "$1\u00a0");

const GIORNI = ["lun", "mar", "mer", "gio", "ven", "sab", "dom"];
const GIORNI_LUNGHI = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"];
const FIDUCIA = { bassa: "Affidabilità bassa", media: "Affidabilità media", buona: "Affidabilità buona" };
const STATI = { bene: "a posto", neutro: "nella norma", attenzione: "attenzione", assente: "assente" };
const SPORT_COACH = ["corsa", "bici", "nuoto", "cammino", "forza"];

const piu = (d, n) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);
const lunedi = (d) => piu(d, -((d.getDay() + 6) % 7));
const maiuscola = (t) => t[0].toUpperCase() + t.slice(1);
const minuscola = (t) => t[0].toLowerCase() + t.slice(1);
const kmBrevi = (m) => km(m, m % 1000 ? 1 : 0);
const breve = (s) => {
  const m = Math.round(s / 60);
  return m < 60 ? `${m} min` : m % 60 ? `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, "0")}` : `${m / 60} h`;
};
/** 7200 -> «2 h», 4500 -> «1 h 15 min» */
const durata = (s) => breve(s).replace(/( h \d\d)$/, "$1 min");
const battiti = (z) => (z ? (z.fc_a != null ? `${numero(z.fc_da)}–${numero(z.fc_a)} bpm` : `da ${numero(z.fc_da)} bpm`) : null);

/** Avviso con «Annulla». */
function conAnnulla(testo, rimetti) {
  const riga = h("span", { style: { display: "flex", gap: "16px", alignItems: "center", justifyContent: "space-between" } }, testo,
    h("button.bottone", { type: "button", onclick: async (e) => { e.currentTarget.disabled = true; try { await rimetti(); } catch (x) { avviso(x.message); } riga.parentElement?.remove(); } }, "Annulla"));
  avviso(riga, 10000);
}

/** Profilo d'intensità: larghezza = tempo, altezza e colore = zona. `scala` = secondi che occupano tutta la larghezza. */
export function profilo(blocchi, { scala, sport, zone, zona, svolto = false, descrizione } = {}) {
  const totale = blocchi.reduce((t, b) => t + b.durata_s, 0);
  const el = h("div.profilo", { class: svolto ? "svolto" : null, role: "img", "aria-label": descrizione ?? riassumi(blocchi), style: { width: `${(100 * totale) / (scala || totale)}%` } },
    blocchi.map((b) => {
      // Per i tratti intensi valgono i battiti della seduta, più precisi di quelli della zona.
      const z = b.zona >= 3 && zona && !svolto ? { da: zona.fc_da, a: zona.fc_a } : b.zona && zone?.find((x) => x.zona === b.zona);
      const testo = [`${tempo(b.durata_s)} ${b.testo}`, b.zona ? `${b.zona >= 3 && zona && !svolto && zona.da !== zona.a ? `zone ${zona.da}–${zona.a}` : `zona ${b.zona}`}${z ? `, ${z.a != null ? `${numero(z.da)}–${numero(z.a)}` : `da ${numero(z.da)}`} bpm` : ""}` : null].filter(Boolean).join(" · ");
      return h("i", { class: b.zona ? `z${b.zona}` : "piano", "data-testo": testo,
        style: { flexGrow: String(b.durata_s), "--zona": String(b.zona ?? 1.6), "--colore": b.zona ? `var(--z${b.zona})` : coloreSport(sport) } });
    }));
  return el;
}
const riassumi = (blocchi) => blocchi.map((b) => `${durata(b.durata_s)} ${b.testo}${b.zona ? `, zona ${b.zona}` : ""}`).join("; ");

/** La scheda completa di una seduta: le sei parti, sempre nello stesso ordine. */
export function scheda(s) {
  const c = s.scheda;
  if (!c) return null;
  const parte = (nome, ...voci) => { const v = voci.flat().filter(Boolean).map(maiuscola); return v.length ? h("div", h("dt", nome), h("dd", v.length > 1 ? h("ul", v.map((t) => h("li", t))) : v[0])) : null; };
  const prova = (p) => [h("b", maiuscola(p.livello)), ". ", p.testo, p.fonte && [" ", p.url ? h("a", { href: p.url, target: "_blank", rel: "noopener" }, p.fonte) : `(${p.fonte})`, p.url && "."]];
  return h("div.scheda-seduta",
    h("dl.parti",
      parte("Obiettivo", c.obiettivo),
      parte("Riscaldamento", c.riscaldamento),
      h("div.centro", h("dt", s.tipo === "forza" ? "Esercizi" : "Parte centrale"), h("dd", c.esercizi.length ? h("ol.esercizi", c.esercizi.map((e) => h("li", h("b", e.nome), h("span.dose", `${e.serie} × ${e.ripetizioni}`), h("span.tenue", e.come)))) : c.centrale.length > 1 ? h("ul", c.centrale.map((t) => h("li", maiuscola(t)))) : maiuscola(c.centrale[0]))),
      parte("Recuperi", c.recuperi), parte("Defaticamento", c.defaticamento), parte("Consigli", c.consigli)),
    h("div.quanto-forte", c.intensita.map((v) => h("div", h("span.tenue", v.nome), h("b", v.valore), h("span.tenue.piccolo", v.nota)))),
    h("p.scala-giu", h("b", "Se è troppo: "), `${c.piu_facile}. `, h("b", "Se è poco: "), `${c.piu_difficile}.`),
    c.dopo && h("details", h("summary", c.dopo.titolo), h("ul", c.dopo.voci.map((t) => h("li", t))), h("p.tenue.piccolo", prova(c.dopo.prova))),
    h("details", h("summary", "Perché funziona"), h("p", c.adattamento), h("p.tenue", prova(c.prova))));
}

/** Il fumetto segue il puntatore sui blocchi di una partitura. */
export function conFumetto(contenitore) {
  const nota = h("div.fumetto", { hidden: true, "aria-hidden": "true" });
  contenitore.append(nota);
  contenitore.addEventListener("pointermove", (e) => {
    const b = e.target.closest?.("[data-testo]");
    nota.hidden = !b;
    if (!b) return;
    if (nota.textContent !== b.dataset.testo) nota.textContent = b.dataset.testo;
    const r = contenitore.getBoundingClientRect(), q = b.getBoundingClientRect();
    const x = Math.min(Math.max(0, q.left + q.width / 2 - r.left - nota.offsetWidth / 2), r.width - nota.offsetWidth);
    nota.style.transform = `translate(${x}px, ${q.top - r.top - nota.offsetHeight - 8}px)`;
  });
  contenitore.addEventListener("pointerleave", () => { nota.hidden = true; });
}

export async function monta(el, { params, segnale }) {
  let dati, richiesta = /^\d{4}-\d{2}-\d{2}$/.test(params[0] ?? "") ? params[0] : "", giro = 0;
  const aperte = new Set();
  const colloquio = h("div", { hidden: true }), dialogo = h("section.dialogo"), strada = h("section.strada");
  const decisione = h("section.decisione"), settimana = h("section.settimana", { "aria-live": "off" }), ragioni = h("section.ragioni"), gara = h("div.gara"), scelteTue = h("div.scelte-tue");
  const pianoIntero = h("section.piano-intero");
  const perchePiano = approfondisci("Perché questo piano", "La strada verso l'obiettivo, il volume e che cosa sta cambiando", strada, ragioni);
  const regola = approfondisci("Regola il piano", "Giorni, sport, durata, obiettivo e gare", h("section.coppia", scelteTue, gara));
  const parti = [decisione, settimana, pianoIntero, dialogo, h("div.altro", regola, perchePiano)];
  el.append(colloquio, ...parti,
    h("p.tenue.piccolo.avvertenza", "Il coach applica regole generali ai tuoi dati: non è un parere medico. In caso di dolore o malessere, fermati e senti un medico."));

  /** La conoscenza prende il posto del piano: prima ci si capisce, poi arrivano le sedute. */
  async function parla(passo) {
    for (const x of parti) x.hidden = true;
    colloquio.hidden = false;
    await conoscenza(colloquio, { segnale, passo, fatto: async () => { colloquio.replaceChildren(); colloquio.hidden = true; for (const x of parti) x.hidden = false; aperte.clear(); await carica(); pianoIntero.scrollIntoView({ block: "start" }); } });
  }

  async function carica(fuoco) {
    const mio = ++giro;
    let nuovi;
    settimana.classList.add("attesa");
    try {
      nuovi = await api(`coach${richiesta ? `?settimana=${richiesta}` : ""}`, { segnale });
    } catch (errore) {
      if (errore.name === "AbortError" || mio !== giro) return;
      if (dati || !richiesta) { if (!dati) throw errore; avviso(errore.message); return; }
      richiesta = ""; // indirizzo con una settimana fuori dai limiti: si torna a quella in corso
      avviso(errore.message);
      return carica(fuoco);
    } finally { if (mio === giro) settimana.classList.remove("attesa"); }
    if (mio !== giro || segnale.aborted) return;
    dati = nuovi;
    if (["da_fare", "in_corso"].includes(dati.conoscenza.stato)) return parla();
    const corrente = dati.settimana.inizio === isoGiorno(lunedi(new Date()));
    history.replaceState(null, "", corrente ? "#/coach" : `#/coach/${dati.settimana.inizio}`);
    disegnaDecisione(); disegnaSettimana(); disegnaPiano(); disegnaDialogo(); disegnaStrada(); disegnaRagioni(); disegnaGara(); disegnaPreferenze();
    if (fuoco) el.querySelector(fuoco)?.focus({ preventScroll: true });
  }

  // --- Oggi -------------------------------------------------------------------

  function disegnaDecisione() {
    const o = dati.oggi, s = o.seduta;
    decisione.className = `decisione ${o.consiglio}${o.fatto ? " fatto" : ""}`;
    decisione.replaceChildren(
      h("div.verdetto",
        h("p.quando", maiuscola(data(o.data, { weekday: "long", day: "numeric", month: "long" }))),
        h("h1", unito(o.titolo)),
        h("div.motivi", o.perche.map((t) => h("p", t))),
        o.fatto && o.attivita_id && h("a.vai", { href: `#/attivita/${o.attivita_id}` }, "Vedi l'attività")),
      h("div.lato",
        s?.struttura?.length ? suggerimento(s) : null,
        h("div.segnali", h("h2", "I segnali di oggi", perche("coach_segnali")),
          h("ul", dati.segnali.map((v) => h("li", { class: v.stato }, h("i", { "aria-hidden": "true" }), h("span", h("span.nascosto", `${STATI[v.stato]}: `), v.testo)))))));
  }

  function suggerimento(s) {
    const scatola = h("div.suggerimento",
      h("div.righe", profilo(s.struttura, { sport: s.sport, zone: dati.zone[s.sport], zona: s.zona })),
      h("p.dettaglio", maiuscola(s.dettaglio), "."),
      s.scheda ? h("button.bottone", { type: "button", onclick: () => apriScheda(s) }, "Apri la seduta completa") : h("dl", s.zona && h("div", h("dt", "Battito"), h("dd", battiti(s.zona), h("span.tenue", s.zona.da === s.zona.a ? ` zona ${s.zona.da}` : ` zone ${s.zona.da}–${s.zona.a}`))),
        h("div", h("dt", "Sforzo"), h("dd", s.sensazione))));
    conFumetto(scatola);
    return scatola;
  }

  function apriScheda(s) {
    const f = h("dialog.p-coach.finestra.larga", { "aria-label": s.titolo, onclose: () => f.remove(), onmousedown: (e) => e.target === f && f.close() }, h("h2", s.titolo), h("p.tenue", `${durata(s.durata_s)}. ${s.perche}`), scheda(s), h("div.azioni", h("button.bottone", { type: "button", onclick: () => f.close() }, "Chiudi")));
    document.body.append(f);
    f.showModal();
  }

  // --- Parliamone ----------------------------------------------------------------

  const salvato = async (testo, annulla) => { aperte.clear(); await carica(); if (annulla) conAnnulla(testo, async () => { await annulla(); if (!segnale.aborted) await carica(); }); else avviso(testo); };

  function disegnaDialogo() {
    const x = dati.diario, st = dati.stato, ultima = x.ultime[0];
    const voce = st?.fermo ?? (st?.avvisi.length ? st.avvisi.join(" ") : ultima && ultima.data >= isoGiorno(piu(new Date(), -4)) ? `${ultima.nome}: ${ultima.testo}` : null);
    dialogo.replaceChildren(
      h("div.racconti", h("h2", x.da_raccontare.length ? "Com'è andata?" : "Il tuo diario", perche("coach_diario")),
        x.da_raccontare.length > 0 && h("ul.da-dire", x.da_raccontare.map((r) => h("li", h("div", h("b", r.nome), h("span.tenue", [data(r.data, { weekday: "long", day: "numeric", month: "short" }), r.durata_s && durata(r.durata_s), r.distanza_m && kmBrevi(r.distanza_m)].filter(Boolean).join(", "))), h("button.bottone", { type: "button", onclick: () => narra(r) }, "Racconta")))),
        voce && h("p.voce-coach", voce),
        st?.serve_medico && h("button.bottone", { type: "button", onclick: viaLibera }, "Un medico mi ha dato il via libera"),
        !x.da_raccontare.length && !voce && h("p.tenue", x.ultime.length ? "Tutto raccontato. Alla prossima seduta." : "Dopo ogni allenamento ti chiedo quanto è stato duro e come stavi: è ciò che l'orologio non sa."),
        x.ultime.length > 0 && h("details.storia", h("summary", "Le ultime sedute raccontate"), h("ul", x.ultime.map((v) => h("li", h("button.testuale", { type: "button", onclick: () => narra({ id: v.attivita_id, nome: v.nome }) }, `${data(v.data, { day: "numeric", month: "short" })}, ${v.nome}`), h("span.tenue", ` ${v.testo}`)))))),
      h("div.richieste", h("h2", "È cambiato qualcosa?"),
        dati.sento && h("p.voce-coach", descriviOggi(dati.sento), " ", h("button.testuale", { type: "button", onclick: async () => { const v = dati.sento; await api("coach/oggi", { metodo: "DELETE" }); await salvato("Tolto.", () => api("coach/oggi", { metodo: "PUT", dati: v })); } }, "Togli")),
        dati.speciale && h("p.voce-coach", descriviSpeciale(dati.speciale), " ", h("button.testuale", { type: "button", onclick: () => cambiaSettimana(null) }, "Togli")),
        h("div.pulsanti", [["Come mi sento oggi", oggiSto], ["Oggi ho poco tempo", pocoOggi], ["Questa settimana ho poco tempo", pocaSettimana], ["Mi serve una settimana leggera", () => cambiaSettimana({ leggera: true })], ["Cambio i giorni di questa settimana", altriGiorni]].map(([t, f]) => h("button", { type: "button", onclick: () => Promise.resolve(f()).catch((e) => avviso(e.message)) }, t)))));
  }

  const narra = (r) => racconta(r, async (esito) => { await salvato(esito ? "Raccontata: ne tengo conto." : "Racconto cancellato."); });
  const ENERGIE = [[1, "A pezzi"], [2, "Poche energie"], [3, "Così così"], [4, "Bene"], [5, "Alla grande"]];
  const descriviOggi = (v) => ["Per oggi so che", [v.sintomi && "hai avuto un sintomo da far vedere", v.energia && `ti senti: ${ENERGIE[v.energia - 1][1].toLowerCase()}`, v.dolore != null && (v.dolore ? `il dolore è ${v.dolore} su 10` : "non hai dolore"), v.tempo_max_s && `hai ${durata(v.tempo_max_s)}`].filter(Boolean).join(", ")].join(" ") + ".";
  const descriviSpeciale = (v) => ["Questa settimana:", [v.leggera && "leggera", v.ore_max_s && `al massimo ${durata(v.ore_max_s)}`, v.giorni && `solo ${v.giorni.map((i) => GIORNI[i]).join(", ")}`].filter(Boolean).join("; ")].join(" ") + ".";
  const salvaOggi = async (cambio) => { const prima = dati.sento; await api("coach/oggi", { metodo: "PUT", dati: { ...prima, ...cambio } }); await salvato("Fatto: la giornata si è adattata.", () => (prima ? api("coach/oggi", { metodo: "PUT", dati: prima }) : api("coach/oggi", { metodo: "DELETE" }))); };

  async function oggiSto() {
    const { fastidi } = (await api("coach/atleta")).elenchi, x = { energia: null, dolore: null, dove: null, sintomi: false, ...dati.sento };
    finestra("Come ti senti oggi?", [h("fieldset", h("legend", "Energie"), scala(ENERGIE, x.energia, (v) => { x.energia = v; }, "Energie di oggi")), ...campiDolore(x, fastidi)], "Salva", async () => {
      if (x.energia == null && x.dolore == null && !x.sintomi) throw new Error("Rispondi ad almeno una domanda.");
      await salvaOggi(x);
    });
  }
  function viaLibera() {
    finestra("Hai il parere di un medico?", [h("p", "Conferma solo se un medico ha valutato il sintomo o la condizione e ti ha detto che puoi allenarti. Riparto con calma.")], "Sì, posso riprendere", async () => { await api("coach/via_libera", { metodo: "POST", dati: {} }); await salvato("Bene. Si riparte con calma."); });
  }
  function pocoOggi() {
    let v = dati.sento?.tempo_max_s ?? null;
    finestra("Quanto tempo hai oggi?", [scala([10, 20, 30, 45, 60].map((m) => [m * 60, `${m} min`]), v, (x) => { v = x; }, "Tempo di oggi"), h("p.tenue", "La seduta si accorcia. Ciò che resta fuori non si recupera domani.")], "Adatta", async () => { if (!v) throw new Error("Scegli quanti minuti hai."); await salvaOggi({ tempo_max_s: v }); });
  }
  async function cambiaSettimana(x) {
    const prima = dati.speciale, scrivi = (v) => api("coach/settimana", { metodo: "PUT", dati: { settimana: dati.settimana.inizio, ...(v ?? {}) } });
    await scrivi(x && { ...prima, ...x });
    await salvato(x ? "Fatto: la settimana si è adattata." : "La settimana torna com'era.", () => scrivi(prima));
  }
  function pocaSettimana() {
    let v = dati.speciale?.ore_max_s ?? null;
    finestra("Quanto tempo hai in tutta la settimana?", [scala([1, 1.5, 2, 3, 4, 5].map((o) => [o * 3600, durata(o * 3600)]), v, (x) => { v = x; }, "Tempo della settimana"), h("p.tenue", "Tengo le sedute che contano di più e accorcio il resto. La settimana dopo non si raddoppia.")], "Adatta", async () => { if (!v) throw new Error("Scegli quanto tempo hai."); await cambiaSettimana({ ore_max_s: v }); });
  }
  function altriGiorni() {
    const scelti = new Set(dati.speciale?.giorni ?? dati.preferenze.giorni);
    finestra("In quali giorni puoi, questa settimana?", [h("div.scala", GIORNI.map((g, i) => h("button", { type: "button", "aria-label": GIORNI_LUNGHI[i], "aria-pressed": String(scelti.has(i)), onclick: (e) => { scelti.has(i) ? scelti.delete(i) : scelti.add(i); e.currentTarget.setAttribute("aria-pressed", String(scelti.has(i))); } }, g))), h("p.tenue", "Vale solo per questa settimana.")], "Adatta", async () => { if (!scelti.size) throw new Error("Scegli almeno un giorno."); await cambiaSettimana({ giorni: [...scelti].sort((a, b) => a - b) }); });
  }

  // --- La strada verso l'obiettivo e i progressi -----------------------------------------

  function disegnaStrada() {
    const p = dati.percorso, pr = dati.progressi;
    strada.replaceChildren(
      p ? h("div.percorso", h("h2", "La strada", perche("coach_percorso")), h("p.meta-grande", p.obiettivo), h("p.tenue", `Settimana ${numero(p.settimana)}${p.settimane ? ` di ${numero(p.settimane)}` : ""}${p.breve ? `. A breve: ${p.breve}` : ""}`),
        h("ol.fasi", p.fasi.map((f) => h("li", { class: f.stato }, h("b", f.nome), h("span", f.testo), f.meta != null && f.stato !== "dopo" && [h("span.progresso", { "aria-hidden": "true" }, h("i", { style: { width: `${Math.min(100, (100 * f.valore) / f.meta)}%` } })), h("span.tenue.piccolo", `${numero(f.valore)}${f.unita.includes("su 3") ? "" : ` su ${numero(f.meta)}`} ${f.unita}`)]))),
        p.in_scadenza && h("p.voce-coach", "Il tempo che ti eri dato è quasi finito: guardiamo com'è andata e scegliamo il prossimo obiettivo. ", h("button.testuale", { type: "button", onclick: () => parla(1) }, "Parliamone")))
        : h("div.percorso", h("h2", "La strada"), h("p.tenue", "Non ci siamo ancora presentati: con poche domande il coach può darti un obiettivo, un percorso e sedute su misura."), h("button.bottone.primario", { type: "button", onclick: () => parla(0) }, "Conosciamoci")),
      h("div.progressi", h("h2", "Che cosa sta cambiando"), h("p.tenue", pr.motivo ?? "Ultime 4 settimane contro le 4 precedenti."),
        pr.voci.length > 0 && h("table", h("thead", h("tr", h("th", ""), h("th", "Prima"), h("th", "Adesso"))), h("tbody", pr.voci.map((v) => h("tr", h("td", { title: v.nota || null }, v.nome), h("td.tenue", v.prima), h("td", { class: v.esito }, v.adesso, h("span.nascosto", ` (${v.esito})`)))))),
        pr.voci.some((v) => v.nota) && h("p.tenue.piccolo", pr.voci.find((v) => v.nota).nota)));
  }

  async function copiaRiassunto() {
    let personali = false;
    const area = h("textarea.campo", { rows: 12, readonly: true, "aria-label": "Riassunto" }), leggi = async () => { area.value = (await api(`coach/riassunto?personali=${personali ? "si" : "no"}`)).testo; };
    await leggi();
    finestra("Parlane con Claude", [h("p", "Qui dentro il coach segue regole e non conversa liberamente. Se vuoi ragionarci a parole, copia questo riassunto e incollalo in una chat con Claude."),
      h("p.tenue", "L'app non manda niente: decidi tu. Una volta incollato, però, il testo esce da questo computer."), area,
      h("label.spunta", h("input", { type: "checkbox", onchange: (e) => { personali = e.target.checked; leggi().catch((x) => avviso(x.message)); } }), h("span", "Aggiungi età, zone da proteggere e dolori segnalati"))],
    "Copia il testo", async () => { try { await navigator.clipboard.writeText(area.value); } catch { area.select(); throw new Error("Il browser non mi lascia copiare: il testo è selezionato, premi Comando e C."); } avviso("Copiato."); });
  }

  // --- Il piano intero ------------------------------------------------------------

  /** Una riga per settimana e una colonna per giorno: si vede dove portano le sedute, non solo la prossima. */
  async function disegnaPiano() {
    let p;
    try { p = await api("coach/piano", { segnale }); } catch (errore) { if (errore.name !== "AbortError") pianoIntero.replaceChildren(h("h2.titolo", "Il tuo piano"), h("p.tenue", errore.message)); return; }
    if (segnale.aborted) return;
    const righe = p.settimane, ferma = righe[0].fermo, ultima = righe.at(-1);
    const ore = (x) => breve(x.durata_s), massimo = Math.max(3600, ...righe.flatMap((x) => x.sedute.map((s) => s.durata_s)));
    const barra = (s) => h(`i${s.dura ? ".dura" : ""}`, { class: s.stato, title: `${s.titolo}, ${durata(s.durata_s)}`, style: { height: `${Math.max(18, (100 * s.durata_s) / massimo)}%`, "--colore": coloreSport(s.sport) } });
    const riga = (x) => {
      const primo = comeData(x.inizio), quante = x.sedute.length, dure = x.sedute.filter((s) => s.dura).length, tipo = x.inizio_dolce ? "Inizio dolce" : { costruzione: "Costruzione", scarico: "Scarico", ripresa: "Ripresa", avvicinamento: "Verso la gara", gara: "Gara" }[x.tipo];
      return h("li", h("button", { type: "button", "aria-current": x.inizio === dati.settimana.inizio ? "true" : null, "aria-label": `Settimana del ${data(x.inizio, { day: "numeric", month: "long" })}, ${tipo}: ${quante} ${quante === 1 ? "seduta" : "sedute"}, ${durata(x.durata_s)}${dure ? `, ${dure} intense` : ""}`,
        onclick: () => { richiesta = x.inizio; aperte.clear(); carica().then(() => settimana.scrollIntoView({ block: "start" })); } },
      h("span.quando", h("b", data(x.inizio, { day: "numeric", month: "short" })), h("span.tenue", x.gara ?? (x.tipo === "costruzione" && x.sedute.find((s) => s.dura)?.titolo || tipo))),
      h("span.giorni", { "aria-hidden": "true" }, Array.from({ length: 7 }, (_, i) => { const g = isoGiorno(piu(primo, i)); return h("span", x.sedute.filter((s) => s.data === g).map(barra)); })),
      h("span.conto", h("b", ore(x)), h("span.tenue", `${quante} ${quante === 1 ? "seduta" : "sedute"}`))));
    };
    pianoIntero.replaceChildren(
      h("h2.titolo", p.obiettivo ? `Il tuo piano: ${minuscola(p.obiettivo)}` : "Il tuo piano"),
      ...(ferma ? [h("p", "Il piano è in pausa."), h("p.tenue", ferma)] : [
        h("p", `${righe.length} settimane, fino al ${data(isoGiorno(piu(comeData(ultima.inizio), 6)), { day: "numeric", month: "long" })}. Tocca una settimana per vedere le sedute.`),
        ...(p.obiettivo ? [] : [h("p.tenue", "Per ora viene solo dalle tue abitudini. ", h("button.testuale", { type: "button", onclick: () => parla(0) }, "Rispondi alle domande"), " per averlo su misura.")]),
        ...(p.partenza.length ? [h("p.partenza", p.partenza.join(" "))] : []),
        ...p.suggerimenti.map((x) => h("p.voce-coach", x.testo, " ", h("button.testuale", { type: "button", onclick: () => parla(x.passo) }, "Cambia"))),
        h("div.griglia-piano", h("div.capo", { "aria-hidden": "true" }, h("span"), h("span.giorni", GIORNI.map((g) => h("span", g))), h("span")), h("ol", righe.flatMap((x, i) => [...(x.fase && x.fase.nome !== righe[i - 1]?.fase?.nome ? [h("li.fase", h("b", x.fase.nome), h("span.tenue", x.fase.scopo))] : []), riga(x)]))),
        h("p.tenue.piccolo", "Barra più alta: seduta più lunga. Colore pieno: seduta intensa. Le settimane lontane sono una previsione e cambiano con ciò che fai e racconti. Nel calendario entra solo ciò che confermi con «Metti nel calendario».")]));
  }

  // --- La settimana -------------------------------------------------------------

  function disegnaSettimana() {
    const w = dati.settimana, primo = comeData(w.inizio), oggi = isoGiorno(new Date());
    const tipo = w.fermo ? "in pausa" : w.inizio_dolce ? "un inizio dolce" : { costruzione: "si costruisce", scarico: "più leggera, per recuperare", ripresa: "si riprende con calma", avvicinamento: "verso la gara", gara: "la settimana della gara" }[w.tipo];
    const nome = oggi >= w.inizio && oggi <= w.fine ? "Questa settimana" : `Settimana del ${data(w.inizio, { day: "numeric", month: "long" })}`;
    const vai = (n) => { richiesta = isoGiorno(piu(primo, 7 * n)); aperte.clear(); return carica(n < 0 ? ".freccia.prima" : ".freccia.dopo"); };
    const proposte = dati.sedute.filter((s) => s.stato === "proposta"), delCoach = dati.sedute.filter((s) => s.stato === "in_calendario" || s.stato === "saltata");
    const giorni = Array.from({ length: 7 }, (_, i) => isoGiorno(piu(primo, i)));
    const durate = [...dati.sedute.map((s) => s.durata_s), ...dati.svolte.map((r) => r.durata_s ?? 0), ...dati.a_mano.map((p) => p.durata_s ?? 0)];
    // Scala comune a tutta la settimana, arrotondata alla mezz'ora: i giorni si confrontano a occhio.
    const scala = Math.max(3600, Math.ceil(Math.max(0, ...durate) / 1800) * 1800);
    const partitura = h("div.partitura", giorni.map((g) => rigaGiorno(g, oggi, scala)), righello(scala));
    conFumetto(partitura);
    settimana.replaceChildren(
      h("header.testa", h("div", h("h2.titolo", nome), h("p.tenue", `${data(w.inizio, { day: "numeric", month: "long" })} – ${data(w.fine, { day: "numeric", month: "long" })}, ${tipo}`, w.previsione && ", previsione se segui la settimana in corso")),
        h("div.comandi",
          h("button.freccia.prima", { type: "button", "aria-label": "Settimana precedente", disabled: w.inizio <= dati.limiti.prima, onclick: () => vai(-1) }, "‹"),
          h("button.bottone", { type: "button", onclick: () => { richiesta = isoGiorno(lunedi(new Date())); aperte.clear(); carica(); } }, "Questa settimana"),
          h("button.freccia.dopo", { type: "button", "aria-label": "Settimana successiva", disabled: w.inizio >= dati.limiti.ultima, onclick: () => vai(1) }, "›"))),
      partitura,
      h("footer.sotto",
        legenda(),
        h("div.azioni",
          delCoach.length > 0 && !w.passata && h("button.bottone", { type: "button", onclick: togliTutte }, "Togli dal calendario"),
          proposte.length > 0 && h("button.bottone.primario.metti", { type: "button", onclick: (e) => metti(proposte.map((s) => s.chiave), e.currentTarget) },
            delCoach.length ? `Metti nel calendario le altre ${proposte.length > 1 ? proposte.length : ""}`.replace(/le altre $/, "l'altra") : "Metti nel calendario"),
          !proposte.length && delCoach.some((s) => s.stato === "in_calendario") && h("p.tenue", "Le sedute del coach sono nel ", h("a", { href: `#/calendario/${w.inizio.slice(0, 7)}` }, "calendario"), "."))));
  }

  function legenda() {
    const s = dati.preferenze.sport.find((x) => dati.zone[x]), zone = dati.zone[s];
    return h("ul.legenda", { "aria-label": "Zone di intensità" }, [1, 2, 3, 4, 5].map((z) => h("li", h("i", { style: { height: `${3 + z * 2.6}px`, background: `var(--z${z})` } }), `Zona ${z}`,
      zone && h("span.tenue", ` ${zone[z - 1].a != null ? `${numero(zone[z - 1].da)}–${numero(zone[z - 1].a)}` : `da ${numero(zone[z - 1].da)}`}`))), zone && h("li.tenue", "battiti al minuto", perche("coach_intensita")), !zone && h("li.tenue", "senza battiti: mancano le zone", perche("coach_intensita")));
  }

  const righello = (scala) => {
    const passo = scala > 3 * 3600 ? 3600 : 1800;
    return h("div.righello", { "aria-hidden": "true" }, h("span"), h("div", Array.from({ length: Math.floor(scala / passo) + 1 }, (_, i) => h("span", { class: i * passo === scala ? "fine" : null, style: { left: `${(100 * i * passo) / scala}%` } }, i ? breve(i * passo) : "0"))));
  };

  function rigaGiorno(g, oggi, scala) {
    const i = (comeData(g).getDay() + 6) % 7;
    const voci = [], fatte = dati.svolte.filter((r) => r.data === g), usate = new Set();
    for (const x of dati.gare.filter((x) => x.data === g)) voci.push(rigaGara(x));
    for (const s of dati.sedute.filter((s) => s.data === g)) {
      const r = s.svolta_id && fatte.find((r) => r.id === s.svolta_id);
      if (r) usate.add(r.id);
      voci.push(rigaSeduta(s, r, scala));
    }
    for (const p of dati.a_mano.filter((p) => p.data === g)) {
      const r = p.svolta_id && fatte.find((r) => r.id === p.svolta_id);
      if (r) usate.add(r.id);
      voci.push(r ? rigaSvolta(r, scala, p.titolo) : rigaMano(p, g < oggi, scala));
    }
    voci.unshift(...fatte.filter((r) => !usate.has(r.id)).map((r) => rigaSvolta(r, scala)));
    const vuoto = !voci.length;
    return h("div.giorno", { class: [g === oggi && "oggi", g < oggi && "passato", vuoto && "libero"].filter(Boolean).join(" ") || null, "data-giorno": g },
      h("h3", h("abbr", { title: GIORNI_LUNGHI[i] }, GIORNI[i]), " ", h("b", String(comeData(g).getDate())), g === oggi && h("span.nascosto", " oggi")),
      h("div.voci", vuoto ? h("div.voce", h("div.righe"), h("div.testo", h("p.tenue", g < oggi ? "nessuna attività" : "riposo"))) : voci));
  }

  const voce = (classe, grafico, testo, sotto) => h("div.voce", { class: classe }, h("div.righe", grafico), h("div.testo", testo), sotto);

  const zoneSvolte = (r) => (r.zone?.some(Boolean) ? r.zone.map((s, i) => ({ testo: "in tutto", durata_s: s, zona: i + 1 })).filter((b) => b.durata_s) : null);
  function rigaSvolta(r, scala, piano) {
    const zone = zoneSvolte(r), blocchi = zone ?? [{ testo: r.nome, durata_s: r.durata_s ?? 1200, zona: null }];
    return voce("fatta", profilo(blocchi, { scala, sport: r.sport, zone: dati.zone[r.sport], svolto: true, descrizione: zone ? `Tempo in ogni zona: ${riassumi(blocchi)}` : `${r.nome}, ${durata(r.durata_s)}` }),
      [h("p.nome", h("i.punto", { style: { "--colore": coloreSport(r.sport) } }), h("a", { href: `#/attivita/${r.id}` }, piano ?? r.nome)),
        h("p.tenue", [durata(r.durata_s), r.impegnativa ? "impegnativa" : null, piano ? "fatta come previsto" : "fatta"].filter(Boolean).join(", "))]);
  }

  function rigaMano(p, passata, scala) {
    const largo = p.durata_s ? `${(100 * p.durata_s) / scala}%` : "18%";
    return voce("a-mano", h("div.blocco-mano", { style: { width: largo, "--colore": coloreSport(p.sport) } }),
      [h("p.nome", h("i.punto", { style: { "--colore": coloreSport(p.sport) } }), p.titolo),
        h("p.tenue", [p.durata_s ? durata(p.durata_s) : p.distanza_m ? kmBrevi(p.distanza_m) : "durata non indicata", passata ? "non svolto" : "scritto a mano"].join(", "))]);
  }

  const rigaGara = (x) => voce("di-gara", h("div.traguardo", { "aria-hidden": "true" }),
    [h("p.nome", x.nome), h("p.tenue", ["gara", kmBrevi(x.distanza_m), x.tempo_obiettivo_s && `obiettivo ${tempo(x.tempo_obiettivo_s)}`].filter(Boolean).join(", "))]);

  function rigaSeduta(s, r, scala) {
    const aperta = aperte.has(s.chiave), id = `s-${s.chiave.replaceAll(".", "-")}`;
    const zone = r && zoneSvolte(r), stato = { proposta: null, in_calendario: "in calendario", svolta: "fatta", saltata: "saltata" }[s.stato];
    const blocchi = zone ?? (s.struttura.length ? s.struttura : [{ testo: s.titolo, durata_s: r?.durata_s ?? s.durata_s, zona: null }]);
    const sotto = h("div.spiega", { id, hidden: !aperta },
      s.perche && h("p", s.perche),
      s.scheda ? s.stato !== "svolta" && s.stato !== "saltata" && scheda(s) : s.dettaglio && h("p", maiuscola(s.dettaglio), "."),
      !s.scheda && h("p.tenue", [s.zona && `Battito ${battiti(s.zona)}`, s.tipo === "forza" ? s.sensazione : `Sforzo ${s.sensazione}`].filter(Boolean).join(". "), "."),
      r && h("p", h("a", { href: `#/attivita/${r.id}` }, `Vedi ${r.nome}`)),
      s.stato === "proposta" && h("button.bottone", { type: "button", onclick: (e) => metti([s.chiave], e.currentTarget) }, "Metti solo questa nel calendario"),
      s.altre_forme && h("button.bottone", { type: "button", onclick: async (e) => { e.currentTarget.disabled = true; try { await api("coach/altra_forma", { metodo: "POST", dati: { chiave: s.chiave } }); await carica(`[data-chiave="${s.chiave}"]`); } catch (x) { avviso(x.message); } } }, "Proponi un'altra forma"),
      s.stato === "in_calendario" && s.pianificato_id && h("button.bottone", { type: "button", onclick: () => togli({ id: s.pianificato_id }, `«${s.titolo}» tolta dal calendario.`) }, "Togli dal calendario"));
    const apri = h("button.apri", { type: "button", "aria-expanded": String(aperta), "aria-controls": id, "data-chiave": s.chiave, onclick: () => {
      const ora = sotto.hidden;
      sotto.hidden = !ora; apri.setAttribute("aria-expanded", String(ora));
      if (ora) aperte.add(s.chiave); else aperte.delete(s.chiave);
    } }, s.titolo);
    return voce(`seduta ${s.stato}`, profilo(blocchi, { scala, sport: s.sport, zone: dati.zone[s.sport], zona: s.zona, svolto: !!r, descrizione: r ? `Svolta: ${riassumi(blocchi)}` : undefined }),
      [h("p.nome", h("i.punto", { style: { "--colore": coloreSport(s.sport) } }), apri),
        h("p.tenue", [r ? `${durata(r.durata_s)} di ${durata(s.durata_s)} previsti` : durata(s.durata_s), s.facoltativa && !r && "facoltativa", stato].filter(Boolean).join(", "))], sotto);
  }

  // --- Calendario -----------------------------------------------------------------

  async function metti(chiavi, bottone) {
    bottone.disabled = true;
    try {
      const { aggiunte } = await api("coach/calendario", { metodo: "POST", dati: { settimana: dati.settimana.inizio, chiavi } });
      await carica(chiavi.length === 1 ? `[data-chiave="${chiavi[0]}"]` : ".sotto .bottone");
      if (aggiunte.length) conAnnulla(aggiunte.length === 1 ? "Seduta messa nel calendario." : `${aggiunte.length} sedute messe nel calendario.`, async () => {
        for (const id of aggiunte) await api("coach/calendario", { metodo: "DELETE", dati: { id } });
        if (!segnale.aborted) await carica();
      });
    } catch (errore) { avviso(errore.message); bottone.disabled = false; if (dati) carica(); }
  }
  async function togli(corpo, testo) {
    try {
      const { tolte } = await api("coach/calendario", { metodo: "DELETE", dati: corpo });
      await carica(".sotto .bottone");
      if (tolte.length) conAnnulla(testo ?? (tolte.length === 1 ? "Seduta tolta dal calendario." : `${tolte.length} sedute tolte dal calendario.`), async () => {
        await api("coach/calendario/ripristina", { metodo: "POST", dati: { ids: tolte } });
        if (!segnale.aborted) await carica();
      });
    } catch (errore) { avviso(errore.message); }
  }
  const togliTutte = () => togli({ settimana: dati.settimana.inizio });

  // --- Volume e ragioni --------------------------------------------------------------

  function disegnaRagioni() {
    const w = dati.settimana, a = dati.affidabilita, obiettivo = w.obiettivo.durata_s, fatto = w.svolto.durata_s;
    const totale = fatto + (w.passata ? 0 : w.atteso_s), previsto = w.passata ? obiettivo : Math.max(obiettivo, totale), massimo = Math.max(totale, ...dati.volumi.map((v) => v.durata_s), 1);
    const colonna = (v, i) => h("li", { class: v.questa ? "questa" : null },
      h("span.valore", v.durata_s ? breve(v.durata_s) : "0"),
      h("span.colonna", { "aria-hidden": "true" }, v.previsti_s > 0 && h("i.previsto", { style: { height: `${(100 * v.previsti_s) / massimo}%` } }), v.durata_s - v.previsti_s > 0 && h("i", { style: { height: `${(100 * (v.durata_s - v.previsti_s)) / massimo}%` } })),
      h("span.tenue", v.questa ? "questa" : data(v.inizio, { day: "numeric", month: "short" })));
    const questa = { questa: true, inizio: w.inizio, durata_s: totale, previsti_s: totale - fatto };
    ragioni.replaceChildren(
      h("div.volume", h("h2", "Il volume", perche("coach_volume")),
        h("p.conto", h("span.numero", breve(fatto)), h("span.tenue", previsto ? `${fatto ? "fatti " : ""}su ${durata(previsto)} ${w.passata ? "che il coach avrebbe proposto" : "previsti"}` : "in questa settimana"),
          w.forza_s > 0 && h("span.tenue", `, più ${durata(w.forza_s)} di forza`)),
        w.svolto.carico != null && w.obiettivo.carico != null && fatto > 0 && h("p.tenue", `Carico ${numero(w.svolto.carico)} su ${numero(w.obiettivo.carico)} previsti.`, perche("carico")),
        massimo > 1 && dati.volumi.some((v) => v.durata_s) && [h("ol.colonne", { "aria-label": "Tempo per settimana" }, [...dati.volumi, questa].map(colonna)),
        h("p.tenue.piccolo.chiave", h("i"), "fatto", h("i.previsto"), "previsto")]),
      h("div.motivazioni", h("h2", "Perché così", perche("coach")),
        h("ul", w.perche.map((t) => h("li", t))),
        h("h3", FIDUCIA[a.livello], perche("coach_affidabilita")),
        h("ul.tenue", a.motivi.map((t) => h("li", t)))));
  }

  // --- Gara -----------------------------------------------------------------------------

  function disegnaGara() {
    const x = dati.gara;
    gara.replaceChildren(h("h2", "Prossima gara", perche("coach_gara")),
      ...(x ? [
        h("p.conto-gara", h("span.numerone", x.giorni_mancanti ? numero(x.giorni_mancanti) : "Oggi"), x.giorni_mancanti > 0 && h("span.tenue", x.giorni_mancanti === 1 ? "giorno" : "giorni")),
        h("p.nome-gara", x.nome),
        h("p.tenue", [data(x.data, { weekday: "long", day: "numeric", month: "long", year: "numeric" }), kmBrevi(x.distanza_m), x.dislivello_m ? `${numero(x.dislivello_m)} m di salita` : null, x.tempo_obiettivo_s && `obiettivo ${tempo(x.tempo_obiettivo_s)}`].filter(Boolean).join(", ")),
        h("div.azioni", x.giorni_mancanti > 6 && h("button.bottone", { type: "button", onclick: () => { richiesta = isoGiorno(lunedi(comeData(x.data))); aperte.clear(); carica().then(() => settimana.scrollIntoView({ block: "start" })); }, disabled: isoGiorno(lunedi(comeData(x.data))) > dati.limiti.ultima }, "Vedi quella settimana"),
          h("button.bottone", { type: "button", onclick: finestraGara }, "Aggiungi un'altra"),
          h("button.bottone", { type: "button", onclick: () => eliminaGara(x) }, "Elimina")),
      ] : [h("p.tenue", "Nessuna gara in programma. Con una data, il coach riduce il volume al momento giusto e lascia riposo prima e dopo."),
        h("button.bottone", { type: "button", onclick: finestraGara }, "Aggiungi una gara")]));
  }

  async function eliminaGara(x) {
    try { await api(`gare/${x.id}`, { metodo: "DELETE" }); } catch (errore) { return avviso(errore.message); }
    await carica(".gara .bottone");
    const { data: giorno, nome, distanza_m, dislivello_m, tempo_obiettivo_s } = x;
    conAnnulla(`«${x.nome}» eliminata.`, async () => {
      await api("gare", { metodo: "POST", dati: { data: giorno, nome, distanza_m, dislivello_m, tempo_obiettivo_s, ripristina: true } });
      if (!segnale.aborted) await carica();
    });
  }

  function finestraGara() {
    const torna = document.activeElement, campo = (etichetta, controllo, nota) => h("label.voce-campo", h("span", etichetta), controllo, nota && h("span.piccolo", nota));
    const nome = h("input.campo", { type: "text", maxlength: "120", autocomplete: "off", placeholder: "Per esempio: mezza di primavera" });
    const giorno = h("input.campo", { type: "date", min: isoGiorno(new Date()) });
    const distanza = h("input.campo", { type: "text", inputmode: "decimal", autocomplete: "off" }), salita = h("input.campo", { type: "text", inputmode: "numeric", autocomplete: "off" });
    const obiettivo = h("input.campo", { type: "text", autocomplete: "off", placeholder: "1:45:00" });
    const errore = h("p.errore", { role: "alert", hidden: true }), invio = h("button.bottone.primario", { type: "submit" }, "Aggiungi");
    const sbaglia = (input, testo) => { input.focus(); throw new Error(testo); };
    const cifra = (input, testo) => { const t = input.value.trim().replace(",", "."); if (!t) return null; const v = Number(t); return v >= 0 ? v : sbaglia(input, testo); };
    const finestra = h("dialog.p-coach.finestra", { "aria-label": "Nuova gara", onclose: () => { finestra.remove(); (torna?.isConnected ? torna : gara.querySelector(".bottone"))?.focus(); }, onmousedown: (e) => e.target === finestra && finestra.close() },
      h("h2", "Nuova gara"),
      h("form", { novalidate: true, onsubmit: async (e) => {
        e.preventDefault();
        errore.hidden = true; invio.disabled = true;
        try {
          if (!nome.value.trim()) sbaglia(nome, "Scrivi il nome della gara.");
          if (!giorno.value) sbaglia(giorno, "Scegli il giorno della gara.");
          const k = cifra(distanza, "La distanza: scrivi i chilometri, per esempio 21,1.");
          if (!k) sbaglia(distanza, "Scrivi la distanza in chilometri, per esempio 21,1.");
          const t = obiettivo.value.trim();
          if (t && !/^(\d{1,2}:)?\d{1,3}:\d{2}$/.test(t)) sbaglia(obiettivo, "Il tempo: scrivi ore:minuti:secondi, per esempio 1:45:00, oppure minuti:secondi.");
          await api("gare", { metodo: "POST", dati: { nome: nome.value.trim(), data: giorno.value, distanza_m: Math.round(k * 10000) / 10, dislivello_m: cifra(salita, "Il dislivello: scrivi i metri di salita."), tempo_obiettivo_s: t ? t.split(":").reduce((s, x) => s * 60 + +x, 0) || null : null } });
          finestra.close();
          await carica(".gara .bottone");
        } catch (x) { errore.textContent = x.message; errore.hidden = false; } finally { invio.disabled = false; }
      } },
      campo("Nome", nome), h("div.due", campo("Giorno", giorno), campo("Chilometri", distanza)),
      h("div.due", campo("Salita in metri, se la sai", salita), campo("Tempo obiettivo, se ne hai uno", obiettivo)),
      h("div", scelte([[5, "5 km"], [10, "10 km"], [21.0975, "Mezza"], [42.195, "Maratona"]], null, (v) => { distanza.value = numero(v, v % 1 ? (v > 30 ? 3 : 4) : 0); }, "Distanze comuni")),
      errore, h("div.azioni", h("button.bottone", { type: "button", onclick: () => finestra.close() }, "Chiudi"), invio)));
    document.body.append(finestra);
    finestra.showModal();
    nome.focus();
  }

  // --- Preferenze ---------------------------------------------------------------------------

  function disegnaPreferenze() {
    const p = dati.preferenze;
    const salva = async (cambio, fuoco) => {
      const { dedotte, ...nuove } = { ...dati.preferenze, ...cambio };
      if (nuove.lungo != null && !nuove.giorni.includes(nuove.lungo)) nuove.lungo = null;
      try {
        if (!nuove.giorni.length) throw new Error("Lascia almeno un giorno in cui puoi allenarti.");
        if (!nuove.sport.some((s) => s !== "forza")) throw new Error("Lascia almeno uno tra corsa, bici, nuoto e cammino.");
        await api("coach/preferenze", { metodo: "PUT", dati: nuove });
      } catch (errore) { avviso(errore.message); disegnaPreferenze(); return scelteTue.querySelector(fuoco)?.focus(); }
      aperte.clear();
      await carica(`.scelte-tue ${fuoco}`);
    };
    const gruppo = (nome, voci) => h("div.gruppo", { role: "group", "aria-label": nome }, h("span.tenue", nome), h("div.pulsanti", voci));
    const interruttore = (id, testo, attivo, cambia, lungo) => h("button", { type: "button", "data-id": id, "aria-pressed": String(attivo), "aria-label": lungo, onclick: () => salva(cambia(), `[data-id="${id}"]`) }, testo);
    const scambia = (lista, v) => (lista.includes(v) ? lista.filter((x) => x !== v) : [...lista, v]);
    const durate = [...new Set([30, 45, 60, 75, 90, 120, 150, 180, 240, 300, Math.round(p.durata_max_s / 60)])].sort((a, b) => a - b);
    const tendina = (id, etichetta, voci, attuale, cambia) => h("label.gruppo", h("span.tenue", etichetta), h("select.campo", { "data-id": id, onchange: (e) => salva(cambia(e.target.value), `[data-id="${id}"]`) },
      voci.map(([v, t]) => h("option", { value: String(v), selected: String(v) === String(attuale) }, t))));
    scelteTue.replaceChildren(h("h2", "Le tue scelte"),
      gruppo("Giorni in cui puoi allenarti", GIORNI.map((g, i) => interruttore(`g${i}`, g, p.giorni.includes(i), () => ({ giorni: scambia(p.giorni, i) }), GIORNI_LUNGHI[i]))),
      gruppo("Sport", SPORT_COACH.map((s) => interruttore(`s-${s}`, SPORT[s], p.sport.includes(s), () => ({ sport: scambia(p.sport, s) })))),
      h("div.due",
        tendina("durata", "Durata massima di una seduta", durate.map((m) => [m * 60, durata(m * 60)]), p.durata_max_s, (v) => ({ durata_max_s: +v })),
        tendina("lungo", "Giorno dell'uscita lunga", [["", "Sceglie il coach"], ...p.giorni.map((i) => [i, maiuscola(GIORNI_LUNGHI[i])])], p.lungo ?? "", (v) => ({ lungo: v === "" ? null : +v }))),
      h("p.tenue.piccolo", p.dedotte ? (dati.svolte.length || dati.volumi.some((v) => v.durata_s) ? "Ricavate dalle ultime otto settimane. Ogni modifica si salva da sola." : "Un punto di partenza. Ogni modifica si salva da sola.")
        : ["Ogni modifica si salva da sola. ", h("button.testuale", { type: "button", onclick: async () => {
          const prima = dati.preferenze;
          try { await api("coach/preferenze", { metodo: "DELETE" }); } catch (errore) { return avviso(errore.message); }
          await carica(".scelte-tue [data-id]");
          conAnnulla("Preferenze ricavate di nuovo dai dati.", async () => { const { dedotte, ...x } = prima; await api("coach/preferenze", { metodo: "PUT", dati: x }); if (!segnale.aborted) await carica(); });
        } }, "Torna a quelle ricavate dai dati")]),
      h("div.azioni", h("button.bottone", { type: "button", onclick: () => parla(dati.conoscenza.stato === "completa" ? 6 : 0) }, dati.conoscenza.stato === "completa" ? "Rivedi tutte le risposte" : "Conosciamoci"), h("button.bottone", { type: "button", onclick: () => parla(1) }, "Cambia obiettivo"), h("button.bottone", { type: "button", onclick: () => copiaRiassunto().catch((e) => avviso(e.message)) }, "Parlane con Claude")));
  }

  await carica();
  if (params[0] === "conoscenza") await parla(0);
  if (params[0] === "scelte" && !regola.hidden && colloquio.hidden) { regola.open = true; regola.scrollIntoView({ block: "start" }); }
  attendiCalcoli(segnale, dati);
}
