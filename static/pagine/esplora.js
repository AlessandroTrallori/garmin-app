// Esplora nuovi percorsi: proposte calcolate sulle strade della zona, a partire dalle uscite già fatte.
import {
  api, asseX, asseY, avviso, baseGrafico, coloreSport, conUnita, data, durata, grafico, h, km, miniatura, mostraAvviso, movimentoRidotto, numero, perche, scelte, token, vuoto,
} from "../comune.js";
import { NOTA_MAPPA, calorePiatto, comandiMappa, conAlfa, creaMappa, distanza, fonti, indiceDi, limitiDi } from "../mappe.js";
import { DISFA, tr } from "../lingua.js";

export const titolo = tr("Esplora nuovi percorsi");
const FONDI = [["asfalto", tr("asfalto")], ["non_indicato", tr("strada, fondo non indicato")], ["sterrato", tr("sterrato")], ["sentiero", tr("sentiero")]];
const RAGGI = [["300", "300 m"], ["700", "700 m"], ["1500", "1,5 km"], ["3000", "3 km"]];
const niente = { type: "FeatureCollection", features: [] };
const linea = (punti, properties = {}, id) => ({ type: "Feature", id, properties, geometry: { type: "LineString", coordinates: punti } });
const zoom = (...c) => ["interpolate", ["exponential", 1.4], ["zoom"], ...c];

/** Cerchio di `raggio` metri intorno a un punto, come area. */
function cerchio([x, y], raggio) {
  const k = Math.cos((y * Math.PI) / 180), giro = Array.from({ length: 49 }, (_, i) => { const a = (i / 48) * 2 * Math.PI; return [x + (raggio * Math.sin(a)) / (111_320 * k), y + (raggio * Math.cos(a)) / 111_320]; });
  return { type: "Feature", properties: {}, geometry: { type: "Polygon", coordinates: [giro] } };
}
/** Forma del percorso in 0..1, y verso il basso, per la miniatura. */
function forma(punti) {
  const [o, s, e, n] = limitiDi(punti), k = Math.cos((((s + n) / 2) * Math.PI) / 180), lato = Math.max((e - o) * k, n - s) || 1, passo = Math.max(1, Math.floor(punti.length / 90));
  return punti.filter((_, i) => i % passo === 0 || i === punti.length - 1).map(([x, y]) => [0.5 + ((x - (o + e) / 2) * k) / lato, 0.5 - (y - (s + n) / 2) / lato]);
}

