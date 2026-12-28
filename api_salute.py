"""API dell'assistente per la salute: legge i giorni di Garmin, chiama `salute`, salva azioni, segni e scelte.

Tutto resta nel database locale. Le decisioni sull'allenamento sono del coach: qui si leggono e si rispettano.
"""

from __future__ import annotations

import json
import sqlite3
from collections import defaultdict
from datetime import date, datetime, timedelta

from flask import Blueprint, abort, jsonify

import api_analisi
import api_coach
import archivio
import coach
import lingua
import salute
from analisi import numero
from api_analisi import _corpo, _data, _in, storico
from archivio import ErroreApp
from fonti_salute import FONTI, SOLIDITA
from lingua import tr
from salute import SPIEGAZIONI  # noqa: F401  (la legge server.py)

api = Blueprint("salute", __name__)

RISPOSTE, ESCLUSI = "salute_risposte", "salute_esclusi"
TABELLE = """
CREATE TABLE IF NOT EXISTS salute_azioni (
    id INTEGER PRIMARY KEY AUTOINCREMENT, chiave TEXT NOT NULL, livello INTEGER NOT NULL, azione TEXT NOT NULL,
    base REAL, iniziata TEXT NOT NULL, finita TEXT, stato TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS salute_diario (
    azione_id INTEGER NOT NULL, giorno TEXT NOT NULL, fatto INTEGER NOT NULL, PRIMARY KEY (azione_id, giorno));
"""


# --- Lettura dei giorni -----------------------------------------------------------------------

def _positivo(v: object) -> float | None:
    v = numero(v)
    return v if v is not None and v > 0 else None


def _zero(v: object) -> float | None:
    v = numero(v)
    return v if v is not None and v >= 0 else None


def _istante(v: object) -> datetime | None:
    """Garmin scrive l'ora locale in millisecondi (anche come testo) o in formato ISO."""
    try:
        if isinstance(v, str) and not v.strip().lstrip("-").isdecimal():
            return datetime.fromisoformat(v.strip().rstrip("Z")).replace(tzinfo=None)
        return datetime(1970, 1, 1) + timedelta(milliseconds=int(v)) if v is not None else None
    except (TypeError, ValueError, OverflowError):
        return None


def _notte(giorno: date, d: dict) -> dict:
    d = d.get("dailySleepDTO") or d
    esito = {k: _zero(d.get(c)) for k, c in (("sonno_s", "sleepTimeSeconds"), ("profondo_s", "deepSleepSeconds"), ("leggero_s", "lightSleepSeconds"), ("rem_s", "remSleepSeconds"),
                                            ("sveglio_s", "awakeSleepSeconds"), ("pisolini_s", "napTimeSeconds"), ("risvegli", "awakeCount"))}
    if not esito["sonno_s"]:
        return {}
    esito["spo2"], esito["respiro"] = _positivo(d.get("averageSpO2Value")), _positivo(d.get("averageRespirationValue"))
    inizio, fine = _istante(d.get("sleepStartTimestampLocal")), _istante(d.get("sleepEndTimestampLocal"))
    if inizio and fine:
        zero = datetime.combine(giorno, datetime.min.time())
        a, b = (inizio - zero).total_seconds() / 60, (fine - zero).total_seconds() / 60
        # Una finestra impossibile (fuso orario, dati rotti) falserebbe gli orari: meglio niente.
        if -720 <= a < b <= 1080 and 120 <= b - a <= 960:
            esito["inizio_min"], esito["fine_min"] = a, b
    return esito


def _giornaliero(d: dict) -> dict:
    s = d.get("stress") or {}
    ms = {k: _zero(s.get(c)) for k, c in (("riposo", "restDurationInMillis"), ("basso", "lowStressDurationInMillis"), ("medio", "mediumStressDurationInMillis"), ("alto", "highStressDurationInMillis"))}
    noti = [v for v in ms.values() if v is not None]
    return {
        "passi": _positivo(_in(d, "movement", "steps", "value")), "piani": _zero(_in(d, "movement", "floorsAscended", "value")),
        "min_moderati": _zero(_in(d, "intensityMinutes", "moderate")), "min_vigorosi": _zero(_in(d, "intensityMinutes", "vigorous")),
        "kcal_attive": _positivo(_in(d, "calories", "burnedActive")), "fc_riposo": _positivo(_in(d, "heartRate", "restingValue")), "stress": _positivo(s.get("avgLevel")),
        "stress_medio_s": ms["medio"] / 1000 if ms["medio"] is not None else None, "stress_alto_s": ms["alto"] / 1000 if ms["alto"] is not None else None,
        "stress_totale_s": sum(noti) / 1000 if noti and sum(noti) else None, "bb_max": _zero(_in(d, "bodyBattery", "maxValue")), "bb_min": _zero(_in(d, "bodyBattery", "minValue")),
    }


