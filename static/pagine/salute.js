// Salute: dalle misure alle abitudini, dalle abitudini a poche azioni concrete, con le fonti accanto.
import { api, approfondisci, asseX, asseY, avviso, baseGrafico, coloreSport, comeData, data, durata, grafico, h, numero, perche, rimando, scelte, SPORT, token, vuoto } from "../comune.js";
import { attendiCalcoli } from "./forma.js";
import { LOCALE, minuscola, tr } from "../lingua.js";

export const titolo = tr("Salute");

// Due pagine di lettura più due di servizio, raggiungibili dal piede. I vecchi indirizzi delle schede portano dove è finito il loro contenuto.
const VECCHIE = { scoperte: "abitudini", opportunita: "", azioni: "", progressi: "" };
const GIORNI = [tr("lun"), tr("mar"), tr("mer"), tr("gio"), tr("ven"), tr("sab"), tr("dom")];
const STATI = { bene: tr("Va bene"), migliorabile: tr("Si può migliorare"), ignoto: tr("Dati insufficienti") };
const GIUDIZI = { presto: tr("Troppo presto"), primi_segnali: tr("Primi segnali"), funziona: tr("Sembra funzionare"), nessuna_differenza: tr("Nessuna differenza chiara"), peggiora: tr("Va nella direzione opposta"), poca_aderenza: tr("Fatta troppo poco per giudicare"), senza_confronto: tr("Manca il confronto"), abitudine: tr("Conta l'abitudine") };
const VOTI = { beneficio: tr("Beneficio"), prove: tr("Prove"), pertinenza: tr("Riguarda te"), facilita: tr("Facilità"), sostenibilita: tr("Sostenibilità") };

export async function monta(el, { params, segnale }) {
  if (params[0] in VECCHIE) { location.replace(`#/salute${VECCHIE[params[0]] && `/${VECCHIE[params[0]]}`}`); return null; }
  const scheda = params[0] in VISTE ? params[0] : "panoramica";
  const corpo = h(`div.scheda-${scheda}.corpo`);
  let dati;
  const disegna = () => corpo.replaceChildren(...[VISTE[scheda](dati, { fai, aggiorna })].flat(Infinity).filter((x) => x != null && x !== false));
  const aggiorna = async () => {
    dati = await api("salute", { segnale });
    if (!segnale.aborted) disegna();
  };
  /** Una scrittura, poi la pagina si rilegge: aderenza e consigli cambiano insieme. */
  const fai = async (percorso, metodo, corpoDati, fatto) => {
    try {
      await api(percorso, { metodo, dati: corpoDati });
      await aggiorna();
      if (fatto) avviso(fatto);
      return true;
    } catch (errore) { if (errore.name !== "AbortError") avviso(errore.message); return false; }
  };
  dati = await api("salute", { segnale });
  el.append(corpo);
  if (!dati.giorni_totali && scheda !== "fonti" && scheda !== "dati") {
    corpo.append(vuoto(tr("Garmin non ha ancora fornito dati sulla salute"), tr("Servono un orologio indossato anche di notte e la sincronizzazione con Garmin Connect. Poi premi «Aggiorna» in alto.")));
    return null;
  }
  attendiCalcoli(segnale, dati);
  disegna();
  return null;
}

// --- Mattoni -----------------------------------------------------------------------------------

const segno = (stato) => h("i.segno", { class: stato, "aria-hidden": "true" });
const orario = (m) => { const x = ((Math.round(m) % 1440) + 1440) % 1440; return `${Math.floor(x / 60)}:${String(x % 60).padStart(2, "0")}`; };
const leggi = (v, unita) => (v == null ? "—" : unita === "durata" ? durata(v) : unita === "ora" ? orario(v) : `${numero(v)} ${tr(unita)}`);
const solido = (s) => h("span.solidita", { class: s }, h("i", { "aria-hidden": "true" }), h("i", { "aria-hidden": "true" }), h("i", { "aria-hidden": "true" }), { consolidata: tr("Consolidata"), moderata: tr("Moderata"), preliminare: tr("Preliminare") }[s]);
const rimandi = (chiavi, fonti) => h("ul.rimandi", chiavi.map((k) => h("li", h("a", { href: fonti[k].url, target: "_blank", rel: "noopener noreferrer" }, `${fonti[k].autori.split(/,| e /)[0]}, ${fonti[k].anno}`), h("span.tenue", ` ${fonti[k].tipo}. `), fonti[k].risultato, h("span.limite", tr("Limiti: "), fonti[k].limiti), solido(fonti[k].solidita))));

function svg(tag, attributi, ...figli) {
  const e = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attributi ?? {})) e.setAttribute(k, v);
  e.append(...figli);
  return e;
}

const piede = (qui) => h("p.piede", [["", tr("In breve")], ["fonti", tr("Fonti dei consigli")], ["dati", tr("Dati usati")]].filter(([k]) => k !== qui).map(([k, nome]) => h("a", { href: `#/salute${k && `/${k}`}` }, nome)));
const nonMedico = () => h("p.tenue.piccolo.limiti-medici", tr("Questa sezione non fa diagnosi e non sostituisce un medico. Con dolore al petto, svenimento, fiato che manca a riposo o altri sintomi che preoccupano, non aspettare i dati: senti un medico, o il 112 se è urgente."));

