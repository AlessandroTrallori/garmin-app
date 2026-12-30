// Apre Oltrepasso sul telefono: accende il motore e fa rispondere lui a tutte le richieste della pagina.
const motore = new Worker("motore.js", { type: "module" }), attese = new Map();
let numero = 0;
motore.onmessage = ({ data }) => { attese.get(data.id)?.(data); attese.delete(data.id); };
motore.onerror = () => { for (const f of attese.values()) f({ errore: "motore" }); attese.clear(); };

const reteVera = window.fetch.bind(window);
const interna = (u) => u.origin === location.origin && u.pathname.startsWith("/api/");

async function chiedi(metodo, percorso, intestazioni, corpo) {
  const id = ++numero;
  const r = await new Promise((ok) => { attese.set(id, ok); motore.postMessage({ id, metodo, percorso, intestazioni, corpo }); });
  if (r.errore) { console.error(r.errore); throw new TypeError("motore"); }
  return new Response(r.corpo, { status: r.stato, headers: r.testate });
}

window.fetch = async (cosa, opzioni = {}) => {
  const u = new URL(cosa instanceof Request ? cosa.url : cosa, location.href);
  if (!interna(u)) return reteVera(cosa, opzioni);
  opzioni.signal?.throwIfAborted();
  const corpo = opzioni.body == null ? null : await new Response(opzioni.body).arrayBuffer();
  const risposta = await chiedi(opzioni.method ?? "GET", u.pathname + u.search, Object.fromEntries(new Headers(opzioni.headers)), corpo);
  opzioni.signal?.throwIfAborted();
  return risposta;
};

// I file da scaricare li prepara il motore: su iPhone si apre il foglio di condivisione, altrove si salvano.
document.addEventListener("click", async (e) => {
  const a = e.target.closest?.("a[href]");
  if (!a || !interna(new URL(a.href))) return;
  e.preventDefault();
  const r = await window.fetch(a.href), dati = await r.blob();
  const nome = a.download || /filename="?([^";]+)/.exec(r.headers.get("Content-Disposition") ?? "")?.[1] || "oltrepasso";
  const file = new File([dati], nome, { type: dati.type });
  if (navigator.canShare?.({ files: [file] })) return navigator.share({ files: [file] }).catch(() => {});
  const via = Object.assign(document.createElement("a"), { href: URL.createObjectURL(file), download: nome });
  via.click();
  setTimeout(() => URL.revokeObjectURL(via.href), 6e4);
});

const inglese = !navigator.language.startsWith("it"), t = (it, en) => ((document.documentElement.dataset.pronta ? document.documentElement.lang === "en" : inglese) ? en : it);
const attesa = document.getElementById("attesa"), testo = attesa.querySelector("p");
const messaggio = (m) => { testo.textContent = m; };
const el = (tipo, campi = {}, ...figli) => { const e = Object.assign(document.createElement(tipo), campi); e.append(...figli); return e; };
const NUOVO_CODICE = `https://github.com/settings/personal-access-tokens/new?${new URLSearchParams({ name: "Oltrepasso iPhone", description: "Oltrepasso", expires_in: "365", contents: "read", actions: "write" })}`;

const MOTIVI = {
  rete: () => t("Non c'è rete. Riprova fra poco.", "No connection. Try again shortly."),
  scaduto: () => t("GitHub non riconosce questo codice. Copialo di nuovo per intero.", "GitHub doesn't recognise this code. Copy it again in full."),
  spazio: () => t("Il codice è giusto, ma non vede «oltrepasso-dati». Creane uno scegliendo quello spazio.", "The code works but can't see “oltrepasso-dati”. Create one with that space selected."),
};

/** Un codice solo, una volta sola: dà accesso allo spazio privato con i pacchi cifrati e a nient'altro. */
function moduloCodice(fatto) {
  const campo = el("input", { className: "campo", type: "password", autocomplete: "off", required: true, placeholder: t("Incolla qui il codice", "Paste the code here"), ariaLabel: t("Codice di GitHub", "GitHub code") });
  const tasto = el("button", { className: "bottone primario" }, t("Collega", "Connect")), errore = el("p", { className: "errore", role: "alert" });
  return el("form", { className: "collega", onsubmit: async (e) => {
    e.preventDefault();
    tasto.disabled = true; errore.textContent = "";
    try {
      const r = await window.fetch("/api/telefono/collega", { method: "POST", body: JSON.stringify({ gettone: campo.value }) });
      if (!r.ok) { const { motivo } = await r.json(); errore.textContent = (MOTIVI[motivo] ?? (() => t("Collegamento non riuscito. Riprova.", "Connection failed. Try again.")))(); return; }
      campo.value = "";
      fatto();
    } catch { errore.textContent = t("Collegamento non riuscito. Riprova.", "Connection failed. Try again."); } finally { tasto.disabled = false; }
  } },
  el("ol", {},
    el("li", {}, el("a", { href: NUOVO_CODICE, target: "_blank", rel: "noopener" }, t("Apri GitHub", "Open GitHub")), t(": in «Repository access» scegli «Only select repositories» e poi «oltrepasso-dati».", ": under “Repository access” choose “Only select repositories”, then “oltrepasso-dati”.")),
    el("li", {}, t("In fondo premi «Generate token» e copia il codice.", "At the bottom press “Generate token” and copy the code.")),
    el("li", {}, t("Incollalo qui.", "Paste it here."))), campo, tasto, errore);
}