def _stress(d: dict) -> dict:
    v = d.get("values") or d
    noti = [x for k in ("rest", "low", "medium", "high") if (x := _zero(v.get(f"{k}StressDuration"))) is not None]
    return {"stress": _positivo(v.get("overallStressLevel")), "stress_medio_s": _zero(v.get("mediumStressDuration")), "stress_alto_s": _zero(v.get("highStressDuration")), "stress_totale_s": sum(noti) or None}


def _hrv(d: dict) -> dict:
    d = d.get("hrvSummary") or d
    return {"hrv_ms": _positivo(d.get("lastNightAvg")), "hrv_base_min": _positivo(_in(d, "baseline", "balancedLow")), "hrv_base_max": _positivo(_in(d, "baseline", "balancedUpper"))}


def _peso(d: dict) -> dict:
    grasso = _positivo(d.get("bodyFat"))
    return {**api_analisi._peso(d), "grasso_pct": grasso}


LETTORI = {"giornaliero": lambda g, d: _giornaliero(d), "sonno": _notte, "hrv": lambda g, d: _hrv(d), "stress": lambda g, d: _stress(d), "peso": lambda g, d: _peso(d)}


def leggi_giorni(db: sqlite3.Connection) -> dict[date, dict]:
    giorni: dict[date, dict] = defaultdict(dict)
    segni = ",".join("?" * len(LETTORI))
    for giorno, fonte, testo in db.execute(f"SELECT giorno, fonte, dati_garmin FROM salute WHERE fonte IN ({segni}) ORDER BY giorno, fonte", tuple(LETTORI)):
        dati = json.loads(testo)
        if isinstance(dati, list):
            dati = dati[-1] if dati else None
        if not isinstance(dati, dict):
            continue
        g = date.fromisoformat(giorno)
        for campo, v in LETTORI[fonte](g, dati).items():
            if v is not None:
                giorni[g].setdefault(campo, v)
    return dict(giorni)


# --- Scelte e azioni salvate --------------------------------------------------------------------

def _prepara(db: sqlite3.Connection) -> None:
    db.executescript(TABELLE)


def _leggi_azione(testo: str) -> dict:
    a = json.loads(testo)
    scritta = a.pop("lingua", "it")
    return {**a, **{k: lingua.rileggi(a[k], scritta) for k in ("titolo", "come") if a.get(k)}}


def _scrivi_azione(a: dict) -> str:
    return json.dumps({**a, "lingua": lingua.attuale()}, ensure_ascii=False)


def _leggi_azioni(db: sqlite3.Connection) -> tuple[list[dict], dict]:
    azioni = [{**dict(r), "azione": _leggi_azione(r["azione"]), "iniziata": date.fromisoformat(r["iniziata"]), "finita": date.fromisoformat(r["finita"]) if r["finita"] else None}
              for r in db.execute("SELECT * FROM salute_azioni ORDER BY iniziata, id")]
    segni: dict = defaultdict(dict)
    for r in db.execute("SELECT * FROM salute_diario"):
        segni[r["azione_id"]][date.fromisoformat(r["giorno"])] = bool(r["fatto"])
    return azioni, segni


def _guida(db: sqlite3.Connection, s: api_analisi.Storico, esclusi: list) -> dict:
    """Ciò che dice il coach oggi. I segnali su HRV, battito e sonno sono i suoi: una sola voce in tutta l'app."""
    d = api_coach._dati(db, s)
    p = coach.piano(d, coach.lunedi_di(d["oggi"]))
    via = {c for g in esclusi for c in {"cuore": ("hrv", "fc_riposo"), "sonno": ("sonno",), "attivita": ("tsb", "ieri")}.get(g, ())}
    return {"consiglio": p["oggi"]["consiglio"], "titolo": p["oggi"]["titolo"], "perche": p["oggi"]["perche"], "fermo": p["settimana"].get("fermo"), "serve_medico": bool(d["regole"] and d["regole"].get("serve_medico")), "tipo": p["settimana"]["tipo"], "riposa": coach.allarmi(coach.segnali(d), True) >= 3,
            "segnali": [{k: x[k] for k in ("chiave", "stato", "testo")} for x in p["segnali"] if x["chiave"] not in via]}


