"""API di lettura e calcolo. I calcoli puri stanno in analisi.py."""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
import time
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from datetime import date, datetime, timedelta
from statistics import mean, median

from flask import Blueprint, abort, jsonify, request

import analisi
import archivio
import lingua
from analisi import SPORT, numero
from archivio import ErroreApp
from lingua import tr

api = Blueprint("analisi", __name__)

PERIODI = ("settimana", "mese", "anno")
METRICHE = ("distanza_m", "durata_s", "dislivello_m", "uscite")
ATTESA_CALCOLI = 2.5  # secondi: poi si risponde con ciò che è pronto e `in_calcolo` dice quanto manca


def oggi() -> date:
    return date.today()


# --- Stato in memoria, condiviso tra le richieste ------------------------------

class Storico:
    """Fotografia coerente del database. Non cambia: quando i dati cambiano se ne crea un'altra."""

    def __init__(self, attivita: list[dict], calcoli: dict[int, dict], mancanti: list[int], soglie: dict, salute: dict):
        self.attivita, self.calcoli, self.mancanti, self.soglie, self.salute = attivita, calcoli, mancanti, soglie, salute
        self.per_id = {r["id"]: r for r in attivita}
        self._memo: dict = {}
        self._lucchetto = threading.RLock()

    def memo(self, chiave: object, f: Callable):
        with self._lucchetto:
            if chiave not in self._memo:
                self._memo[chiave] = f()
            return self._memo[chiave]


_lucchetto = threading.Lock()
_lucchetto_calcoli = threading.Lock()
_sveglia = threading.Condition()
_operaio: threading.Thread | None = None
_db: sqlite3.Connection | None = None
_db_file: object = None
_storico: Storico | None = None
_versione_dati = None
_calcoli: dict[int, tuple] = {}  # id -> (firma, calcolo)
_grezze: dict[int, tuple] = {}  # id -> (testo, base)


def _connessione() -> sqlite3.Connection:
    """Una sola connessione di lettura sempre aperta: `data_version` dice se qualcun altro ha scritto."""
    global _db, _db_file, _storico, _versione_dati
    try:
        info = archivio.FILE_DB.stat()
        file = (str(archivio.FILE_DB), info.st_ino)
    except FileNotFoundError:
        file = None
    if _db is None or file is None or file != _db_file:
        if _db is not None:
            _db.close()
        archivio.prepara()
        info = archivio.FILE_DB.stat()
        _db_file = (str(archivio.FILE_DB), info.st_ino)
        _db = sqlite3.connect(archivio.FILE_DB, timeout=30, check_same_thread=False, isolation_level=None)
        _db.row_factory = sqlite3.Row
        _storico = _versione_dati = None
        _calcoli.clear()
        _grezze.clear()
    return _db


def _arrotonda(v: object, cifre: int = 1) -> float | None:
    v = numero(v)
    return None if v is None else round(v, cifre)


def _positivo(v: object, cifre: int = 1) -> float | None:
    v = _arrotonda(v, cifre)
    return v if v and v > 0 else None


def _base(codice: int, inizio: str | None, d: dict) -> dict:
    """I campi di R che vengono direttamente da Garmin, più quelli interni con `_`."""
    tipo_garmin = (d.get("activityType") or {}).get("typeKey")
    sport, tipo = analisi.sport_e_tipo(tipo_garmin)
    try:
        quando = datetime.fromisoformat(d.get("startTimeLocal") or inizio or "").replace(tzinfo=None, microsecond=0)
    except ValueError:
        quando = None
    durata = _positivo(d.get("duration")) or _positivo(d.get("elapsedDuration"))
    distanza = _positivo(d.get("distance"))
    velocita = _positivo(d.get("averageSpeed"), 3)
    if velocita is None and distanza and durata:
        velocita = round(distanza / durata, 3)
    cadenza = {
        "bici": d.get("averageBikingCadenceInRevPerMinute"), "nuoto": d.get("averageSwimCadenceInStrokesPerMinute"),
    }.get(sport, d.get("averageRunningCadenceInStepsPerMinute"))
    return {
        "id": codice, "nome": d.get("activityName") or tipo, "tipo": tipo, "sport": sport,
        "inizio": quando.isoformat() if quando else None, "durata_s": durata, "distanza_m": distanza,
        "dislivello_m": _arrotonda(d.get("elevationGain")), "velocita_ms": velocita,
        "fc_media": _positivo(d.get("averageHR"), 0), "fc_max": _positivo(d.get("maxHR"), 0), "cadenza": _positivo(cadenza, 0),
        "potenza_w": _positivo(d.get("avgPower"), 0), "calorie": _positivo(d.get("calories"), 0),
        "_giorno": quando.date() if quando else None, "_record": (tipo_garmin or "").lower() not in analisi.SENZA_RECORD,
        "_soglia": _positivo(d.get("lactateThresholdBpm"), 0),
        "_dettagli": {
            "luogo": d.get("locationName") or None, "vo2max": _positivo(d.get("vO2MaxValue")),
            "effetto_aerobico": _arrotonda(d.get("aerobicTrainingEffect")), "effetto_anaerobico": _arrotonda(d.get("anaerobicTrainingEffect")),
            "potenza_norm_w": _positivo(d.get("normPower"), 0), "quota_min_m": _arrotonda(d.get("minElevation")),
            "quota_max_m": _arrotonda(d.get("maxElevation")), "temperatura_min": _arrotonda(d.get("minTemperature")),
            "temperatura_max": _arrotonda(d.get("maxTemperature")), "tempo_movimento_s": _positivo(d.get("movingDuration")),
        },
    }


