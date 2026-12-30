// Il proprio anno in un'immagine: scelta del periodo, composizione, salvataggio e stampa.
import { api, ASSENTE, avviso, data, durata, etichettaSport, h, isoGiorno, km, movimentoRidotto, numero, scelte, SPORT, vuoto } from "../comune.js";
import { attendiCalcoli } from "./forma.js";
import { COMPOSIZIONI, FORMATI } from "../poster/composizioni.js";
import { CARTE } from "../poster/colori.js";
import { forme, nelPeriodo, periodi, riassumi, TAGLIO, valide } from "../poster/dati.js";
import { caricaCaratteri, inPng, inSvg, suCanvas } from "../poster/scena.js";
import { inglese, LOCALE, tr } from "../lingua.js";

export const titolo = tr("Anno");

const PREDEFINITE = { composizione: "atlante", carta: "scura", formato: "50x70", nascondi: true };
const AMMESSE = { composizione: COMPOSIZIONI, carta: CARTE, formato: FORMATI };
const memoria = { titoli: {}, sport: null, ...leggiPreferenze() };

function leggiPreferenze() {
  let salvate = {};
  try { salvate = JSON.parse(localStorage.getItem("poster")) ?? {}; } catch { /* preferenze illeggibili: si riparte da quelle iniziali */ }
  const buone = Object.entries(AMMESSE).filter(([k, voci]) => Object.hasOwn(voci, salvate[k])).map(([k]) => [k, salvate[k]]);
  return { ...PREDEFINITE, ...Object.fromEntries(buone), ...(typeof salvate.nascondi === "boolean" ? { nascondi: salvate.nascondi } : {}) };
}
function salvaPreferenze() {
  const { composizione, carta, formato, nascondi } = memoria;
  try { localStorage.setItem("poster", JSON.stringify({ composizione, carta, formato, nascondi })); } catch { /* senza archivio valgono fino alla chiusura */ }
}