/** Primo avvio: si collega Garmin, oppure si parte da una copia di sicurezza. */
function primoAvvio() {
  messaggio(t("Collega i tuoi dati una volta sola: poi si aggiornano da soli e restano su questo telefono.", "Connect your data once: it then updates by itself and stays on this phone."));
  const scegli = el("input", { type: "file", accept: ".zip,application/zip" });
  const modulo = moduloCodice(aspettaDati), copia = el("label", { className: "testuale" }, t("Oppure parti da una copia di sicurezza", "Or start from a backup"), scegli);
  attesa.append(modulo, copia);
  scegli.onchange = async () => {
    if (!scegli.files[0]) return;
    modulo.hidden = copia.hidden = true;
    messaggio(t("Sto leggendo la copia…", "Reading the backup…"));
    try {
      const r = await window.fetch("/api/telefono/importa", { method: "POST", body: await scegli.files[0].arrayBuffer() });
      if (!r.ok) throw new Error((await r.json()).errore);
      location.reload();
    } catch (errore) { modulo.hidden = copia.hidden = false; scegli.value = ""; messaggio(errore instanceof TypeError ? t("Non riesco a leggere questa copia.", "I can't read this backup.") : errore.message); }
  };
}

async function aspettaDati() {
  attesa.querySelectorAll("form, label").forEach((x) => x.remove());
  for (;;) {
    const s = await (await window.fetch("/api/stato")).json();
    if (s.conteggi.attivita && !s.sincronizzazione.attiva) return location.reload();
    if (!s.sincronizzazione.attiva) {
      messaggio(s.sincronizzazione.errore ?? t("Garmin non ha ancora attività da mostrare.", "Garmin has no activities to show yet."));
      attesa.append(el("form", { onsubmit: async (e) => { e.preventDefault(); await window.fetch("/api/sincronizza", { method: "POST", body: "{}" }); aspettaDati(); } }, el("button", { className: "bottone primario" }, t("Riprova", "Try again"))),
        el("form", { onsubmit: async (e) => { e.preventDefault(); await window.fetch("/api/telefono/scollega", { method: "POST" }); location.reload(); } }, el("button", { className: "testuale" }, t("Cambia codice", "Change code"))));
      return;
    }
    messaggio(t("Preparo i tuoi dati. La prima volta può volerci qualche minuto: tieni l'app aperta.", "Preparing your data. The first time can take a few minutes: keep the app open."));
    await new Promise((ok) => setTimeout(ok, 1500));
  }
}

function finestraCodice() {
  const finestra = el("dialog", { onclose: () => finestra.remove() }, el("h2", {}, t("Collegamento", "Connection")),
    el("p", {}, t("Serve solo se i dati non si aggiornano più: il codice di GitHub dura al massimo un anno.", "Only needed if your data stops updating: the GitHub code lasts one year at most.")),
    moduloCodice(() => location.reload()), el("button", { className: "bottone", type: "button", onclick: () => finestra.close() }, t("Chiudi", "Close")));
  document.body.append(finestra);
  finestra.showModal();
}

const carica = (src) => new Promise((ok, no) => document.head.append(Object.assign(document.createElement("script"), { src, onload: ok, onerror: no })));

try {
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch(console.error);
  // Senza questo permesso il telefono può liberare spazio cancellando i dati.
  navigator.storage?.persist?.().catch(() => {});
  const stato = await (await window.fetch("/api/stato")).json();
  if (!stato.conteggi.attivita) {
    if (stato.chiave) { await window.fetch("/api/sincronizza", { method: "POST", body: "{}" }); aspettaDati(); } else primoAvvio();
  }
  else {
    const vera = new DOMParser().parseFromString(await (await chiedi("GET", "/", { "Accept-Language": navigator.language })).text(), "text/html");
    document.documentElement.lang = vera.documentElement.lang;
    vera.querySelectorAll("script").forEach((s) => s.remove());
    await carica("vendor/echarts.min.js");
    document.body.replaceChildren(...vera.body.childNodes);
    document.documentElement.dataset.pronta = "1";
    document.querySelector(".lingue").append(el("button", { type: "button", onclick: finestraCodice }, t("Collegamento", "Connection")));
    // Senza collegamento «Aggiorna» porta a collegarsi, non alla chiave Garmin: quella sul telefono non serve.
    document.addEventListener("click", (e) => { if (!stato.chiave && e.target.closest?.(".sincro")) { e.stopPropagation(); e.preventDefault(); finestraCodice(); } }, true);
    await import("./app.js");
  }
} catch (errore) {
  console.error(errore);
  messaggio(t("Oltrepasso non si è aperto. Chiudilo e riaprilo; se continua, aggiorna iOS.", "Oltrepasso did not open. Close and reopen it; if it keeps happening, update iOS."));
}
