import { DISFA, LOCALE, tr } from "../lingua.js";
import { api, avviso, coloreSport, comeData, conUnita, data, durata, h, isoGiorno, km, miniatura, numero, numeroScritto, ora, scelte, SPORT, tempo, vuoto } from "../comune.js";

export const titolo = tr("Calendario");

const ORDINE = Object.keys(SPORT);
const COME = { corsa: tr("di corsa"), bici: tr("in bici"), nuoto: tr("a nuoto"), cammino: tr("a piedi"), forza: tr("di forza"), altro: tr("di altri sport"), tutti: "" };
const piu = (d, n) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);
const lunedi = (d) => piu(d, -((d.getDay() + 6) % 7));
const oggiIso = () => isoGiorno(new Date());
const maiuscola = (t) => t[0].toUpperCase() + t.slice(1);
const uscite = (n) => `${numero(n)} ${n === 1 ? tr("uscita") : tr("uscite")}`;
const somma = (righe, campo) => righe.reduce((t, r) => t + (r[campo] ?? 0), 0);
const kmBrevi = (m) => km(m, m < 1e5 && m % 1000 ? 1 : 0);

/** Avviso con «Annulla» per rimettere ciò che è stato eliminato. */
function conAnnulla(testo, rimetti) {
  const riga = h("span.annulla", { style: { display: "flex", gap: "16px", alignItems: "center", justifyContent: "space-between" } }, testo,
    h("button.bottone", { type: "button", onclick: async (e) => { e.currentTarget.disabled = true; await rimetti(); riga.parentElement?.remove(); } }, DISFA));
  avviso(riga, 10000);
}