// --- In breve ----------------------------------------------------------------------------------

function panoramica(d, { fai }) {
  const { principali, altre } = d.opportunita, corso = d.piano.length;
  const prima = corso < d.massimo_azioni && principali.find((o) => !o.sospesa), righe = d.piano.filter((a) => a.risultato.giudizio !== "presto");
  const testa = d.guida.fermo ? tr("Adesso conta fermarsi.") : corso ? tr("Continua con quello che hai scelto.") : prima ? prima.titolo : tr("Le tue abitudini reggono bene.");
  return [
    d.attenzioni.length > 0 && attenzioni(d.attenzioni),
    h("section.apertura",
      h("div.detto", h("p.sopra", d.guida.fermo ? tr("Dal coach") : corso ? tr("In questo momento") : prima ? tr("Da dove cominciare") : tr("In questo momento")), h("h1", testa),
        d.guida.fermo ? h("p.frase", d.guida.fermo) : corso ? h("p.frase", tr("Una o due abitudini alla volta si mantengono meglio.")) : prima ? [h("p.frase", prima.osservazione), prima.azione && h("p.frase", tr("Per cominciare: "), h("b", `${prima.azione.titolo}, ${volte(prima.azione.volte)}`), tr(". Trovi tutto più sotto."))] : h("p.frase", tr("Non ci sono opportunità chiare nei dati di oggi: non serve inventarne.")),
        d.guida.fermo && h("div.tasti", h("a.bottone.primario", { href: "#/coach" }, tr("Apri il coach")))),
      quadrante(d.giornata)),
    corso > 0 && azioni(d, { fai }),
    h("section.aree", h("h2", tr("Come vanno le tue abitudini")),
      h("ul", d.quadro.map((a) => h("li", h("h3", segno(a.stato), a.nome), h("span.stato", STATI[a.stato]), h("div", h("p", a.testo), a.punti_forti.filter((t) => t !== a.testo).map((t) => h("p.tenue", t)))))),
      h("p.tenue.piccolo", tr("Non c'è un voto unico: sommare passi, sonno e battito darebbe un numero senza significato. Per numeri e andamenti: "), h("a", { href: "#/recupero" }, tr("sonno e recupero")), ", ", h("a", { href: "#/salute/abitudini" }, tr("abitudini")), ".")),
    principali.length > 0 && h("section.consigli", h("h2.titolo", corso ? tr("Altre idee, quando vorrai") : tr("Che cosa puoi cambiare")),
      h("p.tenue", tr("In ordine di priorità. Scegline una o due: la segui qui e fra qualche settimana vedi se funziona. "), perche("salute_priorita")),
      h("ol.elenco", principali.map((o, i) => h("li", voceOpportunita(o, d, fai, i === 0 && !corso))))),
    righe.length > 0 && h("section.gruppo", h("h2", tr("Sta funzionando? "), perche("salute_risultato")), h("div.risultati", righe.map((a) => rigaRisultato(a, d, fai)))),
    h("div.altro", (d.concluse.length > 0 || d.imparato.length > 0) && approfondisci(tr("Che cosa hai già provato"), tr("Le azioni chiuse e che cosa hanno insegnato"),
      d.concluse.length > 0 && h("div.risultati", d.concluse.map((a) => rigaRisultato(a, d, fai))),
      d.imparato.length > 0 && h("section.gruppo", h("h2", tr("Cosa ho imparato su di te")), h("ul", d.imparato.map((x) => h("li", segno(x.segno === "bene" ? "bene" : "ignoto"), h("span", h("b", x.titolo), ". ", x.testo)))))),
    altre.length > 0 && approfondisci(tr("Possono aspettare"), tr`${altre.length === 1 ? tr("Un'idea") : tr`${altre.length} idee`} con meno peso`, h("div.elenco", altre.map((o) => voceOpportunita(o, d, fai, false)))),
      rimando(tr("Le tue abitudini in numeri"), tr("Passi, minuti attivi, orari del sonno e cinque domande facoltative"), "#/salute/abitudini")),
    nonMedico(), piede(""),
  ];
}

const volte = (n) => (n === 7 ? tr("tutti i giorni") : n === 1 ? tr("una volta a settimana") : tr`${n} giorni a settimana`);
const attenzioni = (voci) => h("section.attenzioni", { role: "note" }, h("h2", tr("Da far vedere a un medico")), voci.map((v) => h("p", v.testo)));