def _firma(r: dict, byte: int) -> list:
    return [byte, r["sport"], r["_record"]]


def _leggi_storico(db: sqlite3.Connection) -> Storico:
    basi, presenti = [], set()
    for codice, inizio, testo in db.execute("SELECT id, inizio, dati_garmin FROM attivita"):
        presenti.add(codice)
        vista = _grezze.get(codice)
        if vista is None or vista[0] != testo:
            vista = _grezze[codice] = (testo, _base(codice, inizio, json.loads(testo)))
        basi.append(vista[1])
    for codice in _grezze.keys() - presenti:
        del _grezze[codice]

    # length() legge solo l'intestazione della riga, non la traccia intera.
    tracce = dict(db.execute("SELECT id, length(dati) FROM tracce WHERE stato = 'ok' AND dati IS NOT NULL"))
    salvati = {r[0] for r in db.execute("SELECT id FROM calcoli WHERE versione = ?", (analisi.VERSIONE,))}
    for codice in _calcoli.keys() - salvati:
        _calcoli.pop(codice, None)
    if salvati - _calcoli.keys():
        for codice, dati in db.execute("SELECT id, dati FROM calcoli WHERE versione = ?", (analisi.VERSIONE,)):
            if codice not in _calcoli:
                salvato = json.loads(dati)
                _calcoli[codice] = (salvato["firma"], _prepara_calcolo(salvato["calcolo"]))
    pronti, mancanti = {}, []
    for r in basi:
        if r["id"] in tracce:
            firma, calcolo = _calcoli.get(r["id"], (None, None))
            if firma == _firma(r, tracce[r["id"]]):
                pronti[r["id"]] = calcolo
            else:
                mancanti.append(r["id"])

    salute = defaultdict(dict)
    for giorno, fonte, testo in db.execute("SELECT giorno, fonte, dati_garmin FROM salute ORDER BY giorno"):
        dati = json.loads(testo)
        if isinstance(dati, list):
            dati = dati[-1] if dati else None
        if isinstance(dati, dict) and fonte in LETTORI:
            for campo, valore in LETTORI[fonte](dati).items():
                if valore is not None:
                    salute[giorno].setdefault(campo, valore)

    profilo = {r[0]: json.loads(r[1]) for r in db.execute("SELECT chiave, dati FROM profilo WHERE chiave IN ('zone_fc', 'impostazioni', 'soglie_misurate')")}
    basi.sort(key=lambda r: (r["inizio"] or "", r["id"]), reverse=True)
    soglie = analisi.soglie(
        profilo.get("zone_fc"), profilo.get("impostazioni"), [r["fc_max"] for r in basi if r["fc_max"]],
        [v["fc_riposo"] for v in list(salute.values())[-60:] if v.get("fc_riposo")],
        next((r["_soglia"] for r in basi if r["_soglia"]), None), profilo.get("soglie_misurate"),
    )
    attivita = []
    for r in basi:
        c = pronti.get(r["id"])
        attivita.append({
            **{k: v for k, v in r.items() if k[0] != "_"},
            "carico": analisi.carico(c["isto"] if c else None, r["fc_media"], r["durata_s"], soglie[r["sport"]]),
            "ha_traccia": r["id"] in tracce, "record": False, "miniatura": c["miniatura"] if c else None,
            "_giorno": r["_giorno"], "_dettagli": r["_dettagli"], "_record": r["_record"],
        })
    storico = Storico(attivita, pronti, mancanti, soglie, dict(salute))
    detentori = {v["attivita_id"] for sport in analisi.DISTANZE for v in tabella_record(storico, sport)}
    for r in attivita:
        r["record"] = r["id"] in detentori
    return storico


def _prepara_calcolo(c: dict) -> dict:
    return {**c, "celle": frozenset(c["celle"]) if c["celle"] else None}


def _attuale() -> Storico:
    global _storico, _versione_dati
    with _lucchetto:
        db = _connessione()
        # La versione si legge prima dei dati: se qualcuno scrive nel frattempo, la prossima richiesta rilegge.
        versione = db.execute("PRAGMA data_version").fetchone()[0]
        if _storico is None or versione != _versione_dati:
            db.execute("BEGIN")
            try:
                _storico = _leggi_storico(db)
            finally:
                db.execute("COMMIT")
            _versione_dati = versione
        return _storico