export async function monta(el, { params, segnale }) {
  let mese = /^\d{4}-\d{2}$/.test(params[0] ?? "") ? comeData(`${params[0]}-01`) : new Date(new Date().getFullYear(), new Date().getMonth(), 1);
  let dati, gare = [], giro = 0;
  const { attivita: tutte } = await api("attivita", { segnale });
  const miniature = new Map(tutte.map((a) => [a.id, a.miniatura]));

  const nomeMese = h("h1", { "aria-live": "polite" });
  const sommario = h("p.sommario");
  const griglia = h("div.mese");
  const obiettivi = h("section.obiettivi");
  const freccia = (verso, testo, segno) => h("button.freccia", { type: "button", "aria-label": testo, onclick: () => vaiMese(new Date(mese.getFullYear(), mese.getMonth() + verso, 1)) }, segno);
  el.append(
    h("header.capo", h("div", nomeMese, sommario),
      h("div.comandi", freccia(-1, tr("Mese precedente"), "‹"), h("button.bottone", { type: "button", onclick: tornaOggi }, tr("Oggi")), freccia(1, tr("Mese successivo"), "›"),
        h("button.bottone.primario", { type: "button", onclick: () => finestraGiorno(mese.getMonth() === new Date().getMonth() && mese.getFullYear() === new Date().getFullYear() ? oggiIso() : isoGiorno(mese)) }, tr("Pianifica")))),
    griglia, obiettivi);

  async function vaiMese(m) { mese = m; await caricaMese(); }
  async function tornaOggi() {
    const o = new Date();
    if (o.getMonth() !== mese.getMonth() || o.getFullYear() !== mese.getFullYear()) await vaiMese(new Date(o.getFullYear(), o.getMonth(), 1));
    const b = griglia.querySelector(`[data-giorno="${oggiIso()}"] .numero-giorno`);
    b?.focus({ preventScroll: true });
    b?.closest(".giorno").scrollIntoView({ block: "center", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  }

  async function caricaMese() {
    const mio = ++giro;
    const da = lunedi(mese), ultimo = new Date(mese.getFullYear(), mese.getMonth() + 1, 0), a = piu(lunedi(ultimo), 6);
    try {
      const [nuovi, elenco] = await Promise.all([api(`calendario?da=${isoGiorno(da)}&a=${isoGiorno(a)}`, { segnale }),
        // Senza le gare il calendario resta utile: un loro errore non deve bloccarlo.
        api("gare", { segnale }).catch((errore) => { if (errore.name === "AbortError") throw errore; return { gare: [] }; })]);
      if (mio !== giro) return;
      dati = nuovi; gare = elenco.gare;
    } catch (errore) {
      if (errore.name !== "AbortError" && mio === giro) griglia.replaceChildren(vuoto(tr("Il mese non si è caricato"), errore.message, h("button.bottone", { onclick: caricaMese }, tr("Riprova"))));
      return;
    }
    history.replaceState(null, "", `#/calendario/${isoGiorno(mese).slice(0, 7)}`);
    nomeMese.replaceChildren(maiuscola(mese.toLocaleDateString(LOCALE, { month: "long" })), " ", h("span.anno", String(mese.getFullYear())));
    disegnaMese(da, a);
  }

  // --- Mese ------------------------------------------------------------------------------

  function disegnaMese(da, a) {
    const fuoco = griglia.contains(document.activeElement) && document.activeElement.closest(".giorno")?.dataset.giorno;
    const nelMese = dati.attivita.filter((x) => x.inizio.slice(0, 7) === isoGiorno(mese).slice(0, 7));
    const perSport = ORDINE.map((s) => [s, somma(nelMese.filter((x) => x.sport === s), "distanza_m")]).filter(([, m]) => m);
    sommario.textContent = nelMese.length
      ? `${uscite(nelMese.length)}, ${durata(somma(nelMese, "durata_s"))}${perSport.map(([s, m]) => `, ${km(m, 0)} ${COME[s]}`).join("")}`
      : mese > new Date() ? tr("Tutto da scrivere.") : tr("Nessuna uscita in questo mese.");

    const settimane = [];
    for (let l = da; l <= a; l = piu(l, 7)) settimane.push(Array.from({ length: 7 }, (_, i) => isoGiorno(piu(l, i))));
    const attivitaDi = (g) => dati.attivita.filter((x) => x.inizio.slice(0, 10) === g).sort((x, y) => x.inizio.localeCompare(y.inizio));
    const pianiDi = (g) => dati.pianificati.filter((p) => p.data === g);
    const massimo = Math.max(1, ...settimane.map((s) => somma(s.flatMap(attivitaDi), "durata_s")));
    const attivo = fuoco || (settimane.flat().includes(oggiIso()) && mese.getMonth() === new Date().getMonth() ? oggiIso() : isoGiorno(mese));

    griglia.replaceChildren(
      h("div.giorni-settimana", { "aria-hidden": "true" }, [tr("lun"), tr("mar"), tr("mer"), tr("gio"), tr("ven"), tr("sab"), tr("dom"), tr("settimana")].map((g) => h("span", g))),
      ...settimane.map((s) => h("div.settimana", s.map((g) => giorno(g, attivitaDi(g), pianiDi(g), g === attivo)), totale(s, s.flatMap(attivitaDi), s.flatMap(pianiDi), massimo))));
    if (fuoco) griglia.querySelector(`[data-giorno="${fuoco}"] .numero-giorno`)?.focus({ preventScroll: true });
  }

  function giorno(g, fatte, piani, attivo) {
    const d = comeData(g), oggi = oggiIso(), dentro = d.getMonth() === mese.getMonth();
    const svolti = new Map(piani.filter((p) => p.svolta_id).map((p) => [p.svolta_id, p]));
    const daMostrare = piani.filter((p) => !fatte.some((a) => a.id === p.svolta_id)), corse = gare.filter((x) => x.data === g);
    const descrizione = [d.toLocaleDateString(LOCALE, { weekday: "long", day: "numeric", month: "long" }), g === oggi && tr("oggi"), ...corse.map((x) => tr`gara: ${x.nome}`),
      fatte.length && uscite(fatte.length), daMostrare.length && tr`${daMostrare.length} in programma`].filter(Boolean).join(", ");
    return h("div.giorno", {
      "data-giorno": g, class: [!dentro && "fuori", g === oggi && "oggi", g > oggi && "futuro", corse.length && "con-gara", !fatte.length && !daMostrare.length && !corse.length && "libero"].filter(Boolean).join(" "),
      onclick: (e) => { if (!e.target.closest("a, button")) finestraGiorno(g); },
    },
    h("button.numero-giorno", { type: "button", tabindex: attivo ? "0" : "-1", "aria-label": tr`${descrizione}. Apri il giorno.`, onclick: () => finestraGiorno(g), onkeydown: (e) => frecce(e, g) },
      h("span.giorno-lungo", d.toLocaleDateString(LOCALE, { weekday: "short" })), String(d.getDate())),
    h("div.contenuto", corse.map((x) => h("button.gara", { type: "button", onclick: () => finestraGiorno(g) }, h("span.titolo-piano", x.nome), h("span", tr`gara, ${kmBrevi(x.distanza_m)}`))), fatte.map((a) => svolta(a, svolti.get(a.id), fatte.length)), daMostrare.map((p) => piano(p, oggi))),
    h("span.piu", { "aria-hidden": "true" }, "+"));
  }

  function svolta(a, eraPiano, quante) {
    const colore = coloreSport(a.sport), punti = miniature.get(a.id);
    // L'area del cerchio cresce con la durata: 20 minuti il minimo, 3 ore il massimo.
    const lato = Math.round(Math.sqrt(Math.min(Math.max((a.durata_s ?? 0) / 10800, 0.11), 1)) * (quante > 1 ? 58 : 88));
    return h("a.svolta", { href: `#/attivita/${a.id}`, style: { "--colore": colore, "--lato": `${lato}px` },
      "aria-label": `${a.nome}, ${SPORT[a.sport] ?? SPORT.altro}, ${durata(a.durata_s)}${a.distanza_m ? `, ${km(a.distanza_m, 1)}` : ""}${eraPiano ? tr(", come da programma") : ""}`, title: `${a.nome}, ${durata(a.durata_s)}` },
    h("span.disco", punti?.length ? miniatura(punti, colore, Math.round(lato * 0.66)) : h("i")),
    h("span.testo", h("span.chiave", a.distanza_m ? km(a.distanza_m, 1) : durata(a.durata_s)), h("span.nome", a.nome),
      eraPiano && h("span.fatto", tr("Come previsto"))));
  }

  function piano(p, oggi) {
    const misura = p.distanza_m ? kmBrevi(p.distanza_m) : p.durata_s ? durata(p.durata_s) : null;
    return h("button.piano", { type: "button", style: { "--colore": coloreSport(p.sport) }, class: [p.svolta_id ? "riuscito" : p.data < oggi && "saltato", p.origine === "coach" && "del-coach"].filter(Boolean).join(" "), onclick: () => finestraGiorno(p.data) },
      h("span.titolo-piano", p.titolo), h("span.tenue", [p.origine === "coach" && tr("coach"), misura, p.svolta_id ? tr("svolto") : p.data < oggi && tr("non svolto")].filter(Boolean).join(", ")));
  }

  function totale(giorni, fatte, piani, massimo) {
    const s = somma(fatte, "durata_s"), attesi = piani.filter((p) => !p.svolta_id && p.data >= oggiIso()).length;
    return h("div.totale",
      h("span.tenue.arco", `${data(giorni[0], { day: "numeric", month: "short" })} – ${data(giorni[6], { day: "numeric", month: "short" })}`),
      fatte.length ? h("span.ore", durata(s)) : h("span.ore.zero", attesi || giorni[0] > oggiIso() || !tutte.length || giorni[6] < tutte.at(-1).inizio.slice(0, 10) ? "" : tr("riposo")),
      fatte.length > 0 && h("span.striscia", { "aria-hidden": "true", style: { width: `${(100 * s) / massimo}%` } },
        ORDINE.map((k) => [k, somma(fatte.filter((x) => x.sport === k), "durata_s")]).filter(([, v]) => v).map(([k, v]) => h("i", { style: { flexGrow: String(v / s), background: coloreSport(k) } }))),
      h("span.tenue.piccolo", [fatte.length && uscite(fatte.length), attesi && tr`${attesi} in programma`].filter(Boolean).join(", ")));
  }

  async function frecce(e, g) {
    const passo = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 }[e.key];
    const pagina = { PageUp: -1, PageDown: 1 }[e.key];
    if (!passo && !pagina) return;
    e.preventDefault();
    const d = comeData(g);
    const meta = passo ? piu(d, passo) : new Date(d.getFullYear(), d.getMonth() + pagina, Math.min(d.getDate(), new Date(d.getFullYear(), d.getMonth() + pagina + 1, 0).getDate()));
    if (pagina || !griglia.querySelector(`[data-giorno="${isoGiorno(meta)}"]`)) await vaiMese(new Date(meta.getFullYear(), meta.getMonth(), 1));
    for (const b of griglia.querySelectorAll(".numero-giorno")) b.tabIndex = -1;
    const b = griglia.querySelector(`[data-giorno="${isoGiorno(meta)}"] .numero-giorno`);
    if (b) { b.tabIndex = 0; b.focus(); }
  }

  // --- Finestre ------------------------------------------------------------------------------

  function apriFinestra(titoloFinestra, ...contenuto) {
    const torna = document.activeElement;
    const giornoDiPartenza = torna?.closest?.(".giorno")?.dataset.giorno;
    const finestra = h("dialog", { class: "p-calendario finestra", "aria-label": titoloFinestra, onclose: () => {
      finestra.remove();
      (torna?.isConnected ? torna : griglia.querySelector(`[data-giorno="${giornoDiPartenza}"] .numero-giorno`))?.focus?.();
    }, onmousedown: (e) => e.target === finestra && finestra.close() },
    h("header", h("h2", titoloFinestra), h("button.freccia", { type: "button", "aria-label": tr("Chiudi"), onclick: () => finestra.close() }, "×")), contenuto);
    document.body.append(finestra);
    finestra.showModal();
    return finestra;
  }
  const campo = (etichetta, controllo) => h("label.voce", h("span", etichetta), controllo);
  /** Modulo con errore scritto dentro la finestra; invia() restituisce i dati o lancia un messaggio. */
  function modulo(percorso, testoInvio, leggi, dopo, ...campi) {
    const errore = h("p.errore", { role: "alert", hidden: true });
    const invio = h("button.bottone.primario", { type: "submit" }, testoInvio);
    return h("form", { novalidate: true, onsubmit: async (e) => {
      e.preventDefault();
      errore.hidden = true; invio.disabled = true;
      try {
        await api(percorso, { metodo: "POST", dati: leggi() });
        e.target.closest("dialog").close();
        await dopo();
      } catch (x) { errore.textContent = x.message; errore.hidden = false; } finally { invio.disabled = false; }
    } }, campi, errore, h("div.azioni", invio));
  }
  const cifra = (input, nome) => {
    if (!input.value.trim()) return null;
    const v = numeroScritto(input.value);
    if (!(v > 0)) { input.focus(); throw new Error(tr`${nome}: scrivi un numero maggiore di zero.`); }
    return v;
  };

  function finestraGiorno(g) {
    const fatte = dati.attivita.filter((a) => a.inizio.slice(0, 10) === g), piani = dati.pianificati.filter((p) => p.data === g), corse = gare.filter((x) => x.data === g);
    let sport = "corsa";
    const giornoCampo = h("input.campo", { type: "date", value: g, required: true });
    const nome = h("input.campo", { type: "text", maxlength: "80", placeholder: tr("Per esempio: fondo lento"), autocomplete: "off" });
    const minuti = h("input.campo", { type: "text", inputmode: "decimal", autocomplete: "off" }), chilometri = h("input.campo", { type: "text", inputmode: "decimal", autocomplete: "off" });
    const note = h("textarea.campo", { rows: "2", maxlength: "500" });
    const finestra = apriFinestra(maiuscola(comeData(g).toLocaleDateString(LOCALE, { weekday: "long", day: "numeric", month: "long" })),
      (fatte.length > 0 || piani.length > 0 || corse.length > 0) && h("ul.del-giorno",
        corse.map((x) => h("li.con-gara", h("a", { href: "#/coach/scelte", onclick: () => finestra.close() }, h("strong", x.nome),
          h("span.tenue", [tr("Gara"), kmBrevi(x.distanza_m), x.tempo_obiettivo_s && tr`obiettivo ${tempo(x.tempo_obiettivo_s)}`].filter(Boolean).join(", "))))),
        fatte.map((a) => h("li", { style: { "--colore": coloreSport(a.sport) } }, h("a", { href: `#/attivita/${a.id}`, onclick: () => finestra.close() }, h("strong", a.nome),
          h("span.tenue", [ora(a.inizio), a.distanza_m && km(a.distanza_m, 1), durata(a.durata_s)].filter(Boolean).join(", "))))),
        piani.map((p) => h("li.previsto", { style: { "--colore": coloreSport(p.sport) } },
          h("div", h("strong", p.titolo), h("span.tenue", [p.origine === "coach" && tr("Proposto dal coach"), SPORT[p.sport] ?? tr("Qualsiasi sport"), p.distanza_m && kmBrevi(p.distanza_m), p.durata_s && durata(p.durata_s), p.svolta_id && tr("svolto")].filter(Boolean).join(", ")), p.note && h("span.tenue.note", p.note)),
          h("button.bottone", { type: "button", "aria-label": tr`Elimina ${p.titolo}`, onclick: (e) => eliminaPiano(p, finestra, e.currentTarget) }, tr("Elimina"))))),
      h("h3", piani.length ? tr("Aggiungi un altro allenamento") : tr("Pianifica un allenamento")),
      modulo("pianificati", tr("Aggiungi"), () => {
        if (!giornoCampo.value) throw new Error(tr("Scegli un giorno."));
        const m = cifra(minuti, tr("Minuti")), k = cifra(chilometri, tr("Chilometri"));
        return { data: giornoCampo.value, sport, titolo: nome.value.trim() || SPORT[sport], durata_s: m && Math.round(m * 60), distanza_m: k && Math.round(k * 1000), note: note.value.trim() || null };
      }, () => {
        const d = comeData(giornoCampo.value);
        // Se il giorno scelto è in un altro mese, ci si sposta lì: si vede subito dov'è finito.
        return griglia.querySelector(`[data-giorno="${giornoCampo.value}"]`) ? caricaMese() : vaiMese(new Date(d.getFullYear(), d.getMonth(), 1));
      },
      scelte(ORDINE.map((s) => [s, SPORT[s]]), sport, (v) => { sport = v; }, tr("Sport")),
      campo(tr("Titolo"), nome),
      h("div.tre", campo(tr("Giorno"), giornoCampo), campo(tr("Minuti"), minuti), campo(tr("Chilometri"), chilometri)),
      campo(tr("Note"), note)));
    if (!fatte.length && !piani.length && !corse.length && matchMedia("(min-width: 761px)").matches) nome.focus();
  }

  async function eliminaPiano(p, finestra, bottone) {
    bottone.disabled = true;
    // Le sedute del coach si tolgono e si rimettono intere, con il loro profilo.
    const delCoach = p.origine === "coach";
    try { await (delCoach ? api("coach/calendario", { metodo: "DELETE", dati: { id: p.id } }) : api(`pianificati/${p.id}`, { metodo: "DELETE" })); } catch (errore) { bottone.disabled = false; finestra.close(); return avviso(errore.message); }
    finestra.close();
    await caricaMese();
    conAnnulla(tr`«${p.titolo}» eliminato.`, () => delCoach ? rimetti("coach/calendario/ripristina", { ids: [p.id] }, caricaMese) : rimetti("pianificati", { data: p.data, sport: p.sport, titolo: p.titolo, durata_s: p.durata_s, distanza_m: p.distanza_m, note: p.note }, caricaMese));
  }
  async function rimetti(percorso, corpo, dopo) {
    try { await api(percorso, { metodo: "POST", dati: corpo }); if (!segnale.aborted) await dopo(); } catch (errore) { avviso(errore.message); }
  }

  // --- Obiettivi -------------------------------------------------------------------------------

  const METRICHE = {
    distanza_m: { nome: tr("Distanza"), unita: tr("chilometri"), scala: 1000, testo: (v) => km(v, v >= 1e5 || v % 1000 === 0 ? 0 : 1) },
    durata_s: { nome: tr("Tempo"), unita: tr("ore"), scala: 3600, testo: durata },
    dislivello_m: { nome: tr("Dislivello"), unita: tr("metri"), scala: 1, testo: (v) => conUnita(v, "m") },
    uscite: { nome: tr("Uscite"), unita: tr("uscite"), scala: 1, testo: (v) => uscite(Math.round(v)) },
  };
  const PERIODI = { settimana: [tr("Settimana"), tr("a settimana")], mese: [tr("Mese"), tr("al mese")], anno: [tr("Anno"), tr("all'anno")] };

  async function caricaObiettivi() {
    let lista;
    try { ({ obiettivi: lista } = await api("obiettivi", { segnale })); } catch (errore) {
      if (errore.name !== "AbortError") obiettivi.replaceChildren(h("h2", tr("Obiettivi")), h("p.tenue", errore.message));
      return;
    }
    obiettivi.replaceChildren(
      h("header", h("h2", tr("Obiettivi")), h("button.bottone", { type: "button", onclick: finestraObiettivo }, tr("Nuovo obiettivo"))),
      lista.length ? h("ul", lista.map(obiettivo)) : h("p.tenue", tr("Nessun obiettivo. Scegline uno raggiungibile: qui vedrai se sei avanti o indietro rispetto al tempo che passa.")));
  }

  function giorniRimasti(periodo) {
    const o = new Date(), oggi = new Date(o.getFullYear(), o.getMonth(), o.getDate());
    const fine = { settimana: piu(lunedi(oggi), 7), mese: new Date(o.getFullYear(), o.getMonth() + 1, 1), anno: new Date(o.getFullYear() + 1, 0, 1) }[periodo];
    return Math.round((fine - oggi) / 864e5);
  }
  const nomeObiettivo = (o) => `${METRICHE[o.metrica].testo(o.valore)}${COME[o.sport] ? ` ${COME[o.sport]}` : ""} ${PERIODI[o.periodo][1]}`;

  function obiettivo(o) {
    const M = METRICHE[o.metrica], attuale = o.attuale ?? 0, atteso = o.valore * o.quota_tempo, diff = attuale - atteso;
    const mancano = o.valore - attuale, rimasti = giorniRimasti(o.periodo);
    const pari = o.metrica === "uscite" ? Math.round(Math.abs(diff)) === 0 : Math.abs(diff) < o.valore * 0.02;
    const stato = mancano <= 0 ? tr("Obiettivo raggiunto") : pari ? tr("Sei in pari con il tempo") : tr`Sei ${diff > 0 ? tr("avanti") : tr("indietro")} di ${M.testo(o.metrica === "durata_s" ? Math.abs(diff) : arrotonda(Math.abs(diff), o.metrica))}`;
    const resto = mancano <= 0 ? (attuale > o.valore ? tr`${M.testo(attuale - o.valore)} oltre il traguardo.` : tr("Traguardo preciso."))
      : tr`Mancano ${M.testo(o.metrica === "uscite" ? Math.ceil(mancano) : mancano)}, ${rimasti === 1 ? tr("oggi è l'ultimo giorno") : tr`${rimasti} giorni oggi compreso`}.`;
    return h("li.obiettivo", { style: { "--colore": o.sport === "tutti" ? "var(--accento)" : coloreSport(o.sport) } },
      h("div.nome-obiettivo", h("h3", nomeObiettivo(o)), h("p.tenue", resto)),
      h("div.avanzamento", h("div.pista", { role: "progressbar", "aria-label": nomeObiettivo(o), "aria-valuemin": "0", "aria-valuemax": "100", "aria-valuenow": String(Math.min(100, Math.round((100 * attuale) / o.valore))) },
        h("i", { style: { width: `${Math.min(100, (100 * attuale) / o.valore)}%` } }),
        h("b", { style: { left: `${100 * Math.min(1, o.quota_tempo)}%` } })),
      h("div.scala", { "aria-hidden": "true" }, h("span.tacca", { style: { left: `${100 * Math.min(1, o.quota_tempo)}%`, translate: `${-100 * Math.min(1, o.quota_tempo)}% 0` } }, tr("tempo trascorso")))),
      h("div.stato", h("span.numero", M.testo(attuale)), h("strong", stato)),
      h("button.togli", { type: "button", "aria-label": tr`Elimina l'obiettivo ${nomeObiettivo(o)}`, title: tr("Elimina"), onclick: async (e) => {
        e.currentTarget.disabled = true;
        try { await api(`obiettivi/${o.id}`, { metodo: "DELETE" }); } catch (errore) { return avviso(errore.message); }
        await caricaObiettivi();
        obiettivi.querySelector("header button").focus();
        conAnnulla(tr("Obiettivo eliminato."), () => rimetti("obiettivi", { sport: o.sport, metrica: o.metrica, periodo: o.periodo, valore: o.valore }, caricaObiettivi));
      } }, "×"));
  }
  const arrotonda = (v, metrica) => (metrica === "distanza_m" && v > 1e4 ? Math.round(v / 1000) * 1000 : v);

  function finestraObiettivo() {
    let sport = "corsa", metrica = "distanza_m", periodo = "mese";
    const valore = h("input.campo", { type: "text", inputmode: "decimal", autocomplete: "off" });
    const unita = h("span"), sceltaMetrica = h("div");
    const disegna = () => {
      // Chilometri e salita di sport diversi non si sommano: con «tutti» restano tempo e uscite.
      const ammesse = Object.entries(METRICHE).filter(([k]) => sport !== "tutti" || k === "durata_s" || k === "uscite");
      if (!ammesse.some(([k]) => k === metrica)) metrica = "uscite";
      sceltaMetrica.replaceChildren(scelte(ammesse.map(([k, m]) => [k, m.nome]), metrica, (v) => { metrica = v; unita.textContent = tr`Quanto, in ${METRICHE[v].unita}`; }, tr("Che cosa contare")));
      unita.textContent = tr`Quanto, in ${METRICHE[metrica].unita}`;
    };
    disegna();
    apriFinestra(tr("Nuovo obiettivo"), modulo("obiettivi", tr("Crea obiettivo"), () => {
      const v = cifra(valore, tr("Quanto"));
      if (!v) { valore.focus(); throw new Error(tr("Scrivi quanto vuoi raggiungere.")); }
      return { sport, metrica, periodo, valore: Math.round(v * METRICHE[metrica].scala) };
    }, caricaObiettivi,
    scelte([["tutti", tr("Tutti")], ...ORDINE.map((s) => [s, SPORT[s]])], sport, (v) => { sport = v; disegna(); }, tr("Sport")),
    sceltaMetrica,
    h("label.voce", unita, valore),
    scelte(Object.entries(PERIODI).map(([k, [n]]) => [k, tr`Ogni ${n.toLowerCase()}`]), periodo, (v) => { periodo = v; }, tr("Periodo"))));
    valore.focus();
  }

  await Promise.all([caricaMese(), caricaObiettivi()]);
}
