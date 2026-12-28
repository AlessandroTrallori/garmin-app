// La prima conoscenza: il coach fa poche domande per volta, poi dice che cosa ne pensa. Usata da coach.js.
import { api, avviso, coloreSport, h, numero, scelte, SPORT } from "../comune.js";

const GIORNI = ["lun", "mar", "mer", "gio", "ven", "sab", "dom"];
const GIORNI_LUNGHI = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"];
const SPORT_COACH = ["corsa", "bici", "nuoto", "cammino", "forza"];
const NOME_SPORT = { ...SPORT, cammino: "Cammino e trekking" };
const ore = (s) => { const m = Math.round(s / 60); return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h${m % 60 ? ` ${String(m % 60).padStart(2, "0")}` : ""}`; };
const elenco = (v) => (v.length < 2 ? v.join("") : `${v.slice(0, -1).join(", ")} e ${v.at(-1)}`);

/** Monta la conversazione in `el`. `fatto(stato)` viene chiamata quando il piano può partire o la persona salta. */
export async function conoscenza(el, { segnale, fatto, passo: daDove }) {
  let d = await api("coach/atleta", { segnale });
  const r = { modo: d.consiglio.modo, orizzonte: "12", sport_nuovi: [], fastidi: [], attrezzi: [], luoghi: [], motivi: [], mobilita: true, fuori_garmin: false, ...Object.fromEntries(Object.entries(d.proposte).filter(([, v]) => v != null)), ...d.atleta };
  let passo = Math.min(daDove ?? d.atleta.passo ?? 0, 6), verso = 1;
  const el2 = (k) => d.elenchi[k];

  // --- Mattoni ---
  const domanda = (testo, ...figli) => h("fieldset.domanda", h("legend", testo), figli);
  const aiuto = (t) => h("p.tenue.piccolo", t);
  function tessere(campo, voci, { piu = false, colonne } = {}) {
    const attivo = (v) => (piu ? r[campo].includes(v) : r[campo] === v);
    const gruppo = h("div.tessere", { class: colonne ? `col-${colonne}` : null }, voci.map(([v, nome, sotto]) => {
      const b = h("button", { type: "button", "aria-pressed": String(attivo(v)), onclick: () => {
        r[campo] = piu ? (attivo(v) ? r[campo].filter((x) => x !== v) : [...r[campo], v]) : v;
        [...gruppo.children].forEach((x, i) => x.setAttribute("aria-pressed", String(attivo(voci[i][0]))));
        gruppo.dispatchEvent(new CustomEvent("cambiato"));
      } }, h("b", nome), sotto && h("span", sotto));
      return b;
    }));
    return gruppo;
  }
  const testo = (campo, etichetta, segnaposto) => h("label.riga-testo", h("span", etichetta), h("input.campo", { type: "text", maxlength: "300", autocomplete: "off", value: r[campo] ?? "", placeholder: segnaposto, oninput: (e) => { r[campo] = e.target.value; } }));
  const tendina = (campo, etichetta, voci) => h("label.riga-testo", h("span", etichetta), h("select.campo", { onchange: (e) => { r[campo] = voci[e.target.selectedIndex][0]; } }, voci.map(([v, t], i) => h("option", { value: String(i), selected: v === (r[campo] ?? null) }, t))));
  const cifra = (campo, etichetta, segnaposto) => h("label.riga-testo", h("span", etichetta), h("input.campo", { type: "text", inputmode: "numeric", autocomplete: "off", value: r[campo] ?? "", placeholder: segnaposto, oninput: (e) => { r[campo] = e.target.value.trim().replace(",", ".") || null; } }));
  const spunta = (campo, etichetta) => h("label.spunta", h("input", { type: "checkbox", checked: r[campo], onchange: (e) => { r[campo] = e.target.checked; } }), h("span", etichetta));
  const vicine = (voci, v) => (v == null || voci.some(([x]) => x === v) ? voci : [...voci, [v, `${ore(v * (v < 600 ? 60 : 1))}`]].sort((a, b) => a[0] - b[0]));

  // --- I passi: [campi salvati, titolo, frase del coach, contenuto] ---
  const PASSI = [
    { campi: ["modo"], titolo: "Prima di allenarti, vorrei conoscerti", frase: "Sono il coach dell'app. Guardo i tuoi dati Garmin, ti faccio qualche domanda e ti dico che cosa ne penso, anche quando non torna. Il programma arriva solo dopo. Bastano tre minuti.",
      corpo: () => { const a = d.abitudini; return [a.n ? abitudini(a) : h("p.tenue", "Nelle ultime otto settimane Garmin non ha allenamenti: partiamo da ciò che mi racconti tu."),
        domanda("Da dove partiamo?", tessere("modo", [["abitudini", "Dalle mie abitudini", "Le guardiamo, capiamo che cosa stanno allenando e le miglioriamo poco alla volta."], ["nuovo", "Da un piano nuovo", "Lo costruiamo insieme, dal tuo obiettivo e dal tuo tempo."]], { colonne: 2 }),
          h("p.parere", h("b", "Io partirei "), d.consiglio.modo === "abitudini" ? "dalle abitudini. " : "da un piano nuovo. ", d.consiglio.perche))]; } },
    { campi: ["obiettivo", "orizzonte", "breve", "medio", "lungo_termine"], titolo: "Che cosa vuoi ottenere?", frase: "Non serve una gara. Stare bene, durare di più o tenere un'abitudine sono obiettivi veri: cambiano il tipo di sedute, non il loro valore.",
      corpo: () => [domanda("L'obiettivo principale", tessere("obiettivo", el2("obiettivi"), { colonne: 2 })),
        domanda("In quanto tempo?", scelte(el2("orizzonti"), r.orizzonte, (v) => { r.orizzonte = v; }, "Tempo")),
        h("details.facoltativo", { open: !!(r.breve || r.medio || r.lungo_termine) }, h("summary", "Aggiungi un traguardo con parole tue (facoltativo)"), testo("breve", "Tra un mese vorrei", "Per esempio: correre 30 minuti senza fermarmi"), testo("medio", "Tra qualche mese", "Per esempio: una 10 km"), testo("lungo_termine", "Più avanti", "Per esempio: allenarmi ancora tra due anni"))] },
    { campi: ["livello", "sport", "sport_nuovi"], titolo: "Che esperienza hai?", frase: "Conta quanto sei regolare adesso, non quanto andavi forte una volta.",
      corpo: () => { const ora = tessere("sport", SPORT_COACH.map((s) => [s, NOME_SPORT[s]]), { piu: true }), nuovi = h("div"), disegna = () => {
        r.sport_nuovi = r.sport_nuovi.filter((s) => !r.sport.includes(s)); const liberi = SPORT_COACH.filter((s) => !r.sport.includes(s));
        nuovi.replaceChildren(liberi.length ? tessere("sport_nuovi", liberi.map((s) => [s, NOME_SPORT[s]]), { piu: true }) : aiuto("Li pratichi già tutti.")); };
        ora.addEventListener("cambiato", disegna); disegna();
        return [domanda("Oggi", tessere("livello", el2("livelli"), { colonne: 2 })), domanda("Sport che pratichi", ora), domanda("Sport da introdurre, se ce ne sono", nuovi)]; } },
    { campi: ["volte", "minuti", "fuori_garmin", "giorni", "durata_max_s", "lungo", "ore_sett"], titolo: "Quanto tempo hai davvero?", frase: "Meglio tre sedute che fai che cinque che salti. Rispondi pensando a una settimana normale, non a quella ideale.",
      corpo: () => { r.giorni = [...(r.giorni ?? [])]; r.volte ??= 3; r.minuti = Math.round((r.minuti ?? 45) / 5) * 5; r.durata_max_s ??= 5400; const lungo = h("div"), disegna = () => { r.giorni.sort((a, b) => a - b); if (!r.giorni.includes(r.lungo)) r.lungo = null; lungo.replaceChildren(tendina("lungo", "Giorno per la seduta più lunga", [[null, "Sceglie il coach"], ...r.giorni.map((i) => [i, GIORNI_LUNGHI[i]])])); };
        const giorni = tessere("giorni", GIORNI.map((g, i) => [i, g]), { piu: true }); giorni.classList.add("fitte"); giorni.addEventListener("cambiato", disegna); disegna();
        return [domanda("Quante sedute a settimana vorresti fare?", scelte([1, 2, 3, 4, 5, 6, 7].map((n) => [n, String(n)]), r.volte, (v) => { r.volte = v; }, "Sedute a settimana")),
          domanda("In quali giorni puoi?", giorni),
          domanda("Quanto dura una seduta?", h("div.due", tendina("minuti", "Di solito", vicine([15, 20, 30, 40, 45, 60, 75, 90, 120, 150, 180].map((m) => [m, ore(m * 60)]), r.minuti)), tendina("durata_max_s", "Al massimo", vicine([1800, 2700, 3600, 4500, 5400, 7200, 9000, 10800, 14400, 18000].map((s) => [s, ore(s)]), r.durata_max_s))),
            h("div.due", lungo, tendina("ore_sett", "Tetto di ore a settimana", [[null, "Nessun tetto"], ...vicine([2, 3, 4, 5, 6, 8, 10, 12].map((n) => [n, `${n} ore`]), null)])),
            spunta("fuori_garmin", "Mi alleno anche senza orologio: questi numeri sono più veri di quelli di Garmin"))]; } },
    { campi: ["salute", "fastidi", "eta", "note_corpo"], titolo: "Come sta il tuo corpo?", frase: "Non faccio diagnosi e non sostituisco medico o fisioterapista. Mi serve per non proporti ciò che può farti male. Le risposte restano su questo computer.",
      corpo: () => { const nota = h("p.parere", { hidden: r.salute !== "si_no" }, "Allora prima il medico, poi il programma: possiamo finire la conoscenza, ma non preparo sedute finché non hai il suo parere.");
        const t = tessere("salute", [["nessuna", "No, niente di questo"], ["si_ok", "Sì, e un medico mi ha detto che posso allenarmi"], ["si_no", "Sì, e non ne ho ancora parlato con un medico"], ["non_dico", "Preferisco non dirlo"]], { colonne: 2 }); t.addEventListener("cambiato", () => { nota.hidden = r.salute !== "si_no"; });
        return [domanda("Hai una malattia di cuore, polmoni, reni o metabolismo (come il diabete)? O ti capita, sotto sforzo o a riposo, dolore al petto, svenimenti, palpitazioni insolite o fiato molto corto?", t, nota),
          domanda("C'è una zona che dà fastidio o che hai infortunato di recente?", tessere("fastidi", el2("fastidi"), { piu: true }), aiuto("Se non ce n'è nessuna, lascia vuoto.")),
          domanda("Se vuoi", h("div.due", cifra("eta", "Età", "Serve solo a decidere quanto recupero dare"), testo("note_corpo", "Altro che dovrei sapere", "Per esempio: dormo poco, lavoro in piedi"))),
          aiuto("Non ti chiedo altezza e peso: in questi calcoli non cambierebbero niente.")]; } },
    { campi: ["attrezzi", "luoghi", "vasca_m", "mobilita", "motivi"], titolo: "Che cosa ti piace e che cosa hai?", frase: "Il programma migliore è quello che hai voglia di rifare la settimana dopo.",
      corpo: () => [domanda("Per la forza hai", tessere("attrezzi", el2("attrezzi"), { piu: true }), aiuto("Se non hai niente, uso esercizi a corpo libero.")),
        domanda("Vicino a te c'è", tessere("luoghi", el2("luoghi"), { piu: true })),
        [...r.sport ?? [], ...r.sport_nuovi].includes("nuoto") && domanda("Lunghezza della vasca", scelte([[25, "25 m"], [50, "50 m"], [null, "Non lo so"]], r.vasca_m ?? null, (v) => { r.vasca_m = v; }, "Vasca")),
        domanda("Ti alleni soprattutto per", tessere("motivi", el2("motivi"), { piu: true })),
        spunta("mobilita", "Aggiungi qualche minuto di mobilità dopo le uscite facili")] },
    { campi: [], titolo: "Ecco che cosa ne penso", frase: null, corpo: riepilogo },
  ];

  function abitudini(a) {
    const massimo = Math.max(...a.settimane.map((x) => x.durata_s), 1), media = numero(a.per_settimana, 1);
    return h("section.abitudini",
      h("div.quadro",
        h("div.numeri", h("div", h("span.numero", media), h("span.tenue", "sedute a settimana")), h("div", h("span.numero", ore(a.minuti_settimana * 60)), h("span.tenue", "a settimana")), a.intensita && h("div", h("span.numero", numero(a.intensita.facile * 100), h("small", "%")), h("span.tenue", "del tempo sul facile"))),
        h("div.otto", { role: "img", "aria-label": `Tempo nelle ultime otto settimane: ${a.settimane.map((x) => ore(x.durata_s)).join(", ")}` }, a.settimane.map((x) => h("i", { class: x.durata_s ? null : "zero", style: { height: `${Math.max(3, (100 * x.durata_s) / massimo)}%` }, title: ore(x.durata_s) }))),
        h("p.tenue.piccolo", "Ultime otto settimane intere"),
        h("p.fette", a.sport.map((x) => h("span.sport", { style: { "--colore": coloreSport(x.sport) } }, `${SPORT[x.sport]} ${numero(x.quota * 100)}%`)))),
      h("div.giudizio", a.bene.length > 0 && [h("h3", "Che cosa funziona"), h("ul", a.bene.map((t) => h("li", t)))], a.da_migliorare.length > 0 && [h("h3", "Che cosa cambierei"), h("ul", a.da_migliorare.map((t) => h("li", t)))]));
  }

  function riepilogo() {
    const nome = (k, v) => el2(k).find(([x]) => x === v)?.[1];
    const righe = [["Punto di partenza", r.modo === "abitudini" ? "Le tue abitudini" : "Un piano nuovo", 0], ["Obiettivo", [nome("obiettivi", r.obiettivo), r.orizzonte && nome("orizzonti", r.orizzonte).toLowerCase()].filter(Boolean).join(", "), 1],
      ["Sport", elenco(r.sport.map((s) => NOME_SPORT[s])) + (r.sport_nuovi.length ? `; da introdurre: ${elenco(r.sport_nuovi.map((s) => NOME_SPORT[s].toLowerCase()))}` : ""), 2],
      ["Tempo", `${r.volte} ${r.volte === 1 ? "seduta" : "sedute"} a settimana, ${elenco(r.giorni.map((i) => GIORNI[i]))}, al massimo ${ore(r.durata_max_s)}`, 3],
      ["Corpo", r.fastidi.length ? `Attenzione a ${elenco(r.fastidi.map((x) => nome("fastidi", x).toLowerCase()))}` : r.salute === "nessuna" || r.salute === "si_ok" ? "Nessuna zona da proteggere" : "Da valutare", 4],
      ["Mezzi", elenco([...r.attrezzi.map((x) => nome("attrezzi", x)), ...r.luoghi.map((x) => nome("luoghi", x))]) || "Corpo libero", 5]];
    return [h("ul.discussione", d.discussione.map((v) => h("li", { class: v.peso }, v.testo))),
      h("div.promessa", h("h3", "Che cosa farò"), h("p", "Ogni settimana ti propongo le sedute, con riscaldamento, parte centrale, recuperi e defaticamento. Dopo ogni allenamento ti chiedo com'è andata: se costa troppo alleggerisco, se va bene cresciamo. Quando hai poco tempo o ti senti a terra, dimmelo e riorganizzo.")),
      h("div", h("h3", "Che cosa ho capito"), h("dl.capito", righe.map(([t, v, i]) => h("div", h("dt", t), h("dd", v), h("button.testuale", { type: "button", "aria-label": `Cambia: ${t.toLowerCase()}`, onclick: () => vai(i) }, "Cambia")))))];
  }

  // --- Avanti e indietro ---
  async function vai(n) { verso = n > passo ? 1 : -1; passo = n; if (n === 6) d = { ...d, ...(await api("coach/atleta", { segnale })) }; disegna(); el.querySelector("h1")?.focus({ preventScroll: true }); window.scrollTo(0, 0); }
  async function avanti(bottone) {
    bottone.disabled = true;
    const errore = el.querySelector(".manca");
    errore.textContent = "";
    try {
      const campi = PASSI[passo].campi;
      for (const [k, t] of [["obiettivo", "Scegli l'obiettivo principale: si può cambiare quando vuoi."], ["livello", "Scegli l'esperienza che ti somiglia di più."], ["salute", "Rispondi alla domanda sulla salute, anche con «preferisco non dirlo»."]]) if (campi.includes(k) && !r[k]) throw new Error(t);
      if (campi.includes("giorni") && !r.giorni.length) throw new Error("Scegli almeno un giorno in cui puoi allenarti.");
      await api("coach/atleta", { metodo: "PUT", dati: { ...Object.fromEntries(campi.map((k) => [k, r[k] ?? (["breve", "medio", "lungo_termine", "note_corpo"].includes(k) ? "" : null)])), passo: passo + 1 } });
      await vai(passo + 1);
    } catch (x) { if (x.name !== "AbortError") errore.textContent = x.message; } finally { bottone.disabled = false; }
  }
  async function chiudi(stato, bottone) {
    bottone.disabled = true;
    try { await api("coach/atleta/stato", { metodo: "POST", dati: { stato } }); fatto(stato); } catch (errore) { avviso(errore.message); bottone.disabled = false; }
  }

  function disegna() {
    const p = PASSI[passo], ultimo = passo === 6;
    el.replaceChildren(h("div.intervista", { class: verso > 0 ? "avanti" : "indietro" },
      h("ol.tappe", { "aria-label": `Passo ${passo + 1} di 7` }, PASSI.map((x, i) => h("li", { class: i < passo ? "fatta" : i === passo ? "ora" : null }))),
      h("header", h("h1", { tabindex: -1 }, p.titolo), p.frase && h("p.frase", p.frase)),
      h("div.corpo", p.corpo()),
      h("p.manca", { role: "alert" }),
      h("footer.azioni", ultimo ? h("button.bottone.primario", { type: "button", onclick: (e) => chiudi("completa", e.currentTarget) }, r.salute === "si_no" ? "Salva, aspetto il medico" : "Va bene, crea il piano") : h("button.bottone.primario", { type: "button", onclick: (e) => avanti(e.currentTarget) }, passo ? "Avanti" : "Cominciamo"),
        passo > 0 && h("button.bottone", { type: "button", onclick: () => vai(passo - 1) }, "Indietro"),
        d.atleta.stato === "completa" ? h("button.testuale", { type: "button", onclick: () => fatto("completa") }, "Torna al piano") : !ultimo && h("button.testuale", { type: "button", onclick: (e) => chiudi("saltata", e.currentTarget) }, "Salta per ora, mostrami la settimana"))));
  }
  if (passo === 6) d = { ...d, ...(await api("coach/atleta", { segnale })) };
  disegna();
}
