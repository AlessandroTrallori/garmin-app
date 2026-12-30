"""API di verdetto dopo un allenamento e test della soglia."""

from __future__ import annotations

import logging
import sqlite3
from datetime import date, timedelta

from flask import Blueprint, abort, jsonify

import analisi
import api_analisi
import archivio
import coach
import lingua
import verdetto
from api_analisi import _corpo, storico
from archivio import ErroreApp
from lingua import tr

api = Blueprint("verdetto", __name__)

# Nel profilo: `coach_inviate` = {chiave: seduta} mandate all'orologio; `coach_confronti` = {id attività: seduta proposta quel
# giorno}, fissata al primo confronto perché le proposte cambiano; `soglie_misurate` = {sport: {fc, data, attivita_id}}.
INVIATE, CONFRONTI, MISURATE = "coach_inviate", "coach_confronti", "soglie_misurate"
GIORNI_CONFRONTO, MEMORIA, SPORT_TEST = 7, 400, ("corsa", "bici")

SPIEGAZIONI = {
    "verdetto": analisi._s("Com'è andata", "La seduta prevista accanto a quella fatta.",
        "I tratti si riconoscono dai giri dell'orologio, uno per passo. Per ogni tratto intenso il battito medio, senza i primi 90 secondi, si confronta con i limiti della seduta, con 3 battiti di tolleranza. Sotto l'80% del previsto la seduta è accorciata. Un'uscita facile riesce se il battito sta oltre il limite per meno del 20% del tempo.",
        "Giri e battito della registrazione; la seduta dal calendario, da quella mandata all'orologio o dalla proposta del coach di quel giorno.",
        "Nei tratti sotto i 5 minuti il battito sale in ritardo e un valore basso non si giudica. Le soglie del 20% e dell'80% sono scelte prudenti di questa app, non misure di laboratorio."),
    "soglia": analisi._s("Soglia", "Il battito più alto che si riesce a reggere per circa un'ora.",
        "Se non la misuri, vale quella di Garmin oppure una stima. Nel test: 30 minuti al ritmo più alto che si riesce a tenere costante, da soli; la soglia è il battito medio degli ultimi 20 minuti.",
        "Il battito della registrazione del test. Una fascia toracica è più precisa del polso.",
        "In uno studio su 27 tra podisti e triatleti il battito del test non era diverso in media da quello di laboratorio, con un errore tipico di circa 8 battiti (McGehee e altri, 2005). Cambia da uno sport all'altro. Le zone restano quelle di Garmin; cambiano il carico e i battiti delle sedute a soglia e a ritmo gara."),
}


def _profilo(db: sqlite3.Connection, chiave: str) -> dict:
    from api_coach import _profilo as leggi
    x = leggi(db, chiave)
    return x if isinstance(x, dict) else {}


def _salva(db: sqlite3.Connection, chiave: str, dati: object) -> None:
    from api_coach import _salva as scrivi
    scrivi(db, chiave, dati)


def istantanea(s: dict) -> dict:
    """La seduta senza la scheda, che non serve al confronto."""
    return {**{k: v for k, v in s.items() if k != "scheda"}, "lingua": lingua.attuale()}


def ricorda_inviate(sedute: list[dict], nel_piano: set[str], da: date, a: date) -> None:
    """Le sedute mandate all'orologio: ciò che c'è al polso è ciò con cui si confronta. Quelle tolte dal piano si tolgono."""
    with archivio.database() as db:
        db.execute("BEGIN IMMEDIATE")
        limite = (api_analisi.oggi() - timedelta(days=MEMORIA)).isoformat()
        viste = {k: v for k, v in _profilo(db, INVIATE).items() if v["data"] >= limite and not (da.isoformat() <= v["data"] <= a.isoformat() and k not in nel_piano)}
        _salva(db, INVIATE, viste | {s["chiave"]: istantanea(s) for s in sedute})


