"""API della sfida: due uscite sulla stessa strada, una contro l'altra."""

from __future__ import annotations

import logging

from flask import Blueprint, abort, jsonify, request

import analisi
import archivio
import sfida
from api_analisi import Storico, _pubblica, elenco_percorsi, storico
from archivio import ErroreApp
from lingua import tr

api = Blueprint("sfida", __name__)

CANDIDATI = 40  # uscite confrontate davvero per trovare gli avversari
UGUALE = 0.85  # da qui in su è lo stesso percorso

SPIEGAZIONI: dict = {
    "sfida": analisi._s(
        "Sfida tra due uscite",
        "Due uscite sulla stessa strada partono insieme e corrono a parità di tempo trascorso.",
        "Si cerca il tratto di strada comune e si allineano le due tracce metro per metro, sempre in avanti. "
        "Distacco in un punto = tempo impiegato dalla seconda uscita per arrivarci − tempo impiegato dalla prima.",
        "Posizione GPS, tempo e distanza delle due tracce. Il cronometro parte quando si lascia l'inizio del tratto comune e si ferma durante le soste di almeno 15 secondi; con «Con le soste» corre sempre.",
        "Il GPS sbaglia di qualche metro: un distacco di 1 o 2 secondi equivale alla parità. Dove il GPS manca o le strade si dividono per un breve "
        "tratto, il distacco è interpolato. Se i percorsi si separano del tutto vale solo il pezzo comune più lungo.",
    ),
}


def _flussi(codice: int) -> dict:
    with archivio.database() as db:
        riga = db.execute("SELECT dati FROM tracce WHERE id = ? AND stato = 'ok'", (codice,)).fetchone()
    try:
        return archivio.spacchetta(riga["dati"]).get("flussi") or {} if riga and riga["dati"] else {}
    except Exception:
        logging.exception("Traccia illeggibile")
        return {}


@api.get("/sfida/<int:a>/<int:b>")
def confronto(a: int, b: int):
    s = storico()
    ra, rb = s.per_id.get(a) or abort(404), s.per_id.get(b) or abort(404)
    if a == b:
        raise ErroreApp(tr("Per la sfida servono due uscite diverse."))

    conta = request.args.get("soste") == "si"

    def crea():
        try:
            return sfida.confronta(_flussi(a), _flussi(b), sfida.nomi_uscite(ra["inizio"], rb["inizio"]), conta)
        except ErroreApp as errore:
            return errore
    esito = s.memo(("sfida", a, b, conta), crea)
    if isinstance(esito, ErroreApp):
        raise ErroreApp(str(esito))
    return jsonify({"a": {**_pubblica(ra), "colore_ruolo": "sport"}, "b": {**_pubblica(rb), "colore_ruolo": "accento"}, **esito})


def _avversari(s: Storico, codice: int) -> list[dict]:
    r, c = s.per_id[codice], s.calcoli.get(codice)
    if not c or not c["celle"] or not c["linea"] or not r["distanza_m"]:
        return []
    gruppo = next((p for p in elenco_percorsi(s) if any(u["id"] == codice for u in p["uscite"])), None)
    stesse = {u["id"] for u in gruppo["uscite"]} if gruppo else set()
    prova = []
    for x in s.attivita:
        k = s.calcoli.get(x["id"])
        if x["id"] == codice or x["sport"] != r["sport"] or not x["_giorno"] or not k or not k["celle"] or not k["linea"]:
            continue
        quota = len(c["celle"] & k["celle"]) / max(len(c["celle"]), len(k["celle"]))
        if x["id"] in stesse or quota >= 0.3:
            prova.append((x["id"] in stesse, quota, x, k["linea"]))
    prova.sort(key=lambda p: (not p[0], -round(p[1], 1), -p[2]["_giorno"].toordinal()))
    passo = max(15.0, min(60.0, r["distanza_m"] / 400))
    mia = sfida.pista_da_linea(c["linea"], passo)
    trovati = []
    for _, _, x, linea in prova[:CANDIDATI]:
        # Le celle non dicono il verso: lo dice l'allineamento.
        altra = sfida.pista_da_linea(linea, passo)
        quota = sfida.quota_comune(mia, altra) if mia and altra else 0
        if quota >= sfida.QUOTA_MINIMA:
            trovati.append({"id": x["id"], "nome": x["nome"], "data": x["inizio"], "tempo_s": x["durata_s"], "velocita_ms": x["velocita_ms"],
                            "distanza_m": x["distanza_m"], "etichetta": "", "quota_comune": round(quota, 2)})
    trovati.sort(key=lambda x: x["data"], reverse=True)
    uguali = [x for x in trovati if x["quota_comune"] >= UGUALE and x["tempo_s"]]
    scelti = []

    def segna(x: dict | None, etichetta: str) -> None:
        if x and not x["etichetta"]:
            x["etichetta"] = etichetta
            scelti.append(x)

    rapida = min(uguali, key=lambda x: x["tempo_s"], default=None)
    segna(rapida, "migliore" if rapida and r["durata_s"] and rapida["tempo_s"] < r["durata_s"] else tr("migliore tra le altre"))
    segna(next((x for x in uguali if x["data"] < r["inizio"]), None), "precedente")
    if r["durata_s"]:
        segna(min((x for x in uguali if not x["etichetta"]), key=lambda x: abs(x["tempo_s"] - r["durata_s"]), default=None), tr("tempo più vicino"))
    for x in trovati:
        segna(x, tr("stesso percorso") if x["quota_comune"] >= UGUALE else tr("tratto in comune"))
    return scelti


@api.get("/sfida/avversari/<int:codice>")
def avversari(codice: int):
    s = storico()
    if codice not in s.per_id:
        abort(404)
    return jsonify(avversari=s.memo(("avversari", codice), lambda: _avversari(s, codice)), in_calcolo=len(s.mancanti))
