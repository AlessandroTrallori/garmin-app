// Oggi: che cosa fare, come va la settimana e lo stato di oggi, davanti alla costellazione dei percorsi.
import {
  api, ASSENTE, coloreSport, comeData, conUnita, data, durata, etichettaSport, h, isoGiorno, km,
  miniatura, misura, movimentoRidotto, numero, ora, perche, ritmo, SPORT, token,
} from "../comune.js";
import { attendiCalcoli } from "./forma.js";
import { conFumetto, profilo, unito } from "./coach.js";
import { LOCALE, tr } from "../lingua.js";

export const titolo = tr("Oggi");

const GIORNO = 864e5;
let giaVista = false; // l'animazione completa si vede una volta per apertura dell'app

export async function monta(el, { segnale }) {
  const prendi = (percorso) => api(percorso, { segnale }).catch((errore) => {
    if (errore.name === "AbortError") throw errore;
    console.warn(percorso, errore.message);
    return null;
  });
  // Le tracce sono la risposta più pesante: arrivano mentre il resto è già a schermo.
  const inArrivo = prendi("mappa_calore").catch(() => null);
  const [{ attivita }, riepilogo, forma, recupero, elenco, coach] = await Promise.all([
    api("attivita", { segnale }), prendi("riepiloghi?periodo=settimana"), prendi("forma"),
    prendi("recupero?giorni=30"), prendi("obiettivi"), prendi("coach"),
  ]);

  attendiCalcoli(segnale, riepilogo, forma);

  if (!attivita.length) {
    el.append(primaVolta(), notte(recupero) ?? "");
    return null;
  }

  const cielo = new Cielo(attivita);
  el.append(
    h("section.apertura", cielo.el, h("div.ora", coach ? decisione(coach) : h("h1.titolo", tr("I tuoi allenamenti")), settimana(attivita, riepilogo)), cielo.legenda),
    h("div.corpo",
      h("section.oggi", statoForma(forma, !!coach), ultima(attivita[0])),
      h("section.coppia", traguardi(elenco?.obiettivi), notte(recupero)),
      costanza(attivita)),
  );
  const fine = cielo.collega(segnale);
  inArrivo.then((r) => { if (!segnale.aborted) { cielo.riempi(r?.tracce ?? []); disegnoFine(el, attivita[0], r?.tracce); } });
  return fine;
}

// --- La settimana in corso -------------------------------------------------

function settimana(attivita, riepilogo) {
  const confronto = riepilogo?.confronto, attuale = confronto?.attuale, prima = confronto?.precedente;
  if (attuale?.n) {
    const inKm = attuale.distanza_m > 0;
    return [
      conto(grande(inKm ? attuale.distanza_m : attuale.durata_s, inKm), tr("questa settimana"), [inKm && tr`${durata(attuale.durata_s)} in `, uscite(attuale.n)]),
      h("p.confronto", differenza(attuale, prima, confronto.giorni, inKm)),
    ];
  }
  // Settimana ancora vuota: contano gli ultimi sette giorni, e lo si dice.
  const da = isoGiorno(new Date(Date.now() - 6 * GIORNO));
  const recenti = attivita.filter((a) => a.inizio.slice(0, 10) >= da);
  if (recenti.length) {
    const somma = (campo) => recenti.reduce((t, a) => t + (a[campo] ?? 0), 0);
    const metri = somma("distanza_m"), secondi = somma("durata_s");
    return [
      conto(grande(metri || secondi, metri > 0), tr("negli ultimi 7 giorni"), [metri > 0 && tr`${durata(secondi)} in `, uscite(recenti.length)]),
      h("p.confronto", prima?.n ? tr`La nuova settimana è ancora vuota: la scorsa, a questo punto, eri già a ${prima.distanza_m ? km(prima.distanza_m, 1) : durata(prima.durata_s)}.`
        : tr("La nuova settimana è ancora tutta da scrivere.")),
    ];
  }
  const giorni = Math.max(1, Math.round((comeData(isoGiorno(new Date())) - comeData(attivita[0].inizio.slice(0, 10))) / GIORNO));
  return [
    conto(h("span.numerone", numero(giorni), h("small", giorni === 1 ? tr("giorno") : tr("giorni"))), tr("dall'ultima uscita"), null),
    h("p.confronto", tr("Si riparte quando vuoi: qui trovi tutto quello che hai già fatto.")),
  ];
}

const conto = (cifra, quando, dettaglio) => h("p.conto", cifra, h("span.quanto", h("b", quando), dettaglio && h("span.tenue", dettaglio)));
const grande = (v, inKm) => {
  if (inKm) return h("span.numerone", numero(v / 1000, v < 1e6 ? 1 : 0), h("small", tr("km")));
  const min = Math.round(v / 60);
  return h("span.numerone", numero(Math.floor(min / 60)), h("small", "h"), " ", String(min % 60).padStart(2, "0"), h("small", tr("min")));
};
const uscite = (n) => (n === 1 ? tr("1 uscita") : tr`${numero(n)} uscite`);

