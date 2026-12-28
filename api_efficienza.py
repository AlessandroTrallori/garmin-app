"""API dell'efficienza. I calcoli per attività stanno in un file a parte (efficienza.db), sempre ricreabile."""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
import time
from collections import Counter

from flask import Blueprint, jsonify, request

import api_analisi
import archivio
import efficienza
from analisi import _s
from api_analisi import Storico, elenco_percorsi, storico
from archivio import ErroreApp
from lingua import tr

api = Blueprint("efficienza", __name__)

SPORT = ("corsa", "bici")
ATTESA = 2.5  # secondi: poi si risponde con ciò che è pronto
GRUPPI = {"corsa": ("strada", "sentiero"), "bici": ("strada", "sentiero", "chiuso")}

_sveglia = threading.Condition()
_operaio: threading.Thread | None = None
_file: str | None = None
_pronti: dict[int, tuple[str, dict]] = {}  # id -> (firma, esito)


# --- Cache per attività -----------------------------------------------------------
# Un file separato: scrivere in garmin.db farebbe rileggere tutto lo storico e ostacolerebbe lo scaricamento.

def _apri() -> sqlite3.Connection:
    db = sqlite3.connect(archivio.DATI / "efficienza.db", timeout=30)
    try:
        db.execute("CREATE TABLE IF NOT EXISTS uscite (id INTEGER PRIMARY KEY, firma TEXT NOT NULL, dati TEXT NOT NULL)")
    except BaseException:
        db.close()
        raise
    return db


def _leggi_salvati() -> dict[int, tuple[str, dict]]:
    try:
        db = _apri()
        try:
            return {i: (firma, json.loads(dati)) for i, firma, dati in db.execute("SELECT id, firma, dati FROM uscite")}
        finally:
            db.close()
    except sqlite3.OperationalError:
        logging.exception("Cache dell'efficienza non disponibile")
    except (sqlite3.DatabaseError, ValueError):
        # Il file è solo una copia di calcoli: se è rovinato si rifà.
        logging.warning("Cache dell'efficienza rovinata: la ricreo")
        (archivio.DATI / "efficienza.db").unlink(missing_ok=True)
    return {}


def _salva(nuovi: dict[int, tuple[str, dict]]) -> None:
    try:
        db = _apri()
        try:
            with db:
                db.executemany("INSERT OR REPLACE INTO uscite VALUES (?, ?, ?)",
                               [(i, firma, json.dumps(dati, separators=(",", ":"))) for i, (firma, dati) in nuovi.items()])
        finally:
            db.close()
    except sqlite3.Error:
        logging.exception("Cache dell'efficienza non salvata")  # i valori restano comunque in memoria


def _carica() -> None:
    """Da chiamare con `_sveglia` preso: legge la cache la prima volta o se cambia la cartella dei dati."""
    global _file
    file = str(archivio.FILE_DB)
    if file != _file:
        _pronti.clear()
        _pronti.update(_leggi_salvati())
        _file = file


def _firma(r: dict, byte: int, letta_il: str) -> str:
    return f"{efficienza.VERSIONE}|{byte}|{letta_il}|{r['sport']}|{r['tipo']}"


def _firme(s: Storico) -> dict[int, str]:
    def crea():
        with archivio.database() as db:
            righe = db.execute("SELECT id, length(dati), letta_il FROM tracce WHERE stato = 'ok' AND dati IS NOT NULL").fetchall()
        return {i: _firma(s.per_id[i], byte, letta) for i, byte, letta in righe if i in s.per_id and s.per_id[i]["sport"] in SPORT}
    return s.memo("efficienza_firme", crea)


def _mancanti(s: Storico) -> list[int]:
    return [i for i, firma in _firme(s).items() if _pronti.get(i, (None,))[0] != firma]


def _calcola(codice: int, r: dict) -> tuple[str, dict] | None:
    with archivio.database() as db:
        riga = db.execute("SELECT dati, letta_il FROM tracce WHERE id = ? AND stato = 'ok' AND dati IS NOT NULL", (codice,)).fetchone()
    if riga is None:
        return None
    try:
        flussi = archivio.spacchetta(riga["dati"]).get("flussi") or {}
        esito = efficienza.calcola(flussi, r["sport"], r["tipo"])
    except Exception:
        # Una traccia rovinata non deve bloccare le altre né essere ritentata per sempre.
        logging.exception("Efficienza non calcolabile")
        esito = {"motivo": "illeggibile", "metodo": None, "blocchi": []}
    return _firma(r, len(riga["dati"]), riga["letta_il"]), esito


