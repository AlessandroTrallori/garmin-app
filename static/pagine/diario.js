// Come è andata: il modulo del diario, usato dal coach e dalla pagina dell'attività.
import { api, avviso, h } from "../comune.js";

export const SFORZO = ["", "Quasi niente", "Molto facile", "Facile", "Comodo", "Un po' impegnativo", "Impegnativo", "Duro", "Molto duro", "Durissimo", "Il massimo"];
const ENERGIA = [[1, "A pezzi"], [2, "Poche energie"], [3, "Così così"], [4, "Bene"], [5, "Alla grande"]];

/** Pulsanti a scelta singola, con un secondo tocco si toglie. */
export function scala(voci, valore, alCambio, etichetta, classe) {
  const el = h("div.scala", { role: "group", "aria-label": etichetta, class: classe });
  let attuale = valore;
  const segna = () => [...el.children].forEach((b, i) => b.setAttribute("aria-pressed", String(voci[i][0] === attuale)));
  el.append(...voci.map(([v, t, lungo]) => h("button", { type: "button", "aria-label": lungo, title: lungo, onclick: () => { attuale = attuale === v ? null : v; segna(); alCambio(attuale); } }, t)));
  segna();
  return el;
}

/** Dolore 0-10, zona e sintomi: le stesse domande dopo una seduta e per «oggi». */
export function campiDolore(x, fastidi) {
  const dove = h("label.dove", { hidden: !x.dolore }, "Dove?", h("select.campo", { onchange: (e) => { x.dove = e.target.value || null; } }, h("option", { value: "" }, "Scegli la zona"), fastidi.map(([v, t]) => h("option", { value: v, selected: v === x.dove }, t))));
  const consiglio = h("p.avviso-dolore", { hidden: true });
  const guarda = () => {
    dove.hidden = !x.dolore;
    consiglio.hidden = !(x.dolore >= 4 || x.sintomi);
    consiglio.textContent = x.sintomi ? "Fermati e senti un medico prima di riprendere. Se sta succedendo adesso, chiama il 112." : x.dolore >= 7 ? "Un dolore così non va allenato: fermati e fallo vedere." : "Da 4 in su metto in pausa gli sport che caricano quella zona. Se non scende in pochi giorni, fallo vedere.";
  };
  const el = [h("fieldset", h("legend", "Dolore o fastidio"), scala(Array.from({ length: 11 }, (_, i) => [i, String(i), i === 0 ? "nessun dolore" : i === 10 ? "il peggiore immaginabile" : `${i} su 10`]), x.dolore ?? null, (v) => { x.dolore = v; guarda(); }, "Dolore da 0 a 10", "dieci"), dove),
    h("label.spunta", h("input", { type: "checkbox", checked: x.sintomi, onchange: (e) => { x.sintomi = e.target.checked; guarda(); } }), h("span", "Ho avuto dolore al petto, svenimento, palpitazioni insolite o fiato molto corto")), consiglio];
  guarda();
  return el;
}

/** Finestra con un modulo. `invia` riceve la chiusura e lancia un errore se qualcosa non va. */
export function finestra(titolo, contenuto, testoInvio, invia, extra) {
  const torna = document.activeElement, errore = h("p.errore", { role: "alert", hidden: true }), invio = h("button.bottone.primario", { type: "submit" }, testoInvio);
  const f = h("dialog.finestra-coach", { "aria-label": titolo, onclose: () => { f.remove(); if (torna?.isConnected) torna.focus(); }, onmousedown: (e) => e.target === f && f.close() }, h("h2", titolo),
    h("form", { novalidate: true, onsubmit: async (e) => { e.preventDefault(); errore.hidden = true; invio.disabled = true; try { await invia(); f.close(); } catch (x) { errore.textContent = x.message; errore.hidden = false; } finally { invio.disabled = false; } } },
      contenuto, errore, h("div.azioni", extra?.(() => f.close()), h("button.bottone", { type: "button", onclick: () => f.close() }, "Chiudi"), invio)));
  document.body.append(f);
  f.showModal();
  return f;
}

/** Racconta una seduta. `r` = attività ({id, nome}); `dopo(risposta)` quando è salvata, `dopo(null)` se è stata cancellata. */
export async function racconta(r, dopo) {
  let dati;
  try { dati = await api(`diario/${r.id}`); } catch (errore) { return avviso(errore.message); }
  const x = { rpe: null, energia: null, dolore: null, dove: null, sintomi: false, note: "", ...(dati.voce ?? {}) }, nome = h("p.nome-sforzo", x.rpe ? `${x.rpe}: ${SFORZO[x.rpe]}` : "Da 1 a 10, tutta la seduta nel suo insieme");
  finestra("Com'è andata?", [h("p.tenue", r.nome),
    h("fieldset", h("legend", "Quanto è stata dura?"), scala(Array.from({ length: 10 }, (_, i) => [i + 1, String(i + 1), SFORZO[i + 1]]), x.rpe, (v) => { x.rpe = v; nome.textContent = v ? `${v}: ${SFORZO[v]}` : "Da 1 a 10, tutta la seduta nel suo insieme"; }, "Sforzo da 1 a 10", "dieci sforzo"), nome),
    h("fieldset", h("legend", "Come stavi dopo?"), scala(ENERGIA, x.energia, (v) => { x.energia = v; }, "Energie dopo la seduta")),
    ...campiDolore(x, dati.fastidi),
    h("label.dove", "Note, se vuoi", h("textarea.campo", { rows: 2, maxlength: "500", oninput: (e) => { x.note = e.target.value; } }, x.note ?? ""))],
  "Salva", async () => {
    if (!x.rpe) throw new Error("Scegli quanto è stata dura, da 1 a 10. Il resto è facoltativo.");
    dopo(await api(`diario/${r.id}`, { metodo: "POST", dati: { rpe: x.rpe, energia: x.energia, dolore: x.dolore, dove: x.dove, sintomi: x.sintomi, note: x.note } }));
  }, (chiudi) => dati.voce && h("button.bottone", { type: "button", onclick: async () => { try { await api(`diario/${r.id}`, { metodo: "DELETE" }); chiudi(); dopo(null); } catch (errore) { avviso(errore.message); } } }, "Cancella"));
}