function differenza(attuale, prima, giorni, inKm) {
  const quando = giorni >= 7 ? tr("della settimana scorsa") : tr("della settimana scorsa a questo punto");
  if (!prima?.n) return giorni >= 7 ? tr("La settimana scorsa non avevi registrato uscite.") : tr("La settimana scorsa, a questo punto, non c'era ancora nessuna uscita.");
  const campo = inKm ? "distanza_m" : "durata_s", d = attuale[campo] - (prima[campo] ?? 0);
  const quanto = inKm ? km(Math.abs(d), 1) : durata(Math.abs(d));
  if (Math.abs(d) < (inKm ? 100 : 60)) return tr`Esattamente al passo ${quando}.`;
  return [h("b", { class: d > 0 ? "su" : "giu" }, d > 0 ? tr`${quanto} in più` : tr`${quanto} in meno`), ` ${giorni >= 7 ? tr("rispetto alla settimana scorsa") : tr("rispetto alla settimana scorsa a questo punto")}.`];
}

// --- La costellazione ------------------------------------------------------

/**
 * Tutti i percorsi, traslati sullo stesso punto di partenza.
 * Tre strati: `base` conserva ciò che è già disegnato (si aggiungono solo i tratti nuovi),
 * `alone` ne è una copia piccola e sfocata, `vivo` contiene le punte in movimento e l'evidenziazione.
 */
class Cielo {
  constructor(attivita) {
    this.attivita = new Map(attivita.map((a) => [a.id, a]));
    this.alone = h("canvas.alone", { "aria-hidden": "true" });
    this.base = h("canvas.base", { "aria-hidden": "true" });
    this.vivo = h("canvas.vivo", { tabindex: "0", role: "img", "aria-label": tr("I tuoi percorsi. Frecce per scorrerli, Invio per aprirne uno.") });
    this.etichetta = h("div.targhetta", { hidden: true, "aria-live": "polite" });
    this.el = h("div.cielo", this.alone, this.base, this.vivo, this.etichetta);
    this.testo = h("span", tr("Preparo i percorsi…"));
    this.rivedi = h("button.rivedi", { type: "button", hidden: true, onclick: () => this.parti(true) }, tr("Rivedi"));
    this.legenda = h("p.didascalia", this.testo, this.rivedi);
    this.linee = [];
    this.scelta = -1;
    this.fotogramma = 0;
  }