def _lavora() -> None:
    global _operaio
    file = _file
    try:
        while file == str(archivio.FILE_DB):
            s = storico(attesa=0)
            with _sveglia:
                mancanti = _mancanti(s)
            if not mancanti:
                break
            fatti = 0
            for i in range(0, len(mancanti), 20):
                nuovi = {c: v for c in mancanti[i:i + 20] if (v := _calcola(c, s.per_id[c]))}
                if file != str(archivio.FILE_DB):
                    return
                _salva(nuovi)
                with _sveglia:
                    _pronti.update(nuovi)
                fatti += len(nuovi)
            if not fatti:  # tracce sparite nel frattempo: al prossimo giro lo storico sarà aggiornato
                time.sleep(0.2)
    except Exception:
        logging.exception("Calcolo dell'efficienza interrotto")
    finally:
        with _sveglia:
            _operaio = None
            _sveglia.notify_all()


def _aggiorna(attesa: float | None = None) -> tuple[Storico, dict[int, dict]]:
    """Lo storico e gli esiti pronti in uno stesso istante, dopo aver aspettato un poco."""
    global _operaio
    s = storico(attesa=0)
    fine = time.monotonic() + (ATTESA if attesa is None else attesa)
    with _sveglia:
        _carica()
        if _mancanti(s) and _operaio is None:
            _operaio = threading.Thread(target=_lavora, daemon=True, name="efficienza")
            _operaio.start()
        while _mancanti(s) and _operaio is not None and (resta := fine - time.monotonic()) > 0:
            _sveglia.wait(resta)
    s = storico(attesa=max(0, fine - time.monotonic()))  # i percorsi ripetuti vengono dai calcoli generali
    with _sveglia:
        return s, {i: _pronti[i][1] for i, firma in _firme(s).items() if _pronti.get(i, (None,))[0] == firma}


# --- Risposta -----------------------------------------------------------------------

def _prepara(s: Storico, sport: str, pronti: dict[int, dict]) -> tuple[list[dict], Counter]:
    """Uscite utili dalla più vecchia e motivi delle altre."""
    firme, utili, escluse = _firme(s), [], Counter()
    a = api_analisi.oggi()
    for r in reversed(s.attivita):
        if r["sport"] != sport or not r["_giorno"] or r["_giorno"] > a:
            continue
        if r["id"] not in firme:
            escluse["senza_traccia"] += 1
            continue
        esito = pronti.get(r["id"])
        if esito is None:
            continue  # ancora in calcolo
        if esito["motivo"]:
            escluse[esito["motivo"]] += 1
            continue
        utili.append({
            "id": r["id"], "giorno": r["_giorno"], "nome": r["nome"], "gruppo": efficienza.gruppo(r["tipo"]), "metodo": esito["metodo"],
            "blocchi": esito["blocchi"], "disaccoppiamento": esito["disaccoppiamento"],
            "salita_m_km": round(1000 * r["dislivello_m"] / r["distanza_m"], 1) if r["dislivello_m"] is not None and r["distanza_m"] else None,
        })
    return utili, escluse


def _ripetuti(s: Storico, sport: str) -> list[dict]:
    """Percorsi rifatti: per la bici senza potenza è l'unico confronto diretto, e resta indicativo."""
    return [{
        "id": p["id"], "nome": p["nome"], "n": p["n"], "distanza_m": p["distanza_m"], "dislivello_m": p["dislivello_m"],
        "uscite": [{**u, "nome": s.per_id[u["id"]]["nome"]} for u in p["uscite"] if u["velocita_ms"] and u["fc_media"]],
    } for p in elenco_percorsi(s) if p["sport"] == sport and sum(bool(u["velocita_ms"] and u["fc_media"]) for u in p["uscite"]) >= 2][:2]


def _con_velocita(v: dict | None, potenza: bool) -> dict | None:
    """Accanto a `valore` anche `velocita_ms`, che per la potenza non esiste."""
    return None if v is None else {**v, "velocita_ms": None if potenza else v["valore"]}