def previste(db: sqlite3.Connection, attivita: list[dict], piani: list[dict], istantanee: dict[int, dict]) -> dict[int, tuple[dict, str]]:
    """{id attività: (seduta prevista, da dove viene)}. Il calendario vince sull'orologio, l'orologio sulle proposte."""
    def rileggi(x: dict) -> dict:
        return lingua.rileggi(x, x.get("lingua", "it"))

    per_id, esito = {r["id"]: r for r in attivita}, {}
    for codice, seduta in _profilo(db, CONFRONTI).items():
        if int(codice) in per_id:
            esito[int(codice)] = (rileggi(seduta), "proposta")
    for seduta in _profilo(db, INVIATE).values():
        qui = [r for r in attivita if r["giorno"].isoformat() == seduta["data"] and r["sport"] == seduta["sport"] and r["durata_s"]]
        if qui:
            r = min(qui, key=lambda r: abs(r["durata_s"] - seduta["durata_s"]))
            esito[r["id"]] = (rileggi(seduta), "orologio")
    for p, r in coach.abbina(piani, attivita).items():
        if p in istantanee:
            esito[r["id"]] = (istantanee[p], "calendario")
    return esito


def _traccia(db: sqlite3.Connection, codice: int) -> tuple[dict, list]:
    riga = db.execute("SELECT dati FROM tracce WHERE id = ? AND stato = 'ok'", (codice,)).fetchone()
    try:
        x = archivio.spacchetta(riga["dati"]) if riga and riga["dati"] else {}
        return analisi.ordina_tempo(x.get("flussi") or {}), x.get("giri") or []
    except Exception:
        logging.exception("Traccia illeggibile")
        return {"t": []}, []


def giudica(db: sqlite3.Connection, s: api_analisi.Storico, r: dict, seduta: dict) -> dict | None:
    """Il verdetto, calcolato una volta sola finché i dati non cambiano."""
    def crea() -> dict | None:
        flussi, giri = _traccia(db, r["id"])
        c = s.calcoli.get(r["id"])
        return verdetto.giudica(seduta, r, flussi, giri, c["isto"] if c else None, analisi.intervalli_zone(s.soglie[r["sport"]]))
    return s.memo(("verdetto", r["id"], seduta["chiave"], seduta["durata_s"], seduta.get("formato"), lingua.attuale()), crea)


def recenti(db: sqlite3.Connection, s: api_analisi.Storico, attivita: list[dict], piani: list[dict], istantanee: dict[int, dict], oggi: date) -> list[dict]:
    """I verdetti delle sedute intense delle ultime quattro settimane: li usa il piano. Un test non è una seduta da reggere."""
    ultime = [r for r in attivita if 0 <= (oggi - r["giorno"]).days <= 35]
    voci = []
    for codice, (seduta, _) in previste(db, ultime, [p for p in piani if p["data"] <= oggi.isoformat()], istantanee).items():
        r = next(r for r in ultime if r["id"] == codice)
        if seduta["tipo"] in coach.DURE and seduta.get("formato") not in ("prova", "test_soglia") and (v := giudica(db, s, r, seduta)):
            voci.append({"giorno": r["giorno"], "tipo": seduta["tipo"], "titolo": seduta["titolo"], "esito": v["esito"]})
    return voci


def _proposta(d: dict, r: dict) -> dict | None:
    """La seduta che il coach proponeva quel giorno, solo se il piano c'era già e l'uscita è recente."""
    noto = d["atleta"]
    if not noto or not 0 <= (d["oggi"] - r["giorno"]).days <= GIORNI_CONFRONTO or (noto.get("completata") or "9999")[:16] > (r["inizio"] or ""):
        return None
    return next((x for x in coach.settimana(d, coach.lunedi_di(r["giorno"]))["sedute"] if x["svolta_id"] == r["id"] and not x["pianificato_id"]), None)