export async function monta(el, { segnale }) {
  let d = await api("esplora", { segnale }), scheda = "proposte", scelto = null, modo = null, raggio = "700", vista = null, piatta = null, inverso = false, strade = null, attesa = 0, viva = true;
  let filtri = { ...(d.ricerca?.filtri ?? {}) }, partenza = d.ricerca?.partenza_scelta ? d.ricerca.partenza : null, confronto = null, segni = [], cursore = null, ultimaAttiva = d.lavoro.attiva;

  if (!d.partenza_abituale && !d.in_calcolo && !d.proposte.length && d.attivita.every((a) => !a.n)) {
    el.classList.add("senza-dati");
    el.append(h("h1", tr("Esplora nuovi percorsi")), vuoto(tr("Serve almeno un'uscita con il GPS"), tr("Le proposte partono dai luoghi in cui ti alleni. Premi Aggiorna in alto a destra per scaricare le attività da Garmin.")));
    return null;
  }
  const altezza = () => el.style.setProperty("--alto", `${Math.max(460, innerHeight - Math.max(0, el.getBoundingClientRect().top + scrollY))}px`);
  altezza();
  addEventListener("resize", altezza);

  const tela = h("div.tela"), guida = h("div.guida", { hidden: true, role: "status" }), corpo = h("div.corpo"), testa = h("div.testa");
  const pannello = h("section.pannello", { "aria-label": tr("Proposte") }, testa, corpo);
  const riquadro = h("div.riquadro", tela, guida, h("div.fonti-riga", fonti()));
  el.append(riquadro, pannello);
  const colore = () => coloreSport(d.attivita.find((a) => a.chiave === d.scelta).sport);
  const elencoDi = () => (scheda === "preferiti" ? d.preferiti : scheda === "proposte" ? d.proposte : []);
  const difficolta = (p) => h("span.difficolta", { class: p.difficolta }, h("i", { "aria-hidden": "true" }), d.nomi.difficolta[p.difficolta]);

  // --- Testata del pannello: sport, schede
  function disegnaTesta() {
    testa.replaceChildren(
      h("div.titolo-riga", h("h1", tr("Esplora")), perche("esplora")),
      h("select.campo", { "aria-label": tr("Attività"), onchange: (e) => cambiaAttivita(e.target.value) },
        d.attivita.map((a) => h("option", { value: a.chiave, selected: a.chiave === d.scelta }, `${a.nome}${a.n ? ` (${numero(a.n)} ${a.n === 1 ? tr("uscita") : tr("uscite")})` : ""}`))),
      scelte([["proposte", tr("Proposte")], ["preferiti", tr`Preferiti${d.preferiti.length ? ` ${d.preferiti.length}` : ""}`], ["abitudini", tr("Le tue zone")]], scheda, (v) => { scheda = v; apri(null); }, tr("Sezione")));
  }
  async function cambiaAttivita(chiave) {
    try { d = await api(`esplora?attivita=${chiave}`, { segnale }); } catch (errore) { if (!segnale.aborted) avviso(errore.message); return; }
    filtri = { ...(d.ricerca?.filtri ?? {}) }; partenza = d.ricerca?.partenza_scelta ? d.ricerca.partenza : null; strade = null; mostraStrade(false);
    if (scheda === "preferiti") scheda = "proposte";
    apri(null);
    segui();
  }
  async function ricarica() {
    d = await api(`esplora?attivita=${d.scelta}`, { segnale });
    apri(null);
    segui();
  }

  // --- Ricerca in sottofondo
  async function cerca() {
    try {
      await api("esplora/cerca", { metodo: "POST", dati: { attivita: d.scelta, filtri, partenza: partenza && { lng: partenza.lng, lat: partenza.lat } } });
      d.lavoro = await api("esplora/lavoro");
      if (!d.lavoro.attiva) return ricarica();
      ultimaAttiva = true; scheda = "proposte"; apri(null); segui();
    } catch (errore) { if (!segnale.aborted) avviso(errore.message); }
  }
  function segui() {
    clearTimeout(attesa);
    if (!d.lavoro.attiva || !viva) return;
    ultimaAttiva = true;
    attesa = setTimeout(async () => {
      try {
        d.lavoro = await api("esplora/lavoro", { segnale });
        if (d.lavoro.attiva) { aggiornaLavoro(); segui(); } else if (ultimaAttiva) { ultimaAttiva = false; await ricarica(); }
      } catch (errore) { if (!segnale.aborted) avviso(errore.message); }
    }, 600);
  }
  const barra = h("i"), fase = h("span"), statoLavoro = h("div.lavoro", { role: "status" }, fase, h("div.binario", barra));
  function aggiornaLavoro() {
    const l = d.lavoro;
    fase.textContent = `${l.fase ?? tr("Preparo la ricerca")}${l.totale ? tr`: ${numero(l.fatto)} di ${numero(l.totale)}` : ""}`;
    barra.style.width = `${l.totale ? (100 * l.fatto) / l.totale : 6}%`;
  }

  // --- Filtri
  let filtriAperti = false;
  function riassunto() {
    const tra = (k, unita) => { const [a, b] = [filtri[`${k}_min`], filtri[`${k}_max`]]; return a == null && b == null ? null : a == null ? tr`fino a ${numero(b)} ${unita}` : b == null ? tr`da ${numero(a)} ${unita}` : `${numero(a)}-${numero(b)} ${unita}`; };
    return [tra("distanza", "km"), tra("dislivello", tr("m di salita")), tra("durata", "min"), ...(filtri.difficolta ?? []).map((x) => d.nomi.difficolta[x].toLowerCase()), filtri.terreno && d.nomi.terreni[filtri.terreno].toLowerCase(),
      filtri.forma && (filtri.forma === "anello" ? tr("ad anello") : tr("arrivo diverso")), partenza && tr("partenza scelta")].filter(Boolean);
  }
  function moduloFiltri() {
    const attivi = riassunto();
    const tra = (chiave, nome, unita, passo) => h("div.tra", h("span", nome), ...[tr("min"), tr("max")].map((lato) => h("input.campo", {
      type: "number", inputmode: "numeric", min: 0, step: passo, placeholder: lato === "min" ? tr("da") : tr("a"), value: filtri[`${chiave}_${lato}`], "aria-label": tr`${nome}, ${lato === "min" ? tr("minimo") : tr("massimo")} in ${unita}`,
      oninput: (e) => { if (e.target.value === "") delete filtri[`${chiave}_${lato}`]; else filtri[`${chiave}_${lato}`] = +e.target.value; } })), h("span.tenue", unita));
    const interruttore = (valore, testo) => h("button.pillola", { type: "button", "aria-pressed": String((filtri.difficolta ?? []).includes(valore)), onclick: (e) => {
      const insieme = new Set(filtri.difficolta ?? []);
      insieme.has(valore) ? insieme.delete(valore) : insieme.add(valore);
      filtri.difficolta = [...insieme];
      e.currentTarget.setAttribute("aria-pressed", String(insieme.has(valore)));
    } }, testo);
    return h("details.filtri", { open: filtriAperti, ontoggle: (e) => { filtriAperti = e.target.open; } },
      h("summary", h("strong", tr("Filtri")), h("span.tenue", attivi.length ? attivi.join(", ") : tr("scelgo io in base alle tue uscite"))),
      h("form", { onsubmit: (e) => { e.preventDefault(); filtriAperti = false; cerca(); } },
        tra("distanza", tr("Distanza"), "km", "any"), tra("dislivello", tr("Salita"), "m", "any"), tra("durata", tr("Durata"), "min", "any"),
        h("fieldset", h("legend", tr("Difficoltà per il tuo livello")), Object.entries(d.nomi.difficolta).map(([k, t]) => interruttore(k, t))),
        h("label", h("span", tr("Terreno")), h("select.campo", { onchange: (e) => { if (e.target.value) filtri.terreno = e.target.value; else delete filtri.terreno; } },
          [["", tr("Qualsiasi")], ...Object.entries(d.nomi.terreni)].map(([v, t]) => h("option", { value: v, selected: (filtri.terreno ?? "") === v }, t)))),
        h("div", h("span", tr("Arrivo")), scelte([["", tr("Qualsiasi")], ["anello", tr("Ad anello")], ["linea", tr("In un altro posto")]], filtri.forma ?? "", (v) => { if (v) filtri.forma = v; else delete filtri.forma; }, tr("Arrivo"))),
        h("div", h("span", tr("Partenza")), h("div.riga", h("span.tenue", partenza ? partenza.nome ?? tr("Punto scelto sulla mappa") : tr("La tua abituale")),
          h("button.bottone", { type: "button", onclick: () => scegliPunto("partenza") }, tr("Scegli sulla mappa")), partenza && h("button.bottone", { type: "button", onclick: () => { partenza = null; mostraPartenza(); disegna(); } }, tr("Abituale")))),
        h("div.riga", h("button.bottone.primario", { type: "submit", disabled: d.lavoro.attiva }, tr("Cerca percorsi")),
          attivi.length > 0 && h("button.bottone", { type: "button", onclick: () => { filtri = {}; partenza = null; mostraPartenza(); cerca(); } }, tr("Togli i filtri")))));
  }

  // --- Elenco
  function carta(p) {
    return h("button.carta", { type: "button", onclick: () => apri(p), onpointerenter: () => evidenzia(p.id), onpointerleave: () => evidenzia(null), onfocus: () => evidenzia(p.id), onblur: () => evidenzia(null) },
      miniatura(forma(p.linea), colore(), 58),
      h("span.testo", h("span.tipo", d.nomi.tipi[p.tipo], p.preferita && tr(" · nei preferiti"), p.svolta_id && tr(" · fatto")), h("strong", p.titolo),
        h("span.dati", h("b", km(p.distanza_m, 1)), h("span", conUnita(p.dislivello_m, tr("m di salita"))), h("span", durata(p.durata_s))),
        h("span.dati.tenue", difficolta(p), h("span", tr`${numero(p.nuovo * 100)}% mai percorso`))));
  }
  const FILTRI = { distanza: tr("distanza"), dislivello: tr("salita"), durata: tr("durata"), difficolta: tr("difficoltà"), terreno: tr("terreno"), forma: tr("arrivo") };
  function senzaProposte() {
    const r = d.ricerca;
    if (d.lavoro.attiva) return null;
    if (d.lavoro.errore && d.lavoro.attivita === d.scelta) return h("div.messaggio", h("h2", tr("La ricerca non è riuscita")), h("p", d.lavoro.errore), h("button.bottone.primario", { onclick: cerca }, tr("Riprova")));
    if (d.in_calcolo) return h("div.messaggio", h("h2", tr("Sto ancora leggendo le tue uscite")), h("p", tr`Ne mancano ${numero(d.in_calcolo)}.`), h("button.bottone", { onclick: ricarica }, tr("Ricontrolla")));
    if (!r) return h("div.messaggio", h("h2", tr("Nessuna ricerca ancora")), h("button.bottone.primario", { onclick: cerca }, tr("Cerca percorsi")));
    const colpevoli = Object.keys(FILTRI).filter((k) => r.scarti[k]).sort((a, b) => r.scarti[b] - r.scarti[a]);
    const v = r.vicino;
    return h("div.messaggio", h("h2", tr("Nessun percorso con questi filtri")),
      h("p", colpevoli.length ? tr`Il filtro che ne scarta di più è: ${FILTRI[colpevoli[0]]}.` : tr("In questa zona non trovo giri abbastanza diversi da quelli già visti.")),
      v && h("p.tenue", tr`Il più vicino ha ${km(v.distanza_m, 1)}, ${conUnita(v.dislivello_m, tr("m di salita"))}, ${durata(v.durata_s)}, difficoltà ${d.nomi.difficolta[v.difficolta].toLowerCase()}, terreno ${d.nomi.terreni[v.terreno].toLowerCase()}.`),
      h("button.bottone", { onclick: () => { filtri = {}; partenza = null; mostraPartenza(); cerca(); } }, tr("Togli i filtri e cerca")));
  }
  function elencoProposte() {
    const s = d.ricerca?.stima, a = d.attivita.find((x) => x.chiave === d.scelta);
    const avvertenza = s?.origine === "generica" ? tr`Non ci sono uscite di questo tipo (${a.nome.toLowerCase()}): durata e difficoltà usano valori generici.` : s && s.origine !== "uscite" ? tr`Non ci sono uscite di questo tipo (${a.nome.toLowerCase()}): per la durata uso la tua velocità in «${s.origine}».` : null;
    const pochiSentieri = ["trail", "gravel", "trekking"].includes(d.scelta) && d.proposte.filter((p) => p.terreno === "asfalto").length > d.proposte.length / 2;
    const vuota = d.proposte.length ? null : senzaProposte();
    return [
      moduloFiltri(), d.lavoro.attiva && statoLavoro, avvertenza && h("p.tenue.piccolo", avvertenza),
      pochiSentieri && h("p.tenue.piccolo", tr("Vicino alla partenza ci sono pochi sterrati e sentieri. Per trovarne di più apri i filtri e scegli sulla mappa una partenza più vicina al verde.")),
      vuota ?? h("div.elenco", { class: d.lavoro.attiva ? "vecchio" : null }, d.proposte.map(carta)),
      d.proposte.length > 0 && !d.lavoro.attiva && h("div.riga", h("button.bottone", { onclick: cerca }, tr("Mostrami altre proposte")), h("span.tenue.piccolo", tr`Cercate il ${data(d.creata_il)}`)),
      d.gusti.length > 0 && h("p.tenue.piccolo", tr`Dai tuoi giudizi ho imparato: ${d.gusti.join(", ")}.`), h("p.nota", NOTA_MAPPA),
    ];
  }

  // --- Le tue zone
  function zone() {
    const a = d.abitudini, e = d.ricerca?.esplorato, r = d.ricerca;
    const fascia = (q, f) => (q ? (Math.abs(q.a - q.da) < 0.05 * q.tipica ? f(q.tipica) : `${f(q.da)} - ${f(q.a)}`) : "—");
    const fondi = r?.terreno && FONDI.filter(([k]) => r.terreno[k] >= 0.03).sort((x, y) => r.terreno[y[0]] - r.terreno[x[0]]).map(([k, t]) => `${numero(r.terreno[k] * 100)}% ${t}`).join(", ");
    return [
      a.n ? h("div.blocco", h("h2", tr("Come ti muovi di solito")), h("dl.coppie", [[tr("Distanza"), fascia(a.distanza_m, (v) => km(v, 1))], [tr("Durata"), fascia(a.durata_s, durata)], [tr("Salita"), fascia(a.dislivello_m, (v) => `${numero(v)} m`)],
        [tr("Giri ad anello"), a.anelli == null ? "—" : `${numero(a.anelli * 100)}%`], fondi && [tr("Fondo"), fondi]].filter(Boolean).map(([t, v]) => h("div", h("dt", t), h("dd", v)))),
        h("p.tenue.piccolo", tr`Da ${numero(a.n)} ${a.n === 1 ? tr("uscita") : tr("uscite")} con GPS. Dove c'è un intervallo, la metà centrale delle uscite sta lì dentro.`))
        : h("div.blocco", h("h2", tr("Nessuna uscita di questo tipo")), h("p.tenue", tr("Le proposte partono da valori generici e dalle strade fatte con gli altri sport."))),
      e && e.quota != null && h("div.blocco", h("h2", tr("Quanto conosci la zona"), perche("esplora_nuovo")),
        h("div.conosci", rosa(e.direzioni), h("div", h("span.numero", `${numero(e.quota * 100, e.quota < 0.1 ? 1 : 0)}%`), h("p.tenue", tr`delle strade adatte entro ${km(e.raggio_m, 0)} da ${r.partenza.nome ?? tr("dove parti")}`), direzioneNuova(e.direzioni))),
        h("button.bottone", { "aria-pressed": String(Boolean(strade?.accese)), onclick: () => mostraStrade(!strade?.accese) }, strade?.accese ? tr("Nascondi le strade mai percorse") : tr("Mostra le strade mai percorse"))),
      d.abituali.length > 0 && h("div.blocco", h("h2", tr("I giri che ripeti")), h("div.righe", d.abituali.map((b) => h("a", { href: `#/attivita/${b.id}` }, h("span", b.nome), h("span.tenue", `${km(b.distanza_m, 1)}, ${b.n === 1 ? data(b.data) : tr`${numero(b.n)} volte`}`))))),
      h("div.blocco", h("h2", tr("Zone da evitare")), d.zone.length ? h("div.righe", d.zone.map((z, i) => h("div", h("button.collegamento", { onclick: () => inquadra(limitiDi(cerchio([z.lng, z.lat], z.raggio_m).geometry.coordinates[0])) }, tr`Zona ${i + 1}, raggio ${z.raggio_m < 1000 ? `${numero(z.raggio_m)} m` : km(z.raggio_m, 1)}`),
        h("button.bottone", { onclick: () => togliZona(z) }, tr("Togli"))))) : h("p.tenue", tr("Nessuna. I percorsi non passeranno dalle zone che aggiungi qui.")),
        h("div.riga", scelte(RAGGI, raggio, (v) => { raggio = v; }, tr("Raggio della zona")), h("button.bottone", { onclick: () => scegliPunto("zona") }, tr("Aggiungi sulla mappa")))),
      h("div.blocco", h("h2", tr("Cosa ho imparato dai tuoi giudizi")), h("p", d.gusti.length ? tr`Per ${d.attivita.find((x) => x.chiave === d.scelta).nome.toLowerCase()} cerco ${d.gusti.join(", ")}.` : tr("Ancora niente: dimmi se una proposta ti piace o no, e le prossime cambiano.")),
        d.fatti.length > 0 && h("div.righe", d.fatti.slice(0, 5).map((p) => h("a", { href: `#/attivita/${p.svolta_id}` }, h("span", tr`Fatto: ${p.titolo}`), h("span.tenue", km(p.distanza_m, 1))))),
        (d.gusti.length > 0 || d.esclusi > 0) && h("button.bottone", { onclick: dimentica }, tr("Dimentica giudizi ed esclusioni"))),
    ];
  }
  /** Otto spicchi: lunghi quanto le strade che ci sono, pieni quanto quelle già percorse. */
  function rosa(direzioni) {
    const ns = "http://www.w3.org/2000/svg", svg = document.createElementNS(ns, "svg"), max = Math.max(...direzioni.map((x) => x.strade_m)) || 1;
    svg.setAttribute("viewBox", "-60 -60 120 120"); svg.setAttribute("role", "img");
    svg.setAttribute("aria-label", direzioni.map((x) => tr`${x.nome}: ${x.strade_m ? numero((100 * x.percorse_m) / x.strade_m) : 0}% percorso`).join(", "));
    const spicchio = (i, r, tinta) => {
      const p = document.createElementNS(ns, "path"), [a, b] = [i * 45 - 20.5, i * 45 + 20.5].map((g) => (g * Math.PI) / 180);
      p.setAttribute("d", `M0 0L${r * Math.sin(a)} ${-r * Math.cos(a)}A${r} ${r} 0 0 1 ${r * Math.sin(b)} ${-r * Math.cos(b)}Z`); p.setAttribute("fill", tinta);
      const t = document.createElementNS(ns, "title"); t.textContent = tr`${direzioni[i].nome}: ${km(direzioni[i].percorse_m, 1)} percorsi su ${km(direzioni[i].strade_m, 1)}`; p.append(t);
      svg.append(p);
    };
    direzioni.forEach((x, i) => { const r = 46 * Math.sqrt(x.strade_m / max); spicchio(i, r, token("linea")); if (x.percorse_m) spicchio(i, r * Math.sqrt(x.percorse_m / x.strade_m), colore()); });
    for (const [t, x, y] of [["N", 0, -50], ["E", 53, 3.5], ["S", 0, 57], ["O", -53, 3.5]]) { const s = document.createElementNS(ns, "text"); s.setAttribute("x", x); s.setAttribute("y", y); s.textContent = t; svg.append(s); }
    return svg;
  }
  function direzioneNuova(direzioni) {
    const grandi = direzioni.filter((x) => x.strade_m > 0.4 * Math.max(...direzioni.map((y) => y.strade_m)));
    const meno = grandi.sort((a, b) => a.percorse_m / a.strade_m - b.percorse_m / b.strade_m)[0];
    return meno && h("p", tr`La direzione meno esplorata è ${meno.nome}.`);
  }
  async function dimentica() {
    try { await api(`esplora/giudizi?attivita=${d.scelta}`, { metodo: "DELETE" }); await ricarica(); avviso(tr("Giudizi ed esclusioni dimenticati. I preferiti sono ancora lì.")); } catch (errore) { avviso(errore.message); }
  }

  // --- Scheda di una proposta
  function dettaglio(p) {
    const posizioni = h("div.profilo"), dove = h("div.confronto"), motivi = h("div.motivi", { hidden: true });
    const fondi = FONDI.filter(([k]) => p.fondi_m[k] >= 50);
    const giudica = (dati) => cambia(p, dati);
    const mostraMotivi = () => {
      motivi.hidden = false;
      motivi.replaceChildren(h("span.tenue", tr("Cosa non va?")), ...Object.entries(d.nomi.motivi).map(([k, t]) => h("button.pillola", { type: "button", "aria-pressed": String(p.motivo === k), onclick: () => giudica({ motivo: k }) }, t)));
    };
    if (p.giudizio < 0) mostraMotivi();
    const gpx = `/api/esplora/proposte/${p.id}.gpx${inverso ? "?inverso=1" : ""}`;
    setTimeout(() => { if (posizioni.isConnected) profilo(posizioni, p); caricaConfronto(p, dove); });
    return [
      h("button.bottone.indietro", { onclick: () => apri(null) }, scheda === "preferiti" ? tr("Tutti i preferiti") : tr("Tutte le proposte")),
      h("div", h("span.tipo", d.nomi.tipi[p.tipo]), h("h2.nome", p.titolo)),
      h("div.numeri", ...[[tr("Distanza"), km(p.distanza_m, 1)], [tr("Salita"), conUnita(p.dislivello_m, "m")], [tr("Durata"), durata(p.durata_s)]].map(([t, v]) => h("div", h("span.tenue", t), h("strong", v)))),
      h("div.dati", difficolta(p), perche("esplora_stime"), h("span", p.forma === "anello" ? tr("Ad anello") : tr("Arrivo in un altro posto")), h("span", d.nomi.terreni[p.terreno]), p.quota_max_m != null && h("span", tr`Punto più alto ${numero(p.quota_max_m)} m`)),
      p.svolta_id && h("p", h("a", { href: `#/attivita/${p.svolta_id}` }, tr("Percorso già fatto: apri l'uscita"))),
      h("ul.ragioni", p.perche.map((t) => h("li", t))), h("p", p.descrizione),
      posizioni,
      h("div.fondi", h("div.striscia", { "aria-hidden": "true" }, fondi.map(([k]) => h("i", { class: k, style: { flexGrow: p.fondi_m[k] } }))), h("p.tenue.piccolo", fondi.map(([k, t]) => `${km(p.fondi_m[k], 1)} ${t}`).join(", "))),
      h("div.azioni", h("button.bottone", { class: p.preferita ? "acceso" : "primario", "aria-pressed": String(p.preferita), onclick: () => giudica({ preferita: !p.preferita }) }, p.preferita ? tr("Salvato nei preferiti") : tr("Salva nei preferiti")),
        h("a.bottone", { href: gpx, download: "" }, tr("Scarica GPX")), p.forma === "anello" && h("button.bottone", { "aria-pressed": String(inverso), onclick: () => { inverso = !inverso; apri(p, true); } }, tr("Inverti il verso"))),
      h("details.guida-gpx", h("summary", tr("Come seguirlo con l'orologio")), h("ol", h("li", tr("Scarica il file GPX.")), h("li", tr("Apri "), h("a", { href: "https://connect.garmin.com/app/courses", target: "_blank", rel: "noopener" }, tr("Garmin Connect, sezione Percorsi")), tr(" e importa il file.")), h("li", tr("Salva il percorso e invialo al dispositivo.")),
        h("li", tr("Sull'orologio aprilo dal menu Navigazione dell'attività."))), h("p.tenue.piccolo", tr("Il file lo carichi tu su Garmin: l'app non lo invia da sola. Serve un modello che sappia seguire percorsi."))),
      h("div.giudizio", h("span", tr("Ti piace?")), h("button.pillola", { "aria-pressed": String(p.giudizio > 0), onclick: () => giudica({ giudizio: p.giudizio > 0 ? 0 : 1 }) }, tr("Sì, altri così")),
        h("button.pillola", { "aria-pressed": String(p.giudizio < 0), onclick: () => (p.giudizio < 0 ? giudica({ giudizio: 0 }) : giudica({ giudizio: -1 })) }, tr("No")), h("button.pillola", { onclick: () => escludi(p) }, tr("Non propormelo più"))), motivi,
      dove,
      h("p.nota", tr("Il percorso viene da OpenStreetMap e nessuno l'ha verificato sul posto: controllalo prima di partire e segui i cartelli.")),
    ];
  }
  async function cambia(p, dati) {
    try {
      const r = await api(`esplora/proposte/${p.id}`, { metodo: "PATCH", dati });
      d.gusti = r.gusti;
      for (const lista of [d.proposte, d.preferiti]) { const i = lista.findIndex((x) => x.id === p.id); if (i >= 0) lista[i] = r.proposta; }
      const gia = d.preferiti.some((x) => x.id === p.id);
      if (r.proposta.preferita && !gia) d.preferiti.unshift(r.proposta);
      if (!r.proposta.preferita && gia) d.preferiti = d.preferiti.filter((x) => x.id !== p.id);
      apri(r.proposta, true);
      if (dati.giudizio === 1) avviso(tr("Capito: nelle prossime proposte ne terrò conto."));
      if (dati.motivo === "zona") avviso(tr("Se vuoi evitare del tutto una zona, aggiungila in «Le tue zone»."));
    } catch (errore) { avviso(errore.message); }
  }
  async function escludi(p) {
    try {
      await api(`esplora/proposte/${p.id}`, { metodo: "PATCH", dati: { esclusa: true } });
      await ricarica();
      const nota = h("div", tr("Non lo vedrai più, né lui né giri molto simili. "), h("button.bottone", { onclick: async () => { nota.remove(); try { await api(`esplora/proposte/${p.id}`, { metodo: "PATCH", dati: { esclusa: false } }); await ricarica(); } catch (errore) { avviso(errore.message); } } }, DISFA));
      mostraAvviso(nota);
      setTimeout(() => nota.remove(), 10_000);
    } catch (errore) { if (!segnale.aborted) avviso(errore.message); }
  }
  function profilo(dove, p) {
    if (!p.profilo?.length) return dove.replaceChildren(h("p.tenue", tr("Il profilo delle quote non è disponibile per questa zona.")));
    const lungo = p.profilo.at(-1)[0], punti = inverso ? p.profilo.map(([m, q]) => [lungo - m, q]).reverse() : p.profilo, tinta = colore();
    const g = grafico(dove, {
      ...baseGrafico(), grid: { left: 44, right: 10, top: 10, bottom: 22, outerBoundsMode: "none" },
      tooltip: { ...baseGrafico().tooltip, formatter: ([s]) => { posaCursore(p, s.value[0] / lungo); return tr`${km(s.value[0], 1)}\n${numero(s.value[1])} m di quota`; } },
      xAxis: asseX({ type: "value", max: lungo, axisLabel: { color: token("testo-2"), hideOverlap: true, showMaxLabel: false, formatter: (v) => `${numero(v / 1000)} km` } }),
      yAxis: asseY({ type: "value", scale: true, splitNumber: 3, axisLabel: { color: token("testo-2"), formatter: (v) => `${numero(v)} m` } }),
      series: [{ type: "line", showSymbol: false, data: punti, lineStyle: { color: tinta, width: 2 }, itemStyle: { color: tinta }, areaStyle: { color: conAlfa(tinta, 0.18), origin: "start" } }],
    });
    g.on("globalout", () => posaCursore(p, null));
  }
  async function caricaConfronto(p, dove, con) {
    try { confronto = await api(`esplora/proposte/${p.id}/confronto${con ? `?con=${con}` : ""}`, { segnale }); } catch (errore) { if (!segnale.aborted) avviso(errore.message); return; }
    if (scelto?.id !== p.id || !dove.isConnected) return;
    const u = confronto.uscita;
    vista?.mappa.getSource("confronto").setData(u ? linea(u.linea) : niente);
    if (!u) return;
    const scarto = (a, b, f) => (a == null || b == null ? "—" : `${a >= b ? "+" : "−"}${f(Math.abs(a - b))}`);
    const riga = (t, a, b, f) => h("tr", h("th", { scope: "row" }, t), h("td", f(a)), h("td", f(b)), h("td.tenue", scarto(a, b, f)));
    dove.replaceChildren(h("h3", tr("Accanto a un'uscita già fatta")),
      h("select.campo", { "aria-label": tr("Uscita da confrontare"), onchange: (e) => caricaConfronto(p, dove, e.target.value) }, confronto.scelte.some((x) => x.id === u.id) ? null : h("option", { value: u.id, selected: true }, u.nome),
        confronto.scelte.map((x) => h("option", { value: x.id, selected: x.id === u.id }, `${x.nome}, ${km(x.distanza_m, 1)}, ${data(x.data)}`))),
      h("table", h("thead", h("tr", h("td"), h("th", tr("Proposta")), h("th", tr("Uscita")), h("th", tr("Differenza")))), h("tbody", riga(tr("Distanza"), p.distanza_m, u.distanza_m, (v) => km(v, 1)), riga(tr("Salita"), p.dislivello_m, u.dislivello_m, (v) => conUnita(v, "m")), riga(tr("Durata"), p.durata_s, u.durata_s, durata))),
      h("p.tenue.piccolo", tr`${numero(u.comune * 100)}% di strada in comune. Sulla mappa l'uscita è la linea chiara tratteggiata.`));
  }

  // --- Quadro d'insieme
  function disegna() {
    disegnaTesta();
    aggiornaLavoro();
    const contenuto = scelto ? dettaglio(scelto) : scheda === "abitudini" ? zone() : scheda === "preferiti"
      ? [d.preferiti.length ? h("div.elenco", d.preferiti.map(carta)) : h("div.messaggio", h("h2", tr("Ancora nessun preferito")), h("p", tr("Apri una proposta e salvala: resta qui anche quando le altre cambiano.")))] : elencoProposte();
    corpo.replaceChildren(...contenuto.flat().filter(Boolean));
  }
  function apri(p, fermo = false) {
    if (p?.id !== scelto?.id) inverso = false;
    scelto = p; confronto = null;
    disegna();
    if (!fermo) { pannello.scrollTop = 0; if (p && innerWidth <= 900) riquadro.scrollIntoView({ block: "start", behavior: movimentoRidotto ? "auto" : "smooth" }); }
    aggiornaMappa(!fermo);
  }

  // --- Mappa
  const puntiDi = (p) => (inverso ? [...p.linea].reverse() : p.linea);
  const margini = () => ({ top: 60, bottom: 50, left: 50, right: 70 });
  function inquadra(l, durataMs = 900) {
    if (!vista?.viva) return;
    const cam = vista.mappa.cameraForBounds(l, { padding: margini(), maxZoom: 15.5 });
    if (cam) vista.mappa.easeTo({ ...cam, bearing: 0, pitch: scelto ? 40 : 0, duration: movimentoRidotto ? 0 : durataMs });
  }
  function limitiVisti() {
    const punti = scelto ? scelto.linea : elencoDi().flatMap((p) => p.linea);
    if (punti.length) return limitiDi(punti);
    const c = partenza ?? d.ricerca?.partenza ?? d.partenza_abituale ?? { lng: 12.5, lat: 41.9 };
    return limitiDi(cerchio([c.lng, c.lat], 2500).geometry.coordinates[0]);
  }
  const segno = (classe, dove, testo) => { const s = new vista.ml.Marker({ element: h(`div.segno.${classe}`, { title: testo }, classe === "luogo" ? h("span", testo) : null), anchor: classe === "luogo" ? "left" : "center", opacityWhenCovered: "0.4" }).setLngLat(dove).addTo(vista.mappa); segni.push(s); return s; };
  let segnoPartenza = null;
  function mostraPartenza() {
    segnoPartenza?.remove(); segnoPartenza = null;
    const c = partenza ?? d.ricerca?.partenza ?? d.partenza_abituale;
    if (vista?.viva && c && !scelto) { segnoPartenza = segno("partenza", [c.lng, c.lat], tr("Partenza")); segni.pop(); }
  }
  function aggiornaMappa(muovi) {
    if (piatta) return piatta();
    if (!vista?.viva) return;
    const m = vista.mappa, lista = elencoDi();
    segni.forEach((s) => s.remove()); segni = []; cursore = null;
    m.getSource("proposte").setData({ type: "FeatureCollection", features: scelto ? [] : lista.map((p) => linea(p.linea, { id: p.id }, p.id)) });
    m.getSource("scelto").setData(scelto ? linea(puntiDi(scelto)) : niente);
    m.getSource("confronto").setData(confronto?.uscita ? linea(confronto.uscita.linea) : niente);
    m.getSource("zone").setData({ type: "FeatureCollection", features: d.zone.map((z) => cerchio([z.lng, z.lat], z.raggio_m)) });
    for (const id of ["proposte", "proposte-alone"]) m.setPaintProperty(id, "line-color", colore());
    mostraPartenza();
    if (scelto) {
      const punti = puntiDi(scelto);
      if (distanza(punti[0], punti.at(-1)) > 60) segno("arrivo", punti.at(-1), tr("Arrivo"));
      segno("partenza", punti[0], tr("Partenza"));
      for (const l of scelto.luoghi.filter((x) => ["cima", "belvedere", "castello"].includes(x.tipo) || (x.tipo === "stazione" && scelto.forma === "linea")).slice(0, 6)) segno("luogo", [l.lng, l.lat], `${l.nome ?? tr("Punto panoramico")}${l.tipo === "cima" && l.quota ? `, ${numero(l.quota)} m` : ""}`);
      cursore = segno("cursore", punti[0], ""); cursore.getElement().hidden = true;
    }
    if (muovi) inquadra(limitiVisti());
  }
  function posaCursore(p, quota) {
    if (!cursore) return;
    cursore.getElement().hidden = quota == null;
    if (quota == null) return;
    const punti = puntiDi(p);
    p.strada ??= p.linea.reduce((s, q, i) => { s.push(i ? s[i - 1] + distanza(p.linea[i - 1], q) : 0); return s; }, []);
    const lungo = p.strada.at(-1), i = indiceDi(p.strada, (inverso ? 1 - quota : quota) * lungo);
    cursore.setLngLat(inverso ? punti[punti.length - 1 - i] : punti[i]);
  }
  let acceso = null;
  function evidenzia(id) {
    if (!vista?.viva) return;
    if (acceso != null) vista.mappa.setFeatureState({ source: "proposte", id: acceso }, { sopra: false });
    if ((acceso = id) != null) vista.mappa.setFeatureState({ source: "proposte", id }, { sopra: true });
  }
  async function mostraStrade(si) {
    if (!si) { if (strade) strade.accese = false; vista?.viva && vista.mappa.getSource("strade-note")?.setData(niente); if (scheda === "abitudini" && !scelto) disegna(); return; }
    try { strade ??= await api(`esplora/strade?attivita=${d.scelta}`, { segnale }); } catch (errore) { if (!segnale.aborted) avviso(errore.message); return; }
    strade.accese = true;
    if (!vista?.viva) return avviso(tr("Per vedere le strade serve la mappa, che in questo browser non è disponibile."));
    const molte = (coordinate, fatta) => ({ type: "Feature", properties: { fatta }, geometry: { type: "MultiLineString", coordinates: coordinate } });
    vista.mappa.getSource("strade-note").setData({ type: "FeatureCollection", features: [molte(strade.nuove, false), molte(strade.fatte, true)] });
    const c = d.ricerca.partenza;
    inquadra(limitiDi(cerchio([c.lng, c.lat], strade.raggio_m * 0.8).geometry.coordinates[0]));
    disegna();
  }
  function scegliPunto(cosa) {
    if (!vista?.viva) return avviso(tr("Per scegliere un punto serve la mappa, che in questo browser non è disponibile."));
    modo = cosa;
    guida.hidden = false;
    guida.replaceChildren(h("span", cosa === "partenza" ? tr("Premi sulla mappa il punto da cui vuoi partire") : tr("Premi sulla mappa il centro della zona da evitare")), h("button.bottone", { onclick: finePunto }, tr("Annulla")));
    vista.mappa.getCanvas().style.cursor = "crosshair";
    if (innerWidth <= 900) riquadro.scrollIntoView({ block: "start" });
  }
  function finePunto() { modo = null; guida.hidden = true; if (vista?.viva) vista.mappa.getCanvas().style.cursor = ""; }
  async function puntoScelto({ lng, lat }) {
    const cosa = modo;
    finePunto();
    if (cosa === "partenza") { partenza = { lng, lat }; filtriAperti = true; mostraPartenza(); return disegna(); }
    try {
      d.zone.push(await api("esplora/zone", { metodo: "POST", dati: { lng, lat, raggio_m: +raggio } }));
      disegna(); aggiornaMappa(false);
      const nota = h("div", tr("Zona aggiunta. "), h("button.bottone", { onclick: () => { nota.remove(); cerca(); } }, tr("Rifai la ricerca")));
      mostraAvviso(nota); setTimeout(() => nota.remove(), 10_000);
    } catch (errore) { avviso(errore.message); }
  }
  async function togliZona(z) {
    try { await api(`esplora/zone/${z.id}`, { metodo: "DELETE" }); d.zone = d.zone.filter((x) => x.id !== z.id); disegna(); aggiornaMappa(false); } catch (errore) { avviso(errore.message); }
  }

  disegna();
  segui();
  creaMappa(tela, { limiti: limitiVisti(), segnale, margine: margini(), esagera: 1.3 }).then((v) => {
    if (segnale.aborted) return;
    if (!v) {
      el.classList.add("senza-webgl");
      piatta = () => { const lista = scelto ? [scelto] : elencoDi(); if (lista.length) calorePiatto(tela, lista.map((p) => ({ sport: d.attivita.find((a) => a.chiave === p.attivita).sport, punti: p.linea })), limitiVisti(), coloreSport, margini)(() => true, scelto?.linea); else tela.replaceChildren(); };
      piatta(); addEventListener("resize", piatta);
      return;
    }
    vista = v;
    strati(v.mappa);
    riquadro.append(comandiMappa(v.mappa, h("button.tutto", { type: "button", title: tr("Inquadra tutto"), "aria-label": tr("Inquadra tutto"), onclick: () => inquadra(limitiVisti()) }, h("i.cornice"))));
    v.mappa.on("click", (e) => {
      if (modo) return puntoScelto(e.lngLat);
      if (scelto) return;
      const { x, y } = e.point, f = v.mappa.queryRenderedFeatures([[x - 7, y - 7], [x + 7, y + 7]], { layers: ["proposte"] })[0];
      const p = f && elencoDi().find((q) => q.id === f.properties.id);
      if (p) apri(p);
    });
    v.mappa.on("mousemove", "proposte", (e) => { if (!modo) { v.mappa.getCanvas().style.cursor = "pointer"; evidenzia(e.features[0].properties.id); } });
    v.mappa.on("mouseleave", "proposte", () => { if (!modo) { v.mappa.getCanvas().style.cursor = ""; evidenzia(null); } });
    aggiornaMappa(true);
    if (strade?.accese) mostraStrade(true);
  }).catch((errore) => { if (!segnale.aborted) console.warn(errore); });

  return () => { viva = false; clearTimeout(attesa); removeEventListener("resize", altezza); if (piatta) removeEventListener("resize", piatta); vista?.libera(); };
}

