"""API di «Esplora nuovi percorsi»: lavoro in sottofondo, preferiti, giudizi, zone escluse ed esportazione GPX.

Le proposte e i giudizi stanno in `dati/esplora.db`; le mappe scaricate in `dati/mappe.db`, che si può cancellare.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import random
import re
import sqlite3
import threading
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from statistics import median
from xml.sax.saxutils import escape

from flask import Blueprint, Response, abort, jsonify, request

import analisi
import archivio
import esplora
import lingua
import strade
from analisi import _s, numero
from api_analisi import Storico, _corpo, elenco_percorsi, storico
from archivio import ErroreApp
from esplora import ATTIVITA, DIFFICOLTA, MOTIVI, TERRENI
from lingua import tr

api = Blueprint("esplora", __name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS proposte (
    id INTEGER PRIMARY KEY AUTOINCREMENT, attivita TEXT NOT NULL, lotto TEXT NOT NULL, creata_il TEXT NOT NULL, dati BLOB NOT NULL, impronta BLOB NOT NULL,
    preferita INTEGER NOT NULL DEFAULT 0, voto INTEGER NOT NULL DEFAULT 0, motivo TEXT, esclusa INTEGER NOT NULL DEFAULT 0, svolta_id INTEGER, giudicata_il TEXT);
CREATE TABLE IF NOT EXISTS lotti (
    chiave TEXT PRIMARY KEY, attivita TEXT NOT NULL, lotto TEXT NOT NULL, firma TEXT NOT NULL, creato_il TEXT NOT NULL, dati TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS zone (id INTEGER PRIMARY KEY AUTOINCREMENT, lng REAL NOT NULL, lat REAL NOT NULL, raggio_m REAL NOT NULL);
"""
CAMPI_FILTRI = ("distanza_min", "distanza_max", "dislivello_min", "dislivello_max", "durata_min", "durata_max")


@contextmanager
def _db() -> Iterator[sqlite3.Connection]:
    archivio.DATI.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(archivio.DATI / "esplora.db", timeout=30)
    db.row_factory = sqlite3.Row
    try:
        db.executescript(SCHEMA)
        with db:
            yield db
    finally:
        db.close()


# --- Uscite -------------------------------------------------------------------------

_tracce: dict[int, tuple] = {}  # id -> (firma, dati ricavati)


def _traccia(r: dict) -> dict | None:
    """Punti e caselle di un'uscita, letti una volta sola."""
    with archivio.database() as db:
        riga = db.execute("SELECT length(dati) AS n FROM tracce WHERE id = ? AND stato = 'ok'", (r["id"],)).fetchone()
        if riga is None or not riga["n"]:
            return None
        firma = (str(archivio.DATI), riga["n"])
        if _tracce.get(r["id"], (None,))[0] == firma:
            return _tracce[r["id"]][1]
        blob = db.execute("SELECT dati FROM tracce WHERE id = ?", (r["id"],)).fetchone()["dati"]
    try:
        punti = analisi.punti_gps(analisi.ordina_tempo(archivio.spacchetta(blob).get("flussi") or {}))
    except Exception:
        logging.exception("Traccia illeggibile")
        punti = []
    dati = {"punti": punti, "caselle": esplora.caselle(punti), "partenza": punti[0], "arrivo": punti[-1]} if len(punti) > 10 else None
    _tracce[r["id"]] = (firma, dati)
    return dati


def _uscite(s: Storico) -> dict[str, list[dict]]:
    """Uscite all'aperto con GPS, divise per attività, dalla più recente."""
    def crea() -> dict:
        esito: dict[str, list] = {k: [] for k in ATTIVITA}
        for r in s.attivita:
            voce = esplora.attivita_di(r)
            if voce and r["ha_traccia"] and r["_record"] | ("elettric" in r["tipo"]) and (r["distanza_m"] or 0) > 800 and r["_giorno"] and (t := _traccia(r)):
                esito[voce].append({**{k: r[k] for k in ("id", "nome", "tipo", "sport", "distanza_m", "durata_s", "dislivello_m")}, "data": r["_giorno"].isoformat(), **t})
        return esito
    return s.memo("esplora", crea)


def _passaggi(s: Storico) -> Counter:
    """Quante uscite, di qualsiasi sport, sono passate in ogni casella: una strada già corsa non è nuova in bici."""
    def crea() -> Counter:
        c: Counter = Counter()
        for gruppo in _uscite(s).values():
            for u in gruppo:
                c.update(u["caselle"])
        return c
    return s.memo("esplora_passaggi", crea)