export async function monta(el, { params, segnale }) {
  const oggi = isoGiorno(new Date());
  const [{ attivita, in_calcolo }, { tracce }] = await Promise.all([
    api("attivita", { segnale }), api("mappa_calore", { segnale }),
    caricaCaratteri().catch(() => avviso(tr("I caratteri dell'app non si sono caricati: il poster usa quelli del computer. Ricarica la pagina per riprovare."))),
  ]);
  attendiCalcoli(segnale, { in_calcolo });

  const tutte = valide(attivita, oggi), elenco = periodi(tutte, oggi);
  if (!elenco.length) {
    el.append(vuoto(tr("Il poster aspetta la prima uscita"), tr("Appena arriva un'attività da Garmin, qui trovi il tuo anno in un'immagine da salvare o stampare.")));
    return null;
  }

  let periodo = elenco.find((p) => p.chiave === params[0]) ?? elenco[0];
  const s = memoria;

  // --- Da scelte a scena ---
  const presenti = () => { const q = new Set(nelPeriodo(tutte, periodo).map((a) => a.sport)); return Object.keys(SPORT).filter((x) => q.has(x)); };
  const prepara = () => {
    const sport = s.sport && presenti().includes(s.sport) ? s.sport : null, righe = nelPeriodo(tutte, periodo, sport);
    const riassunto = riassumi(righe), solo = riassunto.sport.length === 1 ? SPORT[riassunto.sport[0].sport] ?? SPORT.altro : null;
    const lungo = (g, anno) => { const t = data(g, { day: "numeric", month: "long", ...(anno ? { year: "numeric" } : {}) }); return inglese ? t : t.replace(/^1 /, "1º "); };
    const dal = `al${/^(8|11) /.test(lungo(periodo.da)) ? "l'" : " "}`, al = `al${/^(8|11) /.test(lungo(periodo.a)) ? "l'" : " "}`;
    const date = periodo.da === periodo.a ? lungo(periodo.a, true) : inglese ? `${lungo(periodo.da, periodo.da.slice(0, 4) !== periodo.a.slice(0, 4))} to ${lungo(periodo.a, true)}` : `d${dal}${lungo(periodo.da, periodo.da.slice(0, 4) !== periodo.a.slice(0, 4))} ${al}${lungo(periodo.a, true)}`;
    const sotto = solo ? `${sport && presenti().length > 1 ? tr`Solo ${solo.toLowerCase()}` : solo}, ${date}` : date[0].toUpperCase() + date.slice(1);
    return {
      sport, riassunto, sotto, periodo, voci: forme(righe, tracce, s.nascondi), nascosti: s.nascondi,
      titolo: (s.titoli[periodo.chiave] ?? "").trim().replace(/\s+/g, " ") || periodo.titolo, carta: s.carta, formato: s.formato,
    };
  };
  let contenuto = prepara();
  const scena = (altro = {}) => { const p = { ...contenuto, ...altro }; return COMPOSIZIONI[altro.composizione ?? s.composizione].disegna(p); };
  const nomeFile = () => {
    const p = periodo.chiave === "tutto" ? periodo.titolo.replace("–", "-") : periodo.chiave === "12mesi" ? `12-mesi-al-${periodo.a}` : periodo.chiave;
    return ["allenamenti", p, contenuto.sport, s.composizione, s.formato, s.carta === "chiara" && "chiaro"].filter(Boolean).join("-");
  };

  // --- Elementi ---
  const cornice = h("div.cornice"), sport = h("div"), corpoTabella = h("div"), esito = h("p.esito.tenue.piccolo", { role: "status" });
  const campoTitolo = h("input.campo", { type: "text", id: "p-anno-titolo", maxlength: "60", autocomplete: "off", oninput: () => { s.titoli[periodo.chiave] = campoTitolo.value; clearTimeout(attesa); attesa = setTimeout(() => aggiorna(), 160); } });
  let attesa, attesaMiniature, attesaFine;

  const miniature = Object.entries(COMPOSIZIONI).map(([chiave, c]) => {
    const tela = h("canvas", { "aria-hidden": "true" });
    return { chiave, tela, el: h("label.composizione",
      h("input", { type: "radio", name: "composizione", value: chiave, checked: chiave === s.composizione, onchange: () => { s.composizione = chiave; salvaPreferenze(); aggiorna({ anima: true, miniature: false }); } }),
      tela, h("b", c.nome), h("span", c.breve)) };
  });

  const salva = h("button.bottone.primario", { type: "button", onclick: esporta }, tr("Salva immagine PNG"));
  const stampa = h("button.bottone", { type: "button", onclick: () => window.print() }, tr("Stampa o PDF"));
  const notaStampa = h("p.tenue.piccolo");
  const scegli = (chiave, valore) => { s[chiave] = valore; salvaPreferenze(); aggiorna(); };

  el.append(
    h("div.banco",
      h("h1", tr("Anno")),
      h("figure.anteprima", cornice, h("figcaption", h("button.bottone", { type: "button", onclick: ingrandisci }, tr("Ingrandisci")))),
      h("div.comandi",
        gruppo(tr("Periodo"), scelte(elenco.map((p) => [p.chiave, p.nome]), periodo.chiave, (v) => {
          periodo = elenco.find((p) => p.chiave === v);
          // Indirizzo aggiornato senza rimontare la pagina.
          history.replaceState(null, "", `#/anno/${v}`);
          periodoNuovo();
          aggiorna({ anima: true });
        }, tr("Periodo"))),
        sport,
        h("fieldset.gruppo", h("legend", tr("Composizione")), h("div.composizioni", miniature.map((m) => m.el))),
        gruppo(tr("Carta"), scelte([["scura", tr("Scura")], ["chiara", tr("Chiara")]], s.carta, (v) => scegli("carta", v), tr("Carta")), h("span.tenue.piccolo", tr("Quella chiara consuma meno inchiostro."))),
        gruppo(tr("Formato"), scelte(Object.entries(FORMATI).map(([k, f]) => [k, f.nome]), s.formato, (v) => scegli("formato", v), tr("Formato"))),
        h("div.gruppo", h("label.nome", { for: "p-anno-titolo" }, tr("Titolo")), campoTitolo),
        h("label.spunta",
          h("input", { type: "checkbox", checked: s.nascondi, onchange: (e) => scegli("nascondi", e.target.checked) }),
          h("span", h("b", tr`Nascondi i primi e ultimi ${TAGLIO} m`), h("span.tenue.piccolo", tr("Spesso è lì che c'è casa. I numeri non cambiano.")))),
        h("div.azioni", salva, stampa), esito, notaStampa)),
    h("details.numeri", h("summary", tr("I numeri del poster")), corpoTabella),
  );

  function periodoNuovo() {
    const voci = presenti();
    if (!voci.includes(s.sport)) s.sport = null;
    sport.replaceChildren(voci.length > 1 ? gruppo(tr("Sport"), scelte([["", tr("Tutti")], ...voci.map((x) => [x, SPORT[x]])], s.sport ?? "", (v) => { s.sport = v || null; aggiorna({ anima: true }); }, tr("Sport"))) : "");
    campoTitolo.value = s.titoli[periodo.chiave] ?? "";
    campoTitolo.placeholder = periodo.titolo;
  }

  function aggiorna({ anima = false, miniature: anche = true } = {}) {
    contenuto = prepara();
    const svg = inSvg(scena(), { anima: anima && !movimentoRidotto });
    svg.setAttribute("role", "img");
    svg.setAttribute("aria-label", descrizione(contenuto, COMPOSIZIONI[s.composizione].nome));
    const { mm, px } = FORMATI[s.formato], [l, a] = mm ?? px;
    cornice.style.setProperty("--proporzione", l / a);
    cornice.classList.toggle("chiara", s.carta === "chiara");
    cornice.replaceChildren(svg);
    clearTimeout(attesaFine);
    if (anima && !movimentoRidotto) attesaFine = setTimeout(() => {
      for (const n of svg.querySelectorAll(".disegna, .affiora")) { n.classList.remove("disegna", "affiora"); n.removeAttribute("pathLength"); }
    }, 2700);
    esito.textContent = "";
    stampa.hidden = !mm;
    notaStampa.textContent = mm ? tr`Il foglio di stampa è ${mm.map((v) => v.toLocaleString(LOCALE)).join(" × ")} mm. Per un file scegli «Salva come PDF».` : tr("1080 × 1920 pixel, a tutto schermo sul telefono.");
    corpoTabella.replaceChildren(tabella(contenuto));
    if (!anche) return;
    clearTimeout(attesaMiniature);
    attesaMiniature = setTimeout(() => {
      for (const m of miniature) if (!segnale.aborted) suCanvas(scena({ composizione: m.chiave }), m.tela, 220);
    }, anima ? 60 : 260);
  }

  async function esporta() {
    clearTimeout(attesa);
    contenuto = prepara();
    const formato = FORMATI[s.formato], nome = `${nomeFile()}.png`;
    salva.disabled = true;
    salva.textContent = tr("Preparo l'immagine…");
    esito.textContent = "";
    await new Promise((ok) => setTimeout(ok, 60)); // lascia comparire il testo del pulsante
    try {
      const { file, larghezza, altezza } = await inPng(scena(), formato.png, formato.mm?.[0]);
      if (segnale.aborted) return;
      const url = URL.createObjectURL(file), link = h("a", { href: url, download: nome });
      el.append(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 60_000);
      const punti = formato.mm && Math.round(larghezza / (formato.mm[0] / 25.4));
      esito.textContent = tr`Pronta: ${numero(larghezza)} × ${numero(altezza)} pixel${punti ? tr`, ${punti} punti per pollice in stampa` : ""}. La trovi tra i download.`;
    } catch (errore) {
      esito.textContent = errore.message;
    } finally {
      salva.disabled = false;
      salva.textContent = tr("Salva immagine PNG");
    }
  }

  function ingrandisci() {
    const finestra = h("dialog.grande", { "aria-label": tr("Poster ingrandito"), onclose: () => finestra.remove(), onclick: (e) => e.target === finestra && finestra.close() },
      h("button.bottone", { type: "button", onclick: () => finestra.close() }, tr("Chiudi")), h("div.lente", { tabindex: "0", role: "region", "aria-label": tr("Poster, scorri per vedere i particolari") }, inSvg(scena())));
    el.append(finestra);
    finestra.showModal();
  }

  // --- Stampa: vale per il pulsante e per ⌘P. Sul foglio va solo il poster, in vettoriale. ---
  const mio = new AbortController();
  let foglio, titoloPagina;
  const togliFoglio = () => { if (!foglio) return; foglio.remove(); foglio = null; document.title = titoloPagina; };
  window.addEventListener("beforeprint", () => {
    togliFoglio();
    clearTimeout(attesa);
    contenuto = prepara();
    const { mm, px } = FORMATI[s.formato], misura = mm ? `${mm[0]}mm ${mm[1]}mm` : `${px[0]}px ${px[1]}px`;
    foglio = h("div.p-anno-stampa", h("style", `@page { size: ${misura}; margin: 0; } @media print { html { background: ${CARTE[s.carta].fondo} !important; } }`), inSvg(scena()));
    document.body.append(foglio);
    titoloPagina = document.title;
    document.title = nomeFile(); // nome proposto per il PDF
  }, { signal: mio.signal });
  window.addEventListener("afterprint", togliFoglio, { signal: mio.signal });

  if (params[0] !== periodo.chiave) history.replaceState(null, "", `#/anno/${periodo.chiave}`);
  periodoNuovo();
  aggiorna({ anima: true });
  return () => { mio.abort(); togliFoglio(); clearTimeout(attesa); clearTimeout(attesaMiniature); clearTimeout(attesaFine); };
}