  collega(segnale) {
    const mio = new AbortController(), opz = { signal: mio.signal };
    this.fermo = false;
    const osservatore = new ResizeObserver(() => this.misura());
    osservatore.observe(this.el);
    // La larghezza piena si prende dal documento: 100vw comprenderebbe la barra di scorrimento.
    const pagina = this.el.closest(".p-panoramica");
    const larga = () => {
      pagina.style.setProperty("--intera", `${document.documentElement.clientWidth}px`);
      pagina.style.setProperty("--alto", `${innerHeight - this.el.parentElement.getBoundingClientRect().top - scrollY}px`);
    };
    const larghezza = new ResizeObserver(larga);
    larghezza.observe(document.documentElement);
    larga();

    const v = this.vivo;
    v.addEventListener("pointermove", (e) => { if (e.pointerType !== "touch") this.punta(e); }, opz);
    v.addEventListener("pointerleave", (e) => { if (e.pointerType !== "touch") this.evidenzia(-1); }, opz);
    v.addEventListener("blur", () => this.evidenzia(-1), opz);
    v.addEventListener("click", (e) => {
      const prima = this.scelta;
      this.punta(e);
      // Al tocco, il primo colpo mostra il nome e il secondo apre.
      if (this.scelta >= 0 && (e.pointerType !== "touch" || prima === this.scelta)) this.apri();
    }, opz);
    v.addEventListener("keydown", (e) => {
      const n = this.linee.length;
      if (!n) return;
      if (e.key === "Enter" && this.scelta >= 0) return this.apri();
      const passo = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1 }[e.key];
      if (!passo) return;
      e.preventDefault();
      this.evidenzia(this.scelta < 0 ? n - 1 : (this.scelta + passo + n) % n);
    }, opz);
    const ferma = () => { this.fermo = true; cancelAnimationFrame(this.fotogramma); mio.abort(); osservatore.disconnect(); larghezza.disconnect(); };
    segnale.addEventListener("abort", ferma, { once: true });
    return ferma;
  }

  apri() { location.hash = `#/attivita/${this.linee[this.scelta].id}`; }

  riempi(tracce) {
    const buone = tracce.filter((t) => t.punti?.length > 1);
    this.raggi = !buone.length;
    this.linee = (this.raggi ? raggiera([...this.attivita.values()]) : buone.map(daTraccia)).filter(Boolean)
      .sort((a, b) => (a.data < b.data ? -1 : a.data > b.data ? 1 : a.id - b.id));
    this.misura(false);
    this.parti();
  }

  /** Adatta le superfici e porta le linee in pixel; `ridisegna` rimette subito lo stato finale. */
  misura(ridisegna = true) {
    const L = this.el.clientWidth, A = this.el.clientHeight;
    if (!L || !A || (ridisegna && L === this.L && A === this.A)) return;
    this.L = L; this.A = A;
    const d = (this.d = Math.min(devicePixelRatio || 1, 2));
    for (const c of [this.base, this.vivo]) { c.width = L * d; c.height = A * d; }
    this.alone.width = Math.ceil(L / 5); this.alone.height = Math.ceil(A / 5);
    const largo = L >= 900;
    const zona = largo ? [L * 0.37, 26, L - 34, A - 58] : [10, 14, L - 10, 360];
    const quantile = (valori, q) => valori.sort((a, b) => a - b)[Math.round((valori.length - 1) * q)] ?? 0;
    const rif = quantile(this.linee.map((l) => l.estensione), 0.95) || 1;
    // Le uscite corte resterebbero un puntino: la scala è compressa, la forma no.
    const misure = this.linee.map((l) => (this.raggi ? 1 : Math.min(1.12, l.estensione / rif) ** 0.6));
    // Inquadra quasi tutti i percorsi; quelli fuori scala possono uscire dal bordo.
    const bordo = (asse, segno) => segno * quantile(this.linee.map((l, i) => segno * misure[i] * l.lati[asse + (segno > 0 ? 2 : 0)]), 0.97);
    const [x0, y0, x1, y1] = [bordo(0, -1), bordo(1, -1), bordo(0, 1), bordo(1, 1)];
    const raggio = Math.min((zona[2] - zona[0]) / (x1 - x0 || 1), (zona[3] - zona[1]) / (y1 - y0 || 1));
    this.cx = (zona[0] + zona[2] - (x0 + x1) * raggio) / 2;
    this.cy = (zona[1] + zona[3] - (y0 + y1) * raggio) / 2;
    for (const [i, l] of this.linee.entries()) {
      const k = raggio * misure[i];
      l.px = l.forma.map((v, i) => v * k + (i % 2 ? this.cy : this.cx));
    }
    this.griglia = null;
    this.vivo.style.cursor = "";
    if (ridisegna && this.linee.length) this.finale();
  }

  penna(l, i) {
    const n = this.linee.length, u = n > 1 ? i / (n - 1) : 1;
    const fondo = this.raggi ? 0.5 : Math.min(0.34, Math.max(0.05, 0.9 / Math.sqrt(n)));
    const c = this.base.getContext("2d");
    c.setTransform(this.d, 0, 0, this.d, 0, 0);
    // La somma accende gli incroci; una parte in "lighten" evita che un giro ripetuto cento volte perda il colore dello sport.
    c.globalCompositeOperation = i % 4 === 0 && n - i > 14 ? "lighter" : "lighten";
    c.lineJoin = "round";
    c.strokeStyle = l.colore;
    c.globalAlpha = Math.min(1, fondo + (0.9 - fondo) * Math.max(0, 1 - (n - 1 - i) / Math.min(14, n)) ** 2.4 + 0.1 * u * u);
    c.lineWidth = 0.9 + 0.9 * u ** 8;
    return c;
  }

  tratto(c, l, da, a) {
    c.beginPath();
    c.moveTo(l.px[2 * da], l.px[2 * da + 1]);
    for (let j = da + 1; j <= a; j++) c.lineTo(l.px[2 * j], l.px[2 * j + 1]);
    c.stroke();
  }

  pulisci(canvas) {
    const c = canvas.getContext("2d");
    c.setTransform(1, 0, 0, 1, 0, 0);
    c.clearRect(0, 0, canvas.width, canvas.height);
  }

  sfuma() {
    const c = this.alone.getContext("2d");
    c.clearRect(0, 0, this.alone.width, this.alone.height);
    c.drawImage(this.base, 0, 0, this.alone.width, this.alone.height);
  }

  finale() {
    cancelAnimationFrame(this.fotogramma);
    this.pulisci(this.base); this.pulisci(this.vivo);
    this.linee.forEach((l, i) => this.tratto(this.penna(l, i), l, 0, l.px.length / 2 - 1));
    this.finito();
  }

  finito() {
    giaVista = true;
    this.mosso = false;
    this.sfuma();
    this.pulisci(this.vivo);
    this.cuore();
    const n = this.linee.length, da = data(this.linee[0].data, { month: "long", year: "numeric" });
    this.testo.textContent = this.raggi
      ? tr`Ogni raggio è un allenamento, lungo quanto la sua durata. I percorsi arrivano con le tracce GPS.`
      : n === 1 ? tr`Il tuo primo percorso, ${da}.` : tr`${numero(n)} percorsi da ${da}, tutti dallo stesso punto di partenza.`;
    this.rivedi.hidden = movimentoRidotto;
    if (this.scelta >= 0) this.evidenzia(this.scelta, true);
  }

  cuore() {
    const c = this.vivo.getContext("2d");
    c.setTransform(this.d, 0, 0, this.d, 0, 0);
    c.globalAlpha = 1;
    c.fillStyle = token("testo");
    c.beginPath(); c.arc(this.cx, this.cy, 2.6, 0, 7); c.fill();
  }

  parti(daCapo = false) {
    if (this.fermo) return;
    this.evidenzia(-1);
    if (!this.linee.length) { this.testo.textContent = ""; return; }
    if (movimentoRidotto) return this.finale();
    cancelAnimationFrame(this.fotogramma);
    this.pulisci(this.base); this.pulisci(this.vivo); this.sfuma();
    this.rivedi.hidden = true;
    this.mosso = true;
    const n = this.linee.length, breve = giaVista && !daCapo;
    const vita = breve ? 700 : 1500, arco = breve ? 700 : Math.min(6500, 1200 + n * 45);
    // Parte piano, accelera, rallenta sulle uscite recenti.
    const inizio = this.linee.map((_, i) => arco * (0.5 - Math.sin(Math.asin(1 - (2 * i) / Math.max(1, n - 1)) / 3)));
    const fatto = new Int32Array(n);
    const bianco = token("testo");
    let zero, primo = 0, giro = 0, mese = "";
    const passo = (adesso) => {
      if (this.fermo) return;
      zero ??= adesso;
      const t = adesso - zero;
      this.pulisci(this.vivo);
      const v = this.vivo.getContext("2d");
      v.setTransform(this.d, 0, 0, this.d, 0, 0);
      v.globalCompositeOperation = "lighter";
      v.lineCap = "round";
      let ultima = primo;
      for (let i = primo; i < n && inizio[i] <= t; i++) {
        const l = this.linee[i], fine = l.px.length / 2 - 1;
        if (fatto[i] >= fine) { if (i === primo) primo++; continue; }
        ultima = i;
        const q = Math.min(1, (t - inizio[i]) / vita), a = Math.max(1, Math.round(fine * (1 - (1 - q) ** 2.2)));
        if (a > fatto[i]) { this.tratto(this.penna(l, i), l, fatto[i], a); fatto[i] = a; }
        // Scia e punta luminosa.
        v.strokeStyle = l.colore; v.lineWidth = 1.8; v.globalAlpha = 0.9 * (1 - q * 0.6);
        this.tratto(v, l, Math.max(0, a - Math.max(2, Math.round(fine * 0.07))), a);
        v.fillStyle = bianco; v.globalAlpha = 1 - q * 0.5;
        v.beginPath(); v.arc(l.px[2 * a], l.px[2 * a + 1], 1.5, 0, 7); v.fill();
      }
      v.globalCompositeOperation = "source-over";
      this.cuore();
      if (giro++ % 5 === 0) this.sfuma();
      const nuovo = data(this.linee[Math.min(ultima, n - 1)].data, { month: "long", year: "numeric" });
      if (nuovo !== mese) this.testo.textContent = mese = nuovo;
      if (primo < n) this.fotogramma = requestAnimationFrame(passo);
      else this.finito();
    };
    this.fotogramma = requestAnimationFrame(passo);
  }

  /** Indice a celle dei punti: trova il percorso più vicino senza scorrerli tutti. */
  indice() {
    const lato = 26, colonne = Math.ceil(this.L / lato) + 1, celle = new Map();
    this.linee.forEach((l, i) => {
      let prima = -1;
      for (let j = 0; j < l.px.length; j += 2) {
        const c = Math.floor(l.px[j] / lato) + colonne * Math.floor(l.px[j + 1] / lato);
        if (c === prima) { celle.get(c).push(i, j); continue; }
        prima = c;
        if (celle.has(c)) celle.get(c).push(i, j); else celle.set(c, [i, j]);
      }
    });
    return (this.griglia = { lato, colonne, celle });
  }

  punta(e) {
    if (this.mosso || !this.linee.length) return;
    const r = this.vivo.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top;
    const { lato, colonne, celle } = this.griglia ?? this.indice();
    const gx = Math.floor(x / lato), gy = Math.floor(y / lato);
    let meglio = lato * lato, trovato = -1;
    for (let cy = gy - 1; cy <= gy + 1; cy++) for (let cx = gx - 1; cx <= gx + 1; cx++) {
      const punti = celle.get(cx + colonne * cy);
      if (!punti) continue;
      for (let k = 0; k < punti.length; k += 2) {
        const p = this.linee[punti[k]].px, j = punti[k + 1], q = (p[j] - x) ** 2 + (p[j + 1] - y) ** 2;
        if (q < meglio || (q === meglio && punti[k] > trovato)) { meglio = q; trovato = punti[k]; }
      }
    }
    this.evidenzia(trovato, false, x, y);
  }

  evidenzia(i, forza, x, y) {
    if (this.mosso) return;
    const l = this.linee[i];
    if (l && !this.etichetta.hidden && x != null) this.posa(x, y);
    if (i === this.scelta && !forza) return;
    this.scelta = l ? i : -1;
    this.el.classList.toggle("scelto", !!l);
    this.vivo.style.cursor = l ? "pointer" : "";
    this.etichetta.hidden = !l;
    if (!this.linee.length || !this.L) return;
    this.pulisci(this.vivo);
    if (!l) return this.cuore();
    const c = this.vivo.getContext("2d"), fine = l.px.length / 2 - 1;
    c.setTransform(this.d, 0, 0, this.d, 0, 0);
    c.lineJoin = c.lineCap = "round";
    c.strokeStyle = l.colore;
    c.globalAlpha = 0.16; c.lineWidth = 11; this.tratto(c, l, 0, fine);
    c.globalAlpha = 0.3; c.lineWidth = 5; this.tratto(c, l, 0, fine);
    c.globalAlpha = 1; c.lineWidth = 2.2; this.tratto(c, l, 0, fine);
    this.cuore();
    const a = this.attivita.get(l.id);
    this.etichetta.replaceChildren(
      h("b", a?.nome || SPORT[l.sport] || tr("Attività")),
      h("span", data(l.data)),
      h("span", etichettaSport(l.sport), a && ` ${[a.distanza_m && km(a.distanza_m, 1), a.durata_s && durata(a.durata_s)].filter(Boolean).join(" · ")}`));
    if (x == null) {
      const m = 2 * Math.floor(fine / 2);
      this.posa(l.px[m], l.px[m + 1]);
    } else this.posa(x, y);
  }

  posa(x, y) {
    const { offsetWidth: w, offsetHeight: alto } = this.etichetta;
    const sx = x + 20 + w > this.L - 12 ? x - w - 20 : x + 20;
    this.etichetta.style.transform = `translate(${Math.max(12, sx)}px, ${Math.min(this.A - alto - 12, Math.max(12, y - alto / 2))}px)`;
  }
}

