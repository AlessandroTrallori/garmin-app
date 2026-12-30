// Mappa di calore di tutti i percorsi, con i percorsi ripetuti e la crescita nel tempo.
import {
  SPORT, api, asseX, asseY, baseGrafico, coloreSport, comeData, data, durata, etichettaSport, grafico, h, isoGiorno, km, movimentoRidotto, numero, perche,
  ritmoTesto, scelte, tempo, token, vuoto,
} from "../comune.js";
import { NOTA_MAPPA, calorePiatto, comandiMappa, creaMappa, fonti, limitiDi, mescola } from "../mappe.js";
import { LOCALE, tr } from "../lingua.js";

export const titolo = tr("Mappa");
const GIORNO = 86_400_000;
const giornoDi = (iso) => Math.floor(comeData(iso).getTime() / GIORNO);

/** Limiti della zona dove si parte più spesso: celle di circa 25 km, più quelle accanto. */
function zonaAbituale(tracce) {
  const celle = new Map(), cella = (t) => [Math.floor(t.punti[0][0] / 0.3), Math.floor(t.punti[0][1] / 0.22)];
  for (const t of tracce) { const c = cella(t).join(); celle.set(c, (celle.get(c) ?? 0) + 1); }
  const [x, y] = [...celle].sort((a, b) => b[1] - a[1])[0][0].split(",").map(Number);
  const vicine = tracce.filter((t) => { const [cx, cy] = cella(t); return Math.abs(cx - x) <= 1 && Math.abs(cy - y) <= 1; });
  // Un'uscita lunghissima non deve allontanare la vista: si tengono i tre quarti più raccolti.
  const riquadri = vicine.map((t) => limitiDi(t.punti)).sort((a, b) => (a[2] - a[0]) - (b[2] - b[0]));
  return limitiDi(riquadri.slice(0, Math.max(1, Math.ceil(riquadri.length * 0.75))).flatMap(([o, s, e, n]) => [[o, s], [e, n]]));
}