def _calcola(codici: Iterable[int], storico: Storico) -> None:
    """Calcola e salva. Chi arriva mentre un altro thread sta calcolando aspetta e trova il lavoro fatto."""
    global _versione_dati
    with _lucchetto_calcoli:
        righe, nuovi = [], {}
        for codice in codici:
            r = storico.per_id[codice]
            with archivio.database() as db:
                riga = db.execute("SELECT dati FROM tracce WHERE id = ? AND stato = 'ok'", (codice,)).fetchone()
            if riga is None or riga["dati"] is None:
                continue
            firma = _firma(r, len(riga["dati"]))
            if _calcoli.get(codice, (None,))[0] == firma:
                continue
            try:
                calcolo = analisi.calcola(archivio.spacchetta(riga["dati"]).get("flussi") or {}, r["sport"], r["_record"])
            except Exception:
                # Una traccia rovinata non deve bloccare le altre né essere ritentata per sempre.
                logging.exception("Traccia non calcolabile")
                calcolo = analisi.calcola({}, r["sport"])
            nuovi[codice] = (firma, _prepara_calcolo(calcolo))
            righe.append((codice, analisi.VERSIONE, json.dumps({"firma": firma, "calcolo": calcolo}, separators=(",", ":"))))
        if righe:
            with archivio.database() as db:
                db.executemany(
                    "INSERT INTO calcoli VALUES (?, ?, ?) ON CONFLICT(id) DO UPDATE SET versione = excluded.versione, dati = excluded.dati", righe
                )
        with _lucchetto:
            _calcoli.update(nuovi)
            _versione_dati = None  # la prossima lettura deve vederli


def _lavora() -> None:
    global _operaio
    try:
        while mancanti := (storico := _attuale()).mancanti:
            for i in range(0, len(mancanti), 25):
                _calcola(mancanti[i:i + 25], storico)
    except Exception:
        logging.exception("Calcoli interrotti")
    finally:
        with _sveglia:
            _operaio = None
            _sveglia.notify_all()


def storico(attesa: float | None = None) -> Storico:
    """Lo storico, dopo aver aspettato un poco i calcoli ancora da fare."""
    global _operaio
    attuale = _attuale()
    if not attuale.mancanti:
        return attuale
    fine = time.monotonic() + (ATTESA_CALCOLI if attesa is None else attesa)
    with _sveglia:
        if _operaio is None:
            _operaio = threading.Thread(target=_lavora, daemon=True, name="calcoli")
            _operaio.start()
        while _operaio is not None and (resta := fine - time.monotonic()) > 0:
            _sveglia.wait(resta)
    return _attuale()


# --- Dati di salute --------------------------------------------------------------

STATI_HRV = {"BALANCED": "Equilibrata", "UNBALANCED": "Non equilibrata", "LOW": "Bassa", "POOR": "Scarsa"}
CAMPI_SALUTE = ("sonno_s", "profondo_s", "leggero_s", "rem_s", "sveglio_s", "punteggio_sonno", "hrv_ms", "hrv_base_min", "hrv_base_max",
                "hrv_stato", "fc_riposo", "stress", "bb_max", "bb_min", "vo2max", "peso_kg", "passi")


def _in(d: object, *percorso: str) -> object:
    for chiave in percorso:
        d = d.get(chiave) if isinstance(d, dict) else None
    return d


def _non_negativo(v: object) -> float | None:
    v = _arrotonda(v)
    return v if v is not None and v >= 0 else None


def _giornaliero(d: dict) -> dict:
    return {
        "passi": _non_negativo(_in(d, "movement", "steps", "value")), "fc_riposo": _positivo(_in(d, "heartRate", "restingValue")),
        "stress": _non_negativo(_in(d, "stress", "avgLevel")), "bb_max": _non_negativo(_in(d, "bodyBattery", "maxValue")),
        "bb_min": _non_negativo(_in(d, "bodyBattery", "minValue")),
    }


def _sonno(d: dict) -> dict:
    d = d.get("dailySleepDTO") or d
    totale = _positivo(d.get("sleepTimeSeconds"))
    if totale is None:
        return {}
    return {
        "sonno_s": totale, "profondo_s": _non_negativo(d.get("deepSleepSeconds")), "leggero_s": _non_negativo(d.get("lightSleepSeconds")),
        "rem_s": _non_negativo(d.get("remSleepSeconds")), "sveglio_s": _non_negativo(d.get("awakeSleepSeconds")),
        "punteggio_sonno": _positivo(_in(d, "sleepScores", "overall", "value")),
    }


