"""Fa girare l'app dentro il telefono: le richieste arrivano dalla pagina, senza rete e senza porte aperte."""

from __future__ import annotations

import base64
import concurrent.futures
import gzip
import io
import json
import logging
import os
import sys
import threading
import types
import zipfile
from datetime import date

os.environ["GARMIN_APP_DATI"] = "/dati"


class _Assente(Exception):
    pass


def _finto(nome: str, **campi) -> types.ModuleType:
    modulo = types.ModuleType(nome)
    modulo.__dict__.update(campi)
    sys.modules[nome] = modulo
    return modulo


def _senza_rete(*_args, **_opzioni):
    raise _requests.ConnectionError


def _prendi(_sessione, indirizzo: str, **_opzioni):
    """Le mappe si scaricano dal browser. Le intestazioni restano le sue: molte non si possono cambiare."""
    from js import XMLHttpRequest
    x = XMLHttpRequest.new()
    try:
        x.open("GET", indirizzo, False)
        x.responseType = "arraybuffer"
        x.send()
    except Exception:
        raise _requests.ConnectionError from None
    if not x.status:
        raise _requests.ConnectionError
    return types.SimpleNamespace(status_code=x.status, content=x.response.to_bytes() if x.response else b"")


class _InFila:
    """Al posto delle squadre di lavoratori: qui si fa una cosa alla volta."""

    def __init__(self, *_args, **_opzioni) -> None:
        self.map = map

    def __enter__(self):
        return self

    def __exit__(self, *_errore) -> None:
        pass


# Sul telefono non si scarica da Garmin e non si apre un server: queste librerie non servono.
_requests = _finto("requests", RequestException=type("RequestException", (OSError,), {}))
_requests.ConnectionError = type("ConnectionError", (_requests.RequestException,), {})
_requests.Timeout = type("Timeout", (_requests.RequestException,), {})
_requests.exceptions = _finto("requests.exceptions", ChunkedEncodingError=type("ChunkedEncodingError", (_requests.RequestException,), {}),
                              RequestException=_requests.RequestException, ConnectionError=_requests.ConnectionError, Timeout=_requests.Timeout)
_requests.Session = type("Session", (), {"__enter__": lambda s: s, "__exit__": lambda s, *_: None, "request": _senza_rete, "get": _prendi})
_requests.get = _requests.post = _requests.put = _requests.delete = _requests.request = _senza_rete
_finto("garmin_personal_api", HttpError=type("HttpError", (_Assente,), {"status_code": None}), GarminPersonalApiError=type("GarminPersonalApiError", (_Assente,), {}),
       GarminPersonalApiClient=_senza_rete, PersonalApiAuthenticator=_senza_rete)
_finto("waitress", serve=_senza_rete)

# Qui non ci sono lavori in sottofondo: un calcolo avviato finisce prima di andare avanti.
# Solo la ricerca di percorsi, che è lunga, la fa un secondo motore (cerca.js): intanto l'app si usa.
_ricerca = False
_sospesi: list[threading.Thread] = []
threading.Thread.start = lambda filo: _sospesi.append(filo) if filo.name == "esplora" else filo.run()
concurrent.futures.ThreadPoolExecutor = _InFila

import api_esplora  # noqa: E402
import archivio  # noqa: E402
import copie  # noqa: E402
import lingua  # noqa: E402
import server  # noqa: E402
import sincronizza  # noqa: E402

archivio.prepara()
lingua.prepara()
# La chiave Garmin sul telefono non c'è mai: per l'app conta solo se è collegato.
_collegato = False
archivio.leggi_chiave = lambda: "telefono" if _collegato else None
_cliente = server.app.test_client()