function daTraccia({ id, sport, data: giorno, punti }) {
  const [lng0, lat0] = punti[0], stringi = Math.cos((lat0 * Math.PI) / 180);
  const forma = new Float32Array(punti.length * 2);
  let estensione = 0;
  punti.forEach(([lng, lat], i) => {
    const x = (lng - lng0) * stringi, y = lat0 - lat;
    forma[2 * i] = x; forma[2 * i + 1] = y;
    estensione = Math.max(estensione, Math.hypot(x, y));
  });
  if (!estensione) return null;
  for (let i = 0; i < forma.length; i++) forma[i] /= estensione;
  return { id, sport, data: giorno, colore: coloreSport(sport), forma, estensione, lati: lati(forma) };
}

/** [xMin, yMin, xMax, yMax] di una forma, origine compresa. */
function lati(forma) {
  const r = [0, 0, 0, 0];
  for (let i = 0; i < forma.length; i++) { r[i % 2] = Math.min(r[i % 2], forma[i]); r[2 + (i % 2)] = Math.max(r[2 + (i % 2)], forma[i]); }
  return r;
}

/** La miniatura ha pochi punti: a questa grandezza si usa la traccia vera, appena arriva. */
function disegnoFine(el, a, tracce) {
  const t = tracce?.find((x) => x.id === a.id), l = t?.punti?.length > 1 && daTraccia(t);
  if (!l) return;
  const [x0, y0, x1, y1] = l.lati, lato = Math.max(x1 - x0, y1 - y0);
  const punti = t.punti.map((_, i) => [0.5 + (l.forma[2 * i] - (x0 + x1) / 2) / lato, 0.5 + (l.forma[2 * i + 1] - (y0 + y1) / 2) / lato]);
  el.querySelector(".disegno")?.replaceChildren(miniatura(punti, coloreSport(a.sport), 340));
}