def _firma(s: Storico) -> str:
    ids = sorted(u["id"] for g in _uscite(s).values() for u in g)
    return hashlib.sha1(json.dumps(ids).encode()).hexdigest()[:16]


def _basi(s: Storico, attivita: str) -> list[dict]:
    """I giri da variare: prima quelli ripetuti, poi le uscite più recenti."""
    uscite = {u["id"]: u for u in _uscite(s)[attivita]}
    basi, visti = [], set()
    for p in elenco_percorsi(s):
        u = next((uscite[x["id"]] for x in reversed(p["uscite"]) if x["id"] in uscite), None)
        if u:
            visti |= {x["id"] for x in p["uscite"]}
            basi.append({**u, "nome": p["nome"], "n": p["n"]})
    for u in uscite.values():
        if u["id"] not in visti and len(basi) < 6 and all(len(u["caselle"] & b["caselle"]) < 0.6 * len(u["caselle"]) for b in basi):
            basi.append({**u, "n": 1})
    return [{"id": u["id"], "nome": u["nome"], "n": u["n"], "data": u["data"], "distanza_m": u["distanza_m"], "caselle": u["caselle"],
             "linea": [(lng, lat) for lat, lng in u["punti"]]} for u in basi[:6]]


# --- Giudizi --------------------------------------------------------------------------

def _pesi(attivita: str) -> dict[str, float]:
    with _db() as db:
        righe = db.execute("SELECT dati, voto, motivo, preferita, svolta_id FROM proposte WHERE attivita = ? AND (voto <> 0 OR preferita OR svolta_id IS NOT NULL) "
                           "ORDER BY giudicata_il, id", (attivita,)).fetchall()
    giudizi = []
    for r in righe:
        valore = r["voto"] or (0.7 if r["preferita"] else 0.8)
        giudizi.append((archivio.spacchetta(r["dati"])["caratteri"], valore, r["motivo"] if r["voto"] < 0 else None))
    return esplora.impara(giudizi)


def _segna_svolte(s: Storico) -> None:
    """Una proposta è fatta quando un'uscita successiva ne ripercorre almeno l'80%."""
    with _db() as db:
        aperte = db.execute("SELECT id, creata_il, dati FROM proposte WHERE svolta_id IS NULL").fetchall()
        if not aperte:
            return
        prima = min(r["creata_il"] for r in aperte)[:10]
        nuove = [u for g in _uscite(s).values() for u in g if u["data"] >= prima]
        for r in aperte if nuove else ():
            p = archivio.spacchetta(r["dati"])
            punti = [strade.unita(*q) for q in p["linea"]]
            fatta = next((u["id"] for u in nuove if u["data"] >= r["creata_il"][:10] and u["distanza_m"] >= 0.7 * p["distanza_m"]
                          and esplora.quota_dentro(punti, u["caselle"]) >= 0.8), None)
            if fatta:
                db.execute("UPDATE proposte SET svolta_id = ?, giudicata_il = COALESCE(giudicata_il, ?) WHERE id = ?", (fatta, archivio.adesso(), r["id"]))


# --- Lavoro in sottofondo ------------------------------------------------------------------

_lucchetto = threading.Lock()
_lavoro: dict = {"attiva": False, "chiave": None, "attivita": None, "fase": None, "fatto": 0, "totale": 0, "errore": None}


def _chiave(attivita: str, filtri: dict, partenza: dict | None) -> str:
    return json.dumps([attivita, filtri, partenza], sort_keys=True)


def _avanti(fase: str, fatto: int, totale: int) -> None:
    _lavoro.update(fase=fase, fatto=fatto, totale=totale)


def _avvia(attivita: str, filtri: dict, partenza: dict | None) -> bool:
    chiave = _chiave(attivita, filtri, partenza)
    with _lucchetto:
        if _lavoro["attiva"]:
            return _lavoro["chiave"] == chiave
        _lavoro.update(attiva=True, chiave=chiave, attivita=attivita, fase=tr("Leggo le tue uscite"), fatto=0, totale=0, errore=None)
    threading.Thread(target=_esegui, args=(attivita, filtri, partenza), daemon=True, name="esplora").start()
    return True


