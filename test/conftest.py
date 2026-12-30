"""Il server di prova del coach: archivio vuoto in una cartella temporanea, oggi è un lunedì fisso."""

import sys
from pathlib import Path

import pytest
from flask import Flask, jsonify

sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent)]
import api_analisi
import api_coach
import api_previsioni
import api_verdetto
import archivio


@pytest.fixture
def cliente(tmp_path, monkeypatch):
    from test_coach import LUN, ZONE
    monkeypatch.setattr(archivio, "DATI", tmp_path)
    monkeypatch.setattr(archivio, "FILE_DB", tmp_path / "garmin.db")
    monkeypatch.setattr(archivio, "FILE_ENV", tmp_path / ".env")
    monkeypatch.setattr(api_analisi, "oggi", lambda: LUN)
    monkeypatch.setattr(api_previsioni, "oggi", lambda: LUN)
    monkeypatch.setattr(api_analisi, "ATTESA_CALCOLI", 30)
    archivio.prepara()
    archivio.salva_profilo("zone_fc", ZONE)
    app = Flask(__name__)
    for m in (api_analisi, api_coach, api_previsioni, api_verdetto):
        app.register_blueprint(m.api, url_prefix="/api")
    app.register_error_handler(archivio.ErroreApp, lambda e: (jsonify(errore=str(e)), 400))
    return app.test_client()
