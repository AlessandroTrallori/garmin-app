// Navigazione, primo avvio e sincronizzazione.
import { api, avviso, comeData, h, vuoto } from "./comune.js";
import { LINGUA, LOCALE, tr } from "./lingua.js";

// Il menu risponde a sei domande; le voci con più pagine mostrano una seconda riga. Le pagine di approfondimento si aprono da quella che completano.
const MENU = [
  { testo: tr("Oggi"), pagine: [["panoramica", tr("Oggi")]] },
  { testo: tr("Coach"), pagine: [["coach", tr("Il tuo piano")], ["calendario", tr("Calendario")]] },
  { testo: tr("Attività"), pagine: [["attivita", tr("Attività")]] },
  { testo: tr("Progressi"), pagine: [["riepiloghi", tr("Riepiloghi")], ["record", tr("Record")], ["forma", tr("Forma")]] },
  { testo: tr("Corpo e salute"), corto: tr("Corpo"), pagine: [["salute", tr("In breve")], ["recupero", tr("Sonno e recupero")], ["muscoli", tr("Muscoli")]] },
  { testo: tr("Mappa"), pagine: [["mappa", tr("I tuoi percorsi")], ["esplora", tr("Esplora nuovi percorsi")]] },
];
const FUORI_MENU = { sfida: "attivita", anno: "riepiloghi", previsioni: "record", efficienza: "forma", segmenti: "mappa" }; // pagina -> voce del menu da evidenziare
const PAGINE = [...new Set([...MENU.flatMap((v) => v.pagine.map(([nome]) => nome)), ...Object.keys(FUORI_MENU)])];
const main = document.getElementById("pagina");
const pulsante = document.querySelector(".sincro");
const barra = document.querySelector(".barra-sincro");
let pulizia, interruttore, stato, daSola = false;

const menu = document.querySelector(".menu"), sottomenu = document.querySelector(".sottomenu");
menu.append(...MENU.map((v) => h("a", { href: `#/${v.pagine[0][0]}`, "aria-label": v.testo }, v.corto ? [h("span.lungo", v.testo), h("span.corto", v.corto)] : v.testo)));

function segnaMenu(nome, dentro) {
  const attiva = FUORI_MENU[nome] ?? nome;
  const posto = MENU.findIndex((v) => v.pagine.some(([n]) => n === attiva));
  [...menu.children].forEach((a, i) => (i === posto ? a.setAttribute("aria-current", MENU[i].pagine.length > 1 ? "true" : "page") : a.removeAttribute("aria-current")));
  const { pagine } = MENU[posto];
  sottomenu.hidden = pagine.length < 2;
  sottomenu.replaceChildren(...pagine.map(([n, testo]) => h("a", { href: `#/${n}`, "aria-current": n === attiva ? (n === nome && !dentro ? "page" : "true") : null }, testo)));
  menu.children[posto].scrollIntoView({ block: "nearest", inline: "nearest" });
}