def _esegui(attivita: str, filtri: dict, partenza: dict | None) -> None:
    errore = None
    try:
        _cerca(attivita, filtri, partenza)
    except ErroreApp as e:
        errore = str(e)
    except Exception:
        logging.exception("Ricerca di percorsi interrotta")
        errore = tr("La ricerca si è interrotta. I dettagli sono nella finestra del Terminale.")
    with _lucchetto:
        _lavoro.update(attiva=False, errore=errore)


def _partenza_abituale(s: Storico, attivita: str) -> dict | None:
    """Da dove si parte di solito per questo sport; se non c'è storico, per qualsiasi sport."""
    uscite = _uscite(s)[attivita] or sorted((u for g in _uscite(s).values() for u in g), key=lambda u: u["data"], reverse=True)
    gruppi = esplora.partenze(uscite[:60])
    return {"lng": round(gruppi[0]["lng"], 5), "lat": round(gruppi[0]["lat"], 5)} if gruppi else None


def _correzione(uscite: list[dict], quote: strade.Quote) -> tuple[float, int]:
    """Rapporto tra il dislivello misurato dall'orologio e quello del modello del terreno sulle stesse strade."""
    rapporti = []
    for u in uscite[:15]:
        if (u["dislivello_m"] or 0) < 30:
            continue
        profilo = esplora.quote_lungo([strade.unita(lng, lat) for lat, lng in u["punti"]], quote)
        su = esplora.salita([q for _, q in profilo]) if profilo else 0
        if su >= 20:
            rapporti.append(u["dislivello_m"] / su)
    return (max(0.5, min(1.5, median(rapporti))), len(rapporti)) if len(rapporti) >= 3 else (1.0, len(rapporti))


def _metro(s: Storico, attivita: str, correzione: float) -> tuple[esplora.Metro, dict]:
    uscite = _uscite(s)
    ab = esplora.abitudini(uscite[attivita], attivita)
    velocita = origine = None
    if not ab["n"]:
        # Stesso sport ma terreno diverso: la velocità è un'indicazione, e la pagina lo dice.
        parente = next((k for k in ATTIVITA if k != attivita and ATTIVITA[k]["sport"] == ATTIVITA[attivita]["sport"] and uscite[k]), None)
        if parente:
            velocita, origine = esplora.abitudini(uscite[parente], parente)["velocita_piana_ms"], ATTIVITA[parente]["nome"]
    return esplora.Metro(attivita, ab, correzione, velocita, origine or "uscite"), ab


