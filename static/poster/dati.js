// Dati del poster: periodo, somme e forme dei percorsi. Nessuna dipendenza dal browser, così si può provare con node.
import { tr } from "../lingua.js";

const giorno = (a) => a.inizio.slice(0, 10);
const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
export const comeData = (g) => { const [a, m, d] = g.split("-").map(Number); return new Date(a, m - 1, d); };
export const spostaGiorni = (g, n) => { const d = comeData(g); d.setDate(d.getDate() + n); return iso(d); };
/** Giorni interi tra due date, senza inciampare nell'ora legale. */
export const distanzaGiorni = (da, a) => Math.round((Date.UTC(...ymd(a)) - Date.UTC(...ymd(da))) / 864e5);
const ymd = (g) => { const [a, m, d] = g.split("-").map(Number); return [a, m - 1, d]; };

/** Le attività con una data, fino a oggi, dalla più vecchia: le stesse che contano nei riepiloghi. */
export const valide = (attivita, oggi) =>
  attivita.filter((a) => a.inizio && giorno(a) <= oggi).sort((a, b) => (a.inizio < b.inizio ? -1 : a.inizio > b.inizio ? 1 : a.id - b.id));

/** I periodi che contengono almeno un'attività: anni dal più recente, «12mesi», «tutto». */
export function periodi(attivita, oggi) {
  if (!attivita.length) return [];
  const anni = [...new Set(attivita.map((a) => a.inizio.slice(0, 4)))].sort().reverse();
  const elenco = anni.map((anno) => {
    const a = anno === oggi.slice(0, 4) ? oggi : `${anno}-12-31`;
    return { chiave: anno, nome: anno, titolo: anno, da: `${anno}-01-01`, a, fine: `${anno}-12-31`, inCorso: a !== `${anno}-12-31` };
  });
  const da12 = comeData(oggi);
  da12.setDate(da12.getDate() + 1);
  da12.setFullYear(da12.getFullYear() - 1);
  const inizio12 = iso(da12), prima = giorno(attivita[0]);
  if (giorno(attivita.at(-1)) >= inizio12) elenco.push({ chiave: "12mesi", nome: tr("Ultimi 12 mesi"), titolo: tr("Ultimi 12 mesi"), da: inizio12, a: oggi, fine: oggi });
  const [primo, ultimo] = [anni.at(-1), anni[0]];
  elenco.push({ chiave: "tutto", nome: tr("Tutto"), titolo: primo === ultimo ? primo : `${primo}–${ultimo}`, da: prima, a: oggi, fine: oggi });
  return elenco;
}

export const nelPeriodo = (attivita, p, sport) => attivita.filter((a) => giorno(a) >= p.da && giorno(a) <= p.a && (!sport || a.sport === sport));

/** Somma i valori presenti; `null` se nessuna attività ha quel dato. */
function somma(righe, campo) {
  const valori = righe.map((r) => r[campo]).filter((v) => v != null);
  return valori.length ? Math.round(valori.reduce((t, v) => t + v, 0) * 10) / 10 : null;
}

export function riassumi(righe) {
  const totale = (r) => ({ n: r.length, durata_s: somma(r, "durata_s"), distanza_m: somma(r, "distanza_m"), dislivello_m: somma(r, "dislivello_m") });
  const gruppi = Map.groupBy ? Map.groupBy(righe, (r) => r.sport) : righe.reduce((m, r) => m.set(r.sport, [...(m.get(r.sport) ?? []), r]), new Map());
  const sport = [...gruppi].map(([nome, r]) => {
    // Dove c'è una distanza la più lunga è in chilometri, altrimenti in durata.
    const campo = r.some((x) => x.distanza_m) ? "distanza_m" : "durata_s";
    const lunga = r.reduce((m, x) => ((x[campo] ?? 0) > (m?.[campo] ?? 0) ? x : m), null);
    return { sport: nome, ...totale(r), lunga: lunga && { campo, valore: lunga[campo], giorno: giorno(lunga) } };
  }).sort((a, b) => (b.durata_s ?? 0) - (a.durata_s ?? 0));
  return { ...totale(righe), giorni: new Set(righe.map(giorno)).size, sport };
}

// --- Forme ------------------------------------------------------------------

export const TAGLIO = 300; // metri nascosti all'inizio e alla fine

/** Da [lng, lat] a metri rispetto al primo punto, nord in alto (y verso il basso). */
function inMetri(punti) {
  const [lng0, lat0] = punti[0], kx = 111_195 * Math.cos((lat0 * Math.PI) / 180);
  return punti.map(([lng, lat]) => [(lng - lng0) * kx, (lat0 - lat) * 111_195]);
}

/** Toglie `metri` di strada da entrambi i capi; `null` se non resta un percorso da disegnare. */
export function accorcia(xy, metri) {
  const lunghi = [0];
  for (let i = 1; i < xy.length; i++) lunghi.push(lunghi[i - 1] + Math.hypot(xy[i][0] - xy[i - 1][0], xy[i][1] - xy[i - 1][1]));
  const da = metri, a = lunghi.at(-1) - metri;
  if (a - da < 200) return null;
  const punto = (m) => {
    let i = 1;
    while (lunghi[i] < m) i++;
    const q = (m - lunghi[i - 1]) / (lunghi[i] - lunghi[i - 1] || 1);
    return [0, 1].map((k) => xy[i - 1][k] + (xy[i][k] - xy[i - 1][k]) * q);
  };
  return [punto(da), ...xy.filter((_, i) => lunghi[i] > da && lunghi[i] < a), punto(a)];
}

/**
 * Una voce per attività. `xy` parte dal primo punto DISEGNATO: se inizio e fine sono nascosti,
 * nemmeno il centro della costellazione dice dov'è la partenza vera.
 */
export function forme(righe, tracce, nascondi) {
  const perId = new Map(tracce.map((t) => [t.id, t.punti]));
  return righe.map((a) => {
    const punti = perId.get(a.id);
    let xy = punti?.length > 1 ? inMetri(punti) : null;
    if (xy && nascondi) xy = accorcia(xy, TAGLIO);
    if (xy) {
      const [x0, y0] = xy[0];
      xy = xy.map(([x, y]) => [x - x0, y - y0]);
    }
    return { id: a.id, sport: a.sport, giorno: giorno(a), durata_s: a.durata_s, distanza_m: a.distanza_m, xy };
  });
}