/** Il quadrante: 24 ore, una riga per notte. I bordi frastagliati sono gli orari irregolari. */
function quadrante({ sonno, allenamenti }) {
  const lato = 440, c = lato / 2, punto = (min, r) => { const a = (min / 1440) * 2 * Math.PI - Math.PI / 2; return [c + r * Math.cos(a), c + r * Math.sin(a)]; };
  const arco = (da, a, r) => { const [x0, y0] = punto(da, r), [x1, y1] = punto(a, r); return `M${x0.toFixed(1)} ${y0.toFixed(1)}A${r} ${r} 0 ${a - da > 720 ? 1 : 0} 1 ${x1.toFixed(1)} ${y1.toFixed(1)}`; };
  const figura = svg("svg", { viewBox: `0 0 ${lato} ${lato}`, role: "img", "aria-label": sonno ? tr`Le tue 24 ore: sonno di solito dalle ${orario(sonno.inizio)} alle ${orario(sonno.fine)}, ${sonno.n} notti; ${allenamenti.length} allenamenti nelle ultime 4 settimane.` : tr("Le tue 24 ore: mancano gli orari del sonno.") });
  for (let o = 0; o < 24; o += 1) {
    const [x0, y0] = punto(o * 60, 186), [x1, y1] = punto(o * 60, o % 6 ? 190 : 196);
    figura.append(svg("line", { x1: x0, y1: y0, x2: x1, y2: y1, class: "tacca" }));
    if (o % 6 === 0) { const [x, y] = punto(o * 60, 208), t = svg("text", { x, y: y + 5, "text-anchor": "middle", class: "ora" }); t.textContent = o; figura.append(t); }
  }
  figura.append(svg("circle", { cx: c, cy: c, r: 186, class: "bordo" }));
  if (sonno) {
    const passo = Math.min(4, 100 / sonno.n);
    sonno.inizi.forEach((inizio, i) => {
      const p = svg("path", { d: arco(inizio, sonno.fini[i], 72 + i * passo), class: "notte", "stroke-width": passo * 0.62 }), t = svg("title");
      t.textContent = tr`Notte finita ${data(sonno.date[i], { weekday: "long", day: "numeric", month: "long" })}: ${orario(inizio)}–${orario(sonno.fini[i])}`;
      p.append(t); figura.append(p);
    });
  }
  for (const a of allenamenti) {
    const p = svg("path", { d: arco(a.inizio, a.inizio + Math.max(12, a.durata), 179), class: "seduta", style: `stroke:${coloreSport(a.sport)}` }), t = svg("title");
    t.textContent = `${SPORT[a.sport] ?? tr("Altro")}, ${data(a.data, { day: "numeric", month: "long" })}, ${orario(a.inizio)}, ${a.durata} min`;
    p.append(t); figura.append(p);
  }
  const mezzo = (y, classe, testo) => { const t = svg("text", { x: c, y, "text-anchor": "middle", class: classe }); t.textContent = testo; figura.append(t); };
  if (sonno) { mezzo(c + 2, "fascia", `${orario(sonno.inizio)}–${orario(sonno.fine)}`); mezzo(c + 24, "sotto", tr("il tuo sonno")); } else mezzo(c + 5, "sotto", tr("orari del sonno assenti"));
  return h("figure.quadrante", figura, h("figcaption.tenue.piccolo", sonno ? tr`Ogni arco è una notte, la più recente all'esterno. Se i bordi sono allineati, gli orari sono regolari.${allenamenti.length ? tr(" Sul bordo, gli allenamenti.") : ""}` : tr("Servono almeno 14 notti con inizio e fine del sonno negli ultimi 28 giorni.")));
}

// --- Abitudini ------------------------------------------------------------------------------------

function abitudini(d, { fai }) {
  // Sonno, battito, HRV e stress hanno già i loro grafici in «Sonno e recupero»: qui c'è solo il resto.
  const mie = d.abitudini.filter((a) => !["sonno_s", "fc_riposo", "hrv_ms", "stress"].includes(a.chiave)), presenti = mie.filter((a) => a.n.mese), assenti = mie.filter((a) => !a.n.mese);
  return [
    h("header.testa", h("h1", tr("Come vivi, in media")), h("p.frase", tr("Conta ciò che si ripete. Un giorno strano resta un giorno strano; un cambiamento lo segnalo solo quando dura. "), perche("salute_tendenza"))),
    h("section.misure", presenti.map(rigaAbitudine)),
    assenti.length > 0 && h("p.tenue", tr`Garmin non ha fornito negli ultimi 28 giorni: ${assenti.map((a) => minuscola(a.nome)).join(", ")}.`),
    d.minuti && linee(d.minuti),
    d.giornata.sonno && regolarita(d.giornata.sonno),
    d.settimana_tipo.length > 0 && h("section", h("h2", tr("La tua settimana tipo")), h("p.tenue", tr("Media di ogni giorno nelle ultime 8 settimane.")), h("div.ritmi", d.settimana_tipo.map(ritmo))),
    domande(d, fai),
    scoperte(d),
    piede("abitudini"),
  ];
}