/** Senza GPS: un giro completo = l'ultimo anno, un raggio per allenamento. */
function raggiera(attivita) {
  const anno = 365 * GIORNO, recenti = attivita.filter((a) => a.durata_s && Date.now() - comeData(a.inizio) < anno);
  const usate = recenti.length ? recenti : attivita.filter((a) => a.durata_s).slice(0, 200);
  const massimo = Math.max(...usate.map((a) => a.durata_s));
  return usate.map((a) => {
    const angolo = ((comeData(a.inizio) - Date.now()) / anno) * 2 * Math.PI - Math.PI / 2, dentro = 0.16;
    const lungo = dentro + (1 - dentro) * Math.sqrt(a.durata_s / massimo), forma = new Float32Array(48);
    for (let j = 0; j < 24; j++) {
      const r = dentro + ((lungo - dentro) * j) / 23;
      forma[2 * j] = Math.cos(angolo) * r; forma[2 * j + 1] = Math.sin(angolo) * r;
    }
    return { id: a.id, sport: a.sport, data: a.inizio, colore: coloreSport(a.sport), forma, estensione: 1, lati: [-1, -1, 1, 1] };
  });
}

// --- Oggi ------------------------------------------------------------------

/** La prima cosa che si legge: che cosa fare oggi, un motivo e, se c'è, il profilo della seduta. Il resto sta nella pagina del coach. */
function decisione({ oggi: o, segnali, zone, conoscenza }) {
  const oggi = data(isoGiorno(new Date()), { weekday: "long", day: "numeric", month: "long" }), quando = h("p.tenue", oggi[0].toUpperCase() + oggi.slice(1));
  if (["da_fare", "in_corso"].includes(conoscenza?.stato)) {
    const ripresa = conoscenza.stato === "in_corso";
    return h("section.frase", { "aria-label": tr("Il coach") }, quando, h("h1.titolo", ripresa ? tr("Riprendiamo da dove eravamo") : tr("Conosciamoci, poi il programma")),
      h("p", tr("Il coach ti fa qualche domanda su obiettivi, tempo e abitudini, poi prepara le sedute. Bastano tre minuti.")), h("a.bottone.primario", { href: "#/coach" }, ripresa ? tr("Continua") : tr("Comincia")));
  }
  const s = o.seduta, avvisi = segnali.filter((v) => v.stato === "attenzione");
  const strada = s?.struttura?.length ? h("div.strada", h("div.righe", profilo(s.struttura, { sport: s.sport, zone: zone[s.sport], zona: s.zona })),
    h("p.tenue", s.zona ? tr`${numero(s.zona.fc_da)}${s.zona.fc_a != null ? `–${numero(s.zona.fc_a)}` : tr(" o più")} battiti al minuto nella parte principale` : s.sensazione)) : null;
  if (strada) conFumetto(strada);
  return h("section.frase", { "aria-label": tr("Che cosa fare oggi") }, quando,
    h("h1.titolo", unito(o.titolo)),
    o.perche[0] && h("p", o.perche[0]),
    strada,
    avvisi.length > 0 && !o.fatto && h("p.tenue", tr`Da tenere d'occhio: ${unito(avvisi[0].testo)}${avvisi.length > 1 ? (avvisi.length > 2 ? tr`. E altri ${avvisi.length - 1} segnali nel coach` : tr(". E un altro segnale nel coach")) : ""}.`),
    h("a.bottone.primario", { href: "#/coach" }, s && !o.fatto ? tr("Apri la seduta") : tr("Vedi il piano")));
}

