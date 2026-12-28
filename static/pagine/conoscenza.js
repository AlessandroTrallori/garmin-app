// La prima conoscenza: il coach fa poche domande per volta, poi dice che cosa ne pensa. Usata da coach.js.
import { api, avviso, coloreSport, h, numero, scelte, SPORT } from "../comune.js";
import { minuscola, tr } from "../lingua.js";

const GIORNI = [tr("lun"), tr("mar"), tr("mer"), tr("gio"), tr("ven"), tr("sab"), tr("dom")];
const GIORNI_LUNGHI = [tr("lunedì"), tr("martedì"), tr("mercoledì"), tr("giovedì"), tr("venerdì"), tr("sabato"), tr("domenica")];
const SPORT_COACH = ["corsa", "bici", "nuoto", "cammino", "forza"];
const NOME_SPORT = { ...SPORT, cammino: tr("Cammino e trekking") };
const ore = (s) => { const m = Math.round(s / 60); return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h${m % 60 ? ` ${String(m % 60).padStart(2, "0")}` : ""}`; };
const elenco = (v) => (v.length < 2 ? v.join("") : tr`${v.slice(0, -1).join(", ")} e ${v.at(-1)}`);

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
    { campi: ["modo"], titolo: tr("Prima di allenarti, vorrei conoscerti"), frase: tr("Sono il coach dell'app. Guardo i tuoi dati Garmin, ti faccio qualche domanda e ti dico che cosa ne penso, anche quando non torna. Il programma arriva solo dopo. Bastano tre minuti."),
      corpo: () => { const a = d.abitudini; return [a.n ? abitudini(a) : h("p.tenue", tr("Nelle ultime otto settimane Garmin non ha allenamenti: partiamo da ciò che mi racconti tu.")),
        domanda(tr("Da dove partiamo?"), tessere("modo", [["abitudini", tr("Dalle mie abitudini"), tr("Le guardiamo, capiamo che cosa stanno allenando e le miglioriamo poco alla volta.")], ["nuovo", tr("Da un piano nuovo"), tr("Lo costruiamo insieme, dal tuo obiettivo e dal tuo tempo.")]], { colonne: 2 }),
          h("p.parere", h("b", tr("Io partirei ")), d.consiglio.modo === "abitudini" ? tr("dalle abitudini. ") : tr("da un piano nuovo. "), d.consiglio.perche))]; } },
    { campi: ["obiettivo", "orizzonte", "breve", "medio", "lungo_termine"], titolo: tr("Che cosa vuoi ottenere?"), frase: tr("Non serve una gara. Stare bene, durare di più o tenere un'abitudine sono obiettivi veri: cambiano il tipo di sedute, non il loro valore."),
      corpo: () => [domanda(tr("L'obiettivo principale"), tessere("obiettivo", el2("obiettivi"), { colonne: 2 })),
        domanda(tr("In quanto tempo?"), scelte(el2("orizzonti"), r.orizzonte, (v) => { r.orizzonte = v; }, tr("Tempo"))),
        h("details.facoltativo", { open: !!(r.breve || r.medio || r.lungo_termine) }, h("summary", tr("Aggiungi un traguardo con parole tue (facoltativo)")), testo("breve", tr("Tra un mese vorrei"), tr("Per esempio: correre 30 minuti senza fermarmi")), testo("medio", tr("Tra qualche mese"), tr("Per esempio: una 10 km")), testo("lungo_termine", tr("Più avanti"), tr("Per esempio: allenarmi ancora tra due anni")))] },
    { campi: ["livello", "sport", "sport_nuovi"], titolo: tr("Che esperienza hai?"), frase: tr("Conta quanto sei regolare adesso, non quanto andavi forte una volta."),
      corpo: () => { const ora = tessere("sport", SPORT_COACH.map((s) => [s, NOME_SPORT[s]]), { piu: true }), nuovi = h("div"), disegna = () => {
        r.sport_nuovi = r.sport_nuovi.filter((s) => !r.sport.includes(s)); const liberi = SPORT_COACH.filter((s) => !r.sport.includes(s));
        nuovi.replaceChildren(liberi.length ? tessere("sport_nuovi", liberi.map((s) => [s, NOME_SPORT[s]]), { piu: true }) : aiuto(tr("Li pratichi già tutti."))); };
        ora.addEventListener("cambiato", disegna); disegna();
        return [domanda(tr("Oggi"), tessere("livello", el2("livelli"), { colonne: 2 })), domanda(tr("Sport che pratichi"), ora), domanda(tr("Sport da introdurre, se ce ne sono"), nuovi)]; } },
    { campi: ["volte", "minuti", "fuori_garmin", "giorni", "durata_max_s", "lungo", "ore_sett"], titolo: tr("Quanto tempo hai davvero?"), frase: tr("Meglio tre sedute che fai che cinque che salti. Rispondi pensando a una settimana normale, non a quella ideale."),
      corpo: () => { r.giorni = [...(r.giorni ?? [])]; r.volte ??= 3; r.minuti = Math.round((r.minuti ?? 45) / 5) * 5; r.durata_max_s ??= 5400; const lungo = h("div"), disegna = () => { r.giorni.sort((a, b) => a - b); if (!r.giorni.includes(r.lungo)) r.lungo = null; lungo.replaceChildren(tendina("lungo", tr("Giorno per la seduta più lunga"), [[null, tr("Sceglie il coach")], ...r.giorni.map((i) => [i, GIORNI_LUNGHI[i]])])); };
        const giorni = tessere("giorni", GIORNI.map((g, i) => [i, g]), { piu: true }); giorni.classList.add("fitte"); giorni.addEventListener("cambiato", disegna); disegna();
        return [domanda(tr("Quante sedute a settimana vorresti fare?"), scelte([1, 2, 3, 4, 5, 6, 7].map((n) => [n, String(n)]), r.volte, (v) => { r.volte = v; }, tr("Sedute a settimana"))),
          domanda(tr("In quali giorni puoi?"), giorni),
          domanda(tr("Quanto dura una seduta?"), h("div.due", tendina("minuti", tr("Di solito"), vicine([15, 20, 30, 40, 45, 60, 75, 90, 120, 150, 180].map((m) => [m, ore(m * 60)]), r.minuti)), tendina("durata_max_s", tr("Al massimo"), vicine([1800, 2700, 3600, 4500, 5400, 7200, 9000, 10800, 14400, 18000].map((s) => [s, ore(s)]), r.durata_max_s))),
            h("div.due", lungo, tendina("ore_sett", tr("Tetto di ore a settimana"), [[null, tr("Nessun tetto")], ...vicine([2, 3, 4, 5, 6, 8, 10, 12].map((n) => [n, tr`${n} ore`]), null)])),
            spunta("fuori_garmin", tr("Mi alleno anche senza orologio: questi numeri sono più veri di quelli di Garmin")))]; } },
    { campi: ["salute", "fastidi", "eta", "note_corpo"], titolo: tr("Come sta il tuo corpo?"), frase: tr("Non faccio diagnosi e non sostituisco medico o fisioterapista. Mi serve per non proporti ciò che può farti male. Le risposte restano su questo computer."),
      corpo: () => { const nota = h("p.parere", { hidden: r.salute !== "si_no" }, tr("Allora prima il medico, poi il programma: possiamo finire la conoscenza, ma non preparo sedute finché non hai il suo parere."));
        const t = tessere("salute", [["nessuna", tr("No, niente di questo")], ["si_ok", tr("Sì, e un medico mi ha detto che posso allenarmi")], ["si_no", tr("Sì, e non ne ho ancora parlato con un medico")], ["non_dico", tr("Preferisco non dirlo")]], { colonne: 2 }); t.addEventListener("cambiato", () => { nota.hidden = r.salute !== "si_no"; });
        return [domanda(tr("Hai una malattia di cuore, polmoni, reni o metabolismo (come il diabete)? O ti capita, sotto sforzo o a riposo, dolore al petto, svenimenti, palpitazioni insolite o fiato molto corto?"), t, nota),
          domanda(tr("C'è una zona che dà fastidio o che hai infortunato di recente?"), tessere("fastidi", el2("fastidi"), { piu: true }), aiuto(tr("Se non ce n'è nessuna, lascia vuoto."))),
          domanda(tr("Se vuoi"), h("div.due", cifra("eta", tr("Età"), tr("Serve solo a decidere quanto recupero dare")), testo("note_corpo", tr("Altro che dovrei sapere"), tr("Per esempio: dormo poco, lavoro in piedi")))),
          aiuto(tr("Non ti chiedo altezza e peso: in questi calcoli non cambierebbero niente."))]; } },
    { campi: ["attrezzi", "luoghi", "vasca_m", "mobilita", "motivi"], titolo: tr("Che cosa ti piace e che cosa hai?"), frase: tr("Il programma migliore è quello che hai voglia di rifare la settimana dopo."),
      corpo: () => [domanda(tr("Per la forza hai"), tessere("attrezzi", el2("attrezzi"), { piu: true }), aiuto(tr("Se non hai niente, uso esercizi a corpo libero."))),
        domanda(tr("Vicino a te c'è"), tessere("luoghi", el2("luoghi"), { piu: true })),
        [...r.sport ?? [], ...r.sport_nuovi].includes("nuoto") && domanda(tr("Lunghezza della vasca"), scelte([[25, "25 m"], [50, "50 m"], [null, tr("Non lo so")]], r.vasca_m ?? null, (v) => { r.vasca_m = v; }, tr("Vasca"))),
        domanda(tr("Ti alleni soprattutto per"), tessere("motivi", el2("motivi"), { piu: true })),
        spunta("mobilita", tr("Aggiungi qualche minuto di mobilità dopo le uscite facili"))] },
    { campi: [], titolo: tr("Ecco che cosa ne penso"), frase: null, corpo: riepilogo },
  ];

  function abitudini(a) {
    const massimo = Math.max(...a.settimane.map((x) => x.durata_s), 1), media = numero(a.per_settimana, 1);
    return h("section.abitudini",
      h("div.quadro",
        h("div.numeri", h("div", h("span.numero", media), h("span.tenue", tr("sedute a settimana"))), h("div", h("span.numero", ore(a.minuti_settimana * 60)), h("span.tenue", tr("a settimana"))), a.intensita && h("div", h("span.numero", numero(a.intensita.facile * 100), h("small", "%")), h("span.tenue", tr("del tempo sul facile")))),
        h("div.otto", { role: "img", "aria-label": tr`Tempo nelle ultime otto settimane: ${a.settimane.map((x) => ore(x.durata_s)).join(", ")}` }, a.settimane.map((x) => h("i", { class: x.durata_s ? null : "zero", style: { height: `${Math.max(3, (100 * x.durata_s) / massimo)}%` }, title: ore(x.durata_s) }))),
        h("p.tenue.piccolo", tr("Ultime otto settimane intere")),
        h("p.fette", a.sport.map((x) => h("span.sport", { style: { "--colore": coloreSport(x.sport) } }, `${SPORT[x.sport]} ${numero(x.quota * 100)}%`)))),
      h("div.giudizio", a.bene.length > 0 && [h("h3", tr("Che cosa funziona")), h("ul", a.bene.map((t) => h("li", t)))], a.da_migliorare.length > 0 && [h("h3", tr("Che cosa cambierei")), h("ul", a.da_migliorare.map((t) => h("li", t)))]));
  }

  function riepilogo() {
    const nome = (k, v) => el2(k).find(([x]) => x === v)?.[1];
    const righe = [[tr("Punto di partenza"), r.modo === "abitudini" ? tr("Le tue abitudini") : tr("Un piano nuovo"), 0], [tr("Obiettivo"), [nome("obiettivi", r.obiettivo), r.orizzonte && nome("orizzonti", r.orizzonte).toLowerCase()].filter(Boolean).join(", "), 1],
      [tr("Sport"), elenco(r.sport.map((s) => NOME_SPORT[s])) + (r.sport_nuovi.length ? tr`; da introdurre: ${elenco(r.sport_nuovi.map((s) => NOME_SPORT[s].toLowerCase()))}` : ""), 2],
      [tr("Tempo"), tr`${r.volte} ${r.volte === 1 ? tr("seduta") : tr("sedute")} a settimana, ${elenco(r.giorni.map((i) => GIORNI[i]))}, al massimo ${ore(r.durata_max_s)}`, 3],
      [tr("Corpo"), r.fastidi.length ? tr`Attenzione a ${elenco(r.fastidi.map((x) => minuscola(nome("fastidi", x))))}` : r.salute === "nessuna" || r.salute === "si_ok" ? tr("Nessuna zona da proteggere") : tr("Da valutare"), 4],
      [tr("Mezzi"), elenco([...r.attrezzi.map((x) => nome("attrezzi", x)), ...r.luoghi.map((x) => nome("luoghi", x))]) || tr("Corpo libero"), 5]];
    return [h("ul.discussione", d.discussione.map((v) => h("li", { class: v.peso }, v.testo))),
      h("div.promessa", h("h3", tr("Che cosa farò")), h("p", tr("Ogni settimana ti propongo le sedute, con riscaldamento, parte centrale, recuperi e defaticamento. Dopo ogni allenamento ti chiedo com'è andata: se costa troppo alleggerisco, se va bene cresciamo. Quando hai poco tempo o ti senti a terra, dimmelo e riorganizzo."))),
      h("div", h("h3", tr("Che cosa ho capito")), h("dl.capito", righe.map(([t, v, i]) => h("div", h("dt", t), h("dd", v), h("button.testuale", { type: "button", "aria-label": tr`Cambia: ${t.toLowerCase()}`, onclick: () => vai(i) }, tr("Cambia"))))))];
  }

  // --- Avanti e indietro ---
  async function vai(n) { verso = n > passo ? 1 : -1; passo = n; if (n === 6) d = { ...d, ...(await api("coach/atleta", { segnale })) }; disegna(); el.querySelector("h1")?.focus({ preventScroll: true }); window.scrollTo(0, 0); }
  async function avanti(bottone) {
    bottone.disabled = true;
    const errore = el.querySelector(".manca");
    errore.textContent = "";
    try {
      const campi = PASSI[passo].campi;
      for (const [k, t] of [["obiettivo", tr("Scegli l'obiettivo principale: si può cambiare quando vuoi.")], ["livello", tr("Scegli l'esperienza che ti somiglia di più.")], ["salute", tr("Rispondi alla domanda sulla salute, anche con «preferisco non dirlo».")]]) if (campi.includes(k) && !r[k]) throw new Error(t);
      if (campi.includes("giorni") && !r.giorni.length) throw new Error(tr("Scegli almeno un giorno in cui puoi allenarti."));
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
      h("ol.tappe", { "aria-label": tr`Passo ${passo + 1} di 7` }, PASSI.map((x, i) => h("li", { class: i < passo ? "fatta" : i === passo ? "ora" : null }))),
      h("header", h("h1", { tabindex: -1 }, p.titolo), p.frase && h("p.frase", p.frase)),
      h("div.corpo", p.corpo()),
      h("p.manca", { role: "alert" }),
      h("footer.azioni", ultimo ? h("button.bottone.primario", { type: "button", onclick: (e) => chiudi("completa", e.currentTarget) }, r.salute === "si_no" ? tr("Salva, aspetto il medico") : tr("Va bene, crea il piano")) : h("button.bottone.primario", { type: "button", onclick: (e) => avanti(e.currentTarget) }, passo ? tr("Avanti") : tr("Cominciamo")),
        passo > 0 && h("button.bottone", { type: "button", onclick: () => vai(passo - 1) }, tr("Indietro")),
        d.atleta.stato === "completa" ? h("button.testuale", { type: "button", onclick: () => fatto("completa") }, tr("Torna al piano")) : !ultimo && h("button.testuale", { type: "button", onclick: (e) => chiudi("saltata", e.currentTarget) }, tr("Salta per ora, mostrami la settimana")))));
  }
  if (passo === 6) d = { ...d, ...(await api("coach/atleta", { segnale })) };
  disegna();
}