def _cerca(attivita: str, filtri: dict, partenza: dict | None) -> None:
    s = storico(attesa=20)
    dove = partenza or _partenza_abituale(s, attivita)
    if dove is None:
        raise ErroreApp(tr("Non so ancora da dove partire: scegli un punto sulla mappa, oppure scarica un'uscita con il GPS."))
    metro, ab = _metro(s, attivita, 1.0)
    tipica = ab["distanza_m"]["tipica"] if ab["distanza_m"] else metro.profilo["distanza"]
    _, centro, massimo = esplora.bersaglio(filtri, metro, tipica, ab["salita_m_km"])
    lungo = max(centro * 1.35, massimo if any(filtri.get(k) is not None for k in ("distanza_max", "durata_max")) else 0)
    raggio = min(metro.profilo["raggio"], max(3000, lungo * 0.3 + 600))
    rete, quote = strade.zona(dove["lng"], dove["lat"], raggio, metro.profilo["bici"], _avanti)
    _avanti(tr("Confronto le strade con le tue uscite"), 0, 0)
    metro.correzione, quante_quote = _correzione([u for g in _uscite(s).values() for u in g if math.dist(strade.unita(*u["partenza"][::-1]), strade.unita(dove["lng"], dove["lat"])) < raggio], quote)
    usati = esplora.usi(rete, _passaggi(s))
    with _db() as db:
        vietate = [(r["lng"], r["lat"], r["raggio_m"]) for r in db.execute("SELECT * FROM zone")]
        viste = db.execute("SELECT impronta, voto, motivo, esclusa, svolta_id FROM proposte WHERE attivita = ? ORDER BY id DESC LIMIT 60", (attivita,)).fetchall()
    ric = esplora.Ricerca(rete, quote, attivita, usati, (dove["lng"], dove["lat"]), vietate, filtri.get("terreno"))
    if ric.inizio is None:
        raise ErroreApp(tr("Vicino a questo punto non trovo strade adatte. Scegli un'altra partenza, o togli una zona esclusa."))
    evitare = []
    for i, r in enumerate(viste):
        forma = frozenset(map(tuple, archivio.spacchetta(r["impronta"])))
        rifiutata = r["esclusa"] or r["voto"] < 0
        evitare.append((forma, 0.4 if rifiutata else 0.6 if r["svolta_id"] or i < 21 else 0.75))
    # Anche un giro «nuovo» che ricalca un'uscita già fatta non serve: ci pensa la quota di strade nuove.
    pesi, x, y = _pesi(attivita), *strade.unita(dove["lng"], dove["lat"])
    intorno = esplora.esplorato(rete, usati, x, y, min(raggio, 3000 if not metro.profilo["bici"] else 8000), attivita)
    settori = [d["strade_m"] / max(d["strade_m"], 1) * (0.25 + 1 - d["percorse_m"] / max(d["strade_m"], 1)) for d in intorno["direzioni"]]
    if not any(settori):
        settori = [1.0] * 8
    basi = [b for b in _basi(s, attivita) if math.dist(strade.unita(*b["linea"][0]), (x, y)) * ric.u < 1500]
    lotto = hashlib.sha1(f"{archivio.adesso()}{random.random()}".encode()).hexdigest()[:12]
    scelte, info = esplora.cerca(ric, metro, filtri, tipica, ab["salita_m_km"], pesi, basi, evitare, random.Random(lotto),
                                 avanti=lambda n, t: _avanti(tr("Provo percorsi diversi"), n, t), settori=settori)
    x0, y0 = rete.nodi[ric.inizio]
    dati = {
        "filtri": filtri, "partenza": {**dove, "nome": _luogo(rete, x0, y0, ric.u)}, "partenza_scelta": partenza is not None, "esplorato": intorno,
        "terreno": esplora.terreno_percorso(rete, usati), "scarti": info["scarti"], "vicino": info["vicino"], "variabili": bool(basi),
        "stima": {"velocita_ms": round(metro.velocita, 2), "origine": metro.origine, "correzione_quote": round(metro.correzione, 2), "uscite_quote": quante_quote},
    }
    chiave, adesso = _chiave(attivita, filtri, partenza), archivio.adesso()
    with _db() as db:
        for p in scelte:
            db.execute("INSERT INTO proposte (attivita, lotto, creata_il, dati, impronta) VALUES (?, ?, ?, ?, ?)",
                       (attivita, lotto, adesso, archivio.impacca(_salvabile(p, tipica, metro.origine)), archivio.impacca(sorted(p["impronta"]))))
        db.execute("INSERT OR REPLACE INTO lotti VALUES (?, ?, ?, ?, ?, ?)", (chiave, attivita, lotto, _firma(s), adesso, json.dumps(dati, ensure_ascii=False)))
        # Le proposte passate senza un giudizio servono solo a non ripetersi: ne restano 60 per attività.
        db.execute("DELETE FROM proposte WHERE attivita = ? AND NOT preferita AND voto = 0 AND NOT esclusa AND svolta_id IS NULL AND lotto NOT IN (SELECT lotto FROM lotti WHERE chiave = ?) "
                   "AND id NOT IN (SELECT id FROM proposte WHERE attivita = ? ORDER BY id DESC LIMIT 60)", (attivita, chiave, attivita))


def _luogo(rete: strade.Rete, x: float, y: float, u: float) -> str | None:
    vicini = [(math.hypot(a - x, b - y) * u, nome) for tipo, nome, a, b, _ in rete.luoghi if nome and tipo in ("neighbourhood", "quarter", "suburb", "hamlet", "village", "town")]
    d, nome = min(vicini, default=(math.inf, None))
    return nome if d < 2500 else None


def _semplifica(p: dict) -> tuple[list, list]:
    """Linea in gradi senza punti superflui (2 m) e quota per ogni punto, per la mappa e per il GPX."""
    u = strade.metri_unita(p["punti"][0][1])
    pesi = analisi.importanza([(x * u, y * u) for x, y in p["punti"]])
    linea, quote, m, profilo = [], [], 0.0, p["profilo"]
    for i, (x, y) in enumerate(p["punti"]):
        if i:
            m += math.dist(p["punti"][i - 1], (x, y)) * u
        if pesi[i] >= 2 or i in (0, len(p["punti"]) - 1):
            lng, lat = strade.gradi(x, y)
            linea.append([round(lng, 6), round(lat, 6)])
            quote.append(profilo[min(len(profilo) - 1, round(m / esplora.PASSO_QUOTE))][1] if profilo else None)
    return linea, quote