function statoForma(forma, conCoach) {
  const o = forma?.oggi;
  if (o?.tsb == null) {
    return h("div.stato", h("h2", tr("Stato di forma")),
      h("p.tenue", tr("Serve qualche settimana di allenamenti con la frequenza cardiaca per dirti se prevale la freschezza o la fatica.")));
  }
  const v = o.variazione_ctl_7g;
  const tendenza = v == null ? "" : Math.abs(v) < 0.5 ? tr("La base è stabile rispetto a una settimana fa.")
    : (v > 0 ? tr`La base è salita di ${numero(Math.abs(v), 1)} punti in una settimana.` : tr`La base è scesa di ${numero(Math.abs(v), 1)} punti in una settimana.`);
  const min = -40, max = 40, posto = ((Math.min(max, Math.max(min, o.tsb)) - min) / (max - min)) * 100;
  return h("div.stato",
    h("h2", tr("Come stai oggi")),
    h("p.titolo.giudizio", o.stato),
    h("p.tenue", consiglio(o.tsb, conCoach), " ", tendenza),
    h("div.equilibrio", { role: "img", "aria-label": tr`Equilibrio ${numero(o.tsb)}, su una scala da fatica a freschezza` },
      h("div.ago", h("i", { style: { left: `${posto}%` } })),
      h("div.estremi", h("span", tr("Fatica")), h("span", tr("Freschezza")))),
    h("a.vai", { href: "#/forma" }, tr("Vedi l'andamento")));
}
// Con la decisione del coach qui sopra, questa frase descrive e basta: due consigli diversi confonderebbero.
const consiglio = (tsb, conCoach) => tsb < -30 ? tr("Il carico recente è ben sopra il tuo solito.")
  : tsb < -10 ? tr("Ti stai allenando più del solito: è così che si migliora.")
  : tsb <= 5 ? tr("Ti stai allenando come al solito.")
  : tsb <= 25 ? (conCoach ? tr("Hai smaltito la fatica delle ultime settimane.") : tr("Hai smaltito la fatica: è un buon momento per una prova impegnativa."))
  : tr("Ti stai allenando molto meno del solito.");

function ultima(a) {
  const r = ritmo(a.velocita_ms, a.sport), colore = coloreSport(a.sport);
  return h("a.ultima", { href: `#/attivita/${a.id}`, style: { "--colore": colore } },
    h("div.disegno", a.miniatura ? miniatura(a.miniatura, colore, 340) : h("span.senza", SPORT[a.sport] ?? "")),
    h("div.scritta",
      h("p.tenue", tr`L'ultima, ${relativo(a.inizio)}`),
      h("p.nome", a.nome || SPORT[a.sport]),
      etichettaSport(a.sport),
      a.record && h("p.primato", tr("Con un nuovo record")),
      h("div.fatti",
        a.distanza_m != null && misura(tr("Distanza"), numero(a.distanza_m / 1000, 2), { unita: tr("km") }),
        misura(tr("Tempo"), durata(a.durata_s)),
        a.velocita_ms && a.distanza_m != null && misura(a.sport === "bici" ? tr("Velocità") : tr("Passo"), r.valore, { unita: r.unita }),
        a.fc_media != null && misura(tr("Battito medio"), numero(a.fc_media), { unita: tr("bpm") }),
        a.dislivello_m ? misura(tr("Salita"), numero(a.dislivello_m), { unita: "m" }) : null)));
}

function relativo(iso) {
  const giorni = Math.round((comeData(isoGiorno(new Date())) - comeData(iso.slice(0, 10))) / GIORNO);
  const alle = tr` alle ${ora(iso)}`;
  if (giorni <= 0) return tr`oggi${alle}`;
  if (giorni === 1) return tr`ieri${alle}`;
  if (giorni < 7) return data(iso, { weekday: "long" }) + alle;
  return data(iso, { day: "numeric", month: "long", ...(giorni > 300 ? { year: "numeric" } : {}) });
}

// --- Costanza --------------------------------------------------------------

