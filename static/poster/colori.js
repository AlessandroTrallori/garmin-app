// Due carte. I colori degli sport sono scelti per ciascun fondo e controllati a coppie
// (contrasto ≥ 3:1 e distinguibili anche con daltonismo protan e deutan).
export const CARTE = {
  scura: {
    fondo: "#0b0e12", testo: "#eef1f4", tenue: "#a3adb8", linea: "#2b333d",
    corsa: "#ff6630", bici: "#2a78d6", forza: "#9c6600", cammino: "#a884f6", nuoto: "#00ad8c", altro: "#7d8894",
  },
  chiara: {
    fondo: "#ffffff", testo: "#12161b", tenue: "#56606b", linea: "#d3d9df",
    corsa: "#f0561c", bici: "#1f5bc4", forza: "#855200", cammino: "#a274f2", nuoto: "#079a86", altro: "#68727d",
  },
};
/** Il tratteggio dà al cammino un secondo segno oltre al colore. */
export const TRATTEGGIO = { cammino: [0.2, 2.3] };