function rigaAbitudine(a) {
  const finestre = [[tr("Ultimo giorno"), a.giorno], [tr("7 giorni"), a.settimana], [tr("28 giorni"), a.mese], [tr("90 giorni"), a.trimestre]];
  return h("details.misura-riga", h("summary",
    h("span.nome", a.nome), h("span.valore", leggi(a.mese ?? a.settimana, a.unita)), scia(a), h("span.lettura", { class: a.tendenza?.chiaro ? "dura" : null }, a.frase)),
    h("dl.finestre", finestre.map(([t, v]) => h("div", h("dt", t), h("dd", leggi(v, a.unita)))), a.fascia && h("div", h("dt", tr("Di solito tra")), h("dd", tr`${leggi(a.fascia[0], a.unita)} e ${leggi(a.fascia[1], a.unita)}`))));
}

/** Medie settimanali con, dietro, la fascia abituale. */
function scia(a) {
  const v = a.settimane.map((s) => s.valore), veri = v.filter((x) => x != null);
  if (veri.length < 3) return h("span.scia");
  const L = 220, H = 44, min = Math.min(...veri, a.fascia?.[0] ?? Infinity), max = Math.max(...veri, a.fascia?.[1] ?? -Infinity), y = (x) => H - 4 - ((x - min) / (max - min || 1)) * (H - 8), x = (i) => 4 + (i / Math.max(1, v.length - 1)) * (L - 8);
  const s = svg("svg", { viewBox: `0 0 ${L} ${H}`, "aria-hidden": "true", preserveAspectRatio: "none" });
  if (a.fascia) s.append(svg("rect", { x: 0, width: L, y: y(a.fascia[1]), height: Math.max(2, y(a.fascia[0]) - y(a.fascia[1])), class: "fascia" }));
  let tratto = "", su = false;
  v.forEach((q, i) => { if (q == null) su = false; else { tratto += `${su ? "L" : "M"}${x(i).toFixed(1)} ${y(q).toFixed(1)}`; su = true; } });
  s.append(svg("path", { d: tratto, class: "linea", "vector-effect": "non-scaling-stroke" }));
  return h("span.scia", { title: tr("Medie settimanali; la fascia è il tuo solito") }, s);
}

function linee(m) {
  const tetto = Math.max(320, m.equivalenti * 1.05), q = (v) => `${(100 * v) / tetto}%`;
  return h("section.oms", h("h2", tr("I minuti che contano per le linee guida")), h("p.tenue", tr("Una settimana tipica delle ultime 4. L'OMS consiglia 150–300 minuti moderati; quelli vigorosi valgono doppio.")),
    h("div.barra-oms", { role: "img", "aria-label": tr`${m.equivalenti} minuti equivalenti; consigliati da 150 a 300` }, h("i.zona", { style: { left: q(150), width: q(150) } }), h("i.mod", { style: { width: q(m.moderati) } }), h("i.vig", { style: { left: q(m.moderati), width: q(2 * m.vigorosi) } })),
    h("div.tacche", { "aria-hidden": "true" }, [0, 150, 300].map((v) => h("span", { style: { left: q(v) } }, v))),
    h("p", h("b", tr`${numero(m.equivalenti)} minuti equivalenti`), tr`: ${numero(m.moderati)} moderati e ${numero(m.vigorosi)} vigorosi.`));
}

const regolarita = (s) => h("section", h("h2", tr("Regolarità del sonno "), perche("salute_regolarita")),
  h("p", tr`Di solito il sonno va dalle ${orario(s.inizio)} alle ${orario(s.fine)}. L'ora di addormentarsi oscilla di circa ${numero(s.var_inizio)} minuti, quella del risveglio di circa ${numero(s.var_fine)}.`),
  h("p.tenue", s.indice != null && tr`Indice di regolarità ${numero(s.indice)} su 100. `, s.weekend != null && Math.abs(s.weekend) >= 30 && (s.weekend > 0 ? tr`Nel fine settimana la notte si sposta di circa ${numero(s.weekend)} minuti in avanti.` : tr`Nel fine settimana la notte si sposta di circa ${numero(-s.weekend)} minuti indietro.`)));

function ritmo(r) {
  const max = Math.max(...r.valori.filter((v) => v != null));
  return h("figure.ritmo", h("figcaption", r.nome), h("div.colonne", r.valori.map((v, i) => h("div", { title: tr`${GIORNI[i]}: ${leggi(v, r.unita)}, ${r.n[i]} giorni` }, h("span.cifra", v == null ? "—" : r.unita === "durata" ? numero(v / 3600, 1) : v >= 1000 ? `${numero(v / 1000, 1)}k` : numero(v)), h("i", { style: { height: v == null ? "0" : `${(90 * v) / max}px` } }), h("span.tenue", GIORNI[i])))), h("span.tenue.piccolo", r.unita === "durata" ? tr("ore") : tr(r.unita)));
}

function domande(d, fai) {
  return h("section.domande", h("h2", tr("Cinque cose che l'orologio non sa")), h("p.tenue", tr("Facoltative. Restano su questo computer e servono solo a scegliere consigli che ti riguardano davvero.")),
    d.domande.map((q) => h("fieldset", h("legend", q.testo), h("div.scala", q.scelte.map(([v, t]) => h("button", { type: "button", "aria-pressed": String(d.risposte[q.chiave] === v), onclick: () => fai("salute/risposte", "PUT", { [q.chiave]: d.risposte[q.chiave] === v ? null : v }) }, t))), h("span.tenue.piccolo", q.perche))));
}