export async function monta(el, { segnale }) {
  const [calore, elenco, ripetuti] = await Promise.all([api("mappa_calore", { segnale }), api("attivita", { segnale }), api("percorsi", { segnale })]);
  const tracce = calore.tracce.filter((t) => t.punti.length > 1).sort((a, b) => (a.data < b.data ? -1 : 1));
  if (!tracce.length) {
    el.classList.add("senza-dati");
    el.append(h("h1", tr("Mappa")), vuoto(tr("Ancora nessun percorso"), elenco.attivita.length
      ? tr("Le attività ci sono, le tracce GPS non ancora. Premi Aggiorna in alto a destra e torna qui quando lo scaricamento è finito.")
      : tr("Premi Aggiorna in alto a destra per scaricare le attività da Garmin.")));
    return null;
  }
  const info = new Map(elenco.attivita.map((r) => [r.id, r]));
  for (const t of tracce) t.g = giornoDi(t.data);
  const inCalcolo = Math.max(calore.in_calcolo ?? 0, ripetuti.in_calcolo ?? 0);
  const primo = tracce[0].g, ultimo = giornoDi(isoGiorno(new Date()));
  const sport = Object.keys(SPORT).filter((s) => tracce.some((t) => t.sport === s));
  const anni = [...new Set(tracce.map((t) => t.data.slice(0, 4)))].reverse();
  let filtro = { sport: "", periodo: "" }, fino = ultimo, scelto = null, finestra = null, vista = null, piatta = null, giro = 0;

  const altezza = () => el.style.setProperty("--alto", `${Math.max(360, innerHeight - Math.max(0, el.getBoundingClientRect().top + scrollY))}px`);
  altezza();
  addEventListener("resize", altezza);

  const tela = h("div.tela"), sommario = h("p.sommario"), lista = h("div.elenco"), scheda = h("div.dettaglio", { hidden: true });
  const etichettaTempo = h("output.quando");
  const cursore = h("input", { type: "range", min: primo, max: ultimo, value: ultimo, "aria-label": tr("Mostra i percorsi fino a questa data"), oninput: () => { ferma(); vaiA(+cursore.value); } });
  const gioca = h("button.bottone.gioca", { type: "button", onclick: () => (giro ? ferma() : cresci()) }, tr("Guarda crescere"));
  const maniglia = h("button.maniglia", { type: "button", "aria-expanded": "true", onclick: () => { const chiuso = pannello.classList.toggle("chiuso"); maniglia.setAttribute("aria-expanded", String(!chiuso)); maniglia.textContent = chiuso ? tr("Apri") : tr("Riduci"); } }, tr("Riduci"));
  const pannello = h("aside.pannello", { "aria-label": tr("Filtri e percorsi ripetuti") },
    h("div.testa", h("h1", tr("Mappa")), maniglia), sommario,
    h("div.filtri", sport.length > 1 ? scelte([["", tr("Tutti")], ...sport.map((s) => [s, SPORT[s]])], "", (s) => cambia({ sport: s }), tr("Sport")) : "",
      h("select.campo", { "aria-label": tr("Periodo"), onchange: (e) => cambia({ periodo: e.target.value }) }, [["", tr("Da sempre")], ["90", tr("Ultimi 90 giorni")], ["365", tr("Ultimi 12 mesi")], ...anni.map((a) => [`a${a}`, tr`Anno ${a}`])].map(([v, t]) => h("option", { value: v }, t)))),
    inCalcolo > 0 && h("p.tenue.piccolo", tr`Sto ancora leggendo ${numero(inCalcolo)} tracce: riapri la pagina tra poco per vederle tutte.`), h("a.segmenti", { href: "#/segmenti" }, h("b", tr("Segmenti")), h("span.tenue", tr("I tuoi tempi su una salita o un tratto che ripeti"))), scheda, lista, h("p.tenue.nota", NOTA_MAPPA));
  el.append(tela, pannello, h("div.linea-tempo", gioca, cursore, etichettaTempo), h("div.fonti-riga", fonti()));

  const nelFiltro = (t) => (!filtro.sport || t.sport === filtro.sport) && (!filtro.periodo || (filtro.periodo[0] === "a" ? t.data.startsWith(filtro.periodo.slice(1)) : t.g > ultimo - +filtro.periodo));
  const visibile = (i) => tracce[i].g <= fino && nelFiltro(tracce[i]);
  const stati = new Array(tracce.length).fill(true);
  function aggiorna() {
    let n = 0, metri = 0;
    tracce.forEach((t, i) => {
      const si = visibile(i);
      if (si) { n++; metri += info.get(t.id)?.distanza_m ?? 0; }
      if (si !== stati[i]) { stati[i] = si; vista?.mappa.setFeatureState({ source: "tracce", id: i }, { via: !si }); }
    });
    piatta?.((i) => stati[i], scelto?.punti);
    sommario.replaceChildren(h("strong", numero(n)), n === 1 ? tr(" percorso") : tr(" percorsi"), ...(metri ? [", ", h("strong", numero(metri / 1000)), " km"] : []));
    etichettaTempo.textContent = data(isoGiorno(new Date((fino + 0.5) * GIORNO)), { month: "short", year: "numeric" });
  }
  function cambia(nuovo) { filtro = { ...filtro, ...nuovo }; finestra?.remove(); scegli(null); aggiorna(); disegnaLista(); }
  function vaiA(giorno) { fino = giorno; cursore.value = giorno; cursore.style.setProperty("--fatto", `${(100 * (giorno - primo)) / (ultimo - primo || 1)}%`); aggiorna(); }
  function ferma() { cancelAnimationFrame(giro); giro = 0; gioca.textContent = tr("Guarda crescere"); }
  function cresci() {
    scegli(null);
    const attivi = tracce.filter(nelFiltro);
    if (!attivi.length) return;
    // Con poco movimento si avanza a mesi, senza scorrere.
    const da = attivi[0].g, a = Math.min(ultimo, attivi.at(-1).g + 1), tempoTotale = Math.min(16_000, 5000 + attivi.length * 40), inizio = performance.now();
    let scorso = -1;
    gioca.textContent = tr("Ferma");
    const passo = (ora) => {
      const q = Math.min(1, (ora - inizio) / tempoTotale), g = Math.round(da + (movimentoRidotto ? Math.floor(q * 8) / 8 : q) * (a - da));
      if (g !== scorso) vaiA((scorso = g));
      if (q < 1) giro = requestAnimationFrame(passo); else { vaiA(ultimo); ferma(); }
    };
    giro = requestAnimationFrame(passo);
  }

  // --- Percorsi ripetuti
  const nelPeriodo = (p) => p.uscite.filter((u) => u.tempo_s > 0 && (!filtro.periodo || (filtro.periodo[0] === "a" ? u.data.startsWith(filtro.periodo.slice(1)) : giornoDi(u.data) > ultimo - +filtro.periodo)));
  function disegnaLista() {
    const righe = ripetuti.percorsi.filter((p) => p.punti?.length > 1 && (!filtro.sport || p.sport === filtro.sport)).map((p) => ({ p, uscite: nelPeriodo(p) })).filter((r) => r.uscite.length > 1).sort((a, b) => b.uscite.length - a.uscite.length);
    lista.replaceChildren(h("h2", tr("Percorsi ripetuti"), perche("percorsi")), ...(righe.length ? righe.map(({ p, uscite }) => {
      const m = Math.min(...uscite.map((u) => u.tempo_s));
      return h("button.voce", { type: "button", onclick: () => scegli(p) }, forma(p), h("span", h("strong", p.nome), h("span.tenue", tr`${km(p.distanza_m, 1)}, migliore ${tempo(m)}`)), h("span.volte", h("strong", numero(uscite.length)), tr(" volte")));
    }) : [h("p.tenue", tr("Qui compaiono i percorsi fatti almeno due volte."))]));
  }
  function scegli(p) {
    scelto = p;
    scheda.hidden = !p; lista.hidden = Boolean(p);
    if (vista?.viva) {
      vista.mappa.getSource("scelto").setData({ type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: p?.punti ?? [] } });
      vista.mappa.setPaintProperty("velo", "background-opacity", p ? 0.62 : 0);
      if (p) inquadra(limitiDi(p.punti), 1100);
    }
    piatta?.((i) => stati[i], p?.punti);
    if (!p) return;
    pannello.classList.remove("chiuso"); maniglia.setAttribute("aria-expanded", "true"); maniglia.textContent = tr("Riduci");
    const uscite = nelPeriodo(p).sort((a, b) => (a.data < b.data ? -1 : 1)), migliore = uscite.reduce((m, u) => (u.tempo_s < m.tempo_s ? u : m)), ultima = uscite.at(-1), prima = uscite[0];
    const dove = h("div.andamento"), guadagno = prima.tempo_s - migliore.tempo_s;
    const link = (u, nome, extra) => h("a.uscita", { href: `#/attivita/${u.id}` }, h("span.tenue", nome), h("strong", tempo(u.tempo_s)), h("span.tenue", [ritmoTesto(u.velocita_ms, p.sport), data(u.data), extra].filter(Boolean).join(", ")));
    scheda.replaceChildren(h("button.bottone.indietro", { type: "button", onclick: () => scegli(null) }, tr("Tutti i percorsi")), h("h2", p.nome),
      h("p.tenue", etichettaSport(p.sport), h("span", tr`${km(p.distanza_m, 1)}${p.dislivello_m ? tr`, ${numero(p.dislivello_m)} m di salita` : ""}, ${uscite.length} uscite`)),
      link(migliore, tr("Migliore"), ""), ultima !== migliore && link(ultima, tr("Ultima"), tr`${tempo(ultima.tempo_s - migliore.tempo_s)} dal migliore`), h("h3", tr("Tempo di ogni uscita")), dove,
      h("p.tenue.piccolo", tr`Più veloce in alto. ${guadagno > 0 ? tr`Dalla prima volta hai tolto ${tempo(guadagno)}. ` : ""}Premi un punto per aprire l'uscita.`));
    pannello.scrollTop = 0;
    andamento(dove, uscite, migliore, coloreSport(p.sport));
  }
  vaiA(ultimo); disegnaLista();
  if (innerWidth <= 900) maniglia.click(); // sul telefono conta prima la mappa

  // --- Mappa
  const limiti = zonaAbituale(tracce);
  const margini = () => (innerWidth > 900 ? { top: 40, bottom: 90, left: pannello.offsetWidth + 60, right: 70 } : { top: 30, bottom: Math.min(pannello.offsetHeight, el.clientHeight * 0.5) + 30, left: 24, right: 24 });
  function inquadra(l, durataMs = 0) {
    if (!vista?.viva) return;
    const cam = vista.mappa.cameraForBounds(l, { padding: margini(), maxZoom: 15 });
    if (cam) vista.mappa.easeTo({ ...cam, bearing: vista.mappa.getBearing(), pitch: vista.mappa.getPitch(), duration: movimentoRidotto ? 0 : durataMs });
  }
  creaMappa(tela, { limiti, segnale, margine: margini(), esagera: 1.3, opzioni: { pitch: 36 } }).then((v) => {
    if (segnale.aborted) return;
    if (!v) { piatta = calorePiatto(tela, tracce, limiti, coloreSport, margini); el.classList.add("senza-webgl"); piatta((i) => stati[i], scelto?.punti); addEventListener("resize", ridisegna); return; }
    vista = v;
    strati(v.mappa, tracce, sport);
    tracce.forEach((_, i) => { if (!stati[i]) v.mappa.setFeatureState({ source: "tracce", id: i }, { via: true }); });
    if (scelto) scegli(scelto);
    el.append(comandiMappa(v.mappa, h("button.tutto", { type: "button", title: tr("Inquadra tutti i percorsi"), "aria-label": tr("Inquadra tutti i percorsi"), onclick: () => inquadra(limitiDi(tracce.filter((_, i) => stati[i]).flatMap((t) => t.punti)), 1400) }, h("i.cornice"))));
    v.mappa.on("click", (e) => {
      const r = 7, { x, y } = e.point;
      const chi = [...new Set(v.mappa.queryRenderedFeatures([[x - r, y - r], [x + r, y + r]], { layers: ["brace"] }).map((f) => f.id))].filter((i) => stati[i]).sort((a, b) => b - a);
      finestra?.remove();
      if (!chi.length) return;
      finestra = new v.ml.Popup({ maxWidth: "290px", closeButton: false, offset: 10 }).setLngLat(e.lngLat).setDOMContent(h("div.qui", h("strong", chi.length === 1 ? tr("Un'uscita passa di qui") : tr`${numero(chi.length)} uscite passano di qui`),
        chi.slice(0, 5).map((i) => { const r2 = info.get(tracce[i].id); return h("a", { href: `#/attivita/${tracce[i].id}` }, h("span", r2?.nome ?? SPORT[tracce[i].sport]), h("span.tenue", data(tracce[i].data))); }), chi.length > 5 && h("span.tenue", tr("Le 5 più recenti.")))).addTo(v.mappa);
    });
    v.mappa.on("mousemove", "brace", () => { v.mappa.getCanvas().style.cursor = "pointer"; });
    v.mappa.on("mouseleave", "brace", () => { v.mappa.getCanvas().style.cursor = ""; });
  }).catch((errore) => { if (!segnale.aborted) console.warn(errore); });
  const ridisegna = () => piatta?.((i) => stati[i], scelto?.punti);

  return () => { cancelAnimationFrame(giro); removeEventListener("resize", altezza); removeEventListener("resize", ridisegna); vista?.libera(); };
}

