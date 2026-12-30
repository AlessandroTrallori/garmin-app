// Il motore di Oltrepasso dentro il telefono: lo stesso codice Python dell'app, senza nessun server.
import { loadPyodide } from "./py/pyodide.mjs";
import * as legame from "./collegamento.js";

let py, ponte, sincro = false, salvataggio = Promise.resolve();
const disco = (leggi) => new Promise((ok, no) => py.FS.syncfs(leggi, (e) => (e ? no(e) : ok())));
// Un salvataggio alla volta, nell'ordine in cui sono stati chiesti.
const salva = () => (salvataggio = salvataggio.catch(() => {}).then(() => disco(false)));

const pronto = (async () => {
  py = await loadPyodide({ indexURL: new URL("./py/", import.meta.url).href });
  const risposta = await fetch("app.zip");
  if (!risposta.ok) throw new Error("app.zip");
  py.unpackArchive(await risposta.arrayBuffer(), "zip", { extractDir: "/app" });
  py.FS.mkdirTree("/dati");
  py.FS.mount(py.FS.filesystems.IDBFS, {}, "/dati");
  await disco(true);
  await py.runPythonAsync("import sys; sys.path.insert(0, '/app')");
  ponte = py.pyimport("ponte");
  ponte.collegato(Boolean(await legame.leggi()));
  await salva();
})();
pronto.catch(() => {});

// Una richiesta alla volta: il motore non ha lavori in sottofondo.
let coda = pronto;
const inCoda = (f) => { const esito = coda.catch(() => {}).then(() => pronto).then(f); coda = esito; return esito; };

/** L'attesa della rete resta fuori dalla coda: intanto l'app si usa. */
async function aggiorna() {
  if (sincro) return;
  sincro = true;
  let guasto = "";
  try {
    await legame.aggiorna({
      visto: () => inCoda(() => ponte.visto()),
      fase: (nome, fatto, totale) => inCoda(() => ponte.fase(nome, fatto, totale)),
      importa: (nome, dati) => inCoda(async () => { ponte.pacco(nome, dati); await salva(); }),
    });
  } catch (errore) { guasto = errore.motivo ?? "altro"; if (!errore.motivo) console.error(String(errore.message).slice(-600)); }
  await inCoda(async () => { ponte.fine(guasto); await salva(); }).catch(() => {});
  sincro = false;
}

/** Un secondo motore cerca su una copia dei dati e rende solo le proposte e le mappe scaricate. */
async function cercaPercorsi() {
  const richiesta = await inCoda(() => ponte.sospeso());
  if (!richiesta) return;
  const file = {};
  await inCoda(() => { for (const f of ["garmin.db", "esplora.db", "mappe.db"]) try { file[f] = py.FS.readFile(`/dati/${f}`); } catch { /* non c'è ancora */ } });
  const secondo = new Worker("cerca.js", { type: "module" });
  const fine = (errore, percorsi = new Uint8Array(), mappe = new Uint8Array()) => {
    secondo.terminate();
    inCoda(async () => { ponte.ricerca_fine(errore, percorsi, mappe); await salva(); }).catch(() => {});
  };
  secondo.onerror = () => fine("La ricerca si è interrotta. Riprova.");
  secondo.onmessage = ({ data }) => (data.fase ? inCoda(() => ponte.ricerca_fase(data.fase)) : fine(data.errore, data.percorsi, data.mappe));
  secondo.postMessage({ richiesta, file });
}

const JSON_OK = { "Content-Type": "application/json" };
const rispondi = (id, stato, dati) => self.postMessage({ id, stato, testate: JSON_OK, corpo: new TextEncoder().encode(JSON.stringify(dati)) });

/** Le richieste che sul telefono hanno un'altra strada. Restituisce false per tutte le altre. */
async function speciale(id, metodo, percorso, corpo) {
  if (metodo !== "POST") return false;
  if (percorso === "/api/sincronizza") {
    if (!(await legame.leggi())) return false;
    await inCoda(() => ponte.fase("collego", 0, 0));
    aggiorna();
  } else if (percorso === "/api/telefono/collega") {
    await legame.collega(JSON.parse(new TextDecoder().decode(corpo)).gettone);
    await inCoda(() => { ponte.collegato(true); ponte.fase("collego", 0, 0); });
    aggiorna();
  } else if (percorso === "/api/telefono/scollega") {
    await legame.dimentica();
    await inCoda(() => ponte.collegato(false));
  } else return false;
  rispondi(id, 200, { ok: true });
  return true;
}
self.onmessage = async ({ data: { id, metodo, percorso, intestazioni, corpo } }) => {
  try {
    if (await speciale(id, metodo, percorso, corpo)) return;
    await inCoda(async () => {
      const esito = ponte.chiedi(metodo, percorso, JSON.stringify(intestazioni ?? {}), new Uint8Array(corpo ?? 0));
      const [stato, testate, dati] = [esito.get(0), JSON.parse(esito.get(1)), esito.get(2)];
      const byte = dati.toJs();
      dati.destroy(); esito.destroy();
      // Una modifica si conferma solo quando è scritta davvero nella memoria del telefono.
      if (metodo !== "GET") await salva();
      self.postMessage({ id, stato, testate, corpo: byte }, [byte.buffer]);
      if (metodo === "GET") salva().catch(() => {});
    });
    cercaPercorsi().catch(() => {});
  } catch (errore) {
    if (errore?.motivo) rispondi(id, 400, { motivo: errore.motivo });
    else self.postMessage({ id, errore: String(errore?.message ?? errore).slice(-600) });
  }
};
