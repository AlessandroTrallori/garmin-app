// Coach: la decisione di oggi, poi la settimana come una partitura (cinque righe = cinque zone).
import { api, approfondisci, avviso, coloreSport, comeData, data, h, isoGiorno, km, numero, numeroScritto, perche, scelte, SPORT, tempo } from "../comune.js";
import { conoscenza } from "./conoscenza.js";
import { campiDolore, finestra, racconta, scala } from "./diario.js";
import { attendiCalcoli } from "./forma.js";
import { soglia } from "./verdetto.js";
import { DISFA, minuscola, tr } from "../lingua.js";

export const titolo = tr("Coach");

// Il numero resta sulla stessa riga della sua unità.
export const unito = (t) => t.replace(/(\d) (?=(h|min)\b)/g, "$1\u00a0");

const GIORNI = [tr("lun"), tr("mar"), tr("mer"), tr("gio"), tr("ven"), tr("sab"), tr("dom")];
const GIORNI_LUNGHI = [tr("lunedì"), tr("martedì"), tr("mercoledì"), tr("giovedì"), tr("venerdì"), tr("sabato"), tr("domenica")];
const FIDUCIA = { bassa: tr("Affidabilità bassa"), media: tr("Affidabilità media"), buona: tr("Affidabilità buona") };
const STATI = { bene: tr("a posto"), neutro: tr("nella norma"), attenzione: tr("attenzione"), assente: tr("assente") };
const SPORT_COACH = ["corsa", "bici", "nuoto", "cammino", "forza"];

const piu = (d, n) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);
const lunedi = (d) => piu(d, -((d.getDay() + 6) % 7));
const maiuscola = (t) => t[0].toUpperCase() + t.slice(1);
const kmBrevi = (m) => km(m, m % 1000 ? 1 : 0);
const breve = (s) => {
  const m = Math.round(s / 60);
  return m < 60 ? `${m} min` : m % 60 ? `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, "0")}` : `${m / 60} h`;
};
/** 7200 -> «2 h», 4500 -> «1 h 15 min» */
const durata = (s) => breve(s).replace(/( h \d\d)$/, "$1 min");
const battiti = (z) => (z ? (z.fc_a != null ? `${numero(z.fc_da)}–${numero(z.fc_a)} bpm` : tr`da ${numero(z.fc_da)} bpm`) : null);

/** Avviso con «Annulla». */
function conAnnulla(testo, rimetti) {
  const riga = h("span", { style: { display: "flex", gap: "16px", alignItems: "center", justifyContent: "space-between" } }, testo,
    h("button.bottone", { type: "button", onclick: async (e) => { e.currentTarget.disabled = true; try { await rimetti(); } catch (x) { avviso(x.message); } riga.parentElement?.remove(); } }, DISFA));
  avviso(riga, 10000);
}

/** Profilo d'intensità: larghezza = tempo, altezza e colore = zona. `scala` = secondi che occupano tutta la larghezza. */
export function profilo(blocchi, { scala, sport, zone, zona, svolto = false, descrizione } = {}) {
  const totale = blocchi.reduce((t, b) => t + b.durata_s, 0);
  const el = h("div.profilo", { class: svolto ? "svolto" : null, role: "img", "aria-label": descrizione ?? riassumi(blocchi), style: { width: `${(100 * totale) / (scala || totale)}%` } },
    blocchi.map((b) => {
      // Per i tratti intensi valgono i battiti della seduta, più precisi di quelli della zona.
      const z = b.zona >= 3 && zona && !svolto ? { da: zona.fc_da, a: zona.fc_a } : b.zona && zone?.find((x) => x.zona === b.zona);
      const testo = [`${tempo(b.durata_s)} ${tr(b.testo)}`, b.zona ? `${b.zona >= 3 && zona && !svolto && zona.da !== zona.a ? tr`zone ${zona.da}–${zona.a}` : tr`zona ${b.zona}`}${z ? tr`, ${z.a != null ? `${numero(z.da)}–${numero(z.a)}` : tr`da ${numero(z.da)}`} bpm` : ""}` : null].filter(Boolean).join(" · ");
      return h("i", { class: b.zona ? `z${b.zona}` : "piano", "data-testo": testo,
        style: { flexGrow: String(b.durata_s), "--zona": String(b.zona ?? 1.6), "--colore": b.zona ? `var(--z${b.zona})` : coloreSport(sport) } });
    }));
  return el;
}
const riassumi = (blocchi) => blocchi.map((b) => `${durata(b.durata_s)} ${tr(b.testo)}${b.zona ? tr`, zona ${b.zona}` : ""}`).join("; ");

