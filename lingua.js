// Lingua dell'app. I testi nel codice sono in italiano e fanno da chiave: lingue/<lingua>.js contiene le traduzioni.
export const LINGUA = document.documentElement.lang === "en" ? "en" : "it";
export const inglese = LINGUA === "en";
/** Per date e numeri. L'inglese è quello britannico: giorno prima del mese e orologio di 24 ore. */
export const LOCALE = inglese ? "en-GB" : "it-IT";
const TESTI = inglese ? (await import("./lingue/en.js")).default : null;

/** tr("testo") oppure tr`testo con ${valori}`. Nella chiave ogni valore è «{}»; nella traduzione {0}, {1}… li rimettono in ordine. */
export function tr(testo, ...valori) {
  if (typeof testo === "string") return TESTI?.[testo] ?? testo;
  const tradotto = TESTI?.[testo.join("{}")];
  if (tradotto == null) return testo.reduce((tutto, pezzo, i) => tutto + valori[i - 1] + pezzo);
  return tradotto.replace(/\{(\d)\}/g, (_, i) => valori[i]);
}

/** L'iniziale minuscola, per mettere un titolo dentro una frase. In inglese «I» e «Achilles» restano maiuscoli. */
export const minuscola = (testo) => (inglese && /^(I\b(?!-)|Achilles)/.test(testo) ? testo : testo.slice(0, 1).toLowerCase() + testo.slice(1));

/** «Annulla» che disfa una cosa già fatta; quello che chiude una finestra senza salvare è tr("Annulla"). */
export const DISFA = inglese ? "Undo" : "Annulla";