def _hrv(d: dict) -> dict:
    d = d.get("hrvSummary") or d
    return {
        "hrv_ms": _positivo(d.get("lastNightAvg")), "hrv_base_min": _positivo(_in(d, "baseline", "balancedLow")),
        "hrv_base_max": _positivo(_in(d, "baseline", "balancedUpper")), "hrv_stato": STATI_HRV.get(d.get("status")),
    }


def _body_battery(d: dict) -> dict:
    colonna = next((x.get("bodyBatteryValueDescriptorIndex") for x in d.get("bodyBatteryValueDescriptorDTOList") or []
                    if x.get("bodyBatteryValueDescriptorKey") == "bodyBatteryLevel"), 1)
    valori = [v for riga in d.get("bodyBatteryValuesArray") or [] if isinstance(riga, list) and len(riga) > colonna
              and (v := _non_negativo(riga[colonna])) is not None]
    return {"bb_max": max(valori), "bb_min": min(valori)} if valori else {}


def _vo2max(d: dict) -> dict:
    for chiave in ("generic", "cycling"):
        v = _positivo(_in(d, chiave, "vo2MaxPreciseValue")) or _positivo(_in(d, chiave, "vo2MaxValue"))
        if v:
            return {"vo2max": v}
    return {}


def _peso(d: dict) -> dict:
    v = _positivo(d.get("weight")) or _positivo(_in(d, "latestWeight", "weight"))
    # Garmin documenta chili ma in pratica usa i grammi.
    return {"peso_kg": round(v / 1000 if v and v > 1000 else v, 1)} if v else {}


LETTORI = {
    "giornaliero": _giornaliero, "sonno": _sonno, "hrv": _hrv, "body_battery": _body_battery,
    "stress": lambda d: {"stress": _non_negativo(_in(d, "values", "overallStressLevel") if "values" in d else d.get("overallStressLevel"))},
    "vo2max": _vo2max, "peso": _peso,
}


# --- Richieste: controlli --------------------------------------------------------

def _pubblica(r: dict, miniatura: bool = True) -> dict:
    return {k: v for k, v in r.items() if k[0] != "_" and (miniatura or k != "miniatura")}


def _scelta(valore: object, ammessi: Iterable[str], cosa: str) -> str:
    if valore not in ammessi:
        raise ErroreApp(tr("{} non valido. Scegli tra: {}.", cosa, ', '.join(ammessi)))
    return valore


def _sport_richiesto() -> str | None:
    v = request.args.get("sport")
    return None if v in (None, "", "tutti") else _scelta(v, SPORT, tr("Sport"))


def _giorni_richiesti() -> int:
    try:
        n = int(request.args.get("giorni", 90))
    except ValueError:
        n = 0
    if not 1 <= n <= 3660:
        raise ErroreApp(tr("Il numero di giorni deve essere tra 1 e 3660."))
    return n