/** La scheda completa di una seduta: le sei parti, sempre nello stesso ordine. */
export function scheda(s) {
  const c = s.scheda;
  if (!c) return null;
  const parte = (nome, ...voci) => { const v = voci.flat().filter(Boolean).map(maiuscola); return v.length ? h("div", h("dt", nome), h("dd", v.length > 1 ? h("ul", v.map((t) => h("li", t))) : v[0])) : null; };
  const prova = (p) => [h("b", maiuscola(p.livello)), ". ", p.testo, p.fonte && [" ", p.url ? h("a", { href: p.url, target: "_blank", rel: "noopener" }, p.fonte) : `(${p.fonte})`, p.url && "."]];
  return h("div.scheda-seduta",
    h("dl.parti",
      parte(tr("Obiettivo"), c.obiettivo),
      parte(tr("Riscaldamento"), c.riscaldamento),
      h("div.centro", h("dt", s.tipo === "forza" ? tr("Esercizi") : tr("Parte centrale")), h("dd", c.esercizi.length ? h("ol.esercizi", c.esercizi.map((e) => h("li", h("b", e.nome), h("span.dose", `${e.serie} × ${e.ripetizioni}`), h("span.tenue", e.come)))) : c.centrale.length > 1 ? h("ul", c.centrale.map((t) => h("li", maiuscola(t)))) : maiuscola(c.centrale[0]))),
      parte(tr("Recuperi"), c.recuperi), parte(tr("Defaticamento"), c.defaticamento), parte(tr("Consigli"), c.consigli)),
    h("div.quanto-forte", c.intensita.map((v) => h("div", h("span.tenue", v.nome), h("b", v.valore), h("span.tenue.piccolo", v.nota)))),
    h("p.scala-giu", h("b", tr("Se è troppo: ")), `${c.piu_facile}. `, h("b", tr("Se è poco: ")), `${c.piu_difficile}.`),
    c.dopo && h("details", h("summary", c.dopo.titolo), h("ul", c.dopo.voci.map((t) => h("li", t))), h("p.tenue.piccolo", prova(c.dopo.prova))),
    h("details", h("summary", tr("Perché funziona")), h("p", c.adattamento), h("p.tenue", prova(c.prova))));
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
  const decisione = h("section.decisione"), settimana = h("section.settimana", { "aria-live": "off" }), ragioni = h("section.ragioni"), gara = h("div.gara"), scelteTue = h("div.scelte-tue"), riquadroSoglia = h("section.la-soglia");
  const pianoIntero = h("section.piano-intero");
  const perchePiano = approfondisci(tr("Perché questo piano"), tr("La strada verso l'obiettivo, il volume e che cosa sta cambiando"), strada, ragioni);
  const regola = approfondisci(tr("Regola il piano"), tr("Giorni, sport, durata, obiettivo, gare e soglia"), h("section.coppia", scelteTue, gara), riquadroSoglia);
  const parti = [decisione, settimana, pianoIntero, dialogo, h("div.altro", regola, perchePiano)];
  el.append(colloquio, ...parti,
    h("p.tenue.piccolo.avvertenza", tr("Il coach applica regole generali ai tuoi dati: non è un parere medico. In caso di dolore o malessere, fermati e senti un medico.")));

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
    disegnaDecisione(); disegnaSettimana(); disegnaPiano(); disegnaDialogo(); disegnaStrada(); disegnaRagioni(); disegnaGara(); disegnaPreferenze(); soglia(riquadroSoglia, () => carica(), segnale);
    if (fuoco) el.querySelector(fuoco)?.focus({ preventScroll: true });
  }

  // --- Oggi -------------------------------------------------------------------

  function disegnaDecisione() {
    const o = dati.oggi, s = o.seduta;
    decisione.className = `decisione ${o.consiglio}${o.fatto ? tr(" fatto") : ""}`;
    decisione.replaceChildren(
      h("div.verdetto",
        h("p.quando", maiuscola(data(o.data, { weekday: "long", day: "numeric", month: "long" }))),
        h("h1", unito(o.titolo)),
        h("div.motivi", o.perche.map((t) => h("p", t))),
        o.fatto && o.attivita_id && h("a.vai", { href: `#/attivita/${o.attivita_id}` }, tr("Vedi l'attività"))),
      h("div.lato",
        s?.struttura?.length ? suggerimento(s) : null,
        h("div.segnali", h("h2", tr("I segnali di oggi"), perche("coach_segnali")),
          h("ul", dati.segnali.map((v) => h("li", { class: v.stato }, h("i", { "aria-hidden": "true" }), h("span", h("span.nascosto", `${STATI[v.stato]}: `), v.testo)))))));
  }

  function suggerimento(s) {
    const scatola = h("div.suggerimento",
      h("div.righe", profilo(s.struttura, { sport: s.sport, zone: dati.zone[s.sport], zona: s.zona })),
      h("p.dettaglio", maiuscola(s.dettaglio), "."),
      s.scheda ? h("button.bottone", { type: "button", onclick: () => apriScheda(s) }, tr("Apri la seduta completa")) : h("dl", s.zona && h("div", h("dt", tr("Battito")), h("dd", battiti(s.zona), h("span.tenue", s.zona.da === s.zona.a ? tr` zona ${s.zona.da}` : tr` zone ${s.zona.da}–${s.zona.a}`))),
        h("div", h("dt", tr("Sforzo")), h("dd", s.sensazione))));
    conFumetto(scatola);
    return scatola;
  }

  function apriScheda(s) {
    const f = h("dialog.p-coach.finestra.larga", { "aria-label": s.titolo, onclose: () => f.remove(), onmousedown: (e) => e.target === f && f.close() }, h("h2", s.titolo), h("p.tenue", `${durata(s.durata_s)}. ${s.perche}`), scheda(s), h("div.azioni", mandabile(s) && h("button.bottone", { type: "button", onclick: () => { f.close(); apriOrologio(s); } }, tr("Manda all'orologio")), h("button.bottone", { type: "button", onclick: () => f.close() }, tr("Chiudi"))));
    document.body.append(f);
    f.showModal();
  }

  // --- Parliamone ----------------------------------------------------------------

  const salvato = async (testo, annulla) => { aperte.clear(); await carica(); if (annulla) conAnnulla(testo, async () => { await annulla(); if (!segnale.aborted) await carica(); }); else avviso(testo); };

  function disegnaDialogo() {
    const x = dati.diario, st = dati.stato, ultima = x.ultime[0];
    const voce = st?.fermo ?? (st?.avvisi.length ? st.avvisi.join(" ") : ultima && ultima.data >= isoGiorno(piu(new Date(), -4)) ? `${ultima.nome}: ${ultima.testo}` : null);
    dialogo.replaceChildren(
      h("div.racconti", h("h2", x.da_raccontare.length ? tr("Com'è andata?") : tr("Il tuo diario"), perche("coach_diario")),
        x.da_raccontare.length > 0 && h("ul.da-dire", x.da_raccontare.map((r) => h("li", h("div", h("b", r.nome), h("span.tenue", [data(r.data, { weekday: "long", day: "numeric", month: "short" }), r.durata_s && durata(r.durata_s), r.distanza_m && kmBrevi(r.distanza_m)].filter(Boolean).join(", "))), h("button.bottone", { type: "button", onclick: () => narra(r) }, tr("Racconta"))))),
        voce && h("p.voce-coach", voce),
        st?.serve_medico && h("button.bottone", { type: "button", onclick: viaLibera }, tr("Un medico mi ha dato il via libera")),
        !x.da_raccontare.length && !voce && h("p.tenue", x.ultime.length ? tr("Tutto raccontato. Alla prossima seduta.") : tr("Dopo ogni allenamento ti chiedo quanto è stato duro e come stavi: è ciò che l'orologio non sa.")),
        x.ultime.length > 0 && h("details.storia", h("summary", tr("Le ultime sedute raccontate")), h("ul", x.ultime.map((v) => h("li", h("button.testuale", { type: "button", onclick: () => narra({ id: v.attivita_id, nome: v.nome }) }, `${data(v.data, { day: "numeric", month: "short" })}, ${v.nome}`), h("span.tenue", ` ${v.testo}`)))))),
      h("div.richieste", h("h2", tr("È cambiato qualcosa?")),
        dati.sento && h("p.voce-coach", descriviOggi(dati.sento), " ", h("button.testuale", { type: "button", onclick: async () => { const v = dati.sento; await api("coach/oggi", { metodo: "DELETE" }); await salvato(tr("Tolto."), () => api("coach/oggi", { metodo: "PUT", dati: v })); } }, tr("Togli"))),
        dati.speciale && h("p.voce-coach", descriviSpeciale(dati.speciale), " ", h("button.testuale", { type: "button", onclick: () => cambiaSettimana(null) }, tr("Togli"))),
        h("div.pulsanti", [[tr("Come mi sento oggi"), oggiSto], [tr("Oggi ho poco tempo"), pocoOggi], [tr("Questa settimana ho poco tempo"), pocaSettimana], [tr("Mi serve una settimana leggera"), () => cambiaSettimana({ leggera: true })], [tr("Cambio i giorni di questa settimana"), altriGiorni]].map(([t, f]) => h("button", { type: "button", onclick: () => Promise.resolve(f()).catch((e) => avviso(e.message)) }, t)))));
  }

  const narra = (r) => racconta(r, async (esito) => { await salvato(esito ? tr("Raccontata: ne tengo conto.") : tr("Racconto cancellato.")); });
  const ENERGIE = [[1, tr("A pezzi")], [2, tr("Poche energie")], [3, tr("Così così")], [4, tr("Bene")], [5, tr("Alla grande")]];
  const descriviOggi = (v) => [tr("Per oggi so che"), [v.sintomi && tr("hai avuto un sintomo da far vedere"), v.energia && tr`ti senti: ${ENERGIE[v.energia - 1][1].toLowerCase()}`, v.dolore != null && (v.dolore ? tr`il dolore è ${v.dolore} su 10` : tr("non hai dolore")), v.tempo_max_s && tr`hai ${durata(v.tempo_max_s)}`].filter(Boolean).join(", ")].join(" ") + ".";
  const descriviSpeciale = (v) => [tr("Questa settimana:"), [v.leggera && tr("leggera"), v.ore_max_s && tr`al massimo ${durata(v.ore_max_s)}`, v.giorni && tr`solo ${v.giorni.map((i) => GIORNI[i]).join(", ")}`].filter(Boolean).join("; ")].join(" ") + ".";
  const salvaOggi = async (cambio) => { const prima = dati.sento; await api("coach/oggi", { metodo: "PUT", dati: { ...prima, ...cambio } }); await salvato(tr("Fatto: la giornata si è adattata."), () => (prima ? api("coach/oggi", { metodo: "PUT", dati: prima }) : api("coach/oggi", { metodo: "DELETE" }))); };

  async function oggiSto() {
    const { fastidi } = (await api("coach/atleta")).elenchi, x = { energia: null, dolore: null, dove: null, sintomi: false, ...dati.sento };
    finestra(tr("Come ti senti oggi?"), [h("fieldset", h("legend", tr("Energie")), scala(ENERGIE, x.energia, (v) => { x.energia = v; }, tr("Energie di oggi"))), ...campiDolore(x, fastidi)], tr("Salva"), async () => {
      if (x.energia == null && x.dolore == null && !x.sintomi) throw new Error(tr("Rispondi ad almeno una domanda."));
      await salvaOggi(x);
    });
  }
  function viaLibera() {
    finestra(tr("Hai il parere di un medico?"), [h("p", tr("Conferma solo se un medico ha valutato il sintomo o la condizione e ti ha detto che puoi allenarti. Riparto con calma."))], tr("Sì, posso riprendere"), async () => { await api("coach/via_libera", { metodo: "POST", dati: {} }); await salvato(tr("Bene. Si riparte con calma.")); });
  }
  function pocoOggi() {
    let v = dati.sento?.tempo_max_s ?? null;
    finestra(tr("Quanto tempo hai oggi?"), [scala([10, 20, 30, 45, 60].map((m) => [m * 60, `${m} min`]), v, (x) => { v = x; }, tr("Tempo di oggi")), h("p.tenue", tr("La seduta si accorcia. Ciò che resta fuori non si recupera domani."))], tr("Adatta"), async () => { if (!v) throw new Error(tr("Scegli quanti minuti hai.")); await salvaOggi({ tempo_max_s: v }); });
  }
  async function cambiaSettimana(x) {
    const prima = dati.speciale, scrivi = (v) => api("coach/settimana", { metodo: "PUT", dati: { settimana: dati.settimana.inizio, ...(v ?? {}) } });
    await scrivi(x && { ...prima, ...x });
    await salvato(x ? tr("Fatto: la settimana si è adattata.") : tr("La settimana torna com'era."), () => scrivi(prima));
  }
  function pocaSettimana() {
    let v = dati.speciale?.ore_max_s ?? null;
    finestra(tr("Quanto tempo hai in tutta la settimana?"), [scala([1, 1.5, 2, 3, 4, 5].map((o) => [o * 3600, durata(o * 3600)]), v, (x) => { v = x; }, tr("Tempo della settimana")), h("p.tenue", tr("Tengo le sedute che contano di più e accorcio il resto. La settimana dopo non si raddoppia."))], tr("Adatta"), async () => { if (!v) throw new Error(tr("Scegli quanto tempo hai.")); await cambiaSettimana({ ore_max_s: v }); });
  }
  function altriGiorni() {
    const scelti = new Set(dati.speciale?.giorni ?? dati.preferenze.giorni);
    finestra(tr("In quali giorni puoi, questa settimana?"), [h("div.scala", GIORNI.map((g, i) => h("button", { type: "button", "aria-label": GIORNI_LUNGHI[i], "aria-pressed": String(scelti.has(i)), onclick: (e) => { scelti.has(i) ? scelti.delete(i) : scelti.add(i); e.currentTarget.setAttribute("aria-pressed", String(scelti.has(i))); } }, g))), h("p.tenue", tr("Vale solo per questa settimana."))], tr("Adatta"), async () => { if (!scelti.size) throw new Error(tr("Scegli almeno un giorno.")); await cambiaSettimana({ giorni: [...scelti].sort((a, b) => a - b) }); });
  }

  // --- La strada verso l'obiettivo e i progressi -----------------------------------------

  function disegnaStrada() {
    const p = dati.percorso, pr = dati.progressi;
    strada.replaceChildren(
      p ? h("div.percorso", h("h2", tr("La strada"), perche("coach_percorso")), h("p.meta-grande", p.obiettivo), h("p.tenue", tr`Settimana ${numero(p.settimana)}${p.settimane ? tr` di ${numero(p.settimane)}` : ""}${p.breve ? tr`. A breve: ${p.breve}` : ""}`),
        h("ol.fasi", p.fasi.map((f) => h("li", { class: f.stato }, h("b", f.nome), h("span", f.testo), f.meta != null && f.stato !== "dopo" && [h("span.progresso", { "aria-hidden": "true" }, h("i", { style: { width: `${Math.min(100, (100 * f.valore) / f.meta)}%` } })), h("span.tenue.piccolo", `${numero(f.valore)}${/ 3$/.test(f.unita) ? "" : tr` su ${numero(f.meta)}`} ${f.unita}`)]))),
        p.in_scadenza && h("p.voce-coach", tr("Il tempo che ti eri dato è quasi finito: guardiamo com'è andata e scegliamo il prossimo obiettivo. "), h("button.testuale", { type: "button", onclick: () => parla(1) }, tr("Parliamone"))))
        : h("div.percorso", h("h2", tr("La strada")), h("p.tenue", tr("Non ci siamo ancora presentati: con poche domande il coach può darti un obiettivo, un percorso e sedute su misura.")), h("button.bottone.primario", { type: "button", onclick: () => parla(0) }, tr("Conosciamoci"))),
      h("div.progressi", h("h2", tr("Che cosa sta cambiando")), h("p.tenue", pr.motivo ?? tr("Ultime 4 settimane contro le 4 precedenti.")),
        pr.voci.length > 0 && h("table", h("thead", h("tr", h("th", ""), h("th", tr("Prima")), h("th", tr("Adesso")))), h("tbody", pr.voci.map((v) => h("tr", h("td", { title: v.nota || null }, v.nome), h("td.tenue", v.prima), h("td", { class: v.esito }, v.adesso, h("span.nascosto", ` (${tr(v.esito)})`)))))),
        pr.voci.some((v) => v.nota) && h("p.tenue.piccolo", pr.voci.find((v) => v.nota).nota)));
  }

  async function copiaRiassunto() {
    let personali = false;
    const area = h("textarea.campo", { rows: 12, readonly: true, "aria-label": tr("Riassunto") }), leggi = async () => { area.value = (await api(`coach/riassunto?personali=${personali ? "si" : "no"}`)).testo; };
    await leggi();
    finestra(tr("Parlane con Claude"), [h("p", tr("Qui dentro il coach segue regole e non conversa liberamente. Se vuoi ragionarci a parole, copia questo riassunto e incollalo in una chat con Claude.")),
      h("p.tenue", tr("L'app non manda niente: decidi tu. Una volta incollato, però, il testo esce da questo telefono.")), area,
      h("label.spunta", h("input", { type: "checkbox", onchange: (e) => { personali = e.target.checked; leggi().catch((x) => avviso(x.message)); } }), h("span", tr("Aggiungi età, zone da proteggere e dolori segnalati")))],
    tr("Copia il testo"), async () => { try { await navigator.clipboard.writeText(area.value); } catch { area.select(); throw new Error(tr("Il browser non mi lascia copiare: il testo è selezionato, premi Comando e C.")); } avviso(tr("Copiato.")); });
  }

  // --- Il piano intero ------------------------------------------------------------

  /** Una riga per settimana e una colonna per giorno: si vede dove portano le sedute, non solo la prossima. */
  async function disegnaPiano() {
    let p;
    try { p = await api("coach/piano", { segnale }); } catch (errore) { if (errore.name !== "AbortError") pianoIntero.replaceChildren(h("h2.titolo", tr("Il tuo piano")), h("p.tenue", errore.message)); return; }
    if (segnale.aborted) return;
    const righe = p.settimane, ferma = righe[0].fermo, ultima = righe.at(-1);
    const ore = (x) => breve(x.durata_s), massimo = Math.max(3600, ...righe.flatMap((x) => x.sedute.map((s) => s.durata_s)));
    const barra = (s) => h(`i${s.dura ? ".dura" : ""}`, { class: s.stato, title: `${s.titolo}, ${durata(s.durata_s)}`, style: { height: `${Math.max(18, (100 * s.durata_s) / massimo)}%`, "--colore": coloreSport(s.sport) } });
    const riga = (x) => {
      const primo = comeData(x.inizio), quante = x.sedute.length, dure = x.sedute.filter((s) => s.dura).length, tipo = x.inizio_dolce ? tr("Inizio dolce") : { costruzione: tr("Costruzione"), scarico: tr("Scarico"), ripresa: tr("Ripresa"), avvicinamento: tr("Verso la gara"), gara: tr("Gara") }[x.tipo];
      return h("li", h("button", { type: "button", "aria-current": x.inizio === dati.settimana.inizio ? "true" : null, "aria-label": tr`Settimana del ${data(x.inizio, { day: "numeric", month: "long" })}, ${tipo}: ${quante} ${quante === 1 ? tr("seduta") : tr("sedute")}, ${durata(x.durata_s)}${dure ? tr`, ${dure} intense` : ""}`,
        onclick: () => { richiesta = x.inizio; aperte.clear(); carica().then(() => settimana.scrollIntoView({ block: "start" })); } },
      h("span.quando", h("b", data(x.inizio, { day: "numeric", month: "short" })), h("span.tenue", x.gara ?? (x.tipo === "costruzione" && x.sedute.find((s) => s.dura)?.titolo || tipo))),
      h("span.giorni", { "aria-hidden": "true" }, Array.from({ length: 7 }, (_, i) => { const g = isoGiorno(piu(primo, i)); return h("span", x.sedute.filter((s) => s.data === g).map(barra)); })),
      h("span.conto", h("b", ore(x)), h("span.tenue", `${quante} ${quante === 1 ? tr("seduta") : tr("sedute")}`))));
    };
    pianoIntero.replaceChildren(
      h("h2.titolo", p.obiettivo ? tr`Il tuo piano: ${minuscola(p.obiettivo)}` : tr("Il tuo piano")),
      ...(ferma ? [h("p", tr("Il piano è in pausa.")), h("p.tenue", ferma)] : [
        h("p", tr`${righe.length} settimane, fino al ${data(isoGiorno(piu(comeData(ultima.inizio), 6)), { day: "numeric", month: "long" })}. Tocca una settimana per vedere le sedute.`),
        ...(p.obiettivo ? [] : [h("p.tenue", tr("Per ora viene solo dalle tue abitudini. "), h("button.testuale", { type: "button", onclick: () => parla(0) }, tr("Rispondi alle domande")), tr(" per averlo su misura."))]),
        ...(p.partenza.length ? [h("p.partenza", p.partenza.join(" "))] : []),
        ...p.suggerimenti.map((x) => h("p.voce-coach", x.testo, " ", h("button.testuale", { type: "button", onclick: () => parla(x.passo) }, tr("Cambia")))),
        h("div.griglia-piano", h("div.capo", { "aria-hidden": "true" }, h("span"), h("span.giorni", GIORNI.map((g) => h("span", g))), h("span")), h("ol", righe.flatMap((x, i) => [...(x.fase && x.fase.nome !== righe[i - 1]?.fase?.nome ? [h("li.fase", h("b", x.fase.nome), h("span.tenue", x.fase.scopo))] : []), riga(x)]))),
        h("p.tenue.piccolo", tr("Barra più alta: seduta più lunga. Colore pieno: seduta intensa. Le settimane lontane sono una previsione e cambiano con ciò che fai e racconti. Nel calendario entra solo ciò che confermi con «Metti nel calendario»."))]));
  }

  // --- La settimana -------------------------------------------------------------

  function disegnaSettimana() {
    const w = dati.settimana, primo = comeData(w.inizio), oggi = isoGiorno(new Date());
    const tipo = w.fermo ? tr("in pausa") : w.inizio_dolce ? tr("un inizio dolce") : { costruzione: tr("si costruisce"), scarico: tr("più leggera, per recuperare"), ripresa: tr("si riprende con calma"), avvicinamento: tr("verso la gara"), gara: tr("la settimana della gara") }[w.tipo];
    const nome = oggi >= w.inizio && oggi <= w.fine ? tr("Questa settimana") : tr`Settimana del ${data(w.inizio, { day: "numeric", month: "long" })}`;
    const vai = (n) => { richiesta = isoGiorno(piu(primo, 7 * n)); aperte.clear(); return carica(n < 0 ? ".freccia.prima" : ".freccia.dopo"); };
    const proposte = dati.sedute.filter((s) => s.stato === "proposta"), delCoach = dati.sedute.filter((s) => s.stato === "in_calendario" || s.stato === "saltata");
    const giorni = Array.from({ length: 7 }, (_, i) => isoGiorno(piu(primo, i)));
    const durate = [...dati.sedute.map((s) => s.durata_s), ...dati.svolte.map((r) => r.durata_s ?? 0), ...dati.a_mano.map((p) => p.durata_s ?? 0)];
    // Scala comune a tutta la settimana, arrotondata alla mezz'ora: i giorni si confrontano a occhio.
    const scala = Math.max(3600, Math.ceil(Math.max(0, ...durate) / 1800) * 1800);
    const partitura = h("div.partitura", giorni.map((g) => rigaGiorno(g, oggi, scala)), righello(scala));
    conFumetto(partitura);
    settimana.replaceChildren(
      h("header.testa", h("div", h("h2.titolo", nome), h("p.tenue", `${data(w.inizio, { day: "numeric", month: "long" })} – ${data(w.fine, { day: "numeric", month: "long" })}, ${tipo}`, w.previsione && tr(", previsione se segui la settimana in corso"))),
        h("div.comandi",
          h("button.freccia.prima", { type: "button", "aria-label": tr("Settimana precedente"), disabled: w.inizio <= dati.limiti.prima, onclick: () => vai(-1) }, "‹"),
          h("button.bottone", { type: "button", onclick: () => { richiesta = isoGiorno(lunedi(new Date())); aperte.clear(); carica(); } }, tr("Questa settimana")),
          h("button.freccia.dopo", { type: "button", "aria-label": tr("Settimana successiva"), disabled: w.inizio >= dati.limiti.ultima, onclick: () => vai(1) }, "›"))),
      partitura,
      h("footer.sotto",
        legenda(),
        h("div.azioni",
          delCoach.length > 0 && !w.passata && h("button.bottone", { type: "button", onclick: togliTutte }, tr("Togli dal calendario")),
          proposte.length > 0 && h("button.bottone.primario.metti", { type: "button", onclick: (e) => metti(proposte.map((s) => s.chiave), e.currentTarget) },
            delCoach.length ? proposte.length > 1 ? tr`Metti nel calendario le altre ${proposte.length}` : tr("Metti nel calendario l'altra") : tr("Metti nel calendario")),
          [...proposte, ...delCoach].some(mandabile) && h("button.bottone", { type: "button", onclick: () => apriOrologio() }, tr("Manda all'orologio")),
          !proposte.length && delCoach.some((s) => s.stato === "in_calendario") && h("p.tenue", tr("Le sedute del coach sono nel "), h("a", { href: `#/calendario/${w.inizio.slice(0, 7)}` }, tr("calendario")), "."))));
  }

  function legenda() {
    const s = dati.preferenze.sport.find((x) => dati.zone[x]), zone = dati.zone[s];
    return h("ul.legenda", { "aria-label": tr("Zone di intensità") }, [1, 2, 3, 4, 5].map((z) => h("li", h("i", { style: { height: `${3 + z * 2.6}px`, background: `var(--z${z})` } }), tr`Zona ${z}`,
      zone && h("span.tenue", ` ${zone[z - 1].a != null ? `${numero(zone[z - 1].da)}–${numero(zone[z - 1].a)}` : tr`da ${numero(zone[z - 1].da)}`}`))), zone && h("li.tenue", tr("battiti al minuto"), perche("coach_intensita")), !zone && h("li.tenue", tr("senza battiti: mancano le zone"), perche("coach_intensita")));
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
      h("h3", h("abbr", { title: GIORNI_LUNGHI[i] }, GIORNI[i]), " ", h("b", String(comeData(g).getDate())), g === oggi && h("span.nascosto", tr(" oggi"))),
      h("div.voci", vuoto ? h("div.voce", h("div.righe"), h("div.testo", h("p.tenue", g < oggi ? tr("nessuna attività") : tr("riposo")))) : voci));
  }

  const voce = (classe, grafico, testo, sotto) => h("div.voce", { class: classe }, h("div.righe", grafico), h("div.testo", testo), sotto);

  const zoneSvolte = (r) => (r.zone?.some(Boolean) ? r.zone.map((s, i) => ({ testo: tr("in tutto"), durata_s: s, zona: i + 1 })).filter((b) => b.durata_s) : null);
  function rigaSvolta(r, scala, piano) {
    const zone = zoneSvolte(r), blocchi = zone ?? [{ testo: r.nome, durata_s: r.durata_s ?? 1200, zona: null }];
    return voce("fatta", profilo(blocchi, { scala, sport: r.sport, zone: dati.zone[r.sport], svolto: true, descrizione: zone ? tr`Tempo in ogni zona: ${riassumi(blocchi)}` : `${r.nome}, ${durata(r.durata_s)}` }),
      [h("p.nome", h("i.punto", { style: { "--colore": coloreSport(r.sport) } }), h("a", { href: `#/attivita/${r.id}` }, piano ?? r.nome)),
        h("p.tenue", [durata(r.durata_s), r.impegnativa ? tr("impegnativa") : null, piano ? tr("fatta come previsto") : tr("fatta")].filter(Boolean).join(", "))]);
  }

  function rigaMano(p, passata, scala) {
    const largo = p.durata_s ? `${(100 * p.durata_s) / scala}%` : "18%";
    return voce("a-mano", h("div.blocco-mano", { style: { width: largo, "--colore": coloreSport(p.sport) } }),
      [h("p.nome", h("i.punto", { style: { "--colore": coloreSport(p.sport) } }), p.titolo),
        h("p.tenue", [p.durata_s ? durata(p.durata_s) : p.distanza_m ? kmBrevi(p.distanza_m) : tr("durata non indicata"), passata ? tr("non svolto") : tr("scritto a mano")].join(", "))]);
  }

  const rigaGara = (x) => voce("di-gara", h("div.traguardo", { "aria-hidden": "true" }),
    [h("p.nome", x.nome), h("p.tenue", [tr("gara"), kmBrevi(x.distanza_m), x.tempo_obiettivo_s && tr`obiettivo ${tempo(x.tempo_obiettivo_s)}`].filter(Boolean).join(", "))]);

  function rigaSeduta(s, r, scala) {
    const aperta = aperte.has(s.chiave), id = `s-${s.chiave.replaceAll(".", "-")}`;
    const zone = r && zoneSvolte(r), stato = { proposta: null, in_calendario: tr("in calendario"), svolta: tr("fatta"), saltata: tr("saltata") }[s.stato];
    const blocchi = zone ?? (s.struttura.length ? s.struttura : [{ testo: s.titolo, durata_s: r?.durata_s ?? s.durata_s, zona: null }]);
    const sotto = h("div.spiega", { id, hidden: !aperta },
      s.perche && h("p", s.perche),
      s.scheda ? s.stato !== "svolta" && s.stato !== "saltata" && scheda(s) : s.dettaglio && h("p", maiuscola(s.dettaglio), "."),
      !s.scheda && h("p.tenue", [s.zona && tr`Battito ${battiti(s.zona)}`, s.tipo === "forza" ? s.sensazione : tr`Sforzo ${s.sensazione}`].filter(Boolean).join(". "), "."),
      r && h("p", h("a", { href: `#/attivita/${r.id}` }, tr`Vedi ${r.nome}`)),
      s.stato === "proposta" && h("button.bottone", { type: "button", onclick: (e) => metti([s.chiave], e.currentTarget) }, tr("Metti solo questa nel calendario")),
      s.altre_forme && h("button.bottone", { type: "button", onclick: async (e) => { e.currentTarget.disabled = true; try { await api("coach/altra_forma", { metodo: "POST", dati: { chiave: s.chiave } }); await carica(`[data-chiave="${s.chiave}"]`); } catch (x) { avviso(x.message); } } }, tr("Proponi un'altra forma")),
      s.stato === "in_calendario" && s.pianificato_id && h("button.bottone", { type: "button", onclick: () => togli({ id: s.pianificato_id }, tr`«${s.titolo}» tolta dal calendario.`) }, tr("Togli dal calendario")),
      mandabile(s) && h("button.bottone", { type: "button", onclick: () => apriOrologio(s) }, tr("Manda all'orologio")));
    const apri = h("button.apri", { type: "button", "aria-expanded": String(aperta), "aria-controls": id, "data-chiave": s.chiave, onclick: () => {
      const ora = sotto.hidden;
      sotto.hidden = !ora; apri.setAttribute("aria-expanded", String(ora));
      if (ora) aperte.add(s.chiave); else aperte.delete(s.chiave);
    } }, s.titolo);
    return voce(`seduta ${s.stato}`, profilo(blocchi, { scala, sport: s.sport, zone: dati.zone[s.sport], zona: s.zona, svolto: !!r, descrizione: r ? tr`Svolta: ${riassumi(blocchi)}` : undefined }),
      [h("p.nome", h("i.punto", { style: { "--colore": coloreSport(s.sport) } }), apri),
        h("p.tenue", [r ? tr`${durata(r.durata_s)} di ${durata(s.durata_s)} previsti` : durata(s.durata_s), s.facoltativa && !r && tr("facoltativa"), stato].filter(Boolean).join(", "))], sotto);
  }

  // --- L'orologio ------------------------------------------------------------------

  const mandabile = (s) => ["proposta", "in_calendario"].includes(s.stato) && s.data >= isoGiorno(new Date()) && (s.struttura.length > 0 || s.tipo === "forza");

  /** Senza fili attraverso Intervals.icu; il cavo resta come riserva, chiuso in fondo. Senza `sola` sono scelte tutte. */
  async function apriOrologio(sola) {
    const quale = sola ? isoGiorno(lunedi(comeData(sola.data))) : dati.settimana.inizio;
    let r;
    try { r = await api(`coach/orologio?settimana=${quale}`, { segnale }); } catch (errore) { if (errore.name !== "AbortError") avviso(errore.message); return; }
    if (!r.sedute.length) return avviso(tr("In questa settimana non ci sono sedute da mandare."));
    if (!r.garmin) return collegaOrologio(sola);
    const scelte = new Set(r.sedute.filter((s) => (sola ? s.chiave === sola.chiave : s.senza_fili)).map((s) => s.chiave));
    const corpo = (soloAria) => ({ settimana: quale, chiavi: r.sedute.filter((s) => scelte.has(s.chiave) && (!soloAria || s.senza_fili)).map((s) => s.chiave) });
    const nota = (s) => (!s.senza_fili ? tr("solo con il cavo: gli esercizi non passano senza fili") : r.inviate[s.chiave] ? tr`Garmin non l'ha accettata: ${r.inviate[s.chiave]}` : s.chiave in r.inviate ? tr("già mandata, si aggiorna") : s.presto ? tr("arriva all'orologio quando mancano meno di sette giorni") : null);
    const manca = { da_collegare: tr("Intervals.icu non è ancora collegato a Garmin: nelle sue impostazioni collega Garmin Connect e permetti gli allenamenti."), da_accendere: tr("Nelle impostazioni di Intervals.icu, scheda Connessioni, riquadro Garmin, accendi «Carica allenamenti pianificati»: senza, le sedute si fermano lì."), ignoto: r.errore }[r.garmin];
    const stato = h("p.orologio", { role: "status", class: manca ? null : "collegato" }, manca ?? tr("Collegato a Garmin, senza cavo."), manca && r.garmin !== "ignoto" && [" ", h("a", { href: "https://intervals.icu/settings", target: "_blank", rel: "noopener" }, tr("Apri le impostazioni"))]);
    const f = finestra(tr("Manda all'orologio"), [
      h("div.da-mandare", r.sedute.map((s) => h("label.spunta", h("input", { type: "checkbox", checked: scelte.has(s.chiave), onchange: (e) => { if (e.target.checked) scelte.add(s.chiave); else scelte.delete(s.chiave); cavo.cambia(); } }),
        h("span", h("b", s.titolo), h("span.tenue", [`${data(s.data, { weekday: "long", day: "numeric", month: "long" })}, ${durata(s.durata_s)}`, nota(s)].filter(Boolean).join(", ")))))),
      stato, h("p.tenue.piccolo", tr("Se il piano cambia, premi di nuovo «Manda»: le sedute si aggiornano e quelle non più previste vengono tolte."))],
    tr("Manda"), async () => {
      const x = corpo(true);
      if (!x.chiavi.length) throw new Error(scelte.size ? tr("La forza passa solo con il cavo: scegli anche un'altra seduta.") : tr("Scegli almeno una seduta."));
      const { mandate, garmin } = await api("coach/orologio", { metodo: "POST", dati: x });
      const fine = garmin === "pronto" ? tr("Tra qualche minuto apri Garmin Connect sul telefono e sincronizza: le trovi sull'orologio nel giorno giusto.") : tr("Sono su Intervals.icu, ma non ancora sull'orologio: manca il collegamento con Garmin.");
      avviso(`${mandate === 1 ? tr("Seduta mandata.") : tr`${mandate} sedute mandate.`} ${fine}`, 15000);
    });
    const cavo = conIlCavo(f, () => corpo(false));
    f.querySelector("form .azioni").before(cavo.el, h("p.piccolo", h("button.testuale", { type: "button", onclick: async () => {
      try { await api("coach/orologio/chiave", { metodo: "DELETE" }); f.close(); avviso(tr("Intervals.icu scollegato da questa app.")); } catch (errore) { avviso(errore.message); }
    } }, tr("Scollega Intervals.icu"))));
  }

  /** La prima volta: tre passi, uno solo dei quali dentro l'app. */
  function collegaOrologio(sola) {
    const chiave = h("input.campo", { type: "password", autocomplete: "off", spellcheck: "false" });
    const fuori = (indirizzo, t) => h("a", { href: indirizzo, target: "_blank", rel: "noopener" }, t);
    finestra(tr("Collega l'orologio, senza cavo"), [
      h("p", tr("Garmin accetta allenamenti solo da servizi autorizzati. Intervals.icu lo è ed è gratuito: riceve le sedute dall'app e le passa al tuo Garmin. Si fa una volta sola.")),
      h("ol.passi-orologio",
        h("li", tr("Crea un account su "), fuori("https://intervals.icu", "Intervals.icu"), "."),
        h("li", tr("Nelle sue "), fuori("https://intervals.icu/settings", tr("impostazioni")), tr(", scheda Connessioni, riquadro Garmin, accendi «Carica allenamenti pianificati» e dai il permesso a Garmin. Serve solo quello: attività e benessere puoi lasciarli spenti.")),
        h("li", tr("Sempre nelle impostazioni, ma nella prima scheda in alto, scorri in fondo fino a «Developer Settings»: copia la «API Key» e incollala qui."), h("label.voce-campo", h("span", tr("Chiave di Intervals.icu")), chiave))),
      h("p.tenue.piccolo", tr("A Intervals.icu l'app manda solo le sedute che scegli: giorno, titolo, durate e limiti di battito, con la frequenza di soglia se lì manca. La chiave resta su questo telefono."))],
    tr("Collega"), async () => {
      if (!chiave.value.trim()) { chiave.focus(); throw new Error(tr("Incolla prima la chiave.")); }
      await api("coach/orologio/chiave", { metodo: "PUT", dati: { chiave: chiave.value } });
      setTimeout(() => apriOrologio(sola));
    });
  }

  /** La riserva: l'orologio si può attaccare anche a finestra aperta. */
  function conIlCavo(f, corpo) {
    const stato = h("p.orologio", { role: "status" }), scarica = h("a", { download: "" }, tr("Scarica i file")), errore = h("p.errore", { role: "alert", hidden: true });
    const copia = h("button.bottone", { type: "button", disabled: true, onclick: async () => {
      errore.hidden = true; copia.disabled = true;
      try {
        const { mandate } = await api("coach/orologio/cavo", { metodo: "POST", dati: corpo() });
        f.close();
        avviso(mandate === 1 ? tr("Seduta copiata. Ora stacca il cavo: sull'orologio apri lo sport, poi Allenamento e Allenamenti.") : tr`${mandate} sedute copiate. Ora stacca il cavo: sull'orologio apri lo sport, poi Allenamento e Allenamenti.`, 15000);
      } catch (x) { errore.textContent = x.message; errore.hidden = false; copia.disabled = false; }
    } }, tr("Copia con il cavo"));
    const cambia = () => { const x = corpo(); scarica.hidden = !x.chiavi.length; scarica.href = `/api/coach/orologio/file?settimana=${x.settimana}${x.chiavi.map((k) => `&chiave=${encodeURIComponent(k)}`).join("")}`; };
    const guarda = async () => {
      if (!f.isConnected || segnale.aborted || !el.open) return;
      try {
        const { orologio } = await api("coach/orologio/cavo", { segnale });
        stato.classList.toggle("collegato", !!orologio); copia.disabled = !orologio;
        stato.textContent = orologio ? tr`Orologio collegato: ${orologio}.` : tr("Collega l'orologio al computer con il suo cavo e sbloccalo. Lo riconosco da solo.");
      } catch { /* si riprova al giro dopo */ }
      setTimeout(guarda, 3000);
    };
    const el = h("details.cavo", { ontoggle: () => el.open && guarda() }, h("summary", tr("Preferisci il cavo?")), stato,
      h("p.tenue", tr("Se non viene riconosciuto, prova un altro cavo e chiudi Garmin Express. Oppure copia i file a mano nella cartella GARMIN/NewFiles dell'orologio.")), errore, h("div.azioni", scarica, copia));
    cambia();
    return { el, cambia };
  }

  // --- Calendario -----------------------------------------------------------------

  async function metti(chiavi, bottone) {
    bottone.disabled = true;
    try {
      const { aggiunte } = await api("coach/calendario", { metodo: "POST", dati: { settimana: dati.settimana.inizio, chiavi } });
      await carica(chiavi.length === 1 ? `[data-chiave="${chiavi[0]}"]` : ".sotto .bottone");
      if (aggiunte.length) conAnnulla(aggiunte.length === 1 ? tr("Seduta messa nel calendario.") : tr`${aggiunte.length} sedute messe nel calendario.`, async () => {
        for (const id of aggiunte) await api("coach/calendario", { metodo: "DELETE", dati: { id } });
        if (!segnale.aborted) await carica();
      });
    } catch (errore) { avviso(errore.message); bottone.disabled = false; if (dati) carica(); }
  }
  async function togli(corpo, testo) {
    try {
      const { tolte } = await api("coach/calendario", { metodo: "DELETE", dati: corpo });
      await carica(".sotto .bottone");
      if (tolte.length) conAnnulla(testo ?? (tolte.length === 1 ? tr("Seduta tolta dal calendario.") : tr`${tolte.length} sedute tolte dal calendario.`), async () => {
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
      h("span.tenue", v.questa ? tr("questa") : data(v.inizio, { day: "numeric", month: "short" })));
    const questa = { questa: true, inizio: w.inizio, durata_s: totale, previsti_s: totale - fatto };
    ragioni.replaceChildren(
      h("div.volume", h("h2", tr("Il volume"), perche("coach_volume")),
        h("p.conto", h("span.numero", breve(fatto)), h("span.tenue", previsto ? tr`${fatto ? tr("fatti ") : ""}su ${durata(previsto)} ${w.passata ? tr("che il coach avrebbe proposto") : tr("previsti")}` : tr("in questa settimana")),
          w.forza_s > 0 && h("span.tenue", tr`, più ${durata(w.forza_s)} di forza`)),
        w.svolto.carico != null && w.obiettivo.carico != null && fatto > 0 && h("p.tenue", tr`Carico ${numero(w.svolto.carico)} su ${numero(w.obiettivo.carico)} previsti.`, perche("carico")),
        massimo > 1 && dati.volumi.some((v) => v.durata_s) && [h("ol.colonne", { "aria-label": tr("Tempo per settimana") }, [...dati.volumi, questa].map(colonna)),
        h("p.tenue.piccolo.chiave", h("i"), tr("fatto"), h("i.previsto"), tr("previsto"))]),
      h("div.motivazioni", h("h2", tr("Perché così"), perche("coach")),
        h("ul", w.perche.map((t) => h("li", t))),
        h("h3", FIDUCIA[a.livello], perche("coach_affidabilita")),
        h("ul.tenue", a.motivi.map((t) => h("li", t)))));
  }

  // --- Gara -----------------------------------------------------------------------------

  function disegnaGara() {
    const x = dati.gara;
    gara.replaceChildren(h("h2", tr("Prossima gara"), perche("coach_gara")),
      ...(x ? [
        h("p.conto-gara", h("span.numerone", x.giorni_mancanti ? numero(x.giorni_mancanti) : tr("Oggi")), x.giorni_mancanti > 0 && h("span.tenue", x.giorni_mancanti === 1 ? tr("giorno") : tr("giorni"))),
        h("p.nome-gara", x.nome),
        h("p.tenue", [data(x.data, { weekday: "long", day: "numeric", month: "long", year: "numeric" }), kmBrevi(x.distanza_m), x.dislivello_m ? tr`${numero(x.dislivello_m)} m di salita` : null, x.tempo_obiettivo_s && tr`obiettivo ${tempo(x.tempo_obiettivo_s)}`].filter(Boolean).join(", ")),
        h("div.azioni", x.giorni_mancanti > 6 && h("button.bottone", { type: "button", onclick: () => { richiesta = isoGiorno(lunedi(comeData(x.data))); aperte.clear(); carica().then(() => settimana.scrollIntoView({ block: "start" })); }, disabled: isoGiorno(lunedi(comeData(x.data))) > dati.limiti.ultima }, tr("Vedi quella settimana")),
          h("button.bottone", { type: "button", onclick: finestraGara }, tr("Aggiungi un'altra")),
          h("button.bottone", { type: "button", onclick: () => eliminaGara(x) }, tr("Elimina"))),
      ] : [h("p.tenue", tr("Nessuna gara in programma. Con una data, il coach riduce il volume al momento giusto e lascia riposo prima e dopo.")),
        h("button.bottone", { type: "button", onclick: finestraGara }, tr("Aggiungi una gara"))]));
  }

  async function eliminaGara(x) {
    try { await api(`gare/${x.id}`, { metodo: "DELETE" }); } catch (errore) { return avviso(errore.message); }
    await carica(".gara .bottone");
    const { data: giorno, nome, distanza_m, dislivello_m, tempo_obiettivo_s } = x;
    conAnnulla(tr`«${x.nome}» eliminata.`, async () => {
      await api("gare", { metodo: "POST", dati: { data: giorno, nome, distanza_m, dislivello_m, tempo_obiettivo_s, ripristina: true } });
      if (!segnale.aborted) await carica();
    });
  }

  function finestraGara() {
    const torna = document.activeElement, campo = (etichetta, controllo, nota) => h("label.voce-campo", h("span", etichetta), controllo, nota && h("span.piccolo", nota));
    const nome = h("input.campo", { type: "text", maxlength: "120", autocomplete: "off", placeholder: tr("Per esempio: mezza di primavera") });
    const giorno = h("input.campo", { type: "date", min: isoGiorno(new Date()) });
    const distanza = h("input.campo", { type: "text", inputmode: "decimal", autocomplete: "off" }), salita = h("input.campo", { type: "text", inputmode: "numeric", autocomplete: "off" });
    const obiettivo = h("input.campo", { type: "text", autocomplete: "off", placeholder: "1:45:00" });
    const errore = h("p.errore", { role: "alert", hidden: true }), invio = h("button.bottone.primario", { type: "submit" }, tr("Aggiungi"));
    const sbaglia = (input, testo) => { input.focus(); throw new Error(testo); };
    const cifra = (input, testo) => { if (!input.value.trim()) return null; const v = numeroScritto(input.value); return v >= 0 ? v : sbaglia(input, testo); };
    const finestra = h("dialog.p-coach.finestra", { "aria-label": tr("Nuova gara"), onclose: () => { finestra.remove(); (torna?.isConnected ? torna : gara.querySelector(".bottone"))?.focus(); }, onmousedown: (e) => e.target === finestra && finestra.close() },
      h("h2", tr("Nuova gara")),
      h("form", { novalidate: true, onsubmit: async (e) => {
        e.preventDefault();
        errore.hidden = true; invio.disabled = true;
        try {
          if (!nome.value.trim()) sbaglia(nome, tr("Scrivi il nome della gara."));
          if (!giorno.value) sbaglia(giorno, tr("Scegli il giorno della gara."));
          const k = cifra(distanza, tr("La distanza: scrivi i chilometri, per esempio 21,1."));
          if (!k) sbaglia(distanza, tr("Scrivi la distanza in chilometri, per esempio 21,1."));
          const t = obiettivo.value.trim();
          if (t && !/^(\d{1,2}:)?\d{1,3}:\d{2}$/.test(t)) sbaglia(obiettivo, tr("Il tempo: scrivi ore:minuti:secondi, per esempio 1:45:00, oppure minuti:secondi."));
          await api("gare", { metodo: "POST", dati: { nome: nome.value.trim(), data: giorno.value, distanza_m: Math.round(k * 10000) / 10, dislivello_m: cifra(salita, tr("Il dislivello: scrivi i metri di salita.")), tempo_obiettivo_s: t ? t.split(":").reduce((s, x) => s * 60 + +x, 0) || null : null } });
          finestra.close();
          await carica(".gara .bottone");
        } catch (x) { errore.textContent = x.message; errore.hidden = false; } finally { invio.disabled = false; }
      } },
      campo(tr("Nome"), nome), h("div.due", campo(tr("Giorno"), giorno), campo(tr("Chilometri"), distanza)),
      h("div.due", campo(tr("Salita in metri, se la sai"), salita), campo(tr("Tempo obiettivo, se ne hai uno"), obiettivo)),
      h("div", scelte([[5, "5 km"], [10, "10 km"], [21.0975, tr("Mezza")], [42.195, tr("Maratona")]], null, (v) => { distanza.value = numero(v, v % 1 ? (v > 30 ? 3 : 4) : 0); }, tr("Distanze comuni"))),
      errore, h("div.azioni", h("button.bottone", { type: "button", onclick: () => finestra.close() }, tr("Chiudi")), invio)));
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
        if (!nuove.giorni.length) throw new Error(tr("Lascia almeno un giorno in cui puoi allenarti."));
        if (!nuove.sport.some((s) => s !== "forza")) throw new Error(tr("Lascia almeno uno tra corsa, bici, nuoto e cammino."));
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
    scelteTue.replaceChildren(h("h2", tr("Le tue scelte")),
      gruppo(tr("Giorni in cui puoi allenarti"), GIORNI.map((g, i) => interruttore(`g${i}`, g, p.giorni.includes(i), () => ({ giorni: scambia(p.giorni, i) }), GIORNI_LUNGHI[i]))),
      gruppo(tr("Sport"), SPORT_COACH.map((s) => interruttore(`s-${s}`, SPORT[s], p.sport.includes(s), () => ({ sport: scambia(p.sport, s) })))),
      h("div.due",
        tendina("durata", tr("Durata massima di una seduta"), durate.map((m) => [m * 60, durata(m * 60)]), p.durata_max_s, (v) => ({ durata_max_s: +v })),
        tendina("lungo", tr("Giorno dell'uscita lunga"), [["", tr("Sceglie il coach")], ...p.giorni.map((i) => [i, maiuscola(GIORNI_LUNGHI[i])])], p.lungo ?? "", (v) => ({ lungo: v === "" ? null : +v }))),
      h("p.tenue.piccolo", p.dedotte ? (dati.svolte.length || dati.volumi.some((v) => v.durata_s) ? tr("Ricavate dalle ultime otto settimane. Ogni modifica si salva da sola.") : tr("Un punto di partenza. Ogni modifica si salva da sola."))
        : [tr("Ogni modifica si salva da sola. "), h("button.testuale", { type: "button", onclick: async () => {
          const prima = dati.preferenze;
          try { await api("coach/preferenze", { metodo: "DELETE" }); } catch (errore) { return avviso(errore.message); }
          await carica(".scelte-tue [data-id]");
          conAnnulla(tr("Preferenze ricavate di nuovo dai dati."), async () => { const { dedotte, ...x } = prima; await api("coach/preferenze", { metodo: "PUT", dati: x }); if (!segnale.aborted) await carica(); });
        } }, tr("Torna a quelle ricavate dai dati"))]),
      h("div.azioni", h("button.bottone", { type: "button", onclick: () => parla(dati.conoscenza.stato === "completa" ? 6 : 0) }, dati.conoscenza.stato === "completa" ? tr("Rivedi tutte le risposte") : tr("Conosciamoci")), h("button.bottone", { type: "button", onclick: () => parla(1) }, tr("Cambia obiettivo")), h("button.bottone", { type: "button", onclick: () => copiaRiassunto().catch((e) => avviso(e.message)) }, tr("Parlane con Claude"))));
  }

  await carica();
  if (params[0] === "conoscenza") await parla(0);
  if (params[0] === "scelte" && !regola.hidden && colloquio.hidden) { regola.open = true; regola.scrollIntoView({ block: "start" }); }
  attendiCalcoli(segnale, dati);
}