function strati(mappa) {
  const [accento, testo, fondo, male, corsa] = ["accento", "testo", "fondo", "male", "nuoto"].map(token), tondo = { "line-cap": "round", "line-join": "round" };
  for (const id of ["zone", "strade-note", "proposte", "confronto", "scelto"]) mappa.addSource(id, { type: "geojson", data: niente, tolerance: 0.2 });
  const strato = (id, source, paint, altro = {}) => mappa.addLayer({ id, type: "line", source, layout: tondo, paint, ...altro }, "sopra-dati");
  mappa.addLayer({ id: "zone", type: "fill", source: "zone", paint: { "fill-color": male, "fill-opacity": 0.16 } }, "sopra-dati");
  strato("zone-bordo", "zone", { "line-color": male, "line-width": 1.4, "line-dasharray": [3, 2] });
  strato("strade-nuove", "strade-note", { "line-color": testo, "line-width": zoom(11, 0.7, 16, 3), "line-opacity": 0.55 }, { filter: ["!", ["get", "fatta"]] });
  strato("strade-fatte", "strade-note", { "line-color": corsa, "line-width": zoom(11, 1.8, 16, 6) }, { filter: ["get", "fatta"] });
  const sopra = (si, no) => ["case", ["boolean", ["feature-state", "sopra"], false], si, no];
  strato("proposte-alone", "proposte", { "line-color": testo, "line-width": zoom(9, 8, 15, 20), "line-blur": zoom(9, 6, 15, 16), "line-opacity": sopra(0.7, 0.16) });
  strato("proposte", "proposte", { "line-color": testo, "line-width": zoom(9, 1.8, 15, 4), "line-opacity": sopra(1, 0.75) });
  strato("scelto-alone", "scelto", { "line-color": accento, "line-width": zoom(8, 12, 15, 26), "line-blur": zoom(8, 10, 15, 22), "line-opacity": 0.4 });
  strato("scelto-contorno", "scelto", { "line-color": fondo, "line-width": zoom(8, 4, 15, 9), "line-opacity": 0.6 });
  strato("scelto", "scelto", { "line-color": accento, "line-width": zoom(8, 2.4, 15, 5) });
  strato("confronto", "confronto", { "line-color": testo, "line-width": zoom(8, 1.4, 15, 2.6), "line-opacity": 0.8, "line-dasharray": [2, 2] }, { layout: { "line-join": "round" } });
}
