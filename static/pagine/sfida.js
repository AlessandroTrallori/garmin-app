// Due uscite sulla stessa strada, una contro l'altra: #/sfida/<a>/<b>
import {
  ASSENTE, api, asseX, asseY, avviso, baseGrafico, comeData, coloreSport, data, grafico, h, km, movimentoRidotto, numero, ora, perche, ritmo, scelte, tempo, token, vuoto,
} from "../comune.js";
import { comandiMappa, conAlfa, creaMappa, distanza, fonti, guida, indiceDi, limitiDi, mescola, svolta } from "../mappe.js";
import { aPasso } from "./attivita.js";
import { inglese, tr } from "../lingua.js";

export const titolo = tr("Sfida");

const LUCI = 26; // punti di ogni scia
const interpola = (xs, ys, x) => {
  const k = Math.max(1, indiceDi(xs, x)), q = Math.min(1, Math.max(0, (x - xs[k - 1]) / (xs[k] - xs[k - 1] || 1)));
  return ys[k - 1] + (ys[k] - ys[k - 1]) * q;
};
const NIENTE = { top: 0, bottom: 0, left: 0, right: 0 };
const passoKm = (lunga, quanti) => [100, 200, 500, 1000, 2000, 5000, 10_000, 20_000].find((x) => lunga / x <= quanti) ?? 50_000;
const limita = (v, min, max) => Math.min(max, Math.max(min, v));

// ------------------------------------------------------------ Nomi

/** Le due uscite si distinguono dalla data; dall'ora se sono dello stesso giorno. */
function nomina(a, b) {
  const stessoGiorno = a.inizio.slice(0, 10) === b.inizio.slice(0, 10), anno = a.inizio.slice(0, 4) !== b.inizio.slice(0, 4) ? { year: "numeric" } : {};
  return [a, b].map((r) => {
    const g = comeData(r.inizio).getDate(), articolo = inglese ? "" : [1, 8, 11].includes(g) ? "l’" : "il ";
    const breve = stessoGiorno ? ora(r.inizio) : data(r.inizio, { day: "numeric", month: "short", ...anno });
    return {
      breve, chi: stessoGiorno ? tr`l’uscita delle ${breve}` : `${articolo}${g === 1 && !inglese ? breve.replace("1", "1º") : breve}`,
      grande: stessoGiorno ? breve : data(r.inizio, { day: "numeric", month: "long" }), sotto: stessoGiorno ? data(r.inizio, { day: "numeric", month: "long", year: "numeric" }) : tr`${data(r.inizio, { weekday: "long", ...(anno.year ? { day: "numeric", month: "long", year: "numeric" } : {}) })}, ore ${ora(r.inizio)}`,
    };
  });
}
const maiuscola = (s) => s.charAt(0).toUpperCase() + s.slice(1);
/** Un distacco: "14 s", "1:23 min". */
const scarto = (s) => { s = Math.round(Math.abs(s)); return s < 60 ? [numero(s), "s"] : [tempo(s), s < 3600 ? "min" : "h"]; };
const scartoTesto = (s) => scarto(s).join(" ");

// ------------------------------------------------------------ Calcoli

/** Un'uscita che corre: dove si trova, quanto va veloce e quando passa da un punto. */
function atleta(tr) {
  const { t, strada, dist, lng, lat, fc } = tr, fine = t.at(-1);
  // Tempo del primo arrivo a ogni metro: si tengono solo i punti che avanzano.
  const mm = [strada[0]], tt = [t[0]];
  strada.forEach((m, i) => { if (m > mm.at(-1) + 0.05) { mm.push(m); tt.push(t[i]); } });
  return {
    fine, conFc: Boolean(fc?.some((v) => v != null)),
    metro: (T) => (T >= fine ? strada.at(-1) : interpola(t, strada, T)),
    punto: (T) => { const k = Math.max(1, indiceDi(t, T)), q = limita((T - t[k - 1]) / (t[k] - t[k - 1] || 1), 0, 1); return [lng[k - 1] + (lng[k] - lng[k - 1]) * q, lat[k - 1] + (lat[k] - lat[k - 1]) * q]; },
    arrivo: (m) => interpola(mm, tt, m),
    velocita: (T) => { const da = limita(T - 8, 0, fine), a = limita(T + 8, 0, fine); return a > da ? (interpola(t, dist, a) - interpola(t, dist, da)) / (a - da) : 0; },
    fc: (T) => fc?.[indiceDi(t, Math.min(T, fine))] ?? null,
  };
}

function prepara(d) {
  const A = atleta(d.tracce.a), B = atleta(d.tracce.b), { strada: metri, lng, lat } = d.tracce.a;
  // La linea su cui si guida: solo i punti che avanzano, così le soste non creano nodi.
  const punti = [], strada = [], lunghi = [0];
  metri.forEach((m, i) => { if (!punti.length || m > strada.at(-1) + 0.5) { punti.push([lng[i], lat[i]]); strada.push(m); } });
  for (let i = 1; i < punti.length; i++) lunghi.push(lunghi[i - 1] + distanza(punti[i - 1], punti[i]));
  const lunga = strada.at(-1), xs = d.distacco.map((p) => p[0]), ys = d.distacco.map((p) => p[1]);
  // Chi era davanti in ogni tratto: cambia solo oltre un secondo e mezzo, per non contare il rumore del GPS.
  const tratti = [{ m: 0, chi: null }], sorpassi = [];
  let ultimoZero = 0;
  ys.forEach((s, i) => {
    if (i && Math.sign(s) !== Math.sign(ys[i - 1])) ultimoZero = xs[i];
    const chi = s > 1.5 ? "a" : s < -1.5 ? "b" : null, prima = tratti.at(-1);
    if (!chi || chi === prima.chi) return;
    if (!prima.chi) prima.chi = chi;
    else { tratti.push({ m: ultimoZero, chi }); sorpassi.push({ m: ultimoZero, chi }); }
  });
  const bici = d.a.sport === "bici", respiro = Math.min(lunga * 0.08, bici ? 700 : 260);
  return {
    d, A, B, punti, strada, lunga, xs, ys, tratti, sorpassi, bici, respiro, limiti: limitiDi(punti), fine: Math.max(A.fine, B.fine), via: guida(punti, strada, Math.max(20, respiro)),
    distacco: (m) => interpola(xs, ys, m), quota: (m) => interpola(strada, lunghi, m) / (lunghi.at(-1) || 1), quandoPassa: (m) => Math.min(A.arrivo(m), B.arrivo(m)),
    zoom: bici ? 14.6 : 15.9, zoomSolo: bici ? 13.6 : 14.7, zoomMinimo: bici ? 11 : 12.4, volo: limita(lunga / 200, 40, 95),
  };
}

// ------------------------------------------------------------ Pagina