def _risposta(s: Storico, pronti: dict[int, dict], sport: str, terreno: str | None, fc: int | None, percorso: int | None) -> dict:
    utili, escluse = _prepara(s, sport, pronti)
    per_gruppo = {g: [u for u in utili if u["gruppo"] == g] for g in GRUPPI[sport]}
    minuti = {g: sum(len(u["blocchi"]) for u in v) for g, v in per_gruppo.items()}
    if terreno is None:
        terreno = max(GRUPPI[sport], key=lambda g: minuti[g])
    scelte = per_gruppo[terreno]
    # In bici watt e salite non si mescolano: vince il metodo con più uscite, a parità la potenza.
    metodi = Counter(u["metodo"] for u in scelte)
    metodo = max(metodi, key=lambda m: (metodi[m], m == "potenza")) if metodi else ("corsa" if sport == "corsa" else "salita")
    if metodi:
        escluse["altro_metodo"] = len(scelte) - metodi[metodo]
        scelte = [u for u in scelte if u["metodo"] == metodo]
    # Vento, scia e fondo cambiano da una strada all'altra: senza watt si confronta solo lo stesso percorso.
    giri, scelto = [], None
    if metodo == "salita" and scelte:
        utili_id = {u["id"] for u in scelte}
        giri = sorted(({"id": p["id"], "nome": p["nome"], "ids": ids} for p in elenco_percorsi(s)
                       if p["sport"] == sport and len(ids := utili_id & {u["id"] for u in p["uscite"]}) >= 2), key=lambda p: -len(p["ids"]))
        scelto = next((p for p in giri if p["id"] == percorso), giri[0] if giri else None)
        dentro = [u for u in scelte if scelto and u["id"] in scelto["ids"]]
        escluse["altro_percorso"] = len(scelte) - len(dentro)
        scelte = dentro
    esito = efficienza.riassumi(scelte, api_analisi.oggi(), fc)
    potenza = metodo == "potenza"
    for c in esito["curva"]:
        c["periodi"] = {k: _con_velocita(v, potenza) for k, v in c["periodi"].items()}
    if esito["a_battito"]:
        esito["a_battito"]["punti"] = [_con_velocita(p, potenza) for p in esito["a_battito"]["punti"]]
    motivo = None
    if not scelte:
        if not utili and not sum(escluse.values()):
            motivo = "nessuna_attivita"
        elif metodo == "salita":
            motivo = "serve_percorso_ripetuto" if escluse["altro_percorso"] else "serve_potenza_o_salita"
        else:
            motivo = "nessuna_uscita_utile"
    return {
        **esito, "sport": sport, "metodo": metodo, "terreno": terreno, "motivo": motivo,
        "percorso": {"id": scelto["id"], "nome": scelto["nome"]} if scelto else None,
        "scelte_percorso": [{"id": p["id"], "nome": p["nome"], "uscite": len(p["ids"])} for p in giri],
        "terreni": [{"chiave": g, "uscite": len(v)} for g, v in per_gruppo.items() if v],
        "escluse": [{"motivo": m, "n": n} for m, n in escluse.most_common() if n],
        "percorsi": _ripetuti(s, sport) if sport == "bici" and not potenza else [],
        "sport_presenti": [x for x in SPORT if any(r["sport"] == x for r in s.attivita)],
    }


@api.get("/efficienza")
def leggi():
    sport = api_analisi._scelta(request.args.get("sport") or "corsa", SPORT, tr("Sport"))
    terreno, fc = request.args.get("terreno") or None, request.args.get("fc") or None
    if terreno is not None:
        api_analisi._scelta(terreno, GRUPPI[sport], tr("Terreno"))
    if fc is not None:
        try:
            fc = int(fc)
        except ValueError:
            fc = 0
        if not 80 <= fc <= 210:
            raise ErroreApp(tr("Il battito di riferimento deve essere un numero tra 80 e 210."))
    try:
        percorso = int(request.args["percorso"]) if request.args.get("percorso") else None
    except ValueError:
        raise ErroreApp(tr("Percorso non valido.")) from None
    s, pronti = _aggiorna()
    mancanti = _firme(s).keys() - pronti.keys()
    if sport == "bici":  # i percorsi ripetuti dipendono anche dai calcoli generali
        mancanti = mancanti | set(s.mancanti)
    in_calcolo = sum(s.per_id[i]["sport"] == sport for i in mancanti)
    chiave = ("efficienza", sport, terreno, fc, percorso, api_analisi.oggi())
    # Il risultato si tiene solo quando è definitivo.
    dati = _risposta(s, pronti, sport, terreno, fc, percorso) if in_calcolo else s.memo(chiave, lambda: _risposta(s, pronti, sport, terreno, fc, percorso))
    return jsonify(**dati, in_calcolo=in_calcolo)