def chiedi(metodo: str, percorso: str, intestazioni: str, corpo) -> tuple[int, str, bytes]:
    dati = corpo.to_bytes()
    if _ricerca and metodo != "GET" and percorso.startswith("/api/esplora"):
        # Il secondo motore sta scrivendo le proposte: una modifica adesso andrebbe persa.
        testo = "Aspetta la fine della ricerca." if lingua.attuale() != "en" else "Wait for the search to finish."
        return 409, json.dumps({"Content-Type": "application/json"}), json.dumps({"errore": testo}).encode()
    if (metodo, percorso) == ("POST", "/api/telefono/importa"):
        with server.app.test_request_context(base_url=server.INDIRIZZO):
            return _importa(dati)
    r = _cliente.open(percorso, method=metodo, headers=json.loads(intestazioni), data=dati, base_url=server.INDIRIZZO)
    return r.status_code, json.dumps({k: v for k, v in r.headers.items() if k in ("Content-Type", "Content-Disposition")}), r.data


def sospeso() -> str:
    """La ricerca appena chiesta, da passare al secondo motore. Vuoto se non ce n'è."""
    global _ricerca
    if not _sospesi:
        return ""
    _ricerca = True
    return json.dumps(_sospesi.pop()._args)


def ricerca_fase(testo: str) -> None:
    api_esplora._lavoro.update(json.loads(testo))


def ricerca_fine(errore: str, percorsi, mappe) -> None:
    """Le proposte nuove entrano al posto delle vecchie; se è andata male, tutto resta com'era."""
    global _ricerca
    _ricerca = False
    if percorsi.byteLength:
        (archivio.DATI / "esplora.db").write_bytes(percorsi.to_bytes())
        (archivio.DATI / "mappe.db").write_bytes(mappe.to_bytes())
    api_esplora._lavoro.update(attiva=False, errore=errore or None)


def cerca(richiesta: str, racconta) -> str:
    """Gira nel secondo motore, su una copia dei dati."""
    api_esplora._avanti = lambda fase, fatto, totale: racconta(json.dumps({"fase": fase, "fatto": fatto, "totale": totale}))
    api_esplora._esegui(*json.loads(richiesta))
    return api_esplora._lavoro["errore"] or ""


def _importa(dati: bytes) -> tuple[int, str, bytes]:
    """Una copia di sicurezza fatta su un altro dispositivo. Il controllo e lo scambio sono quelli delle copie."""
    testate = json.dumps({"Content-Type": "application/json"})
    nome = f"oltrepasso-{date.today().isoformat()}.zip"
    cartella = archivio.DATI / "copie"
    try:
        if not zipfile.is_zipfile(io.BytesIO(dati)):
            raise archivio.ErroreApp("Questo file non è una copia di Oltrepasso.")
        cartella.mkdir(parents=True, exist_ok=True)
        (cartella / nome).write_bytes(dati)
        with archivio.database() as db:
            vuoto = not db.execute("SELECT EXISTS (SELECT 1 FROM attivita)").fetchone()[0]
        copie.ripristina(nome)
        if vuoto:  # al primo avvio non c'era niente da mettere da parte
            (cartella / nome.replace(".zip", "-prima.zip")).unlink(missing_ok=True)
    except archivio.ErroreApp as errore:
        (cartella / nome).unlink(missing_ok=True)
        return 400, testate, json.dumps({"errore": str(errore)}).encode()
    except Exception:
        logging.exception("Importazione")
        return 500, testate, json.dumps({"errore": "Non riesco a leggere questa copia."}).encode()
    return 200, testate, b'{"ok": true}'


# --- I dati che arrivano da Garmin ----------------------------------------------------------

