"""Muscoli più usati: proporzioni, esercizi di forza, periodi vuoti, e il modello 3D che deve combaciare con l'elenco."""

import json
import struct
from datetime import date, timedelta
from pathlib import Path

import pytest
from flask import Flask, jsonify
from test_coach import LUN, chiedi

import api_analisi
import api_muscoli
import archivio
import muscoli

OGGI = date(2026, 3, 2)


def una(sport="corsa", minuti=60, carico=45.0, giorno=OGGI, esercizi=(), codice=1):
    return {"id": codice, "giorno": giorno, "nome": sport, "sport": sport, "durata_s": minuti * 60, "carico": carico, "esercizi": list(esercizi)}


def serie(categoria, n=3):
    return muscoli.esercizi({"summarizedExerciseSets": [{"category": categoria, "sets": n, "reps": 30, "maxWeight": 20000}]})


def test_tabelle_coerenti():
    for quote in muscoli.SPORT.values():
        assert set(quote) <= set(muscoli.MUSCOLI) and all(0 < q <= 1 for q in quote.values())
    for _, principali, aiuti in muscoli.ESERCIZI.values():
        assert principali and set(principali + aiuti) <= set(muscoli.MUSCOLI) and not set(principali) & set(aiuti)


def test_corsa_e_bici():
    assert muscoli.riassunto([una()], [], OGGI)["ordine"][0] == "polpacci"
    r = muscoli.riassunto([una("bici")], [], OGGI)
    assert r["ordine"][0] == "quadricipiti" and next(m for m in r["muscoli"] if m["chiave"] == "quadricipiti")["uso"] == 1
    assert sum(x["quota"] for x in r["gruppi"]) == pytest.approx(1, abs=0.01)


def test_intensita_ha_limiti():
    assert muscoli.intensita(None, 3600) == muscoli.intensita(45, 3600) == 1
    assert muscoli.intensita(9999, 3600) == 1.8 and muscoli.intensita(0.1, 3600) == 0.7


def test_forza_conta_solo_gli_esercizi_conosciuti():
    p = muscoli.lavoro(una("forza", esercizi=serie("BENCH_PRESS", 4)))
    assert p == {"pettorali": 12.0, "tricipiti": 12.0, "deltoidi": 6.0}
    assert muscoli.lavoro(una("forza", esercizi=serie("UNKNOWN"))) is None
    r = muscoli.riassunto([una("forza", esercizi=serie("UNKNOWN", 5)), una("forza", codice=2)], [], OGGI)
    assert r["ordine"] == [] and r["copertura"]["senza_esercizi"] == 2 and r["copertura"]["serie_ignote"] == 5
    assert all(m["uso"] == 0 and m["ultima"] is None for m in r["muscoli"])


def test_dati_strani_non_rompono():
    assert muscoli.esercizi({}) == muscoli.esercizi({"summarizedExerciseSets": None}) == muscoli.esercizi({"summarizedExerciseSets": ["x"]}) == []
    e = muscoli.esercizi({"summarizedExerciseSets": [{"category": None, "sets": -1, "reps": "x", "maxWeight": 0}]})[0]
    assert (e["nome"], e["serie"], e["ripetizioni"], e["peso_max_kg"]) == (None, 1, None, None)
    r = muscoli.riassunto([una("altro"), una(minuti=0, codice=2)], [], OGGI)
    assert r["copertura"]["usate"] == 0 and r["copertura"]["sport_non_previsto"] == 1 and r["copertura"]["senza_durata"] == 1


def test_confronto_con_prima():
    m = {x["chiave"]: x for x in muscoli.riassunto([una(minuti=120)], [una(giorno=OGGI - timedelta(days=30))], OGGI)["muscoli"]}
    assert m["polpacci"]["variazione"] == pytest.approx(muscoli.intensita(45, 7200) * 2 - 1, abs=0.01) and m["pettorali"]["variazione"] is None
    assert m["polpacci"]["ultima"]["giorni_fa"] == 0


def test_modello_3d_ha_gli_stessi_muscoli():
    file = Path(muscoli.__file__).parent / "static" / "ologramma" / "corpo.bin"
    testo = (file.parent.parent / "ologramma.js").read_text()
    assert file.stat().st_size > 1_000_000 and struct.unpack_from("<I", file.read_bytes())[0]
    assert "corpo.bin" in testo


def test_api(tmp_path, monkeypatch):
    monkeypatch.setattr(archivio, "DATI", tmp_path)
    monkeypatch.setattr(archivio, "FILE_DB", tmp_path / "garmin.db")
    monkeypatch.setattr(api_analisi, "oggi", lambda: LUN)
    monkeypatch.setattr(api_analisi, "ATTESA_CALCOLI", 30)
    archivio.prepara()
    app = Flask(__name__)
    app.register_blueprint(api_muscoli.api, url_prefix="/api")
    app.register_error_handler(archivio.ErroreApp, lambda e: (jsonify(errore=str(e)), 400))
    c = app.test_client()
    assert chiedi(c, "get", "muscoli")["ordine"] == []
    with archivio.database() as db:
        for i, (tipo, extra) in enumerate([("running", {}), ("strength_training", {"summarizedExerciseSets": [{"category": "PULL_UP", "sets": 3, "reps": 20}]})]):
            x = {"activityId": i + 1, "activityName": "x", "activityType": {"typeKey": tipo}, "startTimeLocal": f"{LUN} 08:00:00", "duration": 3600, "distance": 9000, **extra}
            db.execute("INSERT INTO attivita VALUES (?,?,?,?)", (i + 1, x["startTimeLocal"], json.dumps(x), "x"))
    assert chiedi(c, "get", "muscoli?giorni=7")["ordine"][0] == "polpacci"
    assert chiedi(c, "get", "muscoli?giorni=tutto&sport=forza")["ordine"][0] in ("dorsali", "bicipiti")
    chiedi(c, "get", "muscoli?giorni=13", codice=400)