@api.get("/verdetto/<int:codice>")
def leggi(codice: int):
    from api_coach import _dati
    s = storico()
    if codice not in s.per_id:
        abort(404)
    with archivio.database() as db:
        d = _dati(db, s)
        r = next((r for r in d["attivita"] if r["id"] == codice), None)
        if r is None:
            return jsonify(verdetto=None)
        seduta, origine = previste(db, d["attivita"], [p for p in d["piani"] if p["data"] == r["giorno"].isoformat()], d["istantanee"]).get(codice, (None, None))
        nuova = _proposta(d, r) if seduta is None else None
        if nuova and nuova["tipo"] != "forza":
            seduta, origine = nuova, "proposta"
            db.execute("BEGIN IMMEDIATE")
            _salva(db, CONFRONTI, {**_profilo(db, CONFRONTI), str(codice): istantanea(nuova)})
        v = giudica(db, s, r, seduta) if seduta else None
        misura = _misura(db, s, r, seduta) if v and seduta.get("formato") == "test_soglia" else None
    if not v:
        return jsonify(verdetto=None)
    effetto = None
    if v["esito"] in ("troppo_forte", "incompleta") and seduta["tipo"] in coach.DURE and seduta.get("formato") not in ("prova", "test_soglia") and d["atleta"] and (d["oggi"] - r["giorno"]).days <= 28:
        effetto = tr("Nel piano la prossima seduta di questo tipo non aumenta: prima si consolida.")
    return jsonify(verdetto={**v, "seduta": {k: seduta[k] for k in ("titolo", "tipo", "sport", "durata_s")}, "origine": origine, "effetto": effetto, "soglia": misura})


# --- Il test della soglia -----------------------------------------------------------------------------

def _misura(db: sqlite3.Connection, s: api_analisi.Storico, r: dict, seduta: dict) -> dict:
    x = verdetto.misura_soglia(*_traccia(db, r["id"]), seduta["struttura"])
    massima = s.soglie[r["sport"]]["massima"]
    if x["fc"] and massima and x["fc"] >= massima:
        x = {**x, "fc": None, "problemi": [tr("Il risultato supera la FC massima che risulta ({}): controlla quel valore in Garmin.", round(massima))]}
    usata = _profilo(db, MISURATE).get(r["sport"]) or {}
    return {**x, "attivita_id": r["id"], "sport": r["sport"], "attuale": s.soglie[r["sport"]]["fc"], "usata": usata.get("attivita_id") == r["id"]}


def _ostacolo(d: dict, sport: str) -> str | None:
    """Perché adesso il test non si può mettere in calendario. Trenta minuti al massimo non sono per ogni momento."""
    noto, regole = d["atleta"], d["regole"] or {}
    if not noto:
        return tr("Prima serve la conoscenza del coach: da lì so se uno sforzo massimo va bene per te.")
    if regole.get("fermo") or (d["sento"] or {}).get("sintomi"):
        return tr("Il piano è in pausa per la salute: il test aspetta.")
    if regole.get("serve_medico"):
        return tr("Per uno sforzo massimo serve prima il parere di un medico.")
    if sport in regole.get("sospesi", ()) or sport in regole.get("niente_dure", ()) or regole.get("dure_max") == 0:
        return tr("In questo momento il piano evita gli sforzi intensi: il test aspetta.")
    if noto.get("livello") == "inizio":
        return tr("Per chi ha iniziato da poco 30 minuti al massimo sono troppi: prima si costruisce la base.")
    if sum(r["sport"] == sport and (d["oggi"] - r["giorno"]).days < 28 for r in d["attivita"]) < 4:
        return tr("Servono almeno 4 uscite di questo sport nelle ultime 4 settimane.")
    if d["preferenze"]["durata_max_s"] < 45 * 60:
        return tr("Il test dura almeno 45 minuti, più della durata massima che hai scelto.")
    return None


def giorno_adatto(d: dict) -> date | None:
    """Il primo giorno utile nelle prossime due settimane: libero, lontano da gare e da altri sforzi."""
    a, uno = d["oggi"], timedelta(days=1)
    presi = {date.fromisoformat(p["data"]) for p in d["piani"]}
    dure = {date.fromisoformat(p["data"]) for p in d["piani"] if (coach.pesante(p, d))} | {r["giorno"] for r in d["attivita"] if (a - r["giorno"]).days <= 2 and coach.dura(r)}
    for i in range(1, 15):
        x = a + timedelta(days=i)
        if x.weekday() in d["preferenze"]["giorni"] and x not in presi and not {x - uno, x + uno} & dure and not any(-7 <= (g["data"] - x).days <= 7 for g in d["gare"]) and not d["speciali"].get(coach.lunedi_di(x).isoformat()):
            return x
    return None