const gruppo = (nome, ...figli) => h("div.gruppo", h("span.nome", { "aria-hidden": "true" }, nome), figli);
const uscite = (n) => (n === 1 ? tr("1 uscita") : tr`${numero(n)} uscite`);

function descrizione({ titolo: t, sotto, riassunto: r }, composizione) {
  const parti = [tr`${uscite(r.n)} in ${r.giorni === 1 ? tr("1 giorno") : tr`${numero(r.giorni)} giorni`}`, r.durata_s && durata(r.durata_s), r.dislivello_m && tr`${numero(r.dislivello_m)} m di dislivello`].filter(Boolean).join(", ");
  const sport = r.sport.map((v) => `${SPORT[v.sport] ?? SPORT.altro}: ${[uscite(v.n), v.distanza_m ? km(v.distanza_m, 1) : v.durata_s && durata(v.durata_s)].filter(Boolean).join(", ")}`).join(". ");
  return tr`Poster «${t}», composizione ${composizione}. ${sotto}: ${parti}. ${sport}.`;
}

function tabella({ riassunto: r }) {
  const lunga = (v) => (v.lunga ? `${v.lunga.campo === "distanza_m" ? km(v.lunga.valore, 1) : durata(v.lunga.valore)}, ${data(v.lunga.giorno)}` : ASSENTE);
  const dislivello = (v) => (v == null ? ASSENTE : `${numero(v)} m`);
  return h("div.scorri", { tabindex: "0", role: "region", "aria-label": tr("I numeri del poster") }, h("table",
    h("thead", h("tr", [tr("Sport"), tr("Uscite"), tr("Distanza"), tr("Tempo"), tr("Dislivello"), tr("Uscita più lunga")].map((t) => h("th", { scope: "col" }, t)))),
    h("tbody", r.sport.map((v) => h("tr", h("td", etichettaSport(v.sport)), h("td", numero(v.n)), h("td", v.distanza_m ? km(v.distanza_m, 1) : ASSENTE), h("td", durata(v.durata_s)), h("td", dislivello(v.dislivello_m)), h("td", lunga(v))))),
    r.sport.length > 1 && h("tfoot", h("tr", h("th", { scope: "row" }, tr`Totale, ${r.giorni === 1 ? tr("1 giorno attivo") : tr`${numero(r.giorni)} giorni attivi`}`), h("td", numero(r.n)), h("td", tr("per sport")), h("td", durata(r.durata_s)), h("td", dislivello(r.dislivello_m)), h("td"))),
  ));
}