/** Ogni passaggio aggiunge luce: molte linee quasi trasparenti si sommano fino al bianco caldo. */
function strati(mappa, tracce, sport) {
  mappa.addSource("tracce", { type: "geojson", tolerance: 0.3, data: { type: "FeatureCollection", features: tracce.map((t, i) => ({ type: "Feature", id: i, properties: { sport: t.sport }, geometry: { type: "LineString", coordinates: t.punti } })) } });
  mappa.addSource("scelto", { type: "geojson", data: { type: "FeatureCollection", features: [] }, tolerance: 0.1 });
  const perSport = (f) => (sport.length === 1 ? f(sport[0]) : ["match", ["get", "sport"], ...sport.slice(1).flatMap((s) => [s, f(s)]), f(sport[0])]);
  const via = (o) => ["case", ["boolean", ["feature-state", "via"], false], 0, o];
  // Sotto 0,03 gli arrotondamenti a 8 bit falsano la tinta. Più tracce ci sono, meno pesa ciascuna: così resta leggibile dove si passa davvero spesso.
  const peso = Math.min(1, Math.sqrt(120 / Math.max(tracce.length, 1)));
  const z = (...c) => ["interpolate", ["exponential", 1.4], ["zoom"], ...c], tondo = { "line-cap": "round", "line-join": "round" };
  const strato = (id, source, paint) => mappa.addLayer({ id, type: "line", source, layout: tondo, paint }, "sopra-dati");
  strato("alone", "tracce", { "line-color": perSport(coloreSport), "line-width": z(8, 7, 12, 14, 16, 34), "line-blur": z(8, 6, 12, 12, 16, 28), "line-opacity": via(Math.max(0.035, 0.06 * peso)) });
  strato("brace", "tracce", { "line-color": perSport(coloreSport), "line-width": z(8, 0.9, 12, 2, 16, 5), "line-opacity": via(0.38 * peso + 0.05) });
  strato("fuoco", "tracce", { "line-color": perSport((s) => mescola(coloreSport(s), token("testo"), 0.78)), "line-width": z(8, 0.7, 12, 1.7, 16, 4), "line-opacity": via(Math.max(0.028, 0.05 * peso)) });
  mappa.addLayer({ id: "velo", type: "background", paint: { "background-color": token("fondo"), "background-opacity": 0, "background-opacity-transition": { duration: 500 } } }, "sopra-dati");
  const a = token("accento");
  strato("scelto-alone", "scelto", { "line-color": a, "line-width": z(8, 14, 15, 30), "line-blur": z(8, 12, 15, 26), "line-opacity": 0.5 });
  strato("scelto", "scelto", { "line-color": a, "line-width": z(8, 2.4, 15, 5.5) });
}