// --- Scoperte -----------------------------------------------------------------------------------------

function scoperte(d) {
  const legami = d.scoperte.filter((s) => s.tipo === "relazione"), altre = d.scoperte.filter((s) => s.tipo !== "relazione" && !s.giornaliera), giorno = d.scoperte.filter((s) => s.giornaliera);
  const voce = (s) => {
    const tela = s.grafico && h("div.nuvola", { role: "img", "aria-label": tr`${s.grafico.y[0]} rispetto a ${s.grafico.x[0]}, un punto per giorno` });
    if (tela) requestAnimationFrame(() => tela.isConnected && nuvola(tela, s.grafico));
    return h("article.scoperta", { class: tela ? "con-grafico" : null }, h("div", h("h3", s.titolo), h("dl", h("div", h("dt", tr("Misurato")), h("dd", s.misurato)), h("div", h("dt", tr("Interpretazione")), h("dd", s.interpretazione))),
      s.fonti?.length > 0 && h("p.piccolo.tenue", tr("Fonte: "), s.fonti.map((k) => h("a", { href: d.fonti[k].url, target: "_blank", rel: "noopener noreferrer" }, `${d.fonti[k].autori.split(/,| e /)[0]}, ${d.fonti[k].anno}`)))), tela);
  };
  return [
    altre.length > 0 && h("section.gruppo", h("h2", tr("Cosa emerge dai tuoi dati")), altre.map(voce)),
    giorno.length > 0 && h("section.gruppo", h("h2", tr("Fuori dal solito, adesso")), giorno.map(voce)),
    approfondisci(tr("Che cosa va insieme a che cosa"), tr("Relazioni deboli tra le tue misure, da leggere con cautela"), h("section.gruppo", h("p.tenue", tr("Come le cerco "), perche("salute_relazioni")), legami.length ? legami.map(voce) : h("p.tenue", d.relazioni_provate ? tr`Ho controllato ${d.relazioni_provate} possibili relazioni tra allenamento, passi, sonno, stress, HRV e battito. Nessuna supera il rumore dei tuoi giorni: preferisco dirtelo che mostrarti un caso.` : tr("Servono almeno 35 giorni in cui due misure siano presenti insieme.")))),
  ];
}

function nuvola(tela, g) {
  const b = baseGrafico(), asse = (u) => (v) => (u === "durata" ? `${numero(v / 3600, 1)} h` : u === "ora" ? orario(v) : numero(v));
  const nome = { nameLocation: "middle", nameTextStyle: { color: token("testo-2") } };
  grafico(tela, { ...b, grid: { left: 60, right: 16, top: 14, bottom: 48, outerBoundsMode: "none" },
    tooltip: { ...b.tooltip, trigger: "item", formatter: ({ value: v }) => `${data(v[2], { weekday: "long", day: "numeric", month: "long" })}\n${g.x[0]}: ${leggi(v[0], g.x[1])}\n${g.y[0]}: ${leggi(v[1], g.y[1])}` },
    xAxis: asseX({ type: "value", scale: true, name: g.x[0], nameGap: 30, ...nome, axisLabel: { color: token("testo-2"), formatter: asse(g.x[1]), hideOverlap: true } }),
    yAxis: asseY({ type: "value", scale: true, name: g.y[0], nameGap: 46, ...nome, axisLabel: { color: token("testo-2"), formatter: asse(g.y[1]) } }),
    series: [{ type: "scatter", data: g.punti, symbolSize: 8, itemStyle: { color: token("nuoto"), opacity: 0.7 } }] });
}

// --- Opportunità ---------------------------------------------------------------------------------------