FASI = {"collego": ("Mi collego", "Connecting"), "aspetto": ("Aspetto Garmin", "Waiting for Garmin"), "scarico": ("Scarico", "Downloading")}
GUASTI = {
    "rete": ("Non c'è rete. I dati già sul telefono restano; riprova più tardi.", "No connection. The data on your phone stays; try again later."),
    "scaduto": ("Il collegamento con GitHub è scaduto: rifallo da «Collegamento», in fondo alla pagina.", "The GitHub link has expired: redo it from “Connection”, at the bottom of the page."),
    "permesso": ("GitHub non dà il permesso: rifai il collegamento in fondo alla pagina.", "GitHub refused permission: redo the connection at the bottom of the page."),
    "spazio": ("Non trovo lo spazio «oltrepasso-dati» su GitHub.", "I can't find the “oltrepasso-dati” space on GitHub."),
    "manca": ("Nello spazio su GitHub manca il codice di Garmin.", "The Garmin code is missing from the GitHub space."),
    "chiave": ("Garmin non accetta più il codice salvato su GitHub: creane uno nuovo e sostituiscilo.", "Garmin no longer accepts the code saved on GitHub: create a new one and replace it."),
    "troppe": ("Garmin chiede di rallentare. Riprova fra un'ora.", "Garmin asks to slow down. Try again in an hour."),
    "lento": ("GitHub non ha risposto in tempo. Riprova più tardi.", "GitHub did not answer in time. Try again later."),
    "pacco": ("I dati arrivati non si aprono: rifai il collegamento in fondo alla pagina.", "The data received can't be opened: redo the connection at the bottom of the page."),
}
ALTRO = ("Aggiornamento non riuscito. Riprova più tardi.", "Update failed. Try again later.")


def collegato(vero: bool) -> None:
    global _collegato
    _collegato = bool(vero)


def visto() -> str:
    return (archivio.leggi_profilo("telefono") or {}).get("visto", "")


def fase(nome: str, fatto: int, totale: int) -> None:
    sincronizza._aggiorna(attiva=True, fase=FASI[nome][lingua.attuale() == "en"], fatto=fatto, totale=totale, errore=None)


def fine(guasto: str) -> None:
    if not guasto:
        sincronizza._ricorda(ultima=archivio.adesso())
    sincronizza._aggiorna(attiva=False, fase=None, fatto=0, totale=0, errore=GUASTI.get(guasto, ALTRO)[lingua.attuale() == "en"] if guasto else None)


def pacco(nome: str, dati) -> None:
    """Unisce un pacco all'archivio in un colpo solo. Diario, piano, gare e preferenze non si toccano."""
    d = json.loads(gzip.decompress(dati.to_bytes()))
    if d["versione"] != 1:
        raise ValueError(d["versione"])
    with archivio.database() as db:
        for r in d["attivita"]:
            prima = db.execute("SELECT dati_garmin FROM attivita WHERE id = ?", (r[0],)).fetchone()
            if prima and prima["dati_garmin"] != r[2]:
                db.execute("DELETE FROM calcoli WHERE id = ?", (r[0],))
            db.execute("INSERT INTO attivita VALUES (?, ?, ?, ?) ON CONFLICT(id) DO UPDATE SET inizio = excluded.inizio, "
                       "dati_garmin = excluded.dati_garmin, scaricata_il = excluded.scaricata_il", r)
        db.executemany("INSERT INTO salute VALUES (?, ?, ?, ?) ON CONFLICT(giorno, fonte) DO UPDATE SET "
                       "dati_garmin = excluded.dati_garmin, scaricata_il = excluded.scaricata_il", d["salute"])
        for codice, stato, blob, letta in d["tracce"]:
            nuovo = base64.b64decode(blob) if blob else None
            prima = db.execute("SELECT stato, dati FROM tracce WHERE id = ?", (codice,)).fetchone()
            # Una traccia buona non si perde per un pacco che non l'ha trovata; se è uguale, i calcoli restano validi.
            if prima and prima["stato"] == "ok" and (stato != "ok" or prima["dati"] == nuovo):
                continue
            db.execute("INSERT OR REPLACE INTO tracce VALUES (?, ?, ?, ?)", (codice, stato, nuovo, letta))
            db.execute("DELETE FROM calcoli WHERE id = ?", (codice,))
        for k, v in {**d["profilo"], "telefono": {"visto": nome}}.items():
            db.execute("INSERT INTO profilo VALUES (?, ?) ON CONFLICT(chiave) DO UPDATE SET dati = excluded.dati", (k, json.dumps(v, ensure_ascii=False)))
        db.execute("DELETE FROM profilo WHERE chiave = 'demo'")
    sincronizza._aggiorna(avvisi=d["avvisi"])
