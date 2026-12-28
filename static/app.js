// Navigazione, primo avvio e sincronizzazione.
import { api, avviso, comeData, h, vuoto } from "./comune.js";

// Il menu risponde a sei domande; le voci con più pagine mostrano una seconda riga. Una pagina è «nome» oppure «nome/scheda».
const MENU = [
  { testo: "Oggi", pagine: [["panoramica", "Oggi"]] },
  { testo: "Coach", pagine: [["coach", "Il tuo piano"], ["calendario", "Calendario"]] },
  { testo: "Attività", pagine: [["attivita", "Attività"]] },
  { testo: "Progressi", pagine: [["riepiloghi", "Riepiloghi"], ["record", "Record"], ["forma", "Forma"], ["previsioni", "Previsioni"], ["efficienza", "Efficienza"]] },
  { testo: "Corpo e salute", corto: "Corpo", pagine: [["salute", "In breve"], ["muscoli", "Muscoli"], ["recupero", "Sonno e recupero"], ["salute/abitudini", "Abitudini"]] },
  { testo: "Mappa", pagine: [["mappa", "I tuoi percorsi"], ["esplora", "Esplora nuovi percorsi"], ["segmenti", "Segmenti"]] },
];
const FUORI_MENU = { sfida: "attivita", anno: "riepiloghi" }; // pagina -> voce del menu da evidenziare
const PAGINE = [...new Set([...MENU.flatMap((v) => v.pagine.map(([nome]) => nome.split("/")[0])), ...Object.keys(FUORI_MENU)])];
const main = document.getElementById("pagina");
const pulsante = document.querySelector(".sincro");
const barra = document.querySelector(".barra-sincro");
let pulizia, interruttore, stato;

const menu = document.querySelector(".menu"), sottomenu = document.querySelector(".sottomenu");
menu.append(...MENU.map((v) => h("a", { href: `#/${v.pagine[0][0]}`, "aria-label": v.testo }, v.corto ? [h("span.lungo", v.testo), h("span.corto", v.corto)] : v.testo)));

function segnaMenu(nome, scheda) {
  const intera = `${nome}/${scheda}`, attiva = FUORI_MENU[nome] ?? (MENU.some((v) => v.pagine.some(([n]) => n === intera)) ? intera : nome);
  const posto = MENU.findIndex((v) => v.pagine.some(([n]) => n === attiva));
  [...menu.children].forEach((a, i) => (i === posto ? a.setAttribute("aria-current", MENU[i].pagine.length > 1 ? "true" : "page") : a.removeAttribute("aria-current")));
  const { pagine } = MENU[posto];
  sottomenu.hidden = pagine.length < 2;
  sottomenu.replaceChildren(...pagine.map(([n, testo]) => h("a", { href: `#/${n}`, "aria-current": n === attiva ? "page" : null }, testo)));
  menu.children[posto].scrollIntoView({ block: "nearest", inline: "nearest" });
}

async function mostra() {
  interruttore?.abort();
  const mio = (interruttore = new AbortController());
  try { pulizia?.(); } catch (errore) { console.error(errore); }
  pulizia = null;
  if (!stato.chiave && !stato.demo && !stato.conteggi.attivita) return benvenuto();

  let [nome, ...params] = location.hash.replace(/^#\//, "").split("/").map(decodeURIComponent);
  if (!PAGINE.includes(nome)) nome = "panoramica";
  segnaMenu(nome, params[0]);

  const el = h(`div.p-${nome}`);
  main.replaceChildren(h("div.scheletro"));
  window.scrollTo(0, 0);
  try {
    const [pagina] = await Promise.all([import(`./pagine/${nome}.js`), stilePagina(nome)]);
    if (mio.signal.aborted) return;
    document.title = `${pagina.titolo} · I miei allenamenti`;
    main.replaceChildren(el);
    const fine = await pagina.monta(el, { params, segnale: mio.signal });
    if (mio.signal.aborted) fine?.(); else pulizia = fine;
  } catch (errore) {
    if (mio.signal.aborted) return;
    console.error(errore);
    main.replaceChildren(vuoto("Questa pagina non si è aperta", errore.message, h("button.bottone", { onclick: mostra }, "Riprova")));
  }
}

function stilePagina(nome) {
  const id = `stile-${nome}`;
  if (document.getElementById(id)) return null;
  return new Promise((ok) => document.head.append(h("link", { id, rel: "stylesheet", href: `pagine/${nome}.css`, onload: ok, onerror: ok })));
}

function moduloChiave() {
  const campo = h("input.campo", { type: "password", autocomplete: "off", required: true, "aria-label": "Chiave Garmin", placeholder: "Incolla qui la chiave" });
  const invia = h("button.bottone.primario", { type: "submit" }, "Collega e scarica tutto");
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
  }, campo, invia, h("p.tenue.piccolo", "La chiave resta su questo computer, nel file .env dell'app."));
}

const passiChiave = () => h("ol", { style: { paddingLeft: "20px", display: "grid", gap: "8px" } },
  h("li", "Apri la ", h("a", { href: "https://connect.garmin.com/app/settings/personalApiToken", target: "_blank", rel: "noopener" }, "pagina della chiave su Garmin Connect"), "."),
  h("li", "Crea una chiave e copiala subito: Garmin la mostra una volta sola."), h("li", "Incollala qui."));

function benvenuto() {
  main.replaceChildren(h("div", { style: { maxWidth: "620px", margin: "8vh auto", display: "grid", gap: "26px" } },
    h("h1", "Tutti i tuoi allenamenti, solo tuoi."), h("p.tenue", "Un coach che prepara la settimana, i tuoi progressi, il sonno e le mappe di dove sei stato. Colleghi Garmin una volta sola e i dati restano su questo computer."),
    passiChiave(), moduloChiave(), h("p.tenue.piccolo", "Il primo scaricamento può durare qualche minuto: intanto l'app si può già usare.")));
}

function cambiaChiave() {
  const finestra = h("dialog", { onclose: () => finestra.remove() }, h("h2", "Serve una nuova chiave Garmin"),
    h("div", { style: { display: "grid", gap: "18px", margin: "16px 0" } }, passiChiave(), moduloChiave()),
    h("button.bottone", { onclick: () => finestra.close() }, "Chiudi"));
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
  pulsante.lastElementChild.textContent = s.attiva ? `${s.fase ?? "Scarico"}${s.totale ? ` ${s.fatto}/${s.totale}` : ""}` : "Aggiorna";
  pulsante.title = s.ultima ? `Ultimo aggiornamento: ${comeData(s.ultima).toLocaleString("it-IT")}` : "";
  if (prima?.sincronizzazione.attiva && !s.attiva) {
    if (s.errore) { avviso(s.errore, 12000); if (/chiave/i.test(s.errore)) cambiaChiave(); }
    else avviso("Tutto aggiornato.");
    for (const testo of s.avvisi ?? []) avviso(testo, 12000);
    mostra();
  }
  if (s.attiva) setTimeout(() => aggiornaStato().catch((errore) => avviso(errore.message)), 1500);
}

pulsante.addEventListener("click", async () => {
  if (!stato.chiave) return cambiaChiave();
  try { await api("sincronizza", { metodo: "POST", dati: {} }); await aggiornaStato(); } catch (errore) { avviso(errore.message); }
});
window.addEventListener("hashchange", mostra);

try {
  await aggiornaStato();
  if (stato.demo) document.body.prepend(h("div.nota-demo", "Dati finti, solo per prova"));
  await mostra();
} catch (errore) {
  main.replaceChildren(vuoto("L'app non risponde", errore.message));
}