function voceOpportunita(o, d, fai, aperta) {
  const pieno = d.piano.length >= d.massimo_azioni;
  return h("details.opportunita", { open: aperta },
    h("summary", h("span.titolo-o", o.titolo), h("span.priorita", { class: o.priorita }, tr`Priorità ${tr(o.priorita)}`), h("span.tenue.osserva", o.osservazione)),
    h("div.dentro",
      o.azione && h("div.da-fare", h("span.etichetta", tr("Cosa fare")), h("p.grande", o.azione.titolo, h("small", volte(o.azione.volte))), h("p", o.azione.come),
        o.sospesa ? h("p.sospesa", o.sospesa) : o.stato === "in_corso" ? h("p.tenue", tr("È già tra le tue azioni.")) : h("div.tasti", h("button.bottone.primario", { type: "button", disabled: pieno, onclick: async () => { if (await fai("salute/azioni", "POST", { chiave: o.chiave }, tr("Aggiunta alle tue azioni."))) document.querySelector(".p-salute .piano")?.scrollIntoView({ block: "center" }); } }, tr("Aggiungi alle mie azioni")), o.azione.coach && h("a.bottone", { href: "#/coach/scelte" }, tr("Apri il coach"))),
        pieno && o.stato !== "in_corso" && !o.sospesa && h("p.piccolo.tenue", tr`Hai già ${d.massimo_azioni} azioni in corso: chiudine una prima di aggiungerne altre.`)),
      !o.azione && h("div.da-fare", h("span.etichetta", tr("Cosa fare")), h("p.grande", o.chiave === "recupero" ? tr("Qualche giorno più leggero") : tr("Prima servono gli orari del sonno")), o.chiave === "recupero" && [h("p", tr("Quanto e come alleggerire lo decide il Coach, che vede anche il carico. Se la stanchezza dura o c'è altro che non va, parlane con un medico.")), h("a.bottone.primario", { href: "#/coach" }, tr("Apri il coach"))]),
      h("dl.ragioni",
        riga(tr("Osservazione"), [o.osservazione, h("span.origine", o.origine === "misurato" ? tr("Misurato da Garmin") : tr("Riferito da te"))]), riga(tr("Perché conta"), o.interpretazione), riga(tr("Beneficio atteso"), o.atteso),
        riga(tr("Come si verifica"), o.verifica.join(", ")), o.imparato && riga(tr("Con te"), o.imparato)),
      h("details.prove", h("summary", tr`Le prove e il punteggio: ${o.fonti.length === 1 ? tr("uno studio") : tr`${o.fonti.length} studi`}`), h("p.tenue", h("span.voti", tr`${o.punti} su 100. `, Object.entries(VOTI).map(([k, t]) => `${t} ${numero(o.voti[k], o.voti[k] % 1 ? 1 : 0)}/5`).join(", "))), rimandi(o.fonti, d.fonti))));
}
const riga = (t, v) => h("div", h("dt", t), h("dd", v));

// --- Azioni ------------------------------------------------------------------------------------------------

function spunta(a, g, fai) {
  if (!g) return null;
  const fatto = g.fatto === true, chiuso = g.futuro || g.prima || a.sospesa;
  const quando = comeData(g.data).toLocaleDateString(LOCALE, { weekday: "long", day: "numeric", month: "long" });
  return h("button.casella", { type: "button", disabled: chiuso, class: [fatto ? "fatta" : g.fatto === false ? "no" : "", g.previsto ? "prevista" : ""].join(" "), "aria-pressed": String(fatto), "aria-label": `${a.azione.titolo}, ${quando}: ${fatto ? tr("fatta") : g.previsto ? tr("in programma") : tr("non in programma")}`,
    title: g.a_mano ? tr("Segnata da te") : fatto ? tr("Riconosciuta dai dati Garmin") : null,
    // Primo tocco segna, secondo toglie: un no esplicito serve solo per correggere ciò che ha visto l'orologio.
    onclick: () => fai("salute/diario", "PUT", { azione: a.id, giorno: g.data, fatto: fatto ? (g.a_mano ? null : false) : g.a_mano ? null : true }) }, fatto ? "✓" : "");
}

function azioni(d, { fai }) {
  const abitudine = d.fonti.singh2024;
  return [
    h("section.piano", h("h2.titolo", tr("Le tue azioni, questa settimana")), h("p.tenue.guida", tr("Tocca un giorno quando l'hai fatta. Ciò che l'orologio riconosce si segna da solo; il bordo chiaro indica i giorni in programma.")), h("div.riga-piano.intestazione", { "aria-hidden": "true" }, h("span"), GIORNI.map((g, i) => h("span", { class: d.piano[0].giorni[i].data === d.oggi ? "oggi" : null }, g))),
      d.piano.map((a) => h("article.azione-p",
        h("div.riga-piano", h("div", h("h2", a.azione.titolo), h("p.tenue.piccolo", tr`${volte(a.azione.volte)}, dal ${data(a.iniziata, { day: "numeric", month: "long" })}`)), a.giorni.map((g) => spunta(a, g, fai))),
        a.sospesa ? h("p.sospesa", tr`In pausa: ${minuscola(a.sospesa)}`) : h("p", a.azione.come),
        a.prossimo && h("div.revisione", h("p", a.prossimo.testo), h("button.bottone.primario", { type: "button", onclick: () => (a.prossimo.tipo === "ferma" ? fai(`salute/azioni/${a.id}`, "PATCH", { chiudi: true }, tr("Azione chiusa. Il risultato resta qui sotto.")) : fai(`salute/azioni/${a.id}`, "PATCH", { gradino: a.prossimo.tipo === "facile" ? -1 : 1 }, tr("Piano aggiornato."))) }, a.prossimo.tasto)),
        h("div.tasti", a.azione.coach && h("a.bottone", { href: "#/coach" }, tr("Apri il coach")), a.piu_facile && a.prossimo?.tipo !== "facile" && h("button.bottone", { type: "button", onclick: () => fai(`salute/azioni/${a.id}`, "PATCH", { gradino: -1 }, tr("Ora è più facile.")) }, tr("Più facile")),
          h("button.bottone", { type: "button", onclick: () => scegliGiorni(a, fai) }, tr("Cambia giorni")), h("button.bottone", { type: "button", onclick: () => fai(`salute/azioni/${a.id}`, "PATCH", { chiudi: true }, tr("Azione chiusa. Il risultato resta qui sotto.")) }, tr("Chiudi")))))),
    h("p.tenue.piccolo", tr`${abitudine.risultato} Saltare un giorno non azzera nulla. `, h("a", { href: abitudine.url, target: "_blank", rel: "noopener noreferrer" }, tr`Singh, ${abitudine.anno}`)),
  ];
}