function costanza(attivita) {
  const giorni = new Map();
  for (const a of attivita) {
    const g = a.inizio.slice(0, 10), v = giorni.get(g) ?? { durata: 0, carico: null, lista: [] };
    v.durata += a.durata_s ?? 0;
    if (a.carico != null) v.carico = (v.carico ?? 0) + a.carico;
    v.lista.push(a);
    giorni.set(g, v);
  }
  const oggi = comeData(isoGiorno(new Date())), lunedi = new Date(oggi);
  lunedi.setDate(oggi.getDate() - ((oggi.getDay() + 6) % 7));
  // Intensità sulla durata: c'è sempre, mentre il carico richiede la frequenza cardiaca.
  const anno = isoGiorno(new Date(oggi - 364 * GIORNO));
  const attivi = [...giorni].filter(([g]) => g >= anno);
  const durate = attivi.map(([, v]) => v.durata).sort((a, b) => a - b);
  const soglia = (q) => durate[Math.floor((durate.length - 1) * q)] ?? 0;
  const limiti = [soglia(0.25), soglia(0.5), soglia(0.8)];
  const livello = (s) => 1 + limiti.filter((l) => s > l).length;

  let fila = 0;
  for (const s = new Date(lunedi), prima = attivita.at(-1).inizio.slice(0, 10); ; s.setDate(s.getDate() - 7)) {
    const c = [...Array(7)].some((_, i) => { const d = new Date(s); d.setDate(s.getDate() + i); return giorni.has(isoGiorno(d)); });
    if (c) fila++; else if (+s !== +lunedi) break; // la settimana in corso può essere ancora vuota
    if (isoGiorno(s) < prima) break;
  }

  const griglia = h("div.anno", { role: "group", "aria-label": tr("Giorni di allenamento") });
  const lettura = h("p.lettura.tenue");
  const riposo = () => lettura.replaceChildren(h("span.scaletta", tr("Meno"), [0, 1, 2, 3, 4].map((l) => h("i", { class: `l${l}` })), tr("Più tempo")));
  const mostra = (g) => {
    const v = giorni.get(g);
    lettura.replaceChildren(h("b", data(g, { weekday: "long", day: "numeric", month: "long" })), " ",
      v ? `${v.lista.map((a) => a.nome || SPORT[a.sport]).join(", ")}, ${durata(v.durata)}${v.carico != null ? tr`, carico ${numero(v.carico)}` : ""}` : tr("riposo"));
  };
  riposo();
  griglia.addEventListener("pointerover", (e) => e.target.dataset.g && mostra(e.target.dataset.g));
  griglia.addEventListener("focusin", (e) => e.target.dataset.g && mostra(e.target.dataset.g));
  griglia.addEventListener("pointerleave", riposo);

  const titolino = h("h2");
  const riempi = () => {
    const passo = griglia.clientWidth < 700 ? 16 : 0;
    const settimane = passo ? Math.min(53, Math.floor((griglia.clientWidth + 3) / passo)) : 53;
    if (settimane === +griglia.dataset.n || settimane < 1) return;
    griglia.dataset.n = settimane;
    titolino.textContent = settimane >= 52 ? tr("Un anno di allenamenti") : tr`Le ultime ${settimane} settimane`;
    griglia.style.setProperty("--settimane", settimane);
    const celle = [];
    let mesePrima = -1;
    for (let s = 0; s < settimane; s++) {
      const d = new Date(lunedi); d.setDate(lunedi.getDate() - 7 * (settimane - 1 - s));
      const ultimoGiorno = new Date(d); ultimoGiorno.setDate(d.getDate() + 6);
      if (ultimoGiorno.getMonth() !== mesePrima) {
        if ((s > 0 || ultimoGiorno.getDate() < 15) && s < settimane - 1) celle.push(h("span.mese", { style: { gridColumn: `${s + 1} / span 4` } }, ultimoGiorno.toLocaleDateString(LOCALE, { month: "short" })));
        mesePrima = ultimoGiorno.getMonth();
      }
      for (let i = 0; i < 7; i++, d.setDate(d.getDate() + 1)) {
        if (d > oggi) break;
        const g = isoGiorno(d), v = giorni.get(g), posto = { gridColumn: String(s + 1), gridRow: String(i + 2) };
        celle.push(v
          ? h("a", { class: `l${livello(v.durata)}`, href: `#/attivita/${v.lista[0].id}`, "data-g": g, style: posto, "aria-label": `${data(g)}: ${durata(v.durata)}` })
          : h("i", { "data-g": g, style: posto }));
      }
    }
    griglia.replaceChildren(...celle);
  };
  const osservatore = new ResizeObserver(() => (griglia.isConnected ? riempi() : osservatore.disconnect()));
  osservatore.observe(griglia);

  return h("section.costanza",
    h("div.testa", titolino, h("p.tenue", h("b", numero(attivi.length)), tr(" giorni attivi negli ultimi 365"), fila > 1 && [", ", h("b", numero(fila)), tr(" settimane di fila con almeno un'uscita")], ".")),
    griglia, lettura);
}

// --- Obiettivi e notte -----------------------------------------------------