def _contesto() -> dict:
    s = storico()
    with archivio.database() as db:
        _prepara(db)
        esclusi = [g for g in (api_coach._profilo(db, ESCLUSI) or []) if g in salute.GRUPPI]
        risposte = api_coach._profilo(db, RISPOSTE) or {}
        giorni = s.memo("salute_giorni", lambda: leggi_giorni(db))
        azioni, segni = _leggi_azioni(db)
        guida = _guida(db, s, esclusi)
    p = salute.Periodo(giorni, api_coach._attivita(s), api_analisi.oggi(), esclusi)
    righe = salute.piano(azioni, segni, p, guida)
    imparato = salute.impara(righe)
    attive = {a["chiave"] for a in azioni if a["stato"] == "attiva"}
    return {"s": s, "p": p, "azioni": azioni, "piano": righe, "imparato": imparato, "guida": guida, "risposte": risposte, "esclusi": esclusi, "opp": salute.opportunita(p, risposte, imparato, attive, guida)}


@api.get("/salute")
def leggi():
    c = _contesto()
    p = c["p"]
    trovate, provate = salute.scoperte(p)
    return jsonify(
        oggi=p.oggi.isoformat(), giorni_totali=sum(1 for x in p.giorni.values() if x), quadro=salute.quadro(p, c["opp"]), guida=c["guida"], attenzioni=salute.attenzioni(p),
        giornata=salute.giornata(p), abitudini=[salute.abitudine(p, m) for m in salute.METRICHE if m != "scarto_sveglia"], settimana_tipo=salute.settimana_tipo(p), minuti=salute.minuti_settimana(p),
        scoperte=trovate, relazioni_provate=provate, opportunita=c["opp"], piano=[r for r in c["piano"] if r["stato"] == "attiva"], concluse=[r for r in reversed(c["piano"]) if r["stato"] != "attiva"],
        imparato=[{"chiave": k, "titolo": salute.CATALOGO[k]["titolo"], **v} for k, v in c["imparato"].items()],
        domande=salute.DOMANDE, risposte=c["risposte"], copertura=salute.copertura(p), non_disponibili=salute.NON_DISPONIBILI, gruppi=[{"chiave": k, "nome": v[0], "usato": k not in c["esclusi"]} for k, v in salute.GRUPPI.items()],
        fonti=FONTI, solidita=SOLIDITA, usi={f: [v["titolo"] for v in salute.CATALOGO.values() if f in v["fonti"]] for f in FONTI}, massimo_azioni=salute.AZIONI_INSIEME, in_calcolo=len(c["s"].mancanti),
    )


# --- Scritture -------------------------------------------------------------------------------------

def _una(db: sqlite3.Connection, codice: int) -> dict:
    return next((a for a in _leggi_azioni(db)[0] if a["id"] == codice), None) or abort(404)


@api.post("/salute/azioni")
def inizia():
    chiave = _corpo().get("chiave")
    c = _contesto()
    scelta = next((r for r in [*c["opp"]["principali"], *c["opp"]["altre"], *c["opp"]["in_corso"]] if r["chiave"] == chiave), None)
    if scelta is None or scelta["azione"] is None:
        raise ErroreApp(tr("Questa azione non è disponibile adesso."))
    if scelta["sospesa"]:
        raise ErroreApp(scelta["sospesa"])
    base = salute.osserva(c["p"], c["risposte"])[0][chiave].get("base")
    with archivio.database() as db:
        db.execute("BEGIN IMMEDIATE")
        attive = [a for a in _leggi_azioni(db)[0] if a["stato"] == "attiva"]
        if any(a["chiave"] == chiave for a in attive):
            raise ErroreApp(tr("Questa azione è già nel tuo piano."))
        if len(attive) >= salute.AZIONI_INSIEME:
            raise ErroreApp(tr("Hai già {} azioni in corso. Una o due abitudini alla volta si mantengono meglio, e si capisce quale funziona: chiudine una prima.", salute.AZIONI_INSIEME))
        codice = db.execute("INSERT INTO salute_azioni (chiave, livello, azione, base, iniziata, stato) VALUES (?, 0, ?, ?, ?, 'attiva')",
                            (chiave, _scrivi_azione(scelta["azione"]), base, c["p"].oggi.isoformat())).lastrowid
    return jsonify(id=codice)


