// La copia di sicurezza, aperta dal fondo di ogni pagina.
import { api, avviso, comeData, data, h, numero, riempi } from "./comune.js";
import { tr } from "./lingua.js";

const LUOGHI = { app: tr("Nella cartella dell'app"), documenti: tr("In Documenti"), icloud: tr("In iCloud Drive") };

export async function apriCopie() {
  let r;
  try { r = await api("copie"); } catch (errore) { return avviso(errore.message); }
  const corpo = h("div.copie"), finestra = h("dialog", { "aria-label": tr("Copia di sicurezza"), onclose: () => finestra.remove(), onmousedown: (e) => e.target === finestra && finestra.close() },
    h("h2", tr("Copia di sicurezza")), corpo, h("div.azioni", h("button.bottone", { type: "button", onclick: () => finestra.close() }, tr("Chiudi"))));
  const prova = (f) => async (e) => {
    const b = e.currentTarget;
    b.disabled = true;
    try { await f(e); } catch (errore) { avviso(errore.message); disegna(); } finally { b.disabled = false; }
  };
  const nomeCopia = (x) => `${data(x.data)}${x.prima ? tr(", prima di un ripristino") : ""}`;
  function conferma(x) {
    riempi(corpo, 
      h("p", tr`Vuoi tornare ai dati del ${nomeCopia(x)}?`),
      h("p.tenue", tr("Diario, piano, calendario e preferenze tornano com'erano quel giorno. Le attività di Garmin più recenti si riscaricano con «Aggiorna». Prima di cambiare, l'app salva una copia di adesso.")),
      h("div.azioni", h("button.bottone", { type: "button", onclick: disegna }, tr("Annulla")),
        h("button.bottone.primario", { type: "button", onclick: prova(async () => { await api("copie/ripristina", { metodo: "POST", dati: { nome: x.nome } }); location.reload(); }) }, tr("Torna a questa copia"))));
  }
  function disegna() {
    const ultima = r.copie.find((x) => !x.prima), vecchia = ultima && (Date.now() - comeData(ultima.data)) / 864e5 > 3;
    riempi(corpo, 
      h("p", ultima ? tr`L'ultima è del ${data(ultima.data)}.` : tr("Non c'è ancora nessuna copia."), " ", tr("L'app ne fa una al giorno da sola e tiene le ultime sette, più una al mese per un anno.")),
      (r.errore || vecchia) && h("p.errore", { role: "alert" }, tr("Le copie non stanno riuscendo: scegli un'altra cartella o premi «Fai una copia adesso».")),
      h("label.voce-campo", h("span", tr("Dove salvarle")), h("select.campo", { onchange: async (e) => {
        try { r = await api("copie/luogo", { metodo: "PUT", dati: { luogo: e.target.value } }); avviso(tr("Fatto: da ora le copie vanno lì.")); } catch (errore) { avviso(errore.message); }
        disegna();
      } }, r.luoghi.map((k) => h("option", { value: k, selected: k === r.luogo }, LUOGHI[k])))),
      h("p.tenue.piccolo", r.luogo === "icloud" ? tr("In iCloud le copie si salvano anche se il computer si rompe. Contengono i tuoi dati di salute, che così passano da Apple.")
        : r.luoghi.includes("icloud") ? tr("Se il computer si rompe si perdono anche le copie: iCloud Drive evita il problema, ma i dati di salute passano da Apple.") : tr("Se il computer si rompe si perdono anche le copie: ogni tanto scaricane una su un disco esterno.")),
      h("div.azioni", h("button.bottone.primario", { type: "button", onclick: prova(async () => { r = await api("copie", { metodo: "POST", dati: {} }); avviso(tr("Copia fatta.")); disegna(); }) }, tr("Fai una copia adesso"))),
      r.copie.length > 0 && h("details", h("summary", tr`Copie salvate (${r.copie.length})`), h("ul.elenco-copie", r.copie.map((x) => h("li", h("span", nomeCopia(x), h("span.tenue", ` ${numero(x.byte / 1e6, 1)} MB`)),
        h("a", { href: `/api/copie/${x.nome}`, download: x.nome }, tr("Scarica")), h("button.testuale", { type: "button", onclick: () => conferma(x) }, tr("Torna a questa")))))),
      h("p.tenue.piccolo", tr("Le chiavi di Garmin e Intervals.icu non entrano mai nelle copie.")));
  }
  disegna();
  document.body.append(finestra);
  finestra.showModal();
}
