// Confronta i numeri del poster con /riepiloghi e /attivita: node static/poster/prova_numeri.js http://127.0.0.1:8765
import assert from "node:assert/strict";
import { accorcia, forme, nelPeriodo, periodi, riassumi, TAGLIO, valide } from "./dati.js";

const base = process.argv[2] ?? "http://127.0.0.1:8765";
const api = async (p) => { const r = await fetch(`${base}/api/${p}`); assert.ok(r.ok, p); return r.json(); };
const d = new Date(), oggi = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const CAMPI = ["durata_s", "distanza_m", "dislivello_m"];

const [{ attivita }, { tracce }, { periodi: anni }, { periodi: giorniMese }] = await Promise.all([api("attivita"), api("mappa_calore"), api("riepiloghi?periodo=anno"), api("riepiloghi?periodo=mese")]);
const tutte = valide(attivita, oggi), elenco = periodi(tutte, oggi);
let confronti = 0;
const uguali = (mio, suo, dove) => {
  assert.equal(mio.n, suo.n, `${dove}: uscite`);
  for (const c of CAMPI) { assert.equal(mio[c], suo[c], `${dove}: ${c}`); confronti++; }
};

const conDati = anni.filter((a) => a.n);
assert.deepEqual(elenco.filter((p) => /^\d{4}$/.test(p.chiave)).map((p) => p.chiave), conDati.map((a) => a.etichetta).reverse(), "anni con dati");
for (const anno of conDati) {
  const p = elenco.find((x) => x.chiave === anno.etichetta), righe = nelPeriodo(tutte, p), mio = riassumi(righe);
  uguali(mio, anno, anno.etichetta);
  assert.equal(mio.sport.length, Object.keys(anno.per_sport).length);
  for (const s of mio.sport) {
    uguali(s, anno.per_sport[s.sport], `${anno.etichetta} ${s.sport}`);
    // Filtrare per sport deve dare gli stessi numeri della riga in tabella.
    uguali(riassumi(nelPeriodo(tutte, p, s.sport)), s, `${anno.etichetta} solo ${s.sport}`);
    // L'uscita più lunga esiste davvero in /attivita ed è la massima.
    const sue = attivita.filter((a) => a.sport === s.sport && a.inizio?.startsWith(anno.etichetta) && a.inizio.slice(0, 10) <= oggi);
    assert.equal(s.lunga.valore, Math.max(...sue.map((a) => a[s.lunga.campo] ?? 0)));
  }
  assert.equal(mio.giorni, new Set(attivita.filter((a) => a.inizio?.startsWith(anno.etichetta) && a.inizio.slice(0, 10) <= oggi).map((a) => a.inizio.slice(0, 10))).size, "giorni attivi");
  assert.equal(anno.n, giorniMese.filter((m) => m.inizio.startsWith(anno.etichetta)).reduce((t, m) => t + m.n, 0), "mesi e anno");
}
if (tutte.length) {
  const tutto = riassumi(nelPeriodo(tutte, elenco.at(-1)));
  assert.equal(tutto.n, conDati.reduce((t, a) => t + a.n, 0));
  for (const c of CAMPI) assert.ok(Math.abs((tutto[c] ?? 0) - conDati.reduce((t, a) => t + (a[c] ?? 0), 0)) < 0.051 * conDati.length, `tutto: ${c}`);
}

// Riservatezza: nessuna coordinata nelle forme, e il primo punto disegnato non è la partenza.
const visibili = forme(tutte, tracce, true), intere = forme(tutte, tracce, false);
assert.equal(visibili.length, tutte.length);
for (const v of visibili) if (v.xy) assert.deepEqual(v.xy[0], [0, 0]);
assert.ok(!("nome" in (visibili[0] ?? {})), "i nomi delle attività possono contenere luoghi");
const lunghezza = (xy) => xy.slice(1).reduce((t, p, i) => t + Math.hypot(p[0] - xy[i][0], p[1] - xy[i][1]), 0);
intere.forEach((v, i) => { if (v.xy && visibili[i].xy) assert.ok(Math.abs(lunghezza(v.xy) - lunghezza(visibili[i].xy) - 2 * TAGLIO) < 0.01); });
assert.deepEqual(accorcia([[0, 0], [1000, 0], [2000, 0]], 300), [[300, 0], [1000, 0], [1700, 0]]);
assert.equal(accorcia([[0, 0], [700, 0]], 300), null);
// 29 febbraio e anni bisestili.
const bisestile = periodi([{ id: 1, inizio: "2024-02-29T08:00:00" }], "2024-02-29");
assert.equal(bisestile.find((p) => p.chiave === "12mesi").da, "2023-03-01");

console.log(`Tutto coincide: ${conDati.length} anni, ${tutte.length} attività, ${confronti} somme confrontate.`);