@api.patch("/salute/azioni/<int:codice>")
def cambia(codice: int):
    x, c = _corpo(), _contesto()
    with archivio.database() as db:
        db.execute("BEGIN IMMEDIATE")
        a = _una(db, codice)
        if x.get("chiudi") is True:
            db.execute("UPDATE salute_azioni SET stato = 'chiusa', finita = ? WHERE id = ? AND stato = 'attiva'", (c["p"].oggi.isoformat(), codice))
        elif x.get("giorni") is not None:
            giorni = api_coach._interi(x["giorni"], tr("Scegli almeno un giorno."))
            azione = {**a["azione"], "giorni": giorni, "volte": len(giorni)}
            db.execute("UPDATE salute_azioni SET azione = ? WHERE id = ?", (_scrivi_azione(azione), codice))
        elif x.get("gradino") in (-1, 1):
            livello, nuova = a["livello"] + x["gradino"], salute.gradino(a, x["gradino"], c["p"])
            if a["stato"] != "attiva" or nuova is None:
                raise ErroreApp(tr("Più di così non si può cambiare."))
            nuova["giorni"] = salute._giorni_adatti(a["chiave"], nuova["volte"], c["p"])
            # Il gradino nuovo è un'azione nuova: il suo «prima e dopo» non si mescola con quello vecchio.
            db.execute("UPDATE salute_azioni SET stato = 'chiusa', finita = ? WHERE id = ?", (c["p"].oggi.isoformat(), codice))
            codice = db.execute("INSERT INTO salute_azioni (chiave, livello, azione, base, iniziata, stato) VALUES (?, ?, ?, ?, ?, 'attiva')",
                                (a["chiave"], livello, _scrivi_azione(nuova), a["base"], c["p"].oggi.isoformat())).lastrowid
        else:
            raise ErroreApp(tr("Richiesta non valida."))
    return jsonify(id=codice)


@api.delete("/salute/azioni/<int:codice>")
def cancella(codice: int):
    with archivio.database() as db:
        _prepara(db)
        db.execute("DELETE FROM salute_diario WHERE azione_id = ?", (codice,))
        db.execute("DELETE FROM salute_azioni WHERE id = ?", (codice,))
    return jsonify(ok=True)


@api.put("/salute/diario")
def segna():
    x = _corpo()
    giorno, fatto = _data(x.get("giorno"), tr("Il giorno")), x.get("fatto")
    if fatto not in (True, False, None):
        raise ErroreApp(tr("Richiesta non valida."))
    with archivio.database() as db:
        _prepara(db)
        a = _una(db, int(numero(x.get("azione")) or 0))
        if not a["iniziata"] <= giorno <= min(api_analisi.oggi(), a["finita"] or date.max):
            raise ErroreApp(tr("Si possono segnare solo i giorni dall'inizio dell'azione fino a oggi."))
        if fatto is None:
            db.execute("DELETE FROM salute_diario WHERE azione_id = ? AND giorno = ?", (a["id"], giorno.isoformat()))
        else:
            db.execute("INSERT INTO salute_diario VALUES (?,?,?) ON CONFLICT(azione_id, giorno) DO UPDATE SET fatto = excluded.fatto", (a["id"], giorno.isoformat(), int(fatto)))
    return jsonify(ok=True)


@api.put("/salute/risposte")
def rispondi():
    ammesse = {d["chiave"]: {s[0] for s in d["scelte"]} for d in salute.DOMANDE}
    x = _corpo()
    if any(k not in ammesse or (v is not None and v not in ammesse[k]) for k, v in x.items()):
        raise ErroreApp(tr("Risposta non valida."))
    with archivio.database() as db:
        db.execute("BEGIN IMMEDIATE")
        nuove = {k: v for k, v in {**(api_coach._profilo(db, RISPOSTE) or {}), **x}.items() if v is not None}
        api_coach._salva(db, RISPOSTE, nuove)
    return jsonify(risposte=nuove)


@api.put("/salute/dati")
def scegli_dati():
    esclusi = _corpo().get("esclusi")
    if not isinstance(esclusi, list) or any(g not in salute.GRUPPI for g in esclusi):
        raise ErroreApp(tr("Richiesta non valida."))
    archivio.salva_profilo(ESCLUSI, sorted(set(esclusi)))
    return jsonify(ok=True)


@api.delete("/salute/tutto")
def dimentica():
    """Cancella ciò che è stato scritto in questa sezione. I dati scaricati da Garmin restano alle altre pagine."""
    with archivio.database() as db:
        _prepara(db)
        db.execute("DELETE FROM salute_diario")
        db.execute("DELETE FROM salute_azioni")
        db.execute("DELETE FROM profilo WHERE chiave IN (?, ?)", (RISPOSTE, ESCLUSI))
    return jsonify(ok=True)