function forma(p) {
  const [o, s, e, n] = limitiDi(p.punti), k = Math.cos((((s + n) / 2) * Math.PI) / 180), lato = Math.max((e - o) * k, n - s) || 1, ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg"), linea = document.createElementNS(ns, "polyline");
  svg.setAttribute("viewBox", "-3 -3 46 46"); svg.setAttribute("width", 46); svg.setAttribute("aria-hidden", "true");
  linea.setAttribute("points", p.punti.map(([x, y]) => `${(20 + (40 * (x - (o + e) / 2) * k) / lato).toFixed(1)},${(20 - (40 * (y - (s + n) / 2)) / lato).toFixed(1)}`).join(" "));
  for (const [c, v] of [["fill", "none"], ["stroke", coloreSport(p.sport)], ["stroke-width", 2], ["stroke-linejoin", "round"]]) linea.setAttribute(c, v);
  svg.append(linea);
  return svg;
}

function andamento(dove, uscite, migliore, colore) {
  const v = uscite.map((u) => u.tempo_s), min = Math.min(...v), max = Math.max(...v), aria = (max - min) * 0.15 || max * 0.03;
  const passo = [5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600].find((p) => (max - min + 2 * aria) / p <= 4) ?? 7200;
  const g = grafico(dove, {
    ...baseGrafico(), grid: { left: 54, right: 12, top: 12, bottom: 24, outerBoundsMode: "none" },
    tooltip: { ...baseGrafico().tooltip, trigger: "item", formatter: ({ dataIndex: i }) => `${tempo(v[i])}\n${data(uscite[i].data)}${uscite[i].fc_media ? tr`\nFC ${numero(uscite[i].fc_media)} bpm` : ""}` },
    xAxis: asseX({ type: "time", axisLabel: { color: token("testo-2"), hideOverlap: true, formatter: (x) => new Date(x).toLocaleDateString(LOCALE, { month: "short", year: "2-digit" }) } }),
    yAxis: asseY({ type: "value", inverse: true, min: Math.floor((min - aria) / passo) * passo, max: Math.ceil((max + aria) / passo) * passo, interval: passo, axisLabel: { color: token("testo-2"), formatter: (x) => (max > 7200 ? durata(x).replace(" min", "") : tempo(x)) } }),
    series: [{ type: "line", symbol: "circle", cursor: "pointer", lineStyle: { color: colore, width: 2, opacity: 0.45 }, data: uscite.map((u) => ({ value: [comeData(u.data).getTime(), u.tempo_s], symbolSize: u === migliore ? 14 : 9, itemStyle: { color: u === migliore ? token("accento") : colore, borderColor: token("piano"), borderWidth: 2 } })) }],
  });
  g.on("click", ({ dataIndex }) => { location.hash = `#/attivita/${uscite[dataIndex].id}`; });
}
