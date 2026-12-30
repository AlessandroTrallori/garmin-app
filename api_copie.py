"""API delle copie di sicurezza."""

from __future__ import annotations

from flask import Blueprint, jsonify, send_file

import copie
import sincronizza
from api_analisi import _corpo
from archivio import ErroreApp
from lingua import tr

api = Blueprint("copie", __name__)
SPIEGAZIONI: dict = {}


@api.get("/copie")
def leggi():
    return jsonify(copie.stato())


@api.post("/copie")
def crea():
    copie.crea()
    return jsonify(copie.stato())


@api.put("/copie/luogo")
def scegli():
    copie.scegli(str(_corpo().get("luogo")))
    return jsonify(copie.stato())


@api.get("/copie/<nome>")
def scarica(nome: str):
    return send_file(copie.percorso(nome).resolve(), as_attachment=True, download_name=nome)


@api.post("/copie/ripristina")
def ripristina():
    if sincronizza.stato()["attiva"]:
        raise ErroreApp(tr("Aspetta la fine dell'aggiornamento da Garmin, poi riprova."))
    copie.ripristina(str(_corpo().get("nome")))
    return jsonify(ok=True)