def _salvabile(p: dict, tipica: float, origine: str) -> dict:
    linea, quote = _semplifica(p)
    luoghi = []
    for l in p["luoghi"]:
        lng, lat = strade.gradi(l["x"], l["y"])
        luoghi.append({**{k: l[k] for k in ("tipo", "nome", "quota", "m")}, "lng": round(lng, 6), "lat": round(lat, 6)})
    fuori = ("tratti", "punti", "impronta", "profilo", "luoghi", "bici")
    passo = max(1, len(p["profilo"] or []) // 240)
    return {**{k: v for k, v in p.items() if k not in fuori}, "linea": linea, "quote": quote, "luoghi": luoghi, "profilo": (p["profilo"] or [])[::passo] or None,
            "caratteri": esplora.caratteri(p, tipica), "stima_durata": origine, "lingua": lingua.attuale()}


# --- Risposte -----------------------------------------------------------------------------------

def _pubblica(r: sqlite3.Row) -> dict:
    p = archivio.spacchetta(r["dati"])
    for k in ("caratteri", "quote", "voto"):
        p.pop(k, None)
    scritta = p.pop("lingua", "it")
    p.update({k: lingua.rileggi(p[k], scritta) for k in ("titolo", "descrizione", "perche") if p.get(k)})
    return {"id": r["id"], "attivita": r["attivita"], "creata_il": r["creata_il"], **p, "preferita": bool(r["preferita"]), "giudizio": r["voto"], "motivo": r["motivo"],
            "svolta_id": r["svolta_id"]}


def _scelta_attivita(v: object) -> str:
    if v not in ATTIVITA:
        raise ErroreApp(tr("Attività non valida."))
    return v


def _filtri(grezzi: object) -> dict:
    grezzi, esito = grezzi if isinstance(grezzi, dict) else {}, {}
    for k in CAMPI_FILTRI:
        if grezzi.get(k) not in (None, ""):
            v = numero(grezzi[k])
            if v is None or not 0 <= v <= 10_000:
                raise ErroreApp(tr("Un filtro non è un numero valido."))
            esito[k] = v
    for k in ("distanza", "dislivello", "durata"):
        if esito.get(f"{k}_min", 0) > esito.get(f"{k}_max", math.inf):
            raise ErroreApp(tr("Nei filtri il minimo di {} supera il massimo.", k))
    difficolta = grezzi.get("difficolta") or []
    if not isinstance(difficolta, list) or set(difficolta) - DIFFICOLTA.keys():
        raise ErroreApp(tr("Difficoltà non valida."))
    if difficolta:
        esito["difficolta"] = sorted(difficolta)
    for k, ammessi in (("terreno", TERRENI), ("forma", ("anello", "linea"))):
        if grezzi.get(k):
            if grezzi[k] not in ammessi:
                raise ErroreApp(tr("Filtro non valido."))
            esito[k] = grezzi[k]
    return esito


def _punto(v: object) -> dict | None:
    if v is None:
        return None
    lng, lat = (numero(v.get(k)) if isinstance(v, dict) else None for k in ("lng", "lat"))
    if lng is None or lat is None or not (-180 <= lng <= 180 and -80 <= lat <= 80):
        raise ErroreApp(tr("Punto sulla mappa non valido."))
    return {"lng": round(lng, 5), "lat": round(lat, 5)}


def _stato_lavoro() -> dict:
    with _lucchetto:
        return {k: _lavoro[k] for k in ("attiva", "attivita", "fase", "fatto", "totale", "errore")}


@api.get("/esplora")
def pagina():
    """Tutto quello che serve ad aprire la sezione. Se mancano proposte, o ci sono uscite nuove, parte una ricerca."""
    s = storico()
    uscite = _uscite(s)
    if s.mancanti == []:
        _segna_svolte(s)
    richiesta = request.args.get("attivita")
    attivita = _scelta_attivita(richiesta) if richiesta else max(ATTIVITA, key=lambda k: len(uscite[k]))
    with _db() as db:
        ultimo = db.execute("SELECT * FROM lotti WHERE attivita = ? ORDER BY creato_il DESC, rowid DESC LIMIT 1", (attivita,)).fetchone()
        proposte = db.execute("SELECT * FROM proposte WHERE lotto = ? AND NOT esclusa ORDER BY id", (ultimo["lotto"],)).fetchall() if ultimo else []
        preferiti = db.execute("SELECT * FROM proposte WHERE preferita AND NOT esclusa ORDER BY id DESC").fetchall()
        fatti = db.execute("SELECT * FROM proposte WHERE svolta_id IS NOT NULL AND NOT esclusa ORDER BY id DESC").fetchall()
        zone = [dict(r) for r in db.execute("SELECT * FROM zone ORDER BY id")]
        esclusi = db.execute("SELECT COUNT(*) FROM proposte WHERE esclusa").fetchone()[0]
    dati = json.loads(ultimo["dati"]) if ultimo else None
    partenza = {k: dati["partenza"][k] for k in ("lng", "lat")} if dati and dati["partenza_scelta"] else None
    chiave = json.loads(ultimo["chiave"]) if ultimo else None
    abituale = _partenza_abituale(s, attivita)
    if not s.mancanti and (abituale or partenza) and (ultimo is None or ultimo["firma"] != _firma(s)) and not (_stato_lavoro()["errore"] and _lavoro["attivita"] == attivita):
        _avvia(attivita, chiave[1] if chiave else {}, partenza)
    ab = esplora.abitudini(uscite[attivita], attivita)
    return jsonify(
        attivita=[{"chiave": k, "nome": v["nome"], "sport": v["sport"], "n": len(uscite[k]), "velocita_ms": round(esplora.abitudini(uscite[k], k)["velocita_piana_ms"] or 0, 2) or None}
                  for k, v in ATTIVITA.items()],
        scelta=attivita, proposte=[_pubblica(r) for r in proposte], preferiti=[_pubblica(r) for r in preferiti], fatti=[_pubblica(r) for r in fatti],
        abitudini={k: ab[k] for k in ("n", "distanza_m", "durata_s", "dislivello_m", "anelli")},
        abituali=[{k: b[k] for k in ("id", "nome", "n", "data", "distanza_m")} for b in _basi(s, attivita)],
        ricerca=dati, creata_il=ultimo["creato_il"] if ultimo else None, partenza_abituale=abituale, zone=zone, esclusi=esclusi,
        gusti=esplora.racconta_gusti(_pesi(attivita)), nomi={"tipi": esplora.TIPI, "terreni": TERRENI, "difficolta": DIFFICOLTA, "motivi": MOTIVI},
        lavoro=_stato_lavoro(), in_calcolo=len(s.mancanti),
    )


@api.get("/esplora/lavoro")
def lavoro():
    return jsonify(_stato_lavoro())


@api.post("/esplora/cerca")
def cerca():
    corpo = _corpo()
    if not _avvia(_scelta_attivita(corpo.get("attivita")), _filtri(corpo.get("filtri")), _punto(corpo.get("partenza"))):
        raise ErroreApp(tr("Sto già cercando altri percorsi: aspetta che finisca."))
    return jsonify(ok=True)


def _riga(codice: int) -> sqlite3.Row:
    with _db() as db:
        return db.execute("SELECT * FROM proposte WHERE id = ?", (codice,)).fetchone() or abort(404)


@api.patch("/esplora/proposte/<int:codice>")
def giudica(codice: int):
    corpo, r = _corpo(), _riga(codice)
    preferita, voto, motivo, esclusa = r["preferita"], r["voto"], r["motivo"], r["esclusa"]
    if "preferita" in corpo:
        preferita = int(bool(corpo["preferita"]))
    if "esclusa" in corpo:
        esclusa = int(bool(corpo["esclusa"]))
    if "giudizio" in corpo:
        if corpo["giudizio"] not in (-1, 0, 1):
            raise ErroreApp(tr("Giudizio non valido."))
        voto, motivo = corpo["giudizio"], None
    if corpo.get("motivo") is not None:
        if corpo["motivo"] not in MOTIVI:
            raise ErroreApp(tr("Motivo non valido."))
        voto, motivo = -1, corpo["motivo"]
    with _db() as db:
        db.execute("UPDATE proposte SET preferita = ?, voto = ?, motivo = ?, esclusa = ?, giudicata_il = ? WHERE id = ?", (preferita, voto, motivo, esclusa, archivio.adesso(), codice))
    return jsonify(proposta=_pubblica(_riga(codice)), gusti=esplora.racconta_gusti(_pesi(r["attivita"])))


@api.delete("/esplora/giudizi")
def azzera():
    """Dimentica gusti ed esclusioni di un'attività; i preferiti restano salvati."""
    attivita = _scelta_attivita(request.args.get("attivita"))
    with _db() as db:
        db.execute("UPDATE proposte SET voto = 0, motivo = NULL, esclusa = 0 WHERE attivita = ?", (attivita,))
    return jsonify(ok=True, gusti=esplora.racconta_gusti(_pesi(attivita)))


@api.post("/esplora/zone")
def aggiungi_zona():
    corpo = _corpo()
    p, raggio = _punto(corpo), numero(corpo.get("raggio_m"))
    if p is None or raggio is None or not 100 <= raggio <= 5000:
        raise ErroreApp(tr("La zona da evitare deve avere un raggio tra 100 m e 5 km."))
    with _db() as db:
        codice = db.execute("INSERT INTO zone (lng, lat, raggio_m) VALUES (?, ?, ?)", (p["lng"], p["lat"], raggio)).lastrowid
    return jsonify(id=codice, **p, raggio_m=raggio)


@api.delete("/esplora/zone/<int:codice>")
def togli_zona(codice: int):
    with _db() as db:
        if not db.execute("DELETE FROM zone WHERE id = ?", (codice,)).rowcount:
            abort(404)
    return jsonify(ok=True)


@api.get("/esplora/proposte/<int:codice>/confronto")
def confronto(codice: int):
    """La proposta accanto a un'uscita già fatta: quella chiesta, o la più simile."""
    p, s = archivio.spacchetta(_riga(codice)["dati"]), storico()
    tutte = [u for k, g in _uscite(s).items() if ATTIVITA[k]["sport"] == ATTIVITA[_riga(codice)["attivita"]]["sport"] for u in g]
    if not tutte:
        return jsonify(uscita=None, scelte=[])
    punti = [strade.unita(*q) for q in p["linea"]]
    comune = {u["id"]: esplora.quota_dentro(punti, u["caselle"]) for u in tutte}
    chiesta = request.args.get("con", type=int)
    u = next((u for u in tutte if u["id"] == chiesta), None) if chiesta else max(tutte, key=lambda u: (round(comune[u["id"]], 2), -abs(u["distanza_m"] - p["distanza_m"])))
    if u is None:
        abort(404)
    passo = max(1, len(u["punti"]) // 600)
    scelte = sorted(tutte, key=lambda x: -comune[x["id"]])[:12]
    return jsonify(
        uscita={**{k: u[k] for k in ("id", "nome", "data", "distanza_m", "durata_s", "dislivello_m")}, "comune": round(comune[u["id"]], 3),
                "linea": [[round(lng, 5), round(lat, 5)] for lat, lng in u["punti"][::passo]]},
        scelte=[{k: x[k] for k in ("id", "nome", "data", "distanza_m")} for x in scelte],
    )


@api.get("/esplora/strade")
def strade_note():
    """Strade intorno alla partenza, divise tra percorse e mai percorse. Solo se la zona è già stata scaricata."""
    attivita, s = _scelta_attivita(request.args.get("attivita")), storico()
    with _db() as db:
        r = db.execute("SELECT dati FROM lotti WHERE attivita = ? ORDER BY creato_il DESC, rowid DESC LIMIT 1", (attivita,)).fetchone()
    if r is None:
        raise ErroreApp(tr("Prima serve una ricerca: poi qui vedi le strade della zona."))
    dati, bici = json.loads(r["dati"]), ATTIVITA[attivita]["bici"]
    dove, raggio = dati["partenza"], dati["esplorato"]["raggio_m"]
    rete, _ = strade.zona(dove["lng"], dove["lat"], raggio, bici)
    usati, (x, y) = esplora.usi(rete, _passaggi(s)), strade.unita(dove["lng"], dove["lat"])
    u, fatte, nuove = strade.metri_unita(y), [], []
    for e, punti in enumerate(rete.punti):
        a, b = punti[len(punti) // 2]
        if math.hypot(a - x, b - y) * u <= raggio and esplora.fattore(attivita, rete.tipo[e], rete.fondo[e], rete.segni[e]):
            (fatte if usati[e] else nuove).append([[round(v, 5) for v in strade.gradi(*p)] for p in punti])
    return jsonify(fatte=fatte, nuove=nuove, raggio_m=raggio)


@api.get("/esplora/proposte/<int:codice>.gpx")
def gpx(codice: int):
    r = _riga(codice)
    p, rovescio = archivio.spacchetta(r["dati"]), request.args.get("inverso") == "1"
    punti = list(zip(p["linea"], p["quote"]))
    if rovescio:
        punti.reverse()
    p["titolo"] = lingua.rileggi(p["titolo"], p.get("lingua", "it"))
    nome = escape(p["titolo"] + (tr(" (verso opposto)") if rovescio else ""))
    righe = "\n".join(f'      <trkpt lat="{lat}" lon="{lng}">' + (f"<ele>{q}</ele>" if q is not None else "") + "</trkpt>" for (lng, lat), q in punti)
    testo = f"""<?xml version="1.0" encoding="UTF-8"?>
<gpx version="1.1" creator="I miei allenamenti" xmlns="http://www.topografix.com/GPX/1/1">
  <metadata><name>{nome}</name><copyright author="OpenStreetMap contributors"><license>https://www.openstreetmap.org/copyright</license></copyright></metadata>
  <trk><name>{nome}</name><desc>{escape(p["descrizione"])}</desc>
    <trkseg>
{righe}
    </trkseg>
  </trk>
</gpx>
"""
    file = re.sub(r"[^a-z0-9]+", "-", p["titolo"].lower().translate(str.maketrans("àèéìòù", "aeeiou"))).strip("-") or "percorso"
    return Response(testo, mimetype="application/gpx+xml", headers={"Content-Disposition": f'attachment; filename="{file}.gpx"'})


SPIEGAZIONI: dict = {
    "esplora": _s(
        "Come nascono le proposte",
        "L'app conosce tutte le strade della zona, sa quali hai già percorso e prova decine di giri nuovi: tiene i migliori, diversi tra loro.",
        "Ogni strada ha un costo: di più se trafficata, di più se l'hai già percorsa, di meno se è nel verde o vicino all'acqua. Il giro è il cammino meno costoso tra tappe scelte "
        "nelle direzioni che hai esplorato meno. Poi ogni giro riceve un voto: strade nuove, natura, distanza vicina a quella cercata, pochi tratti ripetuti, poche strade principali, una salita simile alla tua solita, i tuoi giudizi; per trail, gravel e trekking contano molto sterrati e sentieri.",
        "Le tue uscite con GPS (di tutti gli sport), le strade di OpenStreetMap, un modello pubblico delle quote. Tutto si calcola su questo computer: ai servizi di mappe si chiedono solo i riquadri della zona.",
        "La mappa può essere incompleta o vecchia: un sentiero può essere chiuso, privato o in cattivo stato, e lavori in corso non si vedono. Prima di partire guarda il tracciato; sul posto valgono i cartelli. "
        "Il panorama non si può misurare: l'app conta il verde, l'acqua e i punti panoramici segnati sulla mappa.",
    ),
    "esplora_stime": _s(
        "Durata, dislivello e difficoltà",
        "Sono stime fatte prima di partire, sulla base delle tue uscite.",
        "Durata = (distanza + k × salita) ÷ la tua velocità, con k = 8 a piedi e 15 in bici. La velocità è il valore centrale delle tue ultime uscite, calcolata nello stesso modo. "
        "Difficoltà = lo sforzo (distanza + k × salita, fino al 25% in più sui sentieri) diviso per quello di una tua uscita tipica: facile fino a 0,8; media fino a 1,25; impegnativa fino a 1,8; oltre, "
        "o se supera del 50% la tua uscita più dura, molto impegnativa.",
        "Distanza, durata e dislivello delle ultime 60 uscite di quell'attività. Quote pubbliche, un valore ogni 27 m circa, lisciate su 150 m; se almeno 3 uscite nella zona hanno 30 m di salita, "
        "il dislivello si corregge con quello misurato dal tuo orologio.",
        "Senza uscite di quell'attività si usa la velocità di uno sport vicino o un valore generico: la scheda lo dice. Il dislivello può sbagliare di molto lungo i pendii ripidi e in città. "
        "Caldo, fondo bagnato e soste non sono contati.",
    ),
    "esplora_nuovo": _s(
        "Strade mai percorse",
        "Quanta parte del giro non compare in nessuna delle tue uscite.",
        "Un tratto è conosciuto se almeno il 60% passa a meno di 15-30 m da una tua traccia.",
        "Le tracce GPS di corsa, bici e camminate scaricate nell'app.",
        "Vale solo per le uscite presenti nell'app. Due strade parallele e molto vicine si possono confondere.",
    ),
}
