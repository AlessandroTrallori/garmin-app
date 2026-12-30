"""Avvia l'app sul computer: http://127.0.0.1:8765"""

from __future__ import annotations

import logging
import os
import sys
import threading
import urllib.request
import webbrowser

from flask import Flask, Response, jsonify, request, send_from_directory
from flask.json.provider import DefaultJSONProvider
from waitress import serve
from werkzeug.exceptions import HTTPException

import api_coach
import api_copie
import api_efficienza
import api_esplora
import api_muscoli
import api_previsioni
import api_salute
import api_segmenti
import api_sfida
import api_verdetto
import archivio
import copie
import lingua
import sincronizza
from analisi import SPIEGAZIONI
from api_analisi import api as api_analisi
from lingua import tr

PORTA = int(os.environ.get("PORTA", "8765"))
INDIRIZZO = f"http://127.0.0.1:{PORTA}"
HOST_AMMESSI = {f"127.0.0.1:{PORTA}", f"localhost:{PORTA}"}

app = Flask(__name__, static_folder=None)


class Risposte(DefaultJSONProvider):
    """In inglese traduce anche i testi fissi delle tabelle, che nel codice restano in italiano."""

    def dumps(self, obj, **opzioni):
        return super().dumps(lingua.traduci(obj) if lingua.attuale() != "it" else obj, **opzioni)


app.json = Risposte(app)
app.json.ensure_ascii = False
app.json.sort_keys = False
app.register_blueprint(api_analisi, url_prefix="/api")
for modulo in (api_coach, api_copie, api_efficienza, api_esplora, api_muscoli, api_previsioni, api_salute, api_segmenti, api_sfida, api_verdetto):
    app.register_blueprint(modulo.api, url_prefix="/api")
    SPIEGAZIONI.update(modulo.SPIEGAZIONI)


TESTI_PAGINA = ("Vai al contenuto", "Oggi", "Pagine", "Aggiorna", "Pagine della sezione", "Copia di sicurezza")


@app.before_request
def proteggi():
    # Un sito aperto nel browser non deve poter leggere o modificare questi dati.
    if request.host not in HOST_AMMESSI:
        return jsonify(errore=tr("Indirizzo non ammesso.")), 403
    if request.method not in ("GET", "HEAD") and request.headers.get("X-App") != "garmin":
        return jsonify(errore=tr("Richiesta non ammessa.")), 403
    return None


@app.after_request
def intestazioni(risposta):
    risposta.headers["X-Content-Type-Options"] = "nosniff"
    risposta.headers["Referrer-Policy"] = "no-referrer"
    risposta.headers["Cache-Control"] = (
        "max-age=604800" if request.path.startswith(("/vendor/", "/font/")) else "no-cache"
    )
    risposta.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: blob: https://s3.amazonaws.com https://tiles.openfreemap.org; "
        "connect-src 'self' https://s3.amazonaws.com https://tiles.openfreemap.org; "
        "worker-src 'self' blob:; frame-ancestors 'none'"
    )
    return risposta


@app.errorhandler(archivio.ErroreApp)
def errore_previsto(errore):
    return jsonify(errore=tr(str(errore))), 400


@app.errorhandler(HTTPException)
def errore_http(errore):
    return jsonify(errore=tr("Non trovato.") if errore.code == 404 else tr("Richiesta non valida.")), errore.code


@app.errorhandler(Exception)
def errore_inatteso(errore):
    logging.exception("Errore inatteso")
    return jsonify(errore=tr("Qualcosa è andato storto. I dettagli sono nella finestra del Terminale.")), 500


# Le prime versioni salvavano anche i giorni di Body Battery senza misure: restano nel database, ma non si contano.
GIORNO_PIENO = """fonte <> 'body_battery' OR json_extract(dati_garmin, '$.charged') > 0 OR json_extract(dati_garmin, '$.drained') > 0
                   OR EXISTS (SELECT 1 FROM json_tree(dati_garmin, '$.bodyBatteryValuesArray') v
                              WHERE v.type IN ('integer', 'real') AND v.key > 0 AND v.value > 0)"""


@app.get("/api/stato")
def stato():
    with archivio.database() as db:
        attivita, tracce, giorni = db.execute(
            f"""SELECT (SELECT COUNT(*) FROM attivita), (SELECT COUNT(*) FROM tracce WHERE stato = 'ok'),
                      (SELECT COUNT(DISTINCT giorno) FROM salute WHERE {GIORNO_PIENO})"""
        ).fetchone()
    return jsonify(
        chiave=archivio.leggi_chiave() is not None,
        demo=archivio.leggi_profilo("demo") is True,
        sincronizzazione=sincronizza.stato(),
        conteggi={"attivita": attivita, "tracce": tracce, "giorni_salute": giorni},
    )


@app.post("/api/chiave")
def chiave():
    nuova = str((request.get_json(silent=True) or {}).get("chiave", "")).strip()
    if not nuova:
        raise archivio.ErroreApp(tr("Incolla prima la chiave."))
    # Si salva solo una chiave che Garmin ha accettato.
    sincronizza.verifica_chiave(nuova)
    archivio.salva_chiave(nuova)
    sincronizza.avvia()
    return jsonify(ok=True)


@app.post("/api/sincronizza")
def avvia_sincronizzazione():
    if archivio.leggi_chiave() is None:
        raise archivio.ErroreApp(tr("Manca la chiave Garmin."))
    sincronizza.avvia(completa=bool((request.get_json(silent=True) or {}).get("completa")))
    return jsonify(ok=True)


@app.post("/api/lingua")
def cambia_lingua():
    lingua.scegli((request.get_json(silent=True) or {}).get("lingua"))
    return jsonify(ok=True)


@app.get("/")
def pagina():
    testo = (archivio.CARTELLA / "static" / "index.html").read_text(encoding="utf-8")
    if lingua.prepara(request.accept_languages.best_match(lingua.LINGUE, "en")) != "it":
        testo = testo.replace('<html lang="it">', f'<html lang="{lingua.attuale()}">')
        for frase in TESTI_PAGINA:
            testo = testo.replace(f">{frase}<", f">{tr(frase)}<").replace(f'"{frase}"', f'"{tr(frase)}"')
    return Response(testo, mimetype="text/html")


@app.get("/<path:nome>")
def statici(nome):
    return send_from_directory(archivio.CARTELLA / "static", nome)


def _gia_accesa() -> bool:
    try:
        with urllib.request.urlopen(f"{INDIRIZZO}/api/stato", timeout=2) as risposta:
            return risposta.status == 200
    except OSError:
        return False


def main() -> None:
    logging.basicConfig(level=logging.WARNING)
    apri = "--apri" in sys.argv
    if _gia_accesa():
        print(tr("L'app è già accesa."))
        if apri:
            webbrowser.open(INDIRIZZO)
        return
    archivio.prepara()
    lingua.prepara()
    if archivio.leggi_chiave() and archivio.leggi_profilo("demo") is not True:
        sincronizza.avvia()
    copie.avvia()
    if apri:
        threading.Timer(1, webbrowser.open, [INDIRIZZO]).start()
    print(tr("App accesa: {}", INDIRIZZO))
    serve(app, host="127.0.0.1", port=PORTA, threads=8)


if __name__ == "__main__":
    main()