const PERIODI = { settimana: tr("questa settimana"), mese: tr("questo mese"), anno: tr("quest'anno") };
function valoreObiettivo(metrica, v) {
  if (metrica === "distanza_m") return km(v, v < 1e5 ? 1 : 0);
  if (metrica === "durata_s") return durata(v);
  if (metrica === "dislivello_m") return conUnita(v, "m");
  return uscite(Math.round(v));
}

function traguardi(obiettivi) {
  if (!obiettivi?.length) {
    return h("div.traguardi", h("h2", tr("Obiettivi")),
      h("p.tenue", tr("Scegli quanto vuoi fare in una settimana, in un mese o in un anno: qui vedrai se sei in anticipo.")),
      h("a.bottone", { href: "#/calendario" }, tr("Scegli un obiettivo")));
  }
  return h("div.traguardi", h("h2", tr("Obiettivi")), h("ul", obiettivi.map((o) => {
    const quota = o.valore ? (o.attuale ?? 0) / o.valore : 0, atteso = o.valore * o.quota_tempo, scarto = (o.attuale ?? 0) - atteso;
    const arrotonda = o.metrica === "uscite" ? Math.round(Math.abs(scarto)) : Math.abs(scarto);
    const frase = quota >= 1 ? tr("Raggiunto")
      : arrotonda < o.valore * 0.02 || !arrotonda ? tr("In linea con il tempo trascorso")
      : `${valoreObiettivo(o.metrica, arrotonda)} ${scarto > 0 ? tr("in anticipo") : tr("in ritardo")}`;
    return h("li", { style: { "--colore": o.sport === "tutti" ? "var(--accento)" : coloreSport(o.sport) } },
      h("div.riga", h("span", o.sport === "tutti" ? tr("Tutti gli sport") : SPORT[o.sport], h("span.tenue", ` ${PERIODI[o.periodo] ?? ""}`)),
        h("span", h("b", valoreObiettivo(o.metrica, o.attuale ?? 0)), h("span.tenue", tr` di ${valoreObiettivo(o.metrica, o.valore)}`))),
      h("div.pista", { role: "img", "aria-label": tr`${numero(quota * 100)}% fatto, ${numero(o.quota_tempo * 100)}% del tempo trascorso` },
        h("i", { style: { width: `${Math.min(1, quota) * 100}%` } }), h("em", { style: { left: `${o.quota_tempo * 100}%` } })),
      h("p.tenue.piccolo", frase));
  })), h("p.tenue.piccolo.chiave", h("em"), tr("Dove saresti andando a ritmo costante")));
}

const FASI = [["profondo_s", tr("Profondo"), "f1"], ["leggero_s", tr("Leggero"), "f2"], ["rem_s", "REM", "f3"], ["sveglio_s", tr("Sveglio"), "f4"]];
function notte(recupero) {
  const g = recupero?.giorni?.findLast((d) => d.sonno_s != null || d.hrv_ms != null || d.fc_riposo != null);
  if (!g) return null;
  const giorni = Math.round((comeData(isoGiorno(new Date())) - comeData(g.data)) / GIORNO);
  const fasi = FASI.filter(([campo]) => g[campo]), medie = recupero.medie ?? {};
  const contro = (campo, unita) => {
    const m = medie[campo]?.precedenti28;
    if (m == null || g[campo] == null) return null;
    const d = Math.round(g[campo] - m);
    return d ? tr`${Math.abs(d)} ${unita} ${d > 0 ? tr("sopra") : tr("sotto")} la tua media` : tr("nella tua media");
  };
  return h("div.notte", h("h2", giorni <= 1 && g.sonno_s != null ? tr("Ultima notte") : giorni === 0 ? tr("Oggi") : tr`Notte del ${data(g.data, { day: "numeric", month: "long" })}`),
    g.sonno_s != null && h("p.dormito", h("span.numero", durata(g.sonno_s)), h("span.tenue", g.punteggio_sonno != null ? tr`di sonno, punteggio ${numero(g.punteggio_sonno)} su 100` : tr("di sonno"))),
    fasi.length > 1 && [
      h("div.fasi", { role: "img", "aria-label": fasi.map(([c, n]) => `${n} ${durata(g[c])}`).join(", ") }, fasi.map(([c, , cl]) => h("i", { class: cl, style: { flexGrow: String(g[c]) } }))),
      h("ul.fasi-nomi", fasi.map(([c, n, cl]) => h("li", h("i", { class: cl }), h("span.tenue", n), " ", durata(g[c])))),
    ],
    h("div.indici",
      g.hrv_ms != null && misura(tr("Variabilità del battito (HRV)"), numero(g.hrv_ms), { unita: tr("ms"), nota: contro("hrv_ms", "ms"), spiega: "recupero" }),
      g.fc_riposo != null && misura(tr("Battito a riposo"), numero(g.fc_riposo), { unita: tr("bpm"), nota: contro("fc_riposo", "bpm") })),
    h("a.vai", { href: "#/recupero" }, tr("Vedi sonno e recupero")));
}

function primaVolta() {
  return h("section.inizio", h("i"), h("h1", tr("Tutto parte da qui")), h("p.tenue",
    tr("Ogni uscita diventerà una linea di luce che parte dallo stesso punto. Premi «Aggiorna» in alto per scaricare gli allenamenti da Garmin.")));
}