def _data(v: object, cosa: str = "La data") -> date:
    try:
        return datetime.strptime(v, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        raise ErroreApp(tr("{} non è valida: serve anno-mese-giorno, per esempio 2026-05-31.", cosa)) from None


def _corpo() -> dict:
    corpo = request.get_json(silent=True)
    if not isinstance(corpo, dict):
        raise ErroreApp(tr("Dati mancanti o non leggibili."))
    return corpo


def _quantita(v: object, cosa: str, obbligatoria: bool = False) -> float | None:
    if v in (None, "") and not obbligatoria:
        return None
    n = numero(v)
    if n is None or not 0 < n <= 1e9:
        raise ErroreApp(tr("{} deve essere un numero maggiore di zero.", cosa))
    return n


# --- Attività ----------------------------------------------------------------------

@api.get("/attivita")
def attivita():
    s = storico()
    return jsonify(attivita=[_pubblica(r) for r in s.attivita], in_calcolo=len(s.mancanti))


@api.get("/attivita/<int:codice>")
def dettaglio(codice: int):
    s = _attuale()
    if codice not in s.per_id:
        abort(404)
    if codice in s.mancanti:
        _calcola([codice], s)
    s = storico(attesa=0)
    r = s.per_id.get(codice) or abort(404)
    indice = next(i for i, x in enumerate(s.attivita) if x["id"] == codice)
    flussi, giri = {}, []
    if r["ha_traccia"]:
        with archivio.database() as db:
            riga = db.execute("SELECT dati FROM tracce WHERE id = ? AND stato = 'ok'", (codice,)).fetchone()
        try:
            traccia = archivio.spacchetta(riga["dati"]) if riga and riga["dati"] else {}
            flussi, giri = analisi.ordina_tempo(traccia.get("flussi") or {}), traccia.get("giri") or []
        except Exception:
            logging.exception("Traccia illeggibile")
    c, soglie = s.calcoli.get(codice), s.soglie[r["sport"]]
    secondi = analisi.secondi_zone(c["isto"] if c else None, soglie["limiti"])
    gruppo = next((p for p in elenco_percorsi(s) if any(u["id"] == codice for u in p["uscite"])), None)
    return jsonify({
        **_pubblica(r), **r["_dettagli"], "flussi": analisi.riduci(flussi), "giri": giri,
        "km": analisi.parziali_km(flussi, r["sport"]),
        "zone_fc": [{**z, "secondi": x} for z, x in zip(analisi.intervalli_zone(soglie), secondi)] if secondi else None,
        "migliori": _migliori(s, r),
        "percorso": {k: gruppo[k] for k in ("id", "nome", "n")} if gruppo else None,
        "precedente": s.attivita[indice + 1]["id"] if indice + 1 < len(s.attivita) else None,
        "successiva": s.attivita[indice - 1]["id"] if indice else None,
    })


# --- Riepiloghi ----------------------------------------------------------------------

def _somma(righe: list[dict]) -> dict:
    """Somme dei valori presenti; `null` se ci sono attività ma nessuna ha quel dato."""
    totale: dict = {"n": len(righe)}
    for campo in ("durata_s", "distanza_m", "dislivello_m", "carico"):
        valori = [r[campo] for r in righe if r[campo] is not None]
        totale[campo] = round(sum(valori), 1) if valori or not righe else None
    return totale


def _tra(righe: list[dict], da: date, a: date) -> list[dict]:
    return [r for r in righe if r["_giorno"] and da <= r["_giorno"] <= a]


@api.get("/riepiloghi")
def riepiloghi():
    periodo, sport = _scelta(request.args.get("periodo", "settimana"), PERIODI, tr("Periodo")), _sport_richiesto()
    s, adesso = storico(), oggi()
    righe = [r for r in s.attivita if r["_giorno"] and r["_giorno"] <= adesso and (not sport or r["sport"] == sport)]
    per_periodo = defaultdict(list)
    for r in righe:
        per_periodo[analisi.inizio_periodo(r["_giorno"], periodo)].append(r)
    periodi, g = [], min(per_periodo, default=None)
    while g and g <= adesso:
        dopo, dentro = analisi.periodo_dopo(g, periodo), per_periodo.get(g, [])
        per_sport = defaultdict(list)
        for r in dentro:
            per_sport[r["sport"]].append(r)
        periodi.append({
            "inizio": g.isoformat(), "fine": (dopo - timedelta(days=1)).isoformat(), "etichetta": analisi.etichetta_periodo(g, periodo),
            **_somma(dentro), "per_sport": {k: _somma(per_sport[k]) for k in SPORT if k in per_sport},
        })
        g = dopo
    attuale, precedente, giorni = analisi.finestre_confronto(adesso, periodo)

    def finestra(da: date) -> dict:
        a = da + timedelta(days=giorni - 1)
        return {"inizio": da.isoformat(), "fine": a.isoformat(), **_somma(_tra(righe, da, a))}

    return jsonify(periodi=periodi, confronto={"attuale": finestra(attuale), "precedente": finestra(precedente), "giorni": giorni}, in_calcolo=len(s.mancanti))


# --- Record ----------------------------------------------------------------------------

def _tempi(s: Storico, sport: str) -> dict[str, list[tuple]]:
    """Per ogni distanza: (tempo, inizio, id, giorno) di ogni attività, dal più veloce."""
    def crea():
        tempi = defaultdict(list)
        for r in s.attivita:
            c = s.calcoli.get(r["id"])
            if c and r["sport"] == sport and r["_giorno"]:
                for distanza, tempo in c["migliori"].items():
                    tempi[distanza].append((tempo, r["inizio"], r["id"], r["_giorno"].isoformat()))
        return {k: sorted(v) for k, v in tempi.items()}
    return s.memo(("tempi", sport), crea)


def tabella_record(s: Storico, sport: str) -> list[dict]:
    def crea():
        tabella = []
        for distanza, etichetta, _ in analisi.DISTANZE[sport]:
            if distanza in analisi.NON_MOSTRATE:
                continue
            tempi = _tempi(s, sport).get(str(distanza))
            if not tempi:
                continue
            storia = []
            for tempo, _, codice, giorno in sorted(tempi, key=lambda x: (x[1], x[2])):
                if not storia or tempo < storia[-1]["tempo_s"]:
                    storia.append({"data": giorno, "tempo_s": tempo, "attivita_id": codice})
            tabella.append({"distanza_m": distanza, "etichetta": etichetta, **storia[-1], "storia": storia})
        return tabella
    return s.memo(("record", sport), crea)


def _migliori(s: Storico, r: dict) -> list[dict]:
    c, elenco = s.calcoli.get(r["id"]), []
    for distanza, etichetta, _ in analisi.DISTANZE.get(r["sport"], ()):
        if distanza in analisi.NON_MOSTRATE:
            continue
        tempo = c["migliori"].get(str(distanza)) if c else None
        if tempo is not None:
            posizione = 1 + sum(x[0] < tempo for x in _tempi(s, r["sport"]).get(str(distanza), ()))
            elenco.append({"distanza_m": distanza, "etichetta": etichetta, "tempo_s": tempo, "posizione": posizione})
    return elenco


def _curva(s: Storico, sport: str) -> list[dict]:
    migliori: dict[int, dict] = {}
    for r in reversed(s.attivita):
        c = s.calcoli.get(r["id"])
        if not c or r["sport"] != sport or not r["_giorno"]:
            continue
        for durata, watt in c["potenza"].items():
            d = int(durata)
            if d not in migliori or watt > migliori[d]["potenza_w"]:
                migliori[d] = {"durata_s": d, "potenza_w": watt, "attivita_id": r["id"], "data": r["_giorno"].isoformat()}
    return [migliori[d] for d in sorted(migliori)]


def _primati(s: Storico) -> list[dict]:
    voci = []
    for sport, nome in (("corsa", tr("Corsa")), ("bici", tr("Uscita in bici")), ("nuoto", tr("Nuotata")), ("cammino", tr("Camminata"))):
        for campo, testo, unita in (("distanza_m", tr("più lunga"), "m"), ("durata_s", tr("di maggior durata"), "s"), ("dislivello_m", tr("con più dislivello"), "m")):
            validi = [r for r in s.attivita if r["sport"] == sport and r[campo] and r["_giorno"]]
            if validi:
                r = max(validi, key=lambda x: x[campo])
                voci.append({"etichetta": tr("{} {}", nome, testo), "valore": r[campo], "unita": unita, "sport": sport,
                             "attivita_id": r["id"], "data": r["_giorno"].isoformat()})
    return voci


@api.get("/record")
def record():
    s = storico()
    adatte = [r for r in s.attivita if r["sport"] in analisi.DISTANZE]
    return jsonify(
        corsa=tabella_record(s, "corsa"), bici=tabella_record(s, "bici"),
        curva_potenza=s.memo("curva", lambda: {"corsa": _curva(s, "corsa"), "bici": _curva(s, "bici")}), primati=s.memo("primati", lambda: _primati(s)),
        copertura={"con_traccia": sum(r["ha_traccia"] for r in adatte), "totali": len(adatte)}, in_calcolo=len(s.mancanti),
    )


# --- Zone --------------------------------------------------------------------------------

@api.get("/zone")
def zone():
    giorni, sport = _giorni_richiesti(), _sport_richiesto()
    s, a = storico(), oggi()
    da = a - timedelta(days=giorni - 1)
    soglie = s.soglie[sport or "tutti"]
    totale, settimane = [0] * 5, {}
    g = analisi.inizio_periodo(da, "settimana")
    while g <= a:
        settimane[g] = [0] * 5
        g += timedelta(days=7)
    for r in _tra(s.attivita, da, a):
        c = s.calcoli.get(r["id"])
        if not c or (sport and r["sport"] != sport):
            continue
        # Ogni attività usa le zone del proprio sport, se in Garmin sono diverse.
        secondi = analisi.secondi_zone(c["isto"], s.soglie[r["sport"]]["limiti"])
        if secondi:
            settimana = settimane[analisi.inizio_periodo(r["_giorno"], "settimana")]
            for i, x in enumerate(secondi):
                totale[i] += x
                settimana[i] += x
    metodo = soglie["metodo"]
    if not sport and any(x["limiti"] != soglie["limiti"] for x in s.soglie.values()):
        metodo += tr(". Ogni attività è divisa con le zone del suo sport; i limiti mostrati sono quelli generali")
    return jsonify(
        zone=[{**z, "secondi": x} for z, x in zip(analisi.intervalli_zone(soglie), totale)], metodo=metodo,
        settimane=[{"inizio": k.isoformat(), "secondi": v} for k, v in settimane.items()],
        polarizzazione=analisi.polarizzazione(totale), in_calcolo=len(s.mancanti),
    )


# --- Forma ---------------------------------------------------------------------------------

def _carichi(s: Storico) -> dict[date, float | None]:
    """Carico per giorno con attività; None se nessuna di quelle attività ha un carico."""
    def crea():
        giorni: dict = {}
        for r in s.attivita:
            if r["_giorno"]:
                prima = giorni.get(r["_giorno"])
                giorni[r["_giorno"]] = prima if r["carico"] is None else round((prima or 0) + r["carico"], 1)
        return giorni
    return s.memo("carichi", crea)


def _carico_del(s: Storico, g: date) -> float | None:
    """0 nei giorni senza attività, null dove lo storico non arriva o il carico non è calcolabile."""
    carichi = _carichi(s)
    if g in carichi:
        return carichi[g]
    return 0 if carichi and min(carichi) <= g <= oggi() else None


def _forma(s: Storico) -> dict:
    a, carichi = oggi(), _carichi(s)
    passati = [g for g in carichi if g <= a]
    soglia = s.soglie["tutti"]
    comune = {
        "copertura": {"con_carico": sum(r["carico"] is not None for r in s.attivita), "totali": len(s.attivita)},
        "soglia": {"fc": soglia["fc"], "origine": soglia["origine"]}, "in_calcolo": len(s.mancanti),
    }
    if all(carichi[g] is None for g in passati):
        return {"giorni": [], "oggi": {"ctl": None, "atl": None, "tsb": None, "stato": None, "variazione_ctl_7g": None}, "proiezione": [], **comune}
    inizio = min(passati)
    date_ = [inizio + timedelta(days=i) for i in range((a - inizio).days + 1)]
    valori = analisi.andamento_forma([carichi.get(g) or 0 for g in date_])
    ctl, atl, tsb = valori[-1]
    futuro = analisi.andamento_forma([0] * 14, ctl, atl)

    def voce(g: date, v: tuple) -> dict:
        return {"data": g.isoformat(), "ctl": round(v[0], 1), "atl": round(v[1], 1), "tsb": round(v[2], 1)}

    return {
        "giorni": [{**voce(g, v), "carico": carichi.get(g, 0)} for g, v in zip(date_, valori)],
        "oggi": {"ctl": round(ctl, 1), "atl": round(atl, 1), "tsb": round(tsb, 1), "stato": analisi.stato_forma(tsb, len(date_)),
                 "variazione_ctl_7g": round(ctl - valori[-8][0], 1) if len(valori) > 7 else None},
        "proiezione": [voce(a + timedelta(days=i + 1), v) for i, v in enumerate(futuro)], **comune,
    }


@api.get("/forma")
def forma():
    s = storico()
    return jsonify(s.memo(("forma", oggi()), lambda: _forma(s)))


# --- Recupero ---------------------------------------------------------------------------------

@api.get("/recupero")
def recupero():
    giorni = _giorni_richiesti()
    s, a = storico(), oggi()

    def voce(g: date) -> dict:
        dati = s.salute.get(g.isoformat(), {})
        return {"data": g.isoformat(), **{k: dati.get(k) for k in CAMPI_SALUTE}, "carico": _carico_del(s, g)}

    recenti = [voce(a - timedelta(days=i)) for i in range(35)]

    def media(campo: str, righe: list[dict], minimo: int) -> float | None:
        valori = [r[campo] for r in righe if r[campo] is not None]
        return round(mean(valori), 1) if len(valori) >= minimo else None

    medie = {}
    for campo in (*CAMPI_SALUTE, "carico"):
        if campo != "hrv_stato":
            rara = campo in ("peso_kg", "vo2max")
            medie[campo] = {"ultimi7": media(campo, recenti[:7], 1 if rara else 3), "precedenti28": media(campo, recenti[7:], 1 if rara else 7)}
    return jsonify(giorni=[voce(a - timedelta(days=i)) for i in range(giorni - 1, -1, -1)], medie=medie)


# --- Calendario, piani e obiettivi ---------------------------------------------------------------

@api.get("/calendario")
def calendario():
    mese = oggi().replace(day=1)
    da = _data(request.args["da"]) if request.args.get("da") else mese
    a = _data(request.args["a"]) if request.args.get("a") else analisi.periodo_dopo(da, "mese") - timedelta(days=1)
    if a < da:
        raise ErroreApp(tr("La data finale viene prima di quella iniziale."))
    s = storico()
    righe = _tra(s.attivita, da, a)
    with archivio.database() as db:
        piani = [lingua.rileggi_piano(r) for r in db.execute("SELECT * FROM pianificati WHERE data BETWEEN ? AND ? ORDER BY data, id", (da.isoformat(), a.isoformat()))]
    # Ogni attività completa un solo piano; prima si abbinano i piani con uno sport preciso.
    libere = list(reversed(righe))
    for p in sorted(piani, key=lambda p: p["sport"] == "tutti"):
        svolta = next((r for r in libere if r["_giorno"].isoformat() == p["data"] and p["sport"] in ("tutti", r["sport"])), None)
        p["svolta_id"] = svolta["id"] if svolta else None
        if svolta:
            libere.remove(svolta)
    return jsonify(attivita=[_pubblica(r, miniatura=False) for r in righe], pianificati=piani, in_calcolo=len(s.mancanti))


def _elimina(tabella: str, codice: int):
    with archivio.database() as db:
        if not db.execute(f"DELETE FROM {tabella} WHERE id = ?", (codice,)).rowcount:
            abort(404)
    return jsonify(ok=True)


@api.post("/pianificati")
def nuovo_piano():
    c = _corpo()
    titolo, note = c.get("titolo"), c.get("note")
    if not isinstance(titolo, str) or not titolo.strip():
        raise ErroreApp(tr("Scrivi un titolo per l'allenamento."))
    if note is not None and not isinstance(note, str):
        raise ErroreApp(tr("Le note devono essere un testo."))
    if len(titolo) > 200 or len(note or "") > 2000:
        raise ErroreApp(tr("Il testo è troppo lungo."))
    piano = {
        "data": _data(c.get("data")).isoformat(), "sport": _scelta(c.get("sport"), (*SPORT, "tutti"), tr("Sport")), "titolo": titolo.strip(),
        "durata_s": _quantita(c.get("durata_s"), tr("La durata")), "distanza_m": _quantita(c.get("distanza_m"), tr("La distanza")),
        "note": (note or "").strip() or None,
    }
    with archivio.database() as db:
        codice = db.execute("INSERT INTO pianificati(data, sport, titolo, durata_s, distanza_m, note) VALUES (?,?,?,?,?,?)", tuple(piano.values())).lastrowid
    return jsonify(id=codice, **piano)


@api.delete("/pianificati/<int:codice>")
def elimina_piano(codice: int):
    return _elimina("pianificati", codice)


@api.get("/obiettivi")
def obiettivi():
    s, a = storico(), oggi()
    with archivio.database() as db:
        elenco = [dict(r) for r in db.execute("SELECT id, sport, metrica, periodo, valore FROM obiettivi ORDER BY id")]
    for o in elenco:
        da = analisi.inizio_periodo(a, o["periodo"])
        righe = [r for r in _tra(s.attivita, da, a) if o["sport"] in ("tutti", r["sport"])]
        o["attuale"] = len(righe) if o["metrica"] == "uscite" else round(sum(r[o["metrica"]] or 0 for r in righe), 1)
        o["quota_tempo"] = round(((a - da).days + 1) / (analisi.periodo_dopo(da, o["periodo"]) - da).days, 3)
    return jsonify(obiettivi=elenco)


@api.post("/obiettivi")
def nuovo_obiettivo():
    c = _corpo()
    o = {
        "sport": _scelta(c.get("sport"), (*SPORT, "tutti"), tr("Sport")), "metrica": _scelta(c.get("metrica"), METRICHE, tr("Tipo di obiettivo")),
        "periodo": _scelta(c.get("periodo"), PERIODI, tr("Periodo")), "valore": _quantita(c.get("valore"), tr("Il valore"), obbligatoria=True),
    }
    if o["metrica"] == "uscite" and o["valore"] != int(o["valore"]):
        raise ErroreApp(tr("Il numero di uscite deve essere intero."))
    with archivio.database() as db:
        codice = db.execute("INSERT INTO obiettivi(sport, metrica, periodo, valore) VALUES (?,?,?,?)", tuple(o.values())).lastrowid
    return jsonify(id=codice, **o)


@api.delete("/obiettivi/<int:codice>")
def elimina_obiettivo(codice: int):
    return _elimina("obiettivi", codice)


# --- Mappe -------------------------------------------------------------------------------------------

@api.get("/mappa_calore")
def mappa_calore():
    sport, s = _sport_richiesto(), storico()
    return jsonify(tracce=[
        {"id": r["id"], "sport": r["sport"], "data": r["_giorno"].isoformat() if r["_giorno"] else None, "punti": s.calcoli[r["id"]]["linea"]}
        for r in s.attivita if (not sport or r["sport"] == sport) and r["id"] in s.calcoli and s.calcoli[r["id"]]["linea"]
    ], in_calcolo=len(s.mancanti))


def elenco_percorsi(s: Storico) -> list[dict]:
    def crea():
        uscite = [
            {"id": r["id"], "sport": r["sport"], "distanza_m": r["distanza_m"], "r": r, "partenza": c["partenza"], "celle": c["celle"]}
            for r in reversed(s.attivita) if r["distanza_m"] and r["_giorno"] and (c := s.calcoli.get(r["id"])) and c["celle"]
        ]
        percorsi = []
        for g in analisi.raggruppa_percorsi(uscite):
            if len(g) < 2:
                continue
            dislivelli = [u["r"]["dislivello_m"] for u in g if u["r"]["dislivello_m"] is not None]
            percorsi.append({
                "id": g[0]["id"], "nome": Counter(u["r"]["nome"] for u in g).most_common(1)[0][0], "sport": g[0]["sport"], "n": len(g),
                "distanza_m": round(median(u["distanza_m"] for u in g), 1), "dislivello_m": round(median(dislivelli), 1) if dislivelli else None,
                "punti": s.calcoli[g[-1]["id"]]["linea"],
                "uscite": [{"id": u["id"], "data": u["r"]["_giorno"].isoformat(), "tempo_s": u["r"]["durata_s"],
                            "velocita_ms": u["r"]["velocita_ms"], "fc_media": u["r"]["fc_media"]} for u in g],
            })
        return sorted(percorsi, key=lambda p: -p["n"])
    return s.memo("percorsi", crea)


@api.get("/percorsi")
def percorsi():
    s = storico()
    return jsonify(percorsi=elenco_percorsi(s), in_calcolo=len(s.mancanti))


@api.get("/spiegazioni")
def spiegazioni():
    return jsonify(analisi.SPIEGAZIONI)