export async function monta(el, { params, segnale }) {
  let [a, b] = params.map((x) => Number(x) || 0);
  if (!a) { location.replace("#/attivita"); return null; }
  let avversari = [], d;
  try {
    ({ avversari } = await api(`sfida/avversari/${a}`, { segnale }));
    b ||= avversari[0]?.id;
    if (!b) throw new Error(tr("Nessun'altra uscita segue questa strada nello stesso verso. Quando ripeterai il percorso potrai sfidarla da qui."));
    d = await api(`sfida/${a}/${b}`, { segnale });
  } catch (errore) {
    if (segnale.aborted) return null;
    el.append(h("h1", tr("Sfida")), vuoto(tr("Questa sfida non si può correre"), errore.message, h("div.uscite",
      avversari.filter((x) => x.id !== b).slice(0, 4).map((x) => h("a.bottone", { href: `#/sfida/${a}/${x.id}` }, tr`Sfida ${data(x.data)}`)), h("a.bottone", { href: `#/attivita/${a}` }, tr("Torna all'uscita")))));
    return null;
  }
  return arena(el, { d, avversari, segnale });
}

function arena(el, { d, avversari, segnale }) {
  let conta = false; // le soste entrano nel tempo?
  let s, nomi, colori, fase = "prima", T = 0, va = false, velocita = 1, davanti = null, base = null, piatta = false, libera = false;
  let giro = 0, prima = null, ultimoTesto = 0, ultimaTinta = 0, scintille = [], attese = [], turno = 0, scelta = null, graficoEsito = null, vistaPiatta = null;
  const cam = { bussola: null, zoom: null, peso: 0.5, solo: null };
  const testo = token("testo"), fondo = token("fondo"), accento = token("accento");

  // --- Struttura
  const tela = h("div.tela"), luci = h("canvas.luci", { "aria-hidden": "true" }), c = luci.getContext("2d");
  const fianchi = ["a", "b"].map((k) => { const x = { nome: h("strong"), titolo: h("span.tenue"), ritmo: h("span.numero"), fc: h("span.numero"), stato: h("span.stato", { hidden: true }) }; x.voceFc = h("div", x.fc, h("span", tr("FC"))); x.nomeRitmo = h("span"); x.el = h(`section.fianco.${k}`, h("header", h("i.segno"), h("div", x.nome, x.titolo), x.stato), h("div.valori", h("div", x.ritmo, x.nomeRitmo), x.voceFc)); return x; });
  const secondi = h("span.secondi"), metri = h("span.metri"), chiDavanti = h("span.chi"), distacco = h("div.distacco", { "data-chi": "pari" }, secondi, h("p", metri, chiDavanti));
  const annuncio = h("div.annuncio", { role: "status" }), conto = h("div.conto", { "aria-hidden": "true" });
  const striscia = h("div.striscia"), cursore = h("input", { type: "range", min: 0, max: 1000, step: 1, value: 0, "aria-label": tr("Punto della sfida"), oninput: () => scorri(cursore.value / 1000) });
  const orologio = h("span.orologio"), tasto = h("button.bottone.primario.gioca", { type: "button", onclick: () => (va ? ferma() : riparti()) });
  const plancia = h("div.plancia", striscia, h("div.tasti", tasto, h("button.bottone", { type: "button", onclick: () => { T = 0; azzera(); aggiorna(0, true); riparti(); } }, tr("Da capo")),
    scelte([[1, "1×"], [2, "2×"], [4, "4×"]], 1, (v) => { velocita = v; }, tr("Velocità")), orologio, h("button.bottone.coda-tasti", { type: "button", onclick: () => mostraEsito() }, tr("Esito")), h("button.bottone.coda-tasti", { type: "button", onclick: () => mostraPrima() }, tr("Esci"))));
  const inizio = h("section.inizio", { "aria-label": tr("Prima della sfida") }), finale = h("section.finale", { "aria-label": tr("Esito") });
  const palco = h("div.arena", { "data-fase": "prima" }, tela, h("div.velo"), luci, h("div.gara", fianchi.map((x) => x.el), distacco, annuncio, plancia), conto, inizio, finale, h("div.fonti-riga", fonti()));
  el.append(palco);

  const fuori = [...document.querySelectorAll(".testata, .sottomenu, .salta")];
  for (const x of fuori) x.inert = true;
  document.documentElement.style.overflow = "hidden";
  const chiudi = () => { location.hash = `#/attivita/${s.d.a.id}`; };

  // --- Dati: si possono cambiare senza ricreare la mappa
  function usa(nuovi, altri) {
    d = nuovi; avversari = altri ?? avversari;
    s = prepara(d); nomi = nomina(d.a, d.b); colori = { a: coloreSport(d.a.sport), b: accento };
    el.style.setProperty("--a", colori.a); el.style.setProperty("--b", colori.b);
    document.title = tr`${nomi[0].breve} contro ${nomi[1].breve} · I miei allenamenti`;
    const conFc = s.A.conFc || s.B.conFc;
    fianchi.forEach((x, i) => { x.nome.textContent = nomi[i].breve; x.titolo.textContent = [d.a, d.b][i].nome; x.nomeRitmo.textContent = aPasso(d.a.sport) ? tr("Passo") : tr("Velocità"); x.voceFc.hidden = !conFc; });
    disegnaStriscia(); T = 0; azzera();
    if (base) { base.mappa.getSource("strada").setData(linea(s.punti)); base.mappa.getSource("evidenza").setData(vuota); }
    mostraPrima(true);
  }
  function azzera() { davanti = null; scintille = []; cam.bussola = cam.zoom = cam.solo = null; cam.peso = 0.5; annuncio.classList.remove("vivo"); }
  async function cambia(a, b) {
    const mio = ++turno;
    inizio.classList.add("attende");
    try {
      const [nuovi, altri] = await Promise.all([api(`sfida/${a}/${b}${conta ? "?soste=si" : ""}`, { segnale }), a === d.a.id ? null : api(`sfida/avversari/${a}`, { segnale })]);
      if (mio !== turno || segnale.aborted) return;
      history.replaceState(null, "", `#/sfida/${a}/${b}`);
      usa(nuovi, altri?.avversari);
    } catch (errore) { if (!segnale.aborted) { conta = d.esito.conta_soste; mostraPrima(true); avviso(errore.message); } } finally { inizio.classList.remove("attende"); }
  }
  const poi = (f, ms) => { attese.push(setTimeout(f, ms)); };
  const smettiAttese = () => { attese.forEach(clearTimeout); attese = []; conto.replaceChildren(); };
  function passaA(nuova) {
    smettiAttese(); va = false; fase = nuova; palco.dataset.fase = nuova; vistaPiatta = null; evidenzia(null);
    if (nuova !== "esito") { graficoEsito = null; finale.replaceChildren(); }
    if (nuova !== "prima") inizio.replaceChildren();
    tasto.textContent = tr("Vai");
  }

  // ---------------------------------------------------------- Prima del via

  function mostraPrima(subito) {
    passaA("prima");
    T = 0; azzera();
    const lato = (r, n, k, t) => h(`div.sfidante.${k}`, h("i.segno"), h("h2", n.grande), h("p.tenue", maiuscola(n.sotto)), h("p.nome", r.nome), h("p.tempo", h("span.numero", tempo(t)), h("span.tenue", tr("nel tratto comune"))));
    const quota = Math.min(d.comune.quota_a, d.comune.quota_b), note = [tr`${km(d.comune.distanza_m, 1)} di strada in comune${quota < 0.9 ? tr`, il ${numero(100 * quota)}% dell'uscita più lunga` : ""}`];
    if (d.deviazioni.length) note.push(tr("Per un breve tratto le strade si dividono o manca il GPS: lì il distacco è stimato"));
    const via = h("button.bottone.primario.parti", { type: "button", onclick: () => parti() }, tr("Via"));
    inizio.replaceChildren(h("button.bottone.chiudi", { type: "button", onclick: chiudi }, tr("Chiudi")),
      h("h1.salta-vista", tr`Sfida: ${nomi[0].breve} contro ${nomi[1].breve}`),
      h("div.duello", lato(d.a, nomi[0], "a", d.esito.tempo_a_s), h("div.mezzo", h("span", tr("contro")), h("button.bottone", { type: "button", onclick: () => cambia(d.b.id, d.a.id) }, tr("Scambia"))), lato(d.b, nomi[1], "b", d.esito.tempo_b_s)),
      h("div.partenza", avversari.length > 1 && h("div.avversari", h("h3", tr("Avversario"), h("small", tr("tempi dell'uscita intera, senza pause"))), h("div.rosa", { role: "group", "aria-label": tr("Scegli l'avversario") }, avversari.map((x) => h("button.rivale", {
        type: "button", "aria-pressed": String(x.id === d.b.id), onclick: () => x.id !== d.b.id && cambia(d.a.id, x.id),
      }, h("strong", data(x.data, { day: "numeric", month: "short", ...(x.data.slice(0, 4) === d.a.inizio.slice(0, 4) ? {} : { year: "numeric" }) })), h("span", x.quota_comune >= 0.85 ? tempo(x.tempo_s) : tr`${numero(100 * x.quota_comune)}% in comune`), h("small", maiuscola(tr(x.etichetta))))))),
      h("div.riga-via", h("div.condizioni", d.esito.altrimenti && scelte([[false, tr("Senza soste")], [true, tr("Con le soste")]], conta, (v) => { if (v !== conta) { conta = v; cambia(d.a.id, d.b.id); } }, tr("Tempo delle soste")),
        h("p.tenue", `${note.join(". ")}.`, " ", perche("sfida"))), via)));
    inizio.querySelector("[aria-pressed='true']")?.scrollIntoView({ block: "nearest", inline: "center" });
    via.focus({ preventScroll: true });
    tingi(null);
    inquadra(s.limiti, subito && !base?.vista ? 0 : 1800, true);
    accendi();
  }

  // ---------------------------------------------------------- Gara

  function parti() {
    passaA("gara");
    T = 0; azzera(); aggiorna(0, true, false); tingi(0);
    tasto.focus({ preventScroll: true });
    if (movimentoRidotto) { inquadra(s.limiti, 0); return; }
    if (base) { const v = camera(0, true); base.mappa.flyTo({ ...v, duration: 2700, essential: true }); } else accendi();
    [3, 2, 1].forEach((n, i) => poi(() => conto.replaceChildren(h("b", n)), 250 + i * 820));
    poi(() => { libera = false; riparti(); conto.replaceChildren(h("b.via", tr("Via"))); poi(() => conto.replaceChildren(), 850); }, 2750);
  }
  function riparti() {
    if (fase !== "gara") return;
    if (T >= s.fine) { T = 0; azzera(); }
    smettiAttese();
    tasto.textContent = tr("Pausa");
    const corri = () => { libera = false; va = true; prima = null; giro ||= requestAnimationFrame(fotogramma); };
    // Se nel frattempo la mappa è stata spostata a mano, prima ci si torna sopra.
    if (libera && base && !movimentoRidotto) { base.mappa.easeTo({ ...camera(0, true), duration: 700 }); va = null; poi(corri, 720); } else corri();
  }
  function ferma() { va = false; smettiAttese(); base?.mappa.stop(); tasto.textContent = T >= s.fine ? tr("Rivedi") : tr("Vai"); }
  function scorri(q) {
    // Il cursore segue la strada: a fine corsa si aspetta anche l'arrivo di chi insegue.
    T = q >= 1 ? s.fine : s.quandoPassa(q * s.lunga);
    davanti = null; scintille = []; annuncio.classList.remove("vivo");
    if (va !== true) { smettiAttese(); va = false; tasto.textContent = T >= s.fine ? tr("Rivedi") : tr("Vai"); }
    aggiorna(0, true);
  }

  function fotogramma(adesso) {
    giro = 0;
    if (!palco.isConnected) return;
    const dt = Math.min(0.1, (adesso - (prima ?? adesso)) / 1000);
    prima = adesso;
    scintille = scintille.filter((x) => adesso - x.da < 1500);
    if (va) {
      T = Math.min(s.fine, T + (dt * velocita * s.fine) / s.volo);
      aggiorna(dt);
      if (T >= s.fine) {
        ferma();
        if (d.esito.vincitore !== "pari") scintilla(d.esito.vincitore, s.punti.at(-1));
        poi(() => mostraEsito(), movimentoRidotto ? 300 : 1500);
      }
    } else accendi();
    if (va || scintille.length) giro ||= requestAnimationFrame(fotogramma);
  }

  /** Chi è davanti adesso, di quanti metri e di quanti secondi. */
  function situazione() {
    const ma = s.A.metro(T), mb = s.B.metro(T), salto = ma - mb, chi = salto >= 0 ? "a" : "b", dietro = Math.min(ma, mb);
    const sec = T >= s.fine ? d.esito.secondi : Math.max(0, Math.min(T, chi === "a" ? s.B.fine : s.A.fine) - (chi === "a" ? s.A : s.B).arrivo(dietro));
    return { ma, mb, chi, metri: Math.abs(salto), secondi: sec };
  }
  function aggiorna(dt, subito, conCamera = true) {
    const x = situazione(), adesso = performance.now(), soglia = s.bici ? 10 : 5;
    if (x.metri > soglia || T >= s.fine) {
      const chi = T >= s.fine && d.esito.vincitore !== "pari" ? d.esito.vincitore : x.chi;
      if (davanti && chi !== davanti && dt) sorpasso(chi, x);
      davanti = chi;
    }
    if (base && conCamera && !movimentoRidotto) { base.mappa.jumpTo(camera(dt, subito)); }
    else accendi();
    const q = Math.max(x.ma, x.mb) / s.lunga;
    striscia.style.setProperty("--fatto", `${100 * q}%`);
    striscia.style.setProperty("--dietro", `${(100 * Math.min(x.ma, x.mb)) / s.lunga}%`);
    if (document.activeElement !== cursore || va) cursore.value = T >= s.fine ? 1000 : Math.min(999, Math.round(q * 1000));
    if (subito || adesso - ultimaTinta > 140) { tingi(Math.max(x.ma, x.mb)); ultimaTinta = adesso; }
    if (!subito && adesso - ultimoTesto < 110) return;
    ultimoTesto = adesso;
    const pari = !davanti || (x.secondi < 0.5 && T < s.fine) || (T >= s.fine && d.esito.vincitore === "pari"), [v, unita] = scarto(x.secondi);
    distacco.dataset.chi = pari ? "pari" : davanti;
    secondi.replaceChildren(pari ? tr("Pari") : v, pari ? "" : h("small", unita));
    metri.textContent = pari || x.metri < 1 || T >= s.fine ? "" : x.metri < 1000 ? `${numero(x.metri)} m` : km(x.metri, 1);
    chiDavanti.textContent = pari ? "" : `${davanti === "a" ? nomi[0].breve : nomi[1].breve} ${T >= s.fine ? tr("vince") : tr("davanti")}`;
    distacco.classList.toggle("lungo", v.length > 4);
    orologio.replaceChildren(h("strong", tempo(T)), h("span.tenue", km(Math.max(x.ma, x.mb), 2)));
    [s.A, s.B].forEach((uno, i) => {
      const f = fianchi[i], ms = uno.velocita(T), fermo = ms < 0.5, arrivata = T >= uno.fine, r = ritmo(ms, d.a.sport), battito = arrivata ? null : uno.fc(T);
      f.ritmo.replaceChildren(fermo || arrivata ? ASSENTE : r.valore, fermo || arrivata ? "" : h("small", r.unita));
      f.fc.replaceChildren(battito == null ? ASSENTE : numero(battito), battito == null ? "" : h("small", tr("bpm")));
      f.stato.hidden = !(arrivata || (fermo && T > 5)); f.stato.textContent = arrivata ? tr("All'arrivo") : tr("In sosta");
    });
  }
  function scintilla(chi, dove) { if (!movimentoRidotto) { scintille.push({ chi, dove, da: performance.now() }); giro ||= requestAnimationFrame(fotogramma); } }
  function sorpasso(chi, x) {
    const n = chi === "a" ? 0 : 1;
    annuncio.dataset.chi = chi;
    annuncio.replaceChildren(h("b", tr("Sorpasso")), h("span", tr`${maiuscola(nomi[n].chi)} passa davanti al km ${numero(Math.max(x.ma, x.mb) / 1000, 1)}`));
    annuncio.classList.remove("vivo"); void annuncio.offsetWidth; annuncio.classList.add("vivo");
    scintilla(chi, null);
  }

  // --- Camera: entrambi in quadro finché le figure restano leggibili, poi chi comanda (o chi deve ancora arrivare).
  function camera(dt, subito) {
    const ma = s.A.metro(T), mb = s.B.metro(T), pa = s.via.centro(ma), pb = s.via.centro(mb), largo = Math.max(s.respiro, Math.abs(ma - mb) * 0.7);
    const { clientWidth: w, clientHeight: a } = palco, tende = (tau) => (subito ? 1 : 1 - Math.exp((-dt * Math.sqrt(velocita)) / tau));
    const verso = cam.solo ? s.via.direzione(cam.solo === "a" ? ma : mb) : s.via.direzione((ma + mb) / 2, largo);
    cam.bussola = cam.bussola == null || subito ? verso : cam.bussola + svolta(cam.bussola, verso) * tende(1.1);
    // Quanto spazio serve sullo schermo, lungo e di traverso rispetto alla vista inclinata.
    const lontani = distanza(pa, pb), rotta = Math.atan2((pb[0] - pa[0]) * Math.cos((pa[1] * Math.PI) / 180), pb[1] - pa[1]) - (cam.bussola * Math.PI) / 180;
    const bordi = w < 700 ? { ...NIENTE, top: 215, bottom: 300 } : { ...NIENTE, top: a * 0.1, bottom: a * 0.2 };
    const perMetro = Math.min((w * 0.56) / Math.max(1, lontani * Math.abs(Math.sin(rotta))), (Math.max(90, a - bordi.top - bordi.bottom) * 0.56) / Math.max(1, lontani * Math.abs(Math.cos(rotta)) * 0.62));
    const adatto = Math.log2((perMetro * 40_075_016 * Math.cos((pa[1] * Math.PI) / 180)) / 512), stretto = w < 700 ? 0.5 : 0;
    if (adatto < s.zoomMinimo - 0.15) cam.solo = T >= (davanti === "b" ? s.B : s.A).fine ? (davanti === "b" ? "a" : "b") : davanti ?? "a";
    else if (adatto > s.zoomMinimo + 0.15) cam.solo = null;
    const peso = cam.solo === "a" ? 1 : cam.solo === "b" ? 0 : 0.5, zoom = cam.solo ? s.zoomSolo - stretto : limita(adatto, s.zoomMinimo, s.zoom - stretto);
    cam.peso += (peso - cam.peso) * tende(0.9);
    cam.zoom = cam.zoom == null || subito ? zoom : cam.zoom + (zoom - cam.zoom) * tende(zoom < cam.zoom ? 0.5 : 1.1);
    const apertura = limita((cam.zoom - s.zoomMinimo) / (s.zoom - s.zoomMinimo), 0, 1);
    return { center: [0, 1].map((j) => pa[j] * cam.peso + pb[j] * (1 - cam.peso)), bearing: cam.bussola, zoom: cam.zoom, pitch: 50 + 13 * apertura, padding: bordi };
  }
  function margini() {
    const { clientWidth: w, clientHeight: a } = palco, largo = w > 900;
    if (fase === "prima") return largo ? { top: 40, bottom: a * 0.5, left: w * 0.1, right: w * 0.1 } : { top: 70, bottom: a * 0.62, left: 30, right: 30 };
    if (fase === "esito") return largo ? { top: 90, bottom: 80, left: 80, right: Math.min(560, w * 0.44) + 70 } : { top: 34, bottom: a * 0.6 + 34, left: 40, right: 60 };
    return largo ? { top: 150, bottom: 250, left: 120, right: 120 } : { top: 210, bottom: 250, left: 40, right: 40 };
  }
  function inquadra(limiti, durata, gira) {
    vistaPiatta = null;
    if (!base) return accendi();
    base.vista = true;
    base.mappa.stop();
    const bussola = fase === "prima" ? -18 : base.mappa.getBearing(), pitch = 52, m = margini(), { clientWidth: w, clientHeight: a } = palco;
    // Con la vista inclinata cameraForBounds sposta il centro: qui si misura il riquadro già girato e i margini li applica la mappa.
    const [o, su, e, n] = limiti, k = Math.cos((((su + n) / 2) * Math.PI) / 180), g = (bussola * Math.PI) / 180, [lx, ly] = [(e - o) / 360, (n - su) / 360 / k];
    const largo = lx * Math.abs(Math.cos(g)) + ly * Math.abs(Math.sin(g)), alto = lx * Math.abs(Math.sin(g)) + ly * Math.abs(Math.cos(g));
    const zoom = Math.log2(Math.min((w - m.left - m.right) / Math.max(largo * 1.12, 1e-9), (a - m.top - m.bottom) / Math.max(alto * 0.75, 1e-9)) / 512);
    base.mappa.easeTo({ center: [(o + e) / 2, (su + n) / 2], zoom: Math.min(14.8, zoom), bearing: bussola, pitch, padding: m, duration: movimentoRidotto ? 0 : durata });
    // Un lento giro intorno al percorso mentre si sceglie: finisce da solo.
    if (gira && !movimentoRidotto) poi(() => base?.viva && fase === "prima" && !libera && base.mappa.easeTo({ bearing: bussola + 50, duration: 45_000, easing: (x) => x }), durata + 60);
  }

  // ---------------------------------------------------------- Strada

  const linea = (coordinate) => ({ type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: coordinate } }), vuota = { type: "FeatureCollection", features: [] };
  /** Colora la strada già corsa con il colore di chi era davanti. null = tutta neutra, da scoprire. */
  function tingi(fino) {
    if (!base) return;
    const dopo = conAlfa(testo, fino == null ? 0.9 : 0.42), q = fino == null ? 0 : limita(s.quota(Math.min(fino, s.lunga)), 0, 1), passi = ["step", ["line-progress"]];
    let ultimo = 0;
    if (q <= 0.0005) passi.push(dopo, 0.5, dopo);
    else {
      passi.push(s.tratti[0].chi ? colori[s.tratti[0].chi] : testo);
      for (const t of s.tratti.slice(1)) { const p = s.quota(t.m); if (p > ultimo + 1e-5 && p < q) { passi.push(p, colori[t.chi]); ultimo = p; } }
      if (q < 1) passi.push(Math.max(q, ultimo + 1e-5), dopo); else if (passi.length === 3) passi.push(0.5, passi[2]);
    }
    for (const id of ["strada-alone", "strada"]) base.mappa.setPaintProperty(id, "line-gradient", passi, { validate: false });
  }
  function evidenzia(x) {
    scelta = x;
    const pezzo = x && s.punti.filter((_, i) => s.strada[i] >= x.da_m && s.strada[i] <= x.a_m);
    base?.mappa.getSource("evidenza")?.setData(pezzo?.length > 1 ? linea(pezzo) : vuota);
    if (!base) accendi();
  }
  function strati(mappa) {
    const zoom = (...x) => ["interpolate", ["exponential", 1.5], ["zoom"], ...x], tondo = { "line-cap": "round", "line-join": "round" };
    mappa.addSource("strada", { type: "geojson", data: linea(s.punti), lineMetrics: true, tolerance: 0.1 });
    mappa.addSource("evidenza", { type: "geojson", data: vuota, tolerance: 0.1 });
    const strato = (id, source, paint) => mappa.addLayer({ id, type: "line", source, layout: tondo, paint }, "sopra-dati");
    strato("strada-alone", "strada", { "line-width": zoom(9, 13, 15, 32), "line-blur": zoom(9, 12, 15, 30), "line-opacity": 0.5 });
    strato("evidenza-alone", "evidenza", { "line-width": zoom(9, 16, 15, 34), "line-blur": zoom(9, 10, 15, 22), "line-color": testo, "line-opacity": 0.45 });
    strato("evidenza", "evidenza", { "line-width": zoom(9, 7, 15, 14), "line-color": testo });
    strato("strada-bordo", "strada", { "line-width": zoom(9, 5, 15, 10), "line-color": fondo, "line-opacity": 0.65 });
    strato("strada", "strada", { "line-width": zoom(9, 3, 15, 5.6) });
  }

  // ---------------------------------------------------------- Luci: un solo disegno per mappa 3D e ripiego piatto

  let scalaPx = 1;
  const aloni = {};
  function alone(colore) { // un alone per colore, disegnato una volta
    if (aloni[colore]) return aloni[colore];
    const t = document.createElement("canvas"), x = t.getContext("2d");
    t.width = t.height = 128;
    const g = x.createRadialGradient(64, 64, 0, 64, 64, 64);
    for (const [q, alfa] of [[0, 0.95], [0.18, 0.5], [0.5, 0.13], [1, 0]]) g.addColorStop(q, conAlfa(colore, alfa));
    x.fillStyle = g; x.fillRect(0, 0, 128, 128);
    return (aloni[colore] = t);
  }
  /** Sul ripiego piatto la strada sta ferma: proiezione semplice dentro i margini della fase. */
  function proiezionePiatta() {
    if (vistaPiatta) return vistaPiatta;
    const [o, su, e, n] = scelta ? limitiDi(s.punti) : s.limiti, k = Math.cos((((su + n) / 2) * Math.PI) / 180), m = margini(), { clientWidth: w, clientHeight: a } = palco;
    const u = Math.min((w - m.left - m.right) / Math.max((e - o) * k, 1e-5), (a - m.top - m.bottom) / Math.max(n - su, 1e-5));
    const dx = m.left + (w - m.left - m.right - (e - o) * k * u) / 2, dy = m.top + (a - m.top - m.bottom - (n - su) * u) / 2;
    return (vistaPiatta = ([x, y]) => ({ x: dx + (x - o) * k * u, y: dy + (n - y) * u }));
  }
  const spezzata = (punti) => { c.beginPath(); for (const p of punti) c.lineTo(p.x, p.y); c.stroke(); };
  function stradaPiatta(su) {
    const x = situazione(), fino = fase === "prima" ? 0 : fase === "esito" ? s.lunga : Math.max(x.ma, x.mb), xy = s.punti.map(su);
    const pezzo = (da, a, colore, largo) => { const i = Math.max(0, indiceDi(s.strada, da) - 1), j = indiceDi(s.strada, a); c.strokeStyle = colore; c.lineWidth = largo; spezzata(xy.slice(i, j + 1)); };
    if (scelta) pezzo(scelta.da_m, scelta.a_m, testo, 15);
    pezzo(0, s.lunga, conAlfa(fase === "prima" ? colori.a : testo, 0.12), 16);
    pezzo(0, s.lunga, fondo, 7);
    pezzo(0, s.lunga, conAlfa(testo, fase === "prima" ? 0.82 : 0.3), 4);
    s.tratti.forEach((t, i) => { const a = Math.min(fino, s.tratti[i + 1]?.m ?? s.lunga); if (a > t.m && t.chi) pezzo(t.m, a, colori[t.chi], 4.5); });
  }
  const SCRITTA = "640 13px Archivo, sans-serif";
  function cartello(x, y, testi, colore, forma) {
    c.font = SCRITTA;
    const largo = c.measureText(testi).width + 34, w = palco.clientWidth;
    x = limita(x, largo / 2 + 6, w - largo / 2 - 6);
    c.fillStyle = conAlfa(fondo, 0.86); c.strokeStyle = colore; c.lineWidth = 1.5;
    c.beginPath(); c.roundRect(x - largo / 2, y - 13, largo, 26, 9); c.fill(); c.stroke();
    segno(x - largo / 2 + 14, y, 4.5, colore, forma);
    c.fillStyle = testo; c.textAlign = "left"; c.textBaseline = "middle"; c.fillText(testi, x - largo / 2 + 25, y + 1);
  }
  /** Cerchio pieno per la prima uscita, rombo vuoto per la seconda: si distinguono anche senza colore. */
  function segno(x, y, r, colore, forma) {
    c.beginPath();
    if (forma === "a") { c.arc(x, y, r, 0, 7); c.fillStyle = colore; c.fill(); } else {
      const k = r * 1.35; c.moveTo(x, y - k); c.lineTo(x + k, y); c.lineTo(x, y + k); c.lineTo(x - k, y); c.closePath();
      c.fillStyle = fondo; c.fill(); c.strokeStyle = colore; c.lineWidth = Math.max(1.6, r * 0.42); c.stroke();
    }
  }
  function accendi() {
    const { clientWidth: w, clientHeight: a } = palco;
    if (!w || !s) return;
    const px = Math.min(2, devicePixelRatio);
    if (luci.width !== Math.round(w * px) || luci.height !== Math.round(a * px)) { luci.width = Math.round(w * px); luci.height = Math.round(a * px); vistaPiatta = null; }
    scalaPx = px;
    c.setTransform(scalaPx, 0, 0, scalaPx, 0, 0);
    c.clearRect(0, 0, w, a);
    c.lineCap = c.lineJoin = "round";
    if (!base && !piatta) return;
    const su = base ? (p) => base.mappa.project(p) : proiezionePiatta(), piccolo = w < 700;
    if (piatta) stradaPiatta(su);
    // Partenza e arrivo del tratto comune
    const p0 = su(s.punti[0]), p1 = su(s.punti.at(-1)), dentro = (p) => p.x > -40 && p.x < w + 40 && p.y > -40 && p.y < a + 40, lontane = Math.hypot(p0.x - p1.x, p0.y - p1.y) > 14;
    for (const [p, arrivo] of [[p1, true], [p0, false]]) if (dentro(p) && (lontane || !arrivo)) {
      c.beginPath(); c.arc(p.x, p.y, 6, 0, 7); c.fillStyle = arrivo ? testo : fondo; c.fill(); c.strokeStyle = arrivo ? fondo : testo; c.lineWidth = 2.5; c.stroke();
      if (fase !== "esito" && distanza(s.punti[0], s.punti.at(-1)) > 60) { c.font = "600 12px Archivo, sans-serif"; c.textAlign = "center"; c.textBaseline = "top"; c.lineWidth = 3; c.strokeStyle = conAlfa(fondo, 0.85); c.strokeText(arrivo ? tr("Arrivo") : tr("Partenza"), p.x, p.y + 11); c.fillStyle = testo; c.fillText(arrivo ? tr("Arrivo") : tr("Partenza"), p.x, p.y + 11); }
    }
    if (fase === "prima" || (fase === "esito" && T >= s.fine)) return scoppi(su);

    c.font = SCRITTA;
    const x = situazione(), chi = { a: { uno: s.A, colore: colori.a, alto: piccolo ? 78 : 104 }, b: { uno: s.B, colore: colori.b, alto: piccolo ? 44 : 60 } };
    for (const k of ["a", "b"]) { chi[k].geo = chi[k].uno.punto(Math.min(T, chi[k].uno.fine)); chi[k].p = su(chi[k].geo); }
    // Se i due cartelli si toccano, quello più in alto sale ancora.
    const su1 = chi.a.p.y - chi.a.alto <= chi.b.p.y - chi.b.alto ? chi.a : chi.b, su2 = su1 === chi.a ? chi.b : chi.a;
    if (Math.abs(chi.a.p.x - chi.b.p.x) < c.measureText(nomi[0].breve).width / 2 + c.measureText(nomi[1].breve).width / 2 + 40) su1.alto = Math.max(su1.alto, su1.p.y - (su2.p.y - su2.alto) + 32);
    // Il pezzo di strada che li separa
    if (x.metri > (s.bici ? 40 : 15) && !cam.solo) {
      const da = Math.min(x.ma, x.mb), n = limita(Math.round(x.metri / 25), 3, 36);
      c.strokeStyle = conAlfa(testo, 0.9); c.lineWidth = 2; c.setLineDash([1, 7]);
      spezzata(Array.from({ length: n + 1 }, (_, i) => su(s.via.punto(da + (x.metri * i) / n))));
      c.setLineDash([]);
    }
    // Scie: dove si era negli ultimi istanti. Da fermi si accorciano fino a sparire.
    const passo = (s.fine / s.volo) * (piatta ? 0.12 : 0.075);
    c.globalCompositeOperation = "lighter"; c.lineCap = "butt";
    for (const k of ["b", "a"]) {
      const { uno, colore, p } = chi[k], punti = [p];
      if (T >= uno.fine + passo * LUCI) continue;
      for (let i = 1; i <= LUCI && T - i * passo > 0; i++) punti.push(su(uno.punto(Math.min(uno.fine, T - i * passo))));
      for (const [largo, forza] of [[15, 0.16], [5.5, 0.75]]) for (let i = 1; i < punti.length; i++) {
        const q = 1 - i / (LUCI + 1);
        c.strokeStyle = conAlfa(i < 5 && largo < 6 ? chiaro[k] : colore, forza * q ** 1.6); c.lineWidth = largo * (0.25 + 0.75 * q);
        c.beginPath(); c.moveTo(punti[i - 1].x, punti[i - 1].y); c.lineTo(punti[i].x, punti[i].y); c.stroke();
      }
    }
    c.lineCap = "round";
    // Colonne di luce e figure: chi insegue sotto, chi è davanti sopra
    const ordine = x.chi === "a" ? ["b", "a"] : ["a", "b"];
    for (const k of ordine) {
      const { p, colore, alto } = chi[k];
      if (!dentro(p)) continue;
      const lato = piccolo ? 92 : 124;
      c.drawImage(alone(colore), p.x - lato / 2, p.y - lato * 0.3, lato, lato * 0.6);
      const g = c.createLinearGradient(0, p.y, 0, p.y - alto);
      g.addColorStop(0, conAlfa(colore, 0.95)); g.addColorStop(1, conAlfa(colore, 0.25));
      c.strokeStyle = g; c.lineWidth = 2.5; c.beginPath(); c.moveTo(p.x, p.y); c.lineTo(p.x, p.y - alto); c.stroke();
    }
    c.globalCompositeOperation = "source-over";
    for (const k of ordine) {
      const { p, colore, alto } = chi[k];
      if (!dentro(p)) continue;
      if (k === "a") { c.beginPath(); c.arc(p.x, p.y, 11, 0, 7); c.fillStyle = testo; c.fill(); }
      segno(p.x, p.y, k === "a" ? 8 : 9, colore, k);
    }
    for (const k of ordine) {
      const { p, colore, alto } = chi[k];
      if (dentro(p)) cartello(p.x, p.y - alto - 12, nomi[k === "a" ? 0 : 1].breve, colore, k);
    }
    // Chi è fuori quadro: una freccia sul bordo dice da che parte e quanto lontano
    if (cam.solo && base && fase === "gara" && !movimentoRidotto) {
      const altro = cam.solo === "a" ? "b" : "a", qui = chi[cam.solo].geo, la = chi[altro].geo;
      const verso = Math.atan2((la[0] - qui[0]) * Math.cos((qui[1] * Math.PI) / 180), la[1] - qui[1]) - (base.mappa.getBearing() * Math.PI) / 180;
      const alto = piccolo ? 250 : 200, basso = a - (piccolo ? 320 : 230), fx = limita(w / 2 + Math.sin(verso) * w, 80, w - 80), fy = limita(a / 2 - Math.cos(verso) * a, alto, basso);
      cartello(fx, fy, `${nomi[altro === "a" ? 0 : 1].breve}, ${km(x.metri, 1)} ${x.chi === altro ? tr("avanti") : tr("dietro")}`, chi[altro].colore, altro);
    }
    scoppi(su, chi);
  }
  const chiaro = {};
  function scoppi(su, chi) {
    const adesso = performance.now();
    for (const x of scintille) {
      const p = x.dove ? su(x.dove) : chi?.[x.chi].p, q = (adesso - x.da) / 1500;
      if (!p || q >= 1) continue;
      for (const [ritardo, largo] of [[0, 4], [0.14, 2.5], [0.28, 1.5]]) {
        const k = limita((q - ritardo) / (1 - ritardo), 0, 1);
        if (!k) continue;
        c.strokeStyle = conAlfa(colori[x.chi], 0.9 * (1 - k) ** 1.4); c.lineWidth = largo;
        c.beginPath(); c.ellipse(p.x, p.y, 16 + 170 * (1 - (1 - k) ** 3), (16 + 170 * (1 - (1 - k) ** 3)) * (piatta ? 1 : 0.55), 0, 0, 7); c.stroke();
      }
    }
  }

  // ---------------------------------------------------------- Striscia del distacco

  function disegnaStriscia() {
    chiaro.a = mescola(colori.a, testo, 0.45); chiaro.b = mescola(colori.b, testo, 0.45);
    const ns = "http://www.w3.org/2000/svg", massimo = Math.max(3, ...s.ys.map(Math.abs)), crea = (tag, attributi) => { const x = document.createElementNS(ns, tag); for (const [k, v] of Object.entries(attributi)) x.setAttribute(k, v); return x; };
    const svg = crea("svg", { viewBox: "0 0 1000 100", preserveAspectRatio: "none", "aria-hidden": "true" });
    const X = (m) => ((1000 * m) / s.lunga).toFixed(1), profilo = `M0,50L${s.xs.map((m, i) => `${X(m)},${(50 - (46 * s.ys[i]) / massimo).toFixed(1)}`).join("L")}L1000,50Z`;
    svg.append(crea("path", { d: profilo, class: "sopra" }), crea("path", { d: profilo, class: "sotto" }));
    const q = d.tracce.a.quota, strisciaQuota = q && crea("svg", { viewBox: "0 0 1000 20", preserveAspectRatio: "none", "aria-hidden": "true", class: "quota" });
    if (q) {
      const pieni = q.map((v, i) => [d.tracce.a.strada[i], v]).filter((p) => p[1] != null), min = Math.min(...pieni.map((p) => p[1])), alto = Math.max(20, Math.max(...pieni.map((p) => p[1])) - min);
      strisciaQuota.append(crea("path", { d: `M0,20L${pieni.map(([m, v]) => `${X(m)},${(18 - (16 * (v - min)) / alto).toFixed(1)}`).join("L")}L1000,20Z` }));
    }
    const segni = [...s.sorpassi.map((x) => h(`i.sorpasso.${x.chi}`, { style: { left: `${(100 * x.m) / s.lunga}%` }, "data-m": x.m })),
      ...["a", "b"].flatMap((k) => d.soste[k].map((x) => h(`i.sosta.${k}`, { style: { left: `${(100 * x.m) / s.lunga}%` } })))];
    const ogni = passoKm(s.lunga, innerWidth < 700 ? 5 : 11), tacche = [];
    for (let m = ogni; m < s.lunga * 0.92; m += ogni) tacche.push(h("span", { style: { left: `${(100 * m) / s.lunga}%` } }, numero(m / 1000, ogni < 1000 ? 1 : 0)));
    striscia.replaceChildren(h("p.titolo-striscia", tr("Distacco lungo la strada"), h("span", h("i.segno.a"), tr("sopra")), h("span", h("i.segno.b"), tr("sotto")), segni.some((x) => x.classList.contains("sosta")) && h("span", h("i.sosta"), tr("sosta"))),
      h("div.onda", h("i.zero"), h("div.fatto", svg, segni), h("i.testa"), h("i.coda"), cursore), q ? strisciaQuota : "", h("div.tacche", tacche, h("span.unita", tr("km"))));
  }

  // ---------------------------------------------------------- Esito

  function mostraEsito() {
    passaA("esito");
    base?.mappa.stop();
    T = s.fine; cam.solo = null; davanti = d.esito.vincitore === "pari" ? null : d.esito.vincitore;
    const { esito } = d, pari = esito.vincitore === "pari", n = esito.vincitore === "b" ? 1 : 0, ss = esito.altrimenti, passo = aPasso(d.a.sport);
    const righe = [[tr("Tempo"), tempo(esito.tempo_a_s), tempo(esito.tempo_b_s)], [passo ? tr("Passo medio") : tr("Velocità media"), ...[esito.tempo_a_s, esito.tempo_b_s].map((t) => { const r = ritmo(d.comune.distanza_m / t, d.a.sport); return `${r.valore} ${r.unita}`; })],
      (s.A.conFc || s.B.conFc) && [tr("FC media"), ...["a", "b"].map((k) => { const v = mediaFc(d.tracce[k]); return v ? `${numero(v)} bpm` : ASSENTE; })], (esito.soste_a_s > 0 || esito.soste_b_s > 0) && [conta ? tr("Soste") : tr("Soste, escluse"), ...[esito.soste_a_s, esito.soste_b_s].map((v) => (v ? scartoTesto(v) : "nessuna"))],
      s.sorpassi.length > 0 && [tr("Sorpassi"), ...["a", "b"].map((k) => numero(s.sorpassi.filter((x) => x.chi === k).length))]].filter(Boolean);
    const dove = h("div.grafico"), note = [];
    const caso = conta ? tr("Senza contare le soste") : tr("Contando anche le soste");
    if (ss) note.push(ss.vincitore === "pari" ? tr`${caso} sarebbe parità.` : tr`${caso}: ${nomi[ss.vincitore === "a" ? 0 : 1].breve} davanti di ${scartoTesto(ss.secondi)}.`);
    for (const x of d.deviazioni) note.push(tr`Dal km ${numero(x.da_m / 1000, 1)} al ${numero(x.a_m / 1000, 1)} le strade si dividono o manca il GPS: lì il distacco è stimato.`);
    const [v, unita] = scarto(esito.secondi), svolte = h("div.svolte", d.svolte.map((x) => h("button.svolta", { type: "button", "aria-pressed": "false", onclick: (e) => scegli(x, e.currentTarget) }, h(`i.segno.${x.chi}`), h("span", x.testo), h("small", x.tratto))));
    const scegli = (x, tastoSvolta) => {
      const via = scelta === x;
      for (const y of svolte.children) y.setAttribute("aria-pressed", String(y === tastoSvolta && !via));
      evidenzia(via ? null : x);
      graficoEsito?.setOption({ series: [{ id: "fascia", markArea: { data: via ? [] : [[{ xAxis: x.da_m }, { xAxis: x.a_m }]] } }] });
      const pezzo = via ? null : s.punti.filter((_, i) => s.strada[i] >= x.da_m - 100 && s.strada[i] <= x.a_m + 100);
      if (base) inquadra(pezzo?.length > 1 ? limitiDi(pezzo) : s.limiti, 1200);
    };
    finale.dataset.chi = esito.vincitore;
    finale.replaceChildren(...[h("header", h("p.tenue", pari ? tr("Meno di un secondo di differenza") : tr`Vince ${nomi[n].chi}`), h("h1", pari ? tr("Parità") : [tr("Per "), v, h("small", unita)])),
      h("table", h("thead", h("tr", h("th"), nomi.map((x, i) => h("th", { scope: "col" }, h(`i.segno.${i ? "b" : tr("a")}`), x.breve)))), h("tbody", righe.map(([nome, x, y]) => h("tr", h("th", { scope: "row" }, nome), h("td", x), h("td", y))))),
      note.length > 0 && h("p.nota.tenue", note.join(" ")),
      h("section", h("h2", tr("Distacco lungo la strada"), perche("sfida")), dove),
      h("section", h("h2", tr("Dove si è decisa")), d.svolte.length ? svolte : h("p.tenue", tr("Nessun tratto ha fatto la differenza: il distacco è rimasto quasi uguale per tutta la strada."))),
      h("div.azioni", h("button.bottone.primario.rivedi", { type: "button", onclick: () => parti() }, tr("Rivedi la sfida")), h("button.bottone", { type: "button", onclick: () => mostraPrima() }, tr("Cambia avversario")), h("button.bottone", { type: "button", onclick: chiudi }, tr("Chiudi"))),
      h("p.tenue.piccolo.aperture", tr("Apri l'uscita: "), h("a", { href: `#/attivita/${d.a.id}` }, nomi[0].breve), ", ", h("a", { href: `#/attivita/${d.b.id}` }, nomi[1].breve))].filter(Boolean));
    finale.scrollTop = 0;
    graficoEsito = disegnaGrafico(dove);
    tingi(s.lunga);
    inquadra(s.limiti, 1600);
    accendi();
    finale.querySelector(".rivedi").focus({ preventScroll: true });
  }
  function mediaFc({ t, fc }) {
    let somma = 0, peso = 0;
    fc?.forEach((v, i) => { if (i && v != null && t[i] - t[i - 1] <= 30) { somma += v * (t[i] - t[i - 1]); peso += t[i] - t[i - 1]; } });
    return peso ? somma / peso : null;
  }
  function disegnaGrafico(dove) {
    // Due serie che si danno il cambio sullo zero: sopra davanti la prima uscita, sotto la seconda.
    const sopra = [], sotto = [];
    s.xs.forEach((m, i) => {
      const y = s.ys[i], p = s.ys[i - 1];
      if (i && p * y < 0) { const z = s.xs[i - 1] + ((m - s.xs[i - 1]) * p) / (p - y); sopra.push([z, 0]); sotto.push([z, 0]); if (y > 0) sotto.push([z, null]); else sopra.push([z, null]); }
      sopra.push([m, y >= 0 ? y : null]); sotto.push([m, y <= 0 ? y : null]);
    });
    // Un vantaggio di un istante non merita metà del grafico.
    const alto = Math.max(...s.ys), basso = Math.min(...s.ys), max = alto > 1.5 ? alto : 0, min = basso < -1.5 ? basso : 0, ampio = Math.max(max - min, 6), passo = [1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600].find((x) => ampio / x <= 6) ?? 7200;
    const minuti = passo >= 30, scrivi = (v) => (v === 0 ? "0" : minuti ? tempo(Math.abs(v)) : `${numero(Math.abs(v))} s`), serie = (id, dati, colore) => ({ id, type: "line", data: dati, showSymbol: false, connectNulls: false, lineStyle: { color: colore, width: 2 }, itemStyle: { color: colore }, areaStyle: { color: colore, opacity: 0.24, origin: 0 }, z: 3 });
    const base0 = baseGrafico(), tacche = [], ogni = passoKm(s.lunga, 6), chilometri = [];
    for (let v = Math.ceil(min / passo) * passo; v <= max; v += passo) tacche.push(v || 0);
    for (let m = ogni; m < s.lunga; m += ogni) chilometri.push(m);
    const g = grafico(dove, {
      ...base0, grid: { left: 46, right: 12, top: 20, bottom: 26, outerBoundsMode: "none" },
      tooltip: { ...base0.tooltip, formatter: (p) => { const m = p[0].axisValue, y = s.distacco(m); return `${Math.abs(y) < 0.5 ? tr("Pari") : tr`${scartoTesto(y)}, davanti ${nomi[y > 0 ? 0 : 1].breve}`}\nkm ${numero(m / 1000, 2)}`; } },
      xAxis: [asseX({ type: "value", min: 0, max: s.lunga, axisLine: { onZero: true, lineStyle: { color: token("testo-3") } }, axisLabel: { show: false } }),
        asseX({ type: "value", min: 0, max: s.lunga, position: "bottom", axisLine: { show: false }, axisPointer: { show: false }, axisLabel: { color: token("testo-2"), customValues: chilometri, hideOverlap: true, formatter: (m) => `${numero(m / 1000, ogni < 1000 ? 1 : 0)} km` } })],
      yAxis: asseY({ type: "value", min: min - ampio * 0.13, max: max + ampio * 0.13, axisLabel: { color: token("testo-2"), customValues: tacche, formatter: scrivi }, axisTick: { show: false, customValues: tacche }, splitLine: { show: true, lineStyle: { color: token("linea") } } }),
      series: [serie("sopra", sopra, colori.a), serie("sotto", sotto, colori.b), { id: "fascia", type: "line", data: [], silent: true, markArea: { silent: true, itemStyle: { color: conAlfa(testo, 0.12) }, data: [] } }],
    });
    dove.append(...[["a", max > 0], ["b", min < 0]].filter((x) => x[1]).map(([k]) => h(`span.zona.${k}`, h(`i.segno.${k}`), tr`davanti ${nomi[k === "a" ? 0 : 1].breve}`)));
    // Passando sul grafico i due tornano sulla mappa in quel punto.
    g.getZr().on("mousemove", (e) => {
      const [m] = g.convertFromPixel({ gridIndex: 0 }, [e.offsetX, e.offsetY]);
      T = m >= 0 && m <= s.lunga ? s.quandoPassa(m) : s.fine;
      accendi();
    });
    g.getZr().on("globalout", () => { T = s.fine; accendi(); });
    return g;
  }

  // ---------------------------------------------------------- Avvio, tasti e pulizia

  const tastiera = (e) => {
    if (document.querySelector("dialog[open]")) return;
    if (e.key === "Escape") { e.preventDefault(); if (fase === "prima") chiudi(); else mostraPrima(); }
    if (fase !== "gara") return;
    if (e.key === " " && !e.target.closest("button")) { e.preventDefault(); tasto.click(); }
    const verso = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
    if (verso && e.target !== cursore) { e.preventDefault(); scorri(limita(Math.max(s.A.metro(T), s.B.metro(T)) / s.lunga + verso * 0.02, 0, 1)); }
  };
  document.addEventListener("keydown", tastiera);
  const osserva = new ResizeObserver(() => { vistaPiatta = null; accendi(); });
  osserva.observe(palco);
  usa(d);
  creaMappa(tela, { limiti: s.limiti, segnale, margine: 60, opzioni: { pitch: movimentoRidotto ? 52 : 0 } }).then((m) => {
    if (segnale.aborted) return;
    if (!m) { piatta = true; palco.classList.add("senza-webgl"); return accendi(); }
    base = m;
    strati(m.mappa);
    // Durante la gara chi tocca la mappa mette in pausa e guarda dove vuole.
    for (const evento of ["dragstart", "zoomstart", "rotatestart", "pitchstart"]) m.mappa.on(evento, (e) => { if (e.originalEvent) { libera = true; if (fase === "gara" && va !== false) ferma(); } });
    m.mappa.on("render", accendi);
    palco.append(comandiMappa(m.mappa));
    if (fase === "prima") { tingi(null); inquadra(s.limiti, 2600, true); } else { tingi(fase === "esito" ? s.lunga : Math.max(s.A.metro(T), s.B.metro(T))); inquadra(s.limiti, 0); }
  }).catch((errore) => { if (!segnale.aborted) { console.warn(errore); piatta = true; palco.classList.add("senza-webgl"); accendi(); } });

  return () => {
    va = false;
    cancelAnimationFrame(giro);
    smettiAttese();
    osserva.disconnect();
    document.removeEventListener("keydown", tastiera);
    document.documentElement.style.overflow = "";
    for (const x of fuori) x.inert = false;
    base?.libera();
  };
}
