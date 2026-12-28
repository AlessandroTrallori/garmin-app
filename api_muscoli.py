"""API dell'ologramma: quali muscoli lavorano di più."""

from __future__ import annotations

from datetime import timedelta

from flask import Blueprint, jsonify, request

import api_analisi
import archivio
import muscoli
from api_analisi import storico
from archivio import ErroreApp
from lingua import tr
from muscoli import SPIEGAZIONI  # noqa: F401  (la legge server.py)

api = Blueprint("muscoli", __name__)

PERIODI = {"7": 7, "28": 28, "90": 90, "tutto": None}


def _esercizi() -> dict[int, list[dict]]:
    with archivio.database() as db:
        righe = db.execute("SELECT id, dati_garmin FROM attivita WHERE json_type(dati_garmin, '$.summarizedExerciseSets') = 'array'").fetchall()
    return {r["id"]: muscoli.leggi_esercizi(r["dati_garmin"]) for r in righe}


@api.get("/muscoli")
def leggi():
    periodo, sport = request.args.get("giorni", "28"), request.args.get("sport") or None
    if periodo not in PERIODI:
        raise ErroreApp(tr("Periodo non valido."))
    s, oggi = storico(), api_analisi.oggi()
    esercizi = s.memo("muscoli_esercizi", _esercizi)
    tutte = [{"id": r["id"], "giorno": r["_giorno"], "nome": r["nome"], "sport": r["sport"], "durata_s": r["durata_s"], "carico": r["carico"],
              "esercizi": esercizi.get(r["id"], []) if r["sport"] == "forza" else []}
             for r in s.attivita if r["_giorno"] and r["_giorno"] <= oggi]
    giorni = PERIODI[periodo]
    if giorni:
        inizio = oggi - timedelta(days=giorni - 1)
        dentro = [a for a in tutte if a["giorno"] >= inizio]
        prima = [a for a in tutte if inizio - timedelta(days=giorni) <= a["giorno"] < inizio]
    else:
        inizio, dentro, prima = min((a["giorno"] for a in tutte), default=oggi), tutte, []
    presenti = [x for x in (*muscoli.SPORT, "forza") if any(a["sport"] == x for a in dentro)]
    if sport:
        dentro, prima = [a for a in dentro if a["sport"] == sport], [a for a in prima if a["sport"] == sport]
    return jsonify(
        **muscoli.riassunto(dentro, prima, oggi), sport_presenti=presenti, inizio=inizio.isoformat(), fine=oggi.isoformat(), totale_attivita=len(tutte),
        # Quando nel periodo manca la forza ma altrove c'è, la pagina propone di allargare lo sguardo.
        ultima_forza=max((a["giorno"].isoformat() for a in tutte if any(e["nome"] for e in a["esercizi"])), default=None), in_calcolo=len(s.mancanti),
    )
