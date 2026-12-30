// Il telefono chiede i dati al suo spazio GitHub privato e apre i pacchi che solo lui sa aprire.
const API = "https://api.github.com", SPAZIO = "oltrepasso-dati";
const base64 = (b) => btoa(String.fromCharCode(...new Uint8Array(b)));

/** Le chiavi stanno nella memoria del telefono; quella segreta non si può copiare fuori nemmeno da qui. */
function deposito(scrivi, valore) {
  return new Promise((ok, no) => {
    const apri = indexedDB.open("oltrepasso-collegamento", 1);
    apri.onupgradeneeded = () => apri.result.createObjectStore("voci");
    apri.onerror = () => no(apri.error);
    apri.onsuccess = () => {
      const t = apri.result.transaction("voci", scrivi ? "readwrite" : "readonly"), voci = t.objectStore("voci");
      const r = scrivi ? (valore ? voci.put(valore, "conf") : voci.delete("conf")) : voci.get("conf");
      t.oncomplete = () => { apri.result.close(); ok(r.result); };
      t.onerror = () => no(t.error);
    };
  });
}
export const leggi = () => deposito(false);
export const dimentica = () => deposito(true, null);

export class Guasto extends Error { constructor(motivo) { super(motivo); this.motivo = motivo; } }

async function github(gettone, percorso, opzioni = {}) {
  let r;
  try {
    r = await fetch(API + percorso, { cache: "no-store", ...opzioni, headers: { Accept: "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", Authorization: `Bearer ${gettone}`, ...opzioni.headers } });
  } catch { throw new Guasto("rete"); }
  if (r.status === 401) throw new Guasto("scaduto");
  if (r.status === 404) return null;
  if (!r.ok) throw new Guasto(r.status === 403 ? "permesso" : "github");
  return r;
}
const file = (c, nome) => github(c.gettone, `/repos/${c.utente}/${SPAZIO}/contents/${nome}`, { headers: { Accept: "application/vnd.github.raw+json" } });

export async function collega(gettone) {
  gettone = gettone.trim();
  if (!/^[\x21-\x7e]+$/.test(gettone)) throw new Guasto("scaduto");
  const utente = (await (await github(gettone, "/user"))?.json())?.login;
  if (!utente || !(await github(gettone, `/repos/${utente}/${SPAZIO}/contents/`))) throw new Guasto("spazio");
  const chiavi = await crypto.subtle.generateKey({ name: "ECDH", namedCurve: "P-256" }, false, ["deriveBits"]);
  await deposito(true, { gettone, utente, segreta: chiavi.privateKey, pubblica: base64(await crypto.subtle.exportKey("raw", chiavi.publicKey)) });
}

export async function apri(conf, nome, byte) {
  const punto = await crypto.subtle.importKey("raw", byte.slice(4, 69), { name: "ECDH", namedCurve: "P-256" }, false, []);
  const comune = await crypto.subtle.importKey("raw", await crypto.subtle.deriveBits({ name: "ECDH", public: punto }, conf.segreta, 256), "HKDF", false, ["deriveKey"]);
  const chiave = await crypto.subtle.deriveKey({ name: "HKDF", hash: "SHA-256", salt: new Uint8Array(0), info: new TextEncoder().encode("oltrepasso") }, comune, { name: "AES-GCM", length: 256 }, false, ["decrypt"]);
  return new Uint8Array(await crypto.subtle.decrypt({ name: "AES-GCM", iv: byte.slice(69, 81), additionalData: new TextEncoder().encode(nome) }, chiave, byte.slice(81)));
}

const aspetta = (ms) => new Promise((ok) => setTimeout(ok, ms));
const GIORNO = 864e5;
const quando = (nome) => Date.parse(nome.replace(/^(\d{4})(\d\d)(\d\d)T(\d\d)(\d\d)(\d\d)Z.*/, "$1-$2-$3T$4:$5:$6Z"));

/** visto() → nome dell'ultimo pacco letto; importa(nome, byte) lo salva; fase(testo, fatto, totale) lo racconta. */
export async function aggiorna({ visto, importa, fase, pausa = 5000 }) {
  const conf = await leggi();
  if (!conf) throw new Guasto("scaduto");
  const elenco = async () => ((await (await github(conf.gettone, `/repos/${conf.utente}/${SPAZIO}/contents/pacchi`))?.json()) ?? []).map((x) => x.name).filter((n) => n.endsWith(".bin")).sort();
  const stato = async () => (await (await file(conf, "stato.json"))?.json()) ?? {};
  const prendi = async (nomi) => {
    const ultimo = await visto();
    // Un pacco completo contiene già tutti quelli di prima.
    const nuovi = nomi.filter((n) => !ultimo || n > ultimo), da = Math.max(0, nuovi.findLastIndex((n) => n.includes("-tutto")));
    for (const [i, nome] of nuovi.slice(da).entries()) {
      await fase("scarico", i, nuovi.length - da);
      const r = await file(conf, `pacchi/${nome}`);
      if (!r) continue;
      let dati;
      try { dati = await apri(conf, nome, new Uint8Array(await r.arrayBuffer())); } catch { throw new Guasto("pacco"); }
      await importa(nome, dati);
    }
  };
  await fase("collego", 0, 0);
  let [nomi, prima] = await Promise.all([elenco(), stato()]);
  const mio = prima.telefono === conf.pubblica, ultimo = await visto();
  if (mio) await prendi(nomi);
  const fresco = mio && !prima.errore && Date.now() - Date.parse(prima.riuscito ?? 0) < 10 * 60e3;
  const tutto = !mio || (ultimo ? Date.now() - quando(ultimo) > 80 * GIORNO : !nomi.some((n) => n.includes("-tutto")));
  if (fresco && !tutto) return;
  // Se l'app si era chiusa mentre aspettava, si riprende la stessa richiesta.
  if (!conf.richiesta || conf.richiesta === prima.richiesta || Date.now() - conf.chiesta > 45 * 60e3) {
    conf.richiesta = crypto.randomUUID(); conf.chiesta = Date.now();
    const r = await github(conf.gettone, `/repos/${conf.utente}/${SPAZIO}/actions/workflows/postino.yml/dispatches`, { method: "POST", body: JSON.stringify({ ref: "main", inputs: { telefono: conf.pubblica, tutto: String(tutto), richiesta: conf.richiesta } }) });
    if (!r) throw new Guasto("spazio");
    await deposito(true, conf);
  }
  await fase("aspetto", 0, 0);
  for (;;) {
    if (Date.now() - conf.chiesta > 45 * 60e3) throw new Guasto("lento");
    await aspetta(pausa);
    const s = await stato();
    if (s.richiesta !== conf.richiesta) continue;
    if (s.errore) throw new Guasto(s.errore);
    return prendi(await elenco());
  }
}