function scegliGiorni(a, fai) {
  let giorni = new Set(a.azione.giorni);
  const f = h("dialog.finestra-coach", { onclose: () => f.remove() }, h("h2", tr("In quali giorni?")), h("p.tenue", a.azione.titolo),
    h("div.scala", { style: { margin: "18px 0" } }, GIORNI.map((g, i) => h("button", { type: "button", "aria-pressed": String(giorni.has(i)), onclick: (e) => { giorni.has(i) ? giorni.delete(i) : giorni.add(i); e.currentTarget.setAttribute("aria-pressed", String(giorni.has(i))); } }, g))),
    h("div.azioni", h("button.bottone", { type: "button", onclick: () => f.close() }, tr("Annulla")), h("button.bottone.primario", { type: "button", onclick: async () => { if (!giorni.size) return avviso(tr("Scegli almeno un giorno.")); if (await fai(`salute/azioni/${a.id}`, "PATCH", { giorni: [...giorni] }, tr("Giorni aggiornati."))) f.close(); } }, tr("Salva"))));
  document.body.append(f); f.showModal();
}

// --- Risultati ---------------------------------------------------------------------------------------

function rigaRisultato(a, d, fai) {
  const r = a.risultato, tela = r.serie.length > 6 && h("div.prima-dopo", { role: "img", "aria-label": tr`${r.serie_di[0]}, prima e dopo l'inizio` });
  if (tela) requestAnimationFrame(() => tela.isConnected && primaDopo(tela, a));
  return h("article.risultato", h("div", h("p.piccolo.tenue", `${data(a.iniziata, { day: "numeric", month: "short" })} – ${a.finita ? data(a.finita, { day: "numeric", month: "short" }) : tr("in corso")}`), h("h3", a.azione.titolo), h("p.giudizio", { class: r.giudizio }, GIUDIZI[r.giudizio]), h("p", r.testo),
    a.aderenza != null && h("div.aderenza", h("span.settimane", { "aria-hidden": "true" }, a.settimane.slice(-12).map((s) => h("i", { title: tr`Settimana del ${data(s.inizio, { day: "numeric", month: "short" })}: ${s.fatte} su ${s.volte}` }, h("b", { style: { height: `${100 * Math.min(1, s.fatte / s.volte)}%` } })))), h("span", tr`Rispettata al ${numero(100 * a.aderenza)}%`)),
    r.esiti.slice(1).filter((e) => e.confronto).map((e) => h("p.piccolo.tenue", tr`${e.nome}: ${leggi(e.confronto.prima, e.unita)} prima, ${leggi(e.confronto.dopo, e.unita)} dopo${e.confronto.chiaro ? "." : tr(", dentro le normali oscillazioni.")}`)),
    a.stato !== "attiva" && h("button.bottone.togli", { type: "button", onclick: () => fai(`salute/azioni/${a.id}`, "DELETE", undefined, tr("Tolta dallo storico.")) }, tr("Togli dallo storico"))), tela);
}

const etichettaY = (u) => ({ color: token("testo-2"), formatter: (v) => (u === "durata" ? `${numero(v / 3600, 1)} h` : u === "ora" ? orario(v) : numero(v)) });
function primaDopo(tela, a) {
  const b = baseGrafico(), { serie, serie_di: [nome, u] } = a.risultato, prima = serie.filter(([g]) => g < a.iniziata), dopo = serie.filter(([g]) => g >= a.iniziata), media = (v) => v.reduce((t, [, x]) => t + x, 0) / v.length;
  const segmento = (v, colore) => (v.length < 3 ? [] : [{ type: "line", data: [[v[0][0], media(v)], [v.at(-1)[0], media(v)]], showSymbol: false, silent: true, tooltip: { show: false }, lineStyle: { width: 3, color: colore }, z: 5 }]);
  grafico(tela, { ...b, grid: { left: 54, right: 12, top: 26, bottom: 26, outerBoundsMode: "none" }, tooltip: { ...b.tooltip, trigger: "item", formatter: ({ value: v }) => `${data(v[0], { weekday: "short", day: "numeric", month: "long" })}\n${nome}: ${leggi(v[1], u)}` },
    xAxis: asseX({ type: "time", axisLabel: { color: token("testo-2"), hideOverlap: true, formatter: (t) => new Date(t).toLocaleDateString(LOCALE, { day: "numeric", month: "short" }) } }), yAxis: asseY({ type: "value", scale: true, axisLabel: etichettaY(u) }),
    series: [{ type: "scatter", data: prima, symbolSize: 6, itemStyle: { color: token("testo-3") } }, { type: "scatter", data: dopo, symbolSize: 6, itemStyle: { color: token("nuoto") }, markLine: { silent: true, symbol: "none", label: { formatter: tr("inizio"), color: token("testo-2"), position: "end" }, lineStyle: { color: token("testo-3"), type: "solid" }, data: [{ xAxis: a.iniziata }] } }, ...segmento(prima, token("testo-2")), ...segmento(dopo, token("nuoto"))] });
}