SPIEGAZIONI: dict = {
    "efficienza": _s(
        "Efficienza",
        "Quanto vai veloce a parità di battito. Se lo stesso battito porta a un passo più rapido, il motore è migliorato, anche senza un record.",
        "Si leggono solo i minuti utili: niente riscaldamento, soste, camminata, tratti senza battito o con posizione impossibile, pendenze estreme. "
        "La velocità è riportata in piano e ritardata di circa un minuto, perché il battito risponde in ritardo allo sforzo (Hunt 2015).\n"
        "Per ogni uscita si prendono i minuti entro 10 battiti dal riferimento, nella prima ora, e si calcola la velocità esattamente a quel battito.\n"
        "La tendenza usa gli ultimi sei mesi e il metodo di Theil-Sen, che non si fa ingannare da una singola uscita strana, con un intervallo al 95%. "
        "Se l'intervallo comprende lo zero, nessun cambiamento è riconoscibile.\n"
        "Metri per battito (EF) = velocità in piano al minuto ÷ battito medio.",
        "Frequenza cardiaca, distanza e quota di ogni traccia. In bici i watt, se c'è un misuratore; altrimenti solo le salite tra il 4% e il 15%, "
        "dove conta soprattutto la gravità. Strada, sentiero e tapis roulant non si mescolano mai.",
        "Servono almeno 8 uscite utili distribuite su 6 settimane per parlare di tendenza. Caldo, sonno, caffè, stanchezza e fascia messa male spostano il battito di diversi "
        "colpi da un giorno all'altro. La temperatura non viene corretta: l'orologio al polso misura anche il calore del corpo. "
        "I metri per battito crescono già solo correndo più forte: per questo il confronto si fa a battito fisso. "
        "In bici senza potenza si confrontano solo uscite sullo stesso percorso: vento e scia restano fuori dal calcolo e il peso è supposto costante.",
    ),
    "disaccoppiamento": _s(
        "Tenuta del battito",
        "Quanto il battito si stacca dal passo nella seconda metà di un'uscita continua.",
        "Metri per battito della prima metà contro la seconda: (prima − seconda) ÷ prima × 100. Sotto il 5% la tenuta è considerata buona, "
        "tra 5% e 10% discreta, oltre il 10% lo sforzo era alto o lungo per la base attuale (soglie di Friel, TrainingPeaks).",
        "Uscite con almeno 30 minuti utili quasi senza interruzioni e con ritmo simile nelle due metà (differenza entro l'8%). Il riscaldamento è escluso.",
        "Caldo e poca acqua fanno salire il battito anche con un'ottima base: in uno studio a 35 °C è cresciuto del 12% tra il minuto 15 e il 45. "
        "Le soglie nascono dalla pratica degli allenatori, non da una misura di laboratorio. Un valore sotto zero vuol dire battito in calo a parità di passo.",
    ),
    "velocita_corretta": _s(
        "Passo in piano",
        "Il passo che, su strada piatta, chiederebbe al cuore lo stesso impegno.",
        "Corsa: velocità × (1 + 2,87 i + 15,2 i²), dove i è la pendenza (0,05 = 5%). Al 5% in salita la velocità vale il 18% in più, al 5% in discesa l'11% in meno.\n"
        "Bici senza potenza: watt per chilo stimati da gravità, rotolamento e aria, trasformati nella velocità che servirebbe su una salita al 6%.",
        "Distanza e quota della traccia. La pendenza è la retta che meglio segue la quota nei 60 metri prima e dopo ogni punto (100 in bici). "
        "Nella corsa si usano pendenze tra −12% e +15%.",
        "La curva viene dal battito di milioni di corse (Strava 2017, approssimazione pubblicata da Sci-DANI). La curva classica di Minetti (2002) misura l'ossigeno: "
        "in salita dà un po' di più, in discesa assegna un risparmio che il battito reale non mostra. "
        "Terreno, curve, vento e scarpe non sono considerati. Se la quota è sbagliata lo è anche la correzione.",
    ),
}