def _in_programma(d: dict) -> dict | None:
    p = next((p for p in d["piani"] if p["origine"] == "coach" and p["data"] >= d["oggi"].isoformat() and d["istantanee"].get(p["id"], {}).get("formato") == "test_soglia"), None)
    return {"id": p["id"], "data": p["data"], "sport": p["sport"]} if p else None


@api.get("/coach/soglia")
def guarda_soglia():
    from api_coach import _dati
    s = storico()
    with archivio.database() as db:
        d, misurate = _dati(db, s), _profilo(db, MISURATE)
        fatti = [(r, x) for i, (x, _) in previste(db, d["attivita"], d["piani"], d["istantanee"]).items() if x.get("formato") == "test_soglia" for r in d["attivita"] if r["id"] == i and (d["oggi"] - r["giorno"]).days <= 60]
        ultimo = max(fatti, key=lambda x: x[0]["inizio"] or "", default=None)
        risultato = _misura(db, s, *ultimo) if ultimo else None
    test, voci = _in_programma(d), []
    libero = giorno_adatto(d)
    for sport in SPORT_TEST:
        if sport in d["preferenze"]["sport"]:
            x, ostacolo = s.soglie[sport], _ostacolo(d, sport)
            voci.append({"sport": sport, "fc": x["fc"], "origine": x["origine"], "misurata": sport in misurate, "ostacolo": ostacolo or (None if libero else tr("Nelle prossime due settimane non c'è un giorno adatto: riprova più avanti."))})
    return jsonify(sport=voci, giorno=libero.isoformat() if libero else None, test=test, risultato=risultato if risultato and not risultato["usata"] else None)


@api.post("/coach/soglia/test")
def programma_test():
    from api_coach import ISTANTANEE, _dati, _istantanee, _scrivi
    sport = _corpo().get("sport")
    if sport not in SPORT_TEST:
        raise ErroreApp(tr("Il test si fa di corsa o in bici."))
    s = storico()
    with archivio.database() as db:
        db.execute("BEGIN IMMEDIATE")
        d = _dati(db, s)
        if _in_programma(d):
            raise ErroreApp(tr("Un test è già in calendario."))
        if ostacolo := _ostacolo(d, sport):
            raise ErroreApp(ostacolo)
        giorno = giorno_adatto(d)
        if not giorno:
            raise ErroreApp(tr("Nelle prossime due settimane non c'è un giorno adatto: riprova più avanti."))
        x = coach.test_soglia(giorno, sport, s.soglie[sport], d["preferenze"]["durata_max_s"])
        istantanee, codice = _istantanee(db), _scrivi(db, x)
        istantanee[str(codice)] = {**istantanea(x), "stato": "in_calendario", "pianificato_id": codice}
        _salva(db, ISTANTANEE, istantanee)
    return jsonify(id=codice, data=x["data"])


@api.post("/coach/soglia")
def usa_soglia():
    """Il valore si ricalcola dalla registrazione: dalla pagina arriva solo quale test usare."""
    from api_coach import _dati
    codice, s = _corpo().get("attivita_id"), storico()
    with archivio.database() as db:
        db.execute("BEGIN IMMEDIATE")
        d = _dati(db, s)
        r = next((r for r in d["attivita"] if r["id"] == codice), None)
        seduta = previste(db, d["attivita"], d["piani"], d["istantanee"]).get(codice, (None,))[0] if r else None
        if not seduta or seduta.get("formato") != "test_soglia":
            raise ErroreApp(tr("Questa attività non è un test della soglia."))
        x = _misura(db, s, r, seduta)
        if not x["fc"]:
            raise ErroreApp(" ".join(x["problemi"]))
        _salva(db, MISURATE, {**_profilo(db, MISURATE), r["sport"]: {"fc": x["fc"], "data": r["giorno"].isoformat(), "attivita_id": codice}})
    return jsonify(fc=x["fc"])


@api.delete("/coach/soglia")
def togli_soglia():
    sport = _corpo().get("sport")
    with archivio.database() as db:
        db.execute("BEGIN IMMEDIATE")
        _salva(db, MISURATE, {k: v for k, v in _profilo(db, MISURATE).items() if k != sport})
    return jsonify(ok=True)