// --- Fonti e dati --------------------------------------------------------------------------------------------------

function fonti(d) {
  const elenco = h("div.schede-fonti"), tutte = Object.entries(d.fonti);
  const mostra = (s) => elenco.replaceChildren(...tutte.filter(([, f]) => s === "tutte" || f.solidita === s).map(([k, f]) => h("article",
    h("header", h("span.tenue.piccolo", `${f.tipo}, ${f.anno}`), solido(f.solidita)), h("h3", f.risultato), h("p", h("b", tr("Limiti. ")), f.limiti), d.usi[k].length > 0 && h("p", h("b", tr("Usata per. ")), d.usi[k].join("; "), "."),
    h("p.citazione.piccolo.tenue", `${f.autori}. ${f.titolo}. ${f.dove}. `, h("a", { href: f.url, target: "_blank", rel: "noopener noreferrer" }, tr("Apri l'articolo")), tr` Letto: ${tr(f.letto)}.`))));
  mostra("tutte");
  return [
    h("header.testa", h("h1", tr("Su cosa si basano i consigli")), h("p.frase", tr`${tutte.length} fonti, controllate una per una il 28 dicembre 2026. I riassunti sono miei: per i dettagli apri l'articolo.`)),
    h("dl.legenda", Object.entries(d.solidita).map(([k, t]) => h("div", h("dt", solido(k)), h("dd.tenue", t)))),
    h("div.comandi", scelte([["tutte", tr("Tutte")], ["consolidata", tr("Consolidate")], ["moderata", tr("Moderate")], ["preliminare", tr("Preliminari")]], "tutte", mostra, tr("Solidità"))), elenco, piede("fonti"),
  ];
}

function datiMiei(d, { fai }) {
  const esclusi = new Set(d.gruppi.filter((g) => !g.usato).map((g) => g.chiave));
  return [
    h("header.testa", h("h1", tr("Decidi tu cosa entra")), h("p.frase", tr("Tutto resta su questo computer: questa sezione non manda nulla a nessuno. Ciò che togli qui non viene usato per i consigli; le altre pagine non cambiano."))),
    h("section.interruttori", d.gruppi.map((g) => h("label.spunta", h("input", { type: "checkbox", checked: g.usato, onchange: (e) => { e.target.checked ? esclusi.delete(g.chiave) : esclusi.add(g.chiave); fai("salute/dati", "PUT", { esclusi: [...esclusi] }); } }), h("span", g.nome)))),
    h("section", h("h2", tr("Quanto sono completi")), h("div.tavola", h("table", h("thead", h("tr", h("th", tr("Misura")), h("th", tr("Giorni su 28")), h("th", tr("Quanto fidarsi")))), h("tbody", d.copertura.map((c) => h("tr", h("td", c.nome), h("td.quanti", h("span.pieno", { "aria-hidden": "true" }, h("i", { style: { width: `${(100 * c.giorni) / 28}%` } })), c.escluso ? tr("escluso") : c.giorni ? numero(c.giorni) : tr("assente")), h("td.tenue", c.nota)))))),
      h("p.piccolo.tenue", tr("Fonti sull'accuratezza: "), ["doherty2024", "schyvens2024", "siepe2025"].map((k, i) => [i > 0 && ", ", h("a", { href: d.fonti[k].url, target: "_blank", rel: "noopener noreferrer" }, `${d.fonti[k].autori.split(/,| e /)[0]} ${d.fonti[k].anno}`)]), ".")),
    h("section", h("h2", tr("Cosa manca")), h("ul.manca", d.non_disponibili.map((t) => h("li", t)))),
    h("section", h("h2", tr("Ricominciare da capo")), h("p.tenue", tr("Cancella risposte, azioni e giorni segnati in questa sezione. I dati scaricati da Garmin restano.")), h("div.tasti", h("button.bottone", { type: "button", onclick: () => conferma(fai) }, tr("Cancella ciò che ho scritto qui")))),
    nonMedico(), piede("dati"),
  ];
}

function conferma(fai) {
  const f = h("dialog", { onclose: () => f.remove() }, h("h2", tr("Cancellare azioni e risposte?")), h("p.tenue", { style: { margin: "12px 0 20px" } }, tr("Si perdono anche i confronti prima e dopo. Non si può annullare.")),
    h("div.tasti", h("button.bottone", { onclick: () => f.close() }, tr("Tieni tutto")), h("button.bottone.primario", { onclick: async () => { if (await fai("salute/tutto", "DELETE", undefined, tr("Cancellato."))) f.close(); } }, tr("Cancella"))));
  document.body.append(f); f.showModal();
}

const VISTE = { panoramica, abitudini, fonti, dati: datiMiei };