async function mostra() {
  interruttore?.abort();
  const mio = (interruttore = new AbortController());
  try { pulizia?.(); } catch (errore) { console.error(errore); }
  pulizia = null;
  const nuovo = !stato.chiave && !stato.demo && !stato.conteggi.attivita;
  menu.hidden = pulsante.hidden = nuovo; // senza dati ogni pagina sarebbe vuota
  if (nuovo) { sottomenu.hidden = true; return benvenuto(); }

  let [nome, ...params] = location.hash.replace(/^#\//, "").split("/").map(decodeURIComponent);
  if (!PAGINE.includes(nome)) nome = "panoramica";
  segnaMenu(nome, params[0]);

  const el = h(`div.p-${nome}`);
  main.replaceChildren(h("div.scheletro"));
  window.scrollTo(0, 0);
  try {
    const [pagina] = await Promise.all([import(`./pagine/${nome}.js`), stilePagina(nome)]);
    if (mio.signal.aborted) return;
    document.title = tr`${pagina.titolo} · Oltrepasso`;
    main.replaceChildren(el);
    const fine = await pagina.monta(el, { params, segnale: mio.signal });
    if (mio.signal.aborted) fine?.(); else pulizia = fine;
  } catch (errore) {
    if (mio.signal.aborted) return;
    console.error(errore);
    main.replaceChildren(vuoto(tr("Questa pagina non si è aperta"), errore.message, h("button.bottone", { onclick: mostra }, tr("Riprova"))));
  }
}

function stilePagina(nome) {
  const id = `stile-${nome}`;
  if (document.getElementById(id)) return null;
  return new Promise((ok) => document.head.append(h("link", { id, rel: "stylesheet", href: `pagine/${nome}.css`, onload: ok, onerror: ok })));
}

function moduloChiave() {
  const campo = h("input.campo", { type: "password", autocomplete: "off", required: true, "aria-label": tr("Chiave Garmin"), placeholder: tr("Incolla qui la chiave") });
  const invia = h("button.bottone.primario", { type: "submit" }, tr("Collega e scarica tutto"));
  return h("form", {
    style: { display: "grid", gap: "12px", justifyItems: "start" },
    onsubmit: async (e) => {
      e.preventDefault();
      invia.disabled = true;
      try {
        await api("chiave", { metodo: "POST", dati: { chiave: campo.value } });
        campo.value = "";
        e.target.closest("dialog")?.close();
        await aggiornaStato();
        mostra();
      } catch (errore) { avviso(errore.message); } finally { invia.disabled = false; }
    },
  }, campo, invia, h("p.tenue.piccolo", tr("La chiave resta su questo computer, nel file .env dell'app.")));
}

const passiChiave = () => h("ol", { style: { paddingLeft: "20px", display: "grid", gap: "8px" } },
  h("li", tr("Apri la "), h("a", { href: "https://connect.garmin.com/app/settings/personalApiToken", target: "_blank", rel: "noopener" }, tr("pagina della chiave su Garmin Connect")), "."),
  h("li", tr("Crea una chiave e copiala subito: Garmin la mostra una volta sola.")), h("li", tr("Incollala qui.")));

function benvenuto() {
  main.replaceChildren(h("div", { style: { maxWidth: "620px", margin: "8vh auto", display: "grid", gap: "26px" } },
    h("h1", tr("Tutti i tuoi allenamenti, solo tuoi.")), h("p.tenue", tr("Un coach che prepara la settimana, i tuoi progressi, il sonno e le mappe dei tuoi giri. Colleghi Garmin una volta sola e i dati restano su questo computer.")),
    passiChiave(), moduloChiave(), h("p.tenue.piccolo", tr("Il primo scaricamento può durare qualche minuto: intanto l'app si può già usare."))));
}

function cambiaChiave() {
  const finestra = h("dialog", { onclose: () => finestra.remove() }, h("h2", tr("Serve una nuova chiave Garmin")),
    h("div", { style: { display: "grid", gap: "18px", margin: "16px 0" } }, passiChiave(), moduloChiave()),
    h("button.bottone", { onclick: () => finestra.close() }, tr("Chiudi")));
  document.body.append(finestra);
  finestra.showModal();
}

async function aggiornaStato() {
  const prima = stato;
  stato = await api("stato");
  const s = stato.sincronizzazione;
  pulsante.disabled = s.attiva;
  barra.hidden = !s.attiva;
  barra.firstElementChild.style.width = `${s.totale ? (100 * s.fatto) / s.totale : 4}%`;
  pulsante.lastElementChild.textContent = s.attiva ? `${s.fase ?? tr("Scarico…")}${s.totale ? ` ${s.fatto}/${s.totale}` : ""}` : tr("Aggiorna");
  pulsante.title = s.ultima ? tr`Ultimo aggiornamento: ${comeData(s.ultima).toLocaleString(LOCALE)}` : "";
  if (prima?.sincronizzazione.attiva && !s.attiva) {
    const chiaveRotta = s.errore && /chiave|key/i.test(s.errore);
    // Da sola non disturba: si fa sentire solo se serve una chiave nuova.
    if (s.errore && (!daSola || chiaveRotta)) { avviso(s.errore, 12000); if (chiaveRotta) cambiaChiave(); }
    else if (!daSola) avviso(tr("Tutto aggiornato."));
    if (!daSola) for (const testo of s.avvisi ?? []) avviso(testo, 12000);
    if (!daSola || rileggibile()) mostra();
    daSola = false;
  }
  if (s.attiva) setTimeout(() => aggiornaStato().catch((errore) => avviso(errore.message)), 1500);
}

pulsante.addEventListener("click", async () => {
  if (!stato.chiave) return cambiaChiave();
  try { await api("sincronizza", { metodo: "POST", dati: {} }); await aggiornaStato(); } catch (errore) { avviso(errore.message); }
});
window.addEventListener("hashchange", mostra);

/** Ridisegnare è sicuro solo dove non si sta scrivendo o scegliendo qualcosa. */
const rileggibile = () => ["", "panoramica", "attivita", "riepiloghi", "record", "forma", "recupero", "muscoli"].includes(location.hash.replace(/^#\//, "")) && !document.querySelector("dialog[open]") && !main.querySelector(":focus:is(input, select, textarea)");

// L'app resta accesa per giorni: quando ci si torna dopo qualche ora, i dati nuovi arrivano da soli.
const ORE_FRESCHE = 3;
let ultimaProva = 0;
async function aggiornaDaSola() {
  if (document.hidden || !stato?.chiave || stato.demo || stato.sincronizzazione.attiva || Date.now() - ultimaProva < 36e5) return;
  ultimaProva = Date.now();
  try {
    await aggiornaStato();
    const { attiva, ultima } = stato.sincronizzazione;
    if (attiva || (ultima && Date.now() - comeData(ultima) < ORE_FRESCHE * 36e5)) return;
    daSola = true;
    await api("sincronizza", { metodo: "POST", dati: {} });
    await aggiornaStato();
  } catch (errore) { daSola = false; console.warn(errore.message); }
}
document.addEventListener("visibilitychange", aggiornaDaSola);
window.addEventListener("focus", aggiornaDaSola);

// La lingua vale per tutta l'app, coach compreso: si salva e la pagina si ricarica nello stesso punto.
for (const b of document.querySelectorAll(".lingue button[lang]")) {
  b.setAttribute("aria-pressed", String(b.lang === LINGUA));
  b.addEventListener("click", async () => {
    if (b.lang === LINGUA) return;
    try { await api("lingua", { metodo: "POST", dati: { lingua: b.lang } }); location.reload(); } catch (errore) { avviso(errore.message); }
  });
}

document.querySelector(".apri-copie").addEventListener("click", async () => (await import("./copie.js")).apriCopie());

try {
  await aggiornaStato();
  if (stato.demo) document.body.prepend(h("div.nota-demo", tr("Dati finti, solo per prova")));
  await mostra();
  aggiornaDaSola();
} catch (errore) {
  main.replaceChildren(vuoto(tr("L'app non risponde"), errore.message));
}
