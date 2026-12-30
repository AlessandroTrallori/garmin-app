"""API del coach: legge lo storico, chiama `coach.piano`, scrive preferenze, gare e calendario."""

from __future__ import annotations

import io
import json
import sqlite3
import zipfile
from datetime import date, timedelta
from statistics import median

from flask import Blueprint, Response, abort, jsonify, request

import analisi
import api_analisi
import api_previsioni
import api_verdetto
import archivio
import atleta as conoscenza
import coach
import lingua
import orologio
import previsioni
import programma
import sedute
import senza_fili
from analisi import numero
from api_analisi import _corpo, _data, storico
from archivio import ErroreApp
from coach import SPIEGAZIONI  # noqa: F401  (la legge server.py)
from lingua import tr

api = Blueprint("coach", __name__)

# Nel profilo: `coach_preferenze` e `coach_sedute`, le istantanee delle sedute messe in calendario
# ({id del piano: seduta}). Restano un mese anche dopo l'eliminazione, per poter annullare.
PREFERENZE, ISTANTANEE = "coach_preferenze", "coach_sedute"
# `coach_atleta` = risposte della prima conoscenza; `coach_oggi` = come va oggi; `coach_speciali` = richieste per una
# sola settimana {lunedì: {...}}; `coach_cambi` = {chiave seduta: quante volte è stata chiesta un'altra forma};
# `coach_dolori` = {giorno: dolore e sintomi segnalati fuori dal diario}; `coach_via_libera` = quando un medico ha detto di sì.
ATLETA, SENTO, SPECIALI, CAMBI, DOLORI, VIA_LIBERA = "coach_atleta", "coach_oggi", "coach_speciali", "coach_cambi", "coach_dolori", "coach_via_libera"


def _profilo(db: sqlite3.Connection, chiave: str) -> object | None:
    riga = db.execute("SELECT dati FROM profilo WHERE chiave = ?", (chiave,)).fetchone()
    return json.loads(riga["dati"]) if riga else None


def _salva(db: sqlite3.Connection, chiave: str, dati: object) -> None:
    db.execute("INSERT INTO profilo VALUES (?, ?) ON CONFLICT(chiave) DO UPDATE SET dati = excluded.dati", (chiave, json.dumps(dati, ensure_ascii=False)))


def _attivita(s: api_analisi.Storico) -> list[dict]:
    def crea() -> list[dict]:
        righe = []
        for r in s.attivita:
            if not r["_giorno"]:
                continue
            soglie, c = s.soglie[r["sport"]], s.calcoli.get(r["id"])
            isto = c["isto"] if c else None
            righe.append({
                "id": r["id"], "giorno": r["_giorno"], "inizio": r["inizio"], "sport": r["sport"], "nome": r["nome"], "durata_s": r["durata_s"],
                "distanza_m": r["distanza_m"], "velocita_ms": r["velocita_ms"], "carico": r["carico"], "fc_media": r["fc_media"],
                "alto_s": sum(sec for bpm, sec in isto.items() if int(bpm) >= 0.95 * soglie["fc"]) if isto and soglie["fc"] else None,
                "zone": analisi.secondi_zone(isto, soglie["limiti"]),
                "effetto_aerobico": r["_dettagli"]["effetto_aerobico"], "effetto_anaerobico": r["_dettagli"]["effetto_anaerobico"],
            })
        return righe
    return s.memo("coach_attivita", crea)


def _tsb(s: api_analisi.Storico) -> tuple[dict, int]:
    """TSB di ogni giorno passato e lunghezza dello storico."""
    giorni = s.memo(("forma", api_analisi.oggi()), lambda: api_analisi._forma(s))["giorni"]
    return {x["data"]: x["tsb"] for x in giorni}, len(giorni)


def _dati(db: sqlite3.Connection, s: api_analisi.Storico) -> dict:
    a = api_analisi.oggi()
    attivita = [r for r in _attivita(s) if r["giorno"] <= a]
    tsb, giorni_storico = _tsb(s)
    velocita = {}
    for sport in coach.RESISTENZA:
        valori = [r["velocita_ms"] for r in attivita if r["sport"] == sport and r["velocita_ms"] and r["giorno"] >= a - timedelta(days=60)]
        if valori:
            velocita[sport] = median(valori)
    dedotte = coach.preferenze_dedotte(attivita, coach.lunedi_di(a))
    salvate = _profilo(db, PREFERENZE)
    piani, istantanee = [lingua.rileggi_piano(r) for r in db.execute("SELECT * FROM pianificati ORDER BY data, id")], {int(k): lingua.rileggi(v, v.get("lingua", "it")) for k, v in (_profilo(db, ISTANTANEE) or {}).items()}
    diario, sento, noto = _diario(db, attivita, piani, istantanee), _profilo(db, SENTO), _profilo(db, ATLETA)
    sento = sento if isinstance(sento, dict) and sento.get("data") == a.isoformat() else None
    parziale = {}
    if not (isinstance(noto, dict) and noto.get("stato") == "completa"):
        # Anche a conoscenza saltata o a metà, ciò che è stato detto sulla salute vale.
        parziale, noto = {k: v for k, v in (noto or {}).items() if k == "salute" and v in ("si_no", "non_dico")}, None
    detti = [{**v, "giorno": date.fromisoformat(k)} for k, v in (_profilo(db, DOLORI) or {}).items()]
    svolte = coach.abbina([p for p in piani if p["data"] <= a.isoformat()], attivita)
    del_coach = [{"data": p["data"], "svolta": p["id"] in svolte} for p in piani if p["origine"] == "coach" and p["sport"] != "forza" and p["data"] < a.isoformat()]
    # Senza la prima conoscenza valgono le regole generali, ma dolore, sintomi e fatica raccontati contano sempre.
    regole = conoscenza.regole(noto or parziale, diario, del_coach, detti, a, _profilo(db, VIA_LIBERA)) if noto or parziale or diario or detti or sento else None
    if regole and not noto and not diario:
        regole |= {"crescita": None, "perche_crescita": None}
    return {
        "atleta": noto, "diario": diario, "sento": sento, "regole": regole, "speciali": _profilo(db, SPECIALI) or {}, "cambi": _profilo(db, CAMBI) or {},
        "oggi": a, "attivita": attivita, "ha_storico": bool(attivita), "salute": s.salute, "tsb": tsb, "giorni_storico": giorni_storico, "soglie": s.soglie, "velocita": velocita,
        "piani": piani, "istantanee": istantanee, "verdetti": api_verdetto.recenti(db, s, attivita, piani, istantanee, a) if noto else [],
        "gare": _gare(db), "preferenze": {**salvate, "dedotte": False} if isinstance(salvate, dict) else dedotte,
    }


def _diario(db: sqlite3.Connection, attivita: list[dict], piani: list[dict], istantanee: dict[int, dict]) -> list[dict]:
    """I racconti, con accanto l'attività e ciò che era previsto quel giorno. Un'attività sparita da Garmin non si conta."""
    per_id = {r["id"]: r for r in attivita}
    righe = [(r["attivita_id"], {**json.loads(r["dati"]), "scritto": r["scritto_il"]}) for r in db.execute("SELECT attivita_id, dati, scritto_il FROM diario") if r["attivita_id"] in per_id]
    if not righe:
        return []
    giorni = {per_id[i]["giorno"].isoformat() for i, _ in righe}
    previste = {r["id"]: istantanee.get(p) for p, r in coach.abbina([p for p in piani if p["data"] in giorni], attivita).items()}
    voci = []
    for i, racconto in righe:
        r, prevista = per_id[i], previste.get(i)
        voci.append({**racconto, "attivita_id": i, "giorno": r["giorno"], "sport": r["sport"], "tipo": prevista["tipo"] if prevista else None, **conoscenza.confronta(racconto, r, prevista)})
    return sorted(voci, key=lambda x: (x["giorno"], x["attivita_id"]))


def _gare(db: sqlite3.Connection) -> list[dict]:
    righe = [dict(r) for r in db.execute("SELECT id, data, nome, distanza_m, dislivello_m, tempo_obiettivo_s FROM gare ORDER BY data, id")]
    return [{**r, "data": date.fromisoformat(r["data"])} for r in righe]


def _limiti(d: dict) -> tuple[date, date]:
    questa = coach.lunedi_di(d["oggi"])
    prima = min((r["giorno"] for r in d["attivita"]), default=questa)
    return coach.lunedi_di(prima), questa + timedelta(days=7 * coach.SETTIMANE_AVANTI)


def _lunedi(valore: object, d: dict) -> date:
    a = d["oggi"]
    if valore in (None, ""):
        return coach.lunedi_di(a + timedelta(days=1))  # di domenica si guarda già la prossima
    lunedi = coach.lunedi_di(_data(valore, tr("La settimana")))
    prima, ultima = _limiti(d)
    if lunedi < prima:
        raise ErroreApp(tr("Prima di questa settimana non ci sono attività."))
    if lunedi > ultima:
        raise ErroreApp(tr("Il coach guarda avanti al massimo {} settimane.", coach.SETTIMANE_AVANTI))
    return lunedi


# --- Il piano -----------------------------------------------------------------------------

@api.get("/coach")
def leggi():
    s = storico()
    with archivio.database() as db:
        d = _dati(db, s)
    lunedi = _lunedi(request.args.get("settimana"), d)
    prima, ultima = _limiti(d)
    return jsonify(**_con_schede(coach.piano(d, lunedi), d, s), **_accanto(d, lunedi), limiti={"prima": prima.isoformat(), "ultima": ultima.isoformat()}, in_calcolo=len(s.mancanti))


@api.get("/coach/piano")
def leggi_piano():
    """Tutte le settimane insieme, fino alla fine del tempo che ci si è dati o al massimo 12."""
    s = storico()
    with archivio.database() as db:
        d = _dati(db, s)
    noto = d["atleta"] or {}
    orizzonte = int(noto["orizzonte"]) if noto.get("orizzonte") else coach.SETTIMANE_AVANTI
    restano = orizzonte - (conoscenza.percorso(noto, d["attivita"], d["oggi"])["settimana"] - 1 if noto else 0)
    settimane = coach.panorama(d, max(4, min(coach.SETTIMANE_AVANTI, restano)))
    return jsonify(settimane=settimane, partenza=settimane[0].pop("partenza") if noto else [], obiettivo=conoscenza.OBIETTIVI[noto["obiettivo"]][0] if noto else None, suggerimenti=conoscenza.suggerimenti(noto, sum(r["sport"] == "forza" and r["giorno"] >= d["oggi"] - timedelta(days=120) for r in d["attivita"])) if noto else [])


def _passi(d: dict, s: api_analisi.Storico) -> dict:
    """Ritmi indicativi, solo dove i dati bastano: facile dalle uscite recenti, soglia e ripetute dalle previsioni di corsa."""
    def testo(v: float, sport: str, largo: float) -> str:
        if sport == "bici":
            return tr("{}–{} km/h", round(v * 3.6 * (1 - largo)), round(v * 3.6 * (1 + largo)))
        metri = 100 if sport == "nuoto" else 1000
        return f"{sedute.passo(metri / v * (1 - largo))}–{sedute.passo(metri / v * (1 + largo))} {tr('ogni 100 m') if sport == 'nuoto' else tr('al km')}"

    passi: dict = {}
    for sport in coach.RESISTENZA:
        facili = [r["velocita_ms"] for r in d["attivita"] if r["sport"] == sport and r["velocita_ms"] and r["giorno"] >= d["oggi"] - timedelta(days=60) and coach.dura(r) is False]
        if len(facili) >= 3:
            passi[sport] = {"facile": {"testo": testo(median(facili), sport, 0.05), "nota": tr("come le tue uscite facili recenti; in salita vale lo sforzo")}}
    stima, _ = api_previsioni.stima_attuale(s)
    if previsioni.basta(stima):
        cinque, dieci = (previsioni.prevedi(stima, x) for x in (5000, 10000))
        if "bassa" not in (cinque["affidabilita"], dieci["affidabilita"]):
            # Il ritmo tenuto per circa un'ora: la distanza il cui tempo previsto è 3600 secondi.
            basso, alto = 5000.0, 25000.0
            for _ in range(30):
                mezzo = (basso + alto) / 2
                basso, alto = (mezzo, alto) if previsioni.prevedi(stima, mezzo)["tempo_s"] < 3600 else (basso, mezzo)
            nota = tr("indicativo, dalle tue previsioni di gara, in piano")
            passi.setdefault("corsa", {}).update(soglia={"testo": testo(basso / 3600, "corsa", 0.015), "nota": nota}, ripetute={"testo": testo(5000 / cinque["tempo_s"], "corsa", 0.015), "nota": nota})
    return passi


def _con_schede(p: dict, d: dict, s: api_analisi.Storico) -> dict:
    passi = _passi(d, s)
    noto = {**(d["atleta"] or {}), "sport": d["preferenze"]["sport"]}
    if d["regole"] and d["regole"].get("dolore") and (dove := d["regole"]["dolore"]["dove"]):
        noto["fastidi"] = [*{*(noto.get("fastidi") or []), dove}]
    for x in [*p["sedute"], *([p["oggi"]["seduta"]] if p["oggi"]["seduta"] else [])]:
        giorno = date.fromisoformat(x["data"])
        turno = (coach.lunedi_di(giorno) - date(2024, 1, 1)).days // 7 + (giorno.weekday() >= 4) + d["cambi"].get(x["chiave"], 0)
        prog = programma.settimana(d["atleta"], None, coach.lunedi_di(giorno), d["oggi"]) if d["atleta"] else None
        x["scheda"] = sedute.scheda(x, {**noto, "settimana_piano": prog["nel_giro"] if prog else None}, passi, turno)
        x["altre_forme"] = bool(d["atleta"]) and x["stato"] == "proposta" and (x["tipo"] == "forza" or len(sedute.formati(x["tipo"], x["sport"], noto.get("luoghi") or [])) > 1)
    return p


def _accanto(d: dict, lunedi: date) -> dict:
    """Ciò che circonda il piano: chi si allena, diario, percorso, progressi."""
    a, noto, raccontate = d["oggi"], d["atleta"], {x["attivita_id"] for x in d["diario"]}
    with archivio.database() as db:
        stato = (_profilo(db, ATLETA) or {}).get("stato", "da_fare")
    recenti = [r for r in d["attivita"] if (a - r["giorno"]).days <= 7 and (r["durata_s"] or 0) >= 10 * 60 and r["id"] not in raccontate]
    return {
        "conoscenza": {"stato": stato, "obiettivo": conoscenza.OBIETTIVI[noto["obiettivo"]][0] if noto else None, "modo": noto["modo"] if noto else None},
        "sento": d["sento"], "speciale": d["speciali"].get(lunedi.isoformat()),
        "stato": {k: d["regole"][k] for k in ("fermo", "sospesi", "avvisi", "dolore", "serve_medico")} | {"risposta": d["regole"]["risposta"]} if d["regole"] else None,
        "diario": {"da_raccontare": [_riga(r) for r in sorted(recenti, key=lambda r: r["inizio"] or "", reverse=True)[:3]],
                   "ultime": [{**{k: v for k, v in x.items() if k != "giorno"}, "data": x["giorno"].isoformat(), "nome": next(r["nome"] for r in d["attivita"] if r["id"] == x["attivita_id"])} for x in reversed(d["diario"][-6:])]},
        "percorso": conoscenza.percorso(noto, d["attivita"], a) if noto else None, "progressi": conoscenza.progressi(d["attivita"], d["diario"], a),
    }


def _riga(r: dict) -> dict:
    return {"id": r["id"], "nome": r["nome"], "sport": r["sport"], "data": r["giorno"].isoformat(), "durata_s": r["durata_s"], "distanza_m": r["distanza_m"], "velocita_ms": r["velocita_ms"], "fc_media": r["fc_media"]}


# --- Prima conoscenza --------------------------------------------------------------------------

def _corretto(f, *cosa):
    try:
        return f(*cosa)
    except ValueError as errore:
        raise ErroreApp(str(errore)) from None


@api.get("/coach/atleta")
def leggi_atleta():
    s = storico()
    with archivio.database() as db:
        d, noto = _dati(db, s), _profilo(db, ATLETA) or {}
    ab = conoscenza.abitudini(d["attivita"], d["oggi"])
    p = d["preferenze"]
    return jsonify(
        atleta=noto, abitudini=ab, consiglio=conoscenza.consiglio_modo(ab), mancano=conoscenza.mancano(noto), discussione=conoscenza.discussione(noto, ab, d["gare"], d["oggi"]) if noto.get("obiettivo") else [],
        # Punto di partenza dei moduli: ciò che i dati già dicono, da correggere e non da riscrivere.
        proposte={"giorni": p["giorni"], "sport": p["sport"], "durata_max_s": p["durata_max_s"], "lungo": p["lungo"], "volte": max(2, min(6, round(ab["per_settimana"]))) if ab["n"] else None, "minuti": ab["minuti_seduta"]},
        elenchi={k: [[c, v[0] if isinstance(v, tuple) else v, *(v[1:] if isinstance(v, tuple) else ())] for c, v in x.items()] for k, x in {
            "obiettivi": conoscenza.OBIETTIVI, "orizzonti": conoscenza.ORIZZONTI, "livelli": conoscenza.LIVELLI, "attrezzi": conoscenza.ATTREZZI, "luoghi": conoscenza.LUOGHI, "fastidi": conoscenza.FASTIDI, "motivi": conoscenza.MOTIVI}.items()},
        in_calcolo=len(s.mancanti),
    )


@api.put("/coach/atleta")
def salva_atleta():
    nuovi = _corretto(conoscenza.valida, _corpo())
    with archivio.database() as db:
        db.execute("BEGIN IMMEDIATE")
        noto = {**(_profilo(db, ATLETA) or {"versione": conoscenza.VERSIONE, "stato": "in_corso"}), **nuovi}
        _salva(db, ATLETA, noto)
        if noto["stato"] == "completa" and not conoscenza.mancano(noto):
            _salva(db, PREFERENZE, conoscenza.preferenze(noto))
    return jsonify(atleta=noto)


@api.post("/coach/atleta/stato")
def stato_atleta():
    """`completa` chiude la conoscenza e fa partire il piano; `saltata` lascia il coach com'era; `in_corso` riapre."""
    stato = _corpo().get("stato")
    if stato not in ("completa", "saltata", "in_corso"):
        raise ErroreApp(tr("Richiesta non valida."))
    with archivio.database() as db:
        db.execute("BEGIN IMMEDIATE")
        noto = _profilo(db, ATLETA) or {"versione": conoscenza.VERSIONE}
        if stato == "completa":
            if mancano := conoscenza.mancano(noto):
                raise ErroreApp(tr("Manca ancora: {}.", ', '.join(mancano)))
            noto["completata"] = noto.get("completata") or archivio.adesso()
            if noto.get("obiettivo") != noto.get("obiettivo_seguito"):  # obiettivo nuovo, percorso nuovo
                noto["completata"], noto["obiettivo_seguito"] = archivio.adesso(), noto["obiettivo"]
            _salva(db, PREFERENZE, conoscenza.preferenze(noto))
        _salva(db, ATLETA, {**noto, "stato": stato})
    return jsonify(ok=True)


@api.delete("/coach/atleta")
def dimentica_atleta():
    with archivio.database() as db:
        db.execute("DELETE FROM profilo WHERE chiave IN (?, ?, ?, ?, ?, ?)", (ATLETA, SENTO, SPECIALI, CAMBI, DOLORI, VIA_LIBERA))
    return jsonify(ok=True)


# --- Oggi, questa settimana, un'altra forma ----------------------------------------------------------

def _segna_oggi(x: dict | None) -> None:
    """Salva o toglie ciò che si è detto oggi. Dolore e sintomi vanno anche in `coach_dolori`: domani valgono ancora."""
    a = api_analisi.oggi().isoformat()
    with archivio.database() as db:
        db.execute("BEGIN IMMEDIATE")
        dolori = _profilo(db, DOLORI) or {}
        dolori.pop(a, None)
        if x and (x["dolore"] is not None or x["sintomi"]):
            dolori[a] = {**{k: x[k] for k in ("dolore", "dove", "sintomi")}, "scritto": archivio.adesso()}
        _salva(db, DOLORI, dolori)
        if x:
            _salva(db, SENTO, {**x, "data": a})
        else:
            db.execute("DELETE FROM profilo WHERE chiave = ?", (SENTO,))


@api.put("/coach/oggi")
def come_va():
    x = _corretto(conoscenza.valida_oggi, _corpo())
    _segna_oggi(x)
    return jsonify(sento=x)


@api.delete("/coach/oggi")
def come_va_annulla():
    _segna_oggi(None)
    return jsonify(ok=True)


@api.post("/coach/via_libera")
def via_libera():
    """Chi usa l'app dichiara che un medico ha dato il via libera: è l'unico modo di riaprire dopo un sintomo."""
    with archivio.database() as db:
        db.execute("BEGIN IMMEDIATE")
        _salva(db, VIA_LIBERA, archivio.adesso())
        noto, sento = _profilo(db, ATLETA) or {}, _profilo(db, SENTO)
        if noto.get("salute") == "si_no":
            _salva(db, ATLETA, {**noto, "salute": "si_ok"})
        if sento and sento.get("sintomi"):
            _salva(db, SENTO, {**sento, "sintomi": False})
    return jsonify(ok=True)


@api.put("/coach/settimana")
def settimana_speciale():
    c = _corpo()
    lunedi = coach.lunedi_di(_data(c.get("settimana"), tr("La settimana")))
    ore = numero(c.get("ore_max_s"))
    if ore is not None and not 20 * 60 <= ore <= 40 * 3600:
        raise ErroreApp(tr("Il tempo della settimana: tra 20 minuti e 40 ore."))
    x = {"ore_max_s": round(ore) if ore else None, "leggera": bool(c.get("leggera")), "giorni": _interi(c["giorni"], tr("Scegli almeno un giorno.")) if c.get("giorni") is not None else None}
    with archivio.database() as db:
        db.execute("BEGIN IMMEDIATE")
        limite = (coach.lunedi_di(api_analisi.oggi()) - timedelta(days=56)).isoformat()
        speciali = {k: v for k, v in (_profilo(db, SPECIALI) or {}).items() if k >= limite and k != lunedi.isoformat()}
        if any(x.values()):
            speciali[lunedi.isoformat()] = x
        _salva(db, SPECIALI, speciali)
    return jsonify(speciale=speciali.get(lunedi.isoformat()))


@api.post("/coach/altra_forma")
def altra_forma():
    chiave = _corpo().get("chiave")
    if not isinstance(chiave, str) or len(chiave) > 60:
        raise ErroreApp(tr("Seduta non valida."))
    with archivio.database() as db:
        db.execute("BEGIN IMMEDIATE")
        limite = (api_analisi.oggi() - timedelta(days=31)).isoformat()
        cambi = {k: v for k, v in (_profilo(db, CAMBI) or {}).items() if k[:10] >= limite}
        cambi[chiave] = cambi.get(chiave, 0) + 1
        _salva(db, CAMBI, cambi)
    return jsonify(ok=True)


# --- Diario --------------------------------------------------------------------------------------------

@api.get("/diario/<int:codice>")
def leggi_diario(codice: int):
    s = storico()
    if codice not in s.per_id:
        abort(404)
    with archivio.database() as db:
        voce = next((x for x in _dati(db, s)["diario"] if x["attivita_id"] == codice), None)
    return jsonify(voce={k: v for k, v in voce.items() if k != "giorno"} if voce else None, fastidi=list(conoscenza.FASTIDI.items()))


@api.post("/diario/<int:codice>")
def scrivi_diario(codice: int):
    s = storico()
    r = s.per_id.get(codice)
    if r is None or not r["_giorno"]:
        abort(404)
    x = _corretto(conoscenza.valida_racconto, _corpo())
    with archivio.database() as db:
        db.execute("INSERT INTO diario VALUES (?,?,?,?) ON CONFLICT(attivita_id) DO UPDATE SET giorno = excluded.giorno, dati = excluded.dati, scritto_il = excluded.scritto_il",
                   (codice, r["_giorno"].isoformat(), json.dumps(x, ensure_ascii=False), archivio.adesso()))
    s = storico()
    with archivio.database() as db:
        d = _dati(db, s)
    voce = next(x for x in d["diario"] if x["attivita_id"] == codice)
    return jsonify(voce={k: v for k, v in voce.items() if k != "giorno"}, effetto=d["regole"]["fermo"] or " ".join(d["regole"]["avvisi"]) or d["regole"]["risposta"]["testo"], fermo=bool(d["regole"]["fermo"]))


@api.delete("/diario/<int:codice>")
def cancella_diario(codice: int):
    with archivio.database() as db:
        db.execute("DELETE FROM diario WHERE attivita_id = ?", (codice,))
    return jsonify(ok=True)


@api.get("/coach/riassunto")
def riassunto():
    """Un testo da copiare a mano. L'app non lo manda a nessuno."""
    s = storico()
    with archivio.database() as db:
        d = _dati(db, s)
    a, noto = d["oggi"], d["atleta"]
    return jsonify(testo=conoscenza.riassunto_testo(noto, conoscenza.abitudini(d["attivita"], a), coach.piano(d, coach.lunedi_di(a)), d["regole"], conoscenza.progressi(d["attivita"], d["diario"], a), request.args.get("personali") == "si"))


def _interi(v: object, cosa: str) -> list[int]:
    if not isinstance(v, list) or not v or any(isinstance(x, bool) or not isinstance(x, int) or not 0 <= x <= 6 for x in v):
        raise ErroreApp(cosa)
    return sorted(set(v))


@api.put("/coach/preferenze")
def preferenze():
    c = _corpo()
    giorni = _interi(c.get("giorni"), tr("Scegli almeno un giorno in cui puoi allenarti."))
    sport = c.get("sport")
    if not isinstance(sport, list) or any(x not in coach.SPORT_COACH for x in sport):
        raise ErroreApp(tr("Sport non valido. Scegli tra: {}.", ', '.join(tr(x) for x in coach.SPORT_COACH)))
    if not any(x in coach.RESISTENZA for x in sport):
        raise ErroreApp(tr("Scegli almeno uno tra corsa, bici, nuoto e cammino: con la sola forza il coach non può costruire una settimana."))
    durata = numero(c.get("durata_max_s"))
    if durata is None or not 20 * 60 <= durata <= 8 * 3600:
        raise ErroreApp(tr("La durata massima deve essere tra 20 minuti e 8 ore."))
    lungo = c.get("lungo")
    if lungo is not None and lungo not in _interi([lungo], tr("Il giorno dell'uscita lunga non è valido.")):
        raise ErroreApp(tr("Il giorno dell'uscita lunga non è valido."))
    if lungo is not None and lungo not in giorni:
        raise ErroreApp(tr("Il giorno dell'uscita lunga deve essere tra quelli scelti."))
    nuove = {"giorni": giorni, "sport": [x for x in coach.SPORT_COACH if x in sport], "durata_max_s": round(durata), "lungo": lungo}
    archivio.salva_profilo(PREFERENZE, nuove)
    return jsonify(**nuove, dedotte=False)


@api.delete("/coach/preferenze")
def preferenze_dedotte():
    with archivio.database() as db:
        db.execute("DELETE FROM profilo WHERE chiave = ?", (PREFERENZE,))
    return jsonify(ok=True)


# --- Calendario ------------------------------------------------------------------------------

def _scrivi(db: sqlite3.Connection, s: dict, codice: int | None = None) -> int:
    note = ". ".join(x.rstrip(".") for x in (s.get("dettaglio"), tr("Sforzo {}", s['sensazione']) if s.get("sensazione") and s["tipo"] != "forza" else s.get("sensazione")) if x)
    return db.execute(
        "INSERT INTO pianificati(id, data, sport, titolo, durata_s, distanza_m, note, origine, lingua) VALUES (?,?,?,?,?,?,?,'coach',?)",
        (codice, s["data"], s["sport"], s["titolo"], s["durata_s"], s["distanza_m"], note or None, s.get("lingua", lingua.attuale())),
    ).lastrowid


def _istantanee(db: sqlite3.Connection) -> dict:
    """Quelle ancora utili: in calendario, oppure tolte da poco."""
    viste = _profilo(db, ISTANTANEE) or {}
    presenti = {str(r["id"]) for r in db.execute("SELECT id FROM pianificati")}
    limite = (api_analisi.oggi() - timedelta(days=31)).isoformat()
    return {k: v for k, v in viste.items() if k in presenti or v["data"] >= limite}


@api.post("/coach/calendario")
def metti_in_calendario():
    c = _corpo()
    chiavi = c.get("chiavi")
    if not isinstance(chiavi, list) or not chiavi or len(chiavi) > 50 or any(not isinstance(k, str) for k in chiavi):
        raise ErroreApp(tr("Scegli almeno una seduta."))
    s = storico()
    with archivio.database() as db:
        # Il lucchetto di scrittura si prende prima di leggere: due richieste insieme non creano doppioni.
        db.execute("BEGIN IMMEDIATE")
        d = _dati(db, s)
        lunedi = _lunedi(c.get("settimana"), d)
        sedute = {x["chiave"]: x for x in coach.piano(d, lunedi)["sedute"]}
        istantanee = _istantanee(db)
        aggiunte, presenti, assenti = [], [], []
        for k in dict.fromkeys(chiavi):
            x = sedute.get(k)
            if x is None:
                assenti.append(k)
            elif x["stato"] != "proposta":
                presenti.append(k)
            else:
                codice = _scrivi(db, x)
                istantanee[str(codice)] = {**x, "stato": "in_calendario", "pianificato_id": codice, "lingua": lingua.attuale()}
                aggiunte.append(codice)
        if not aggiunte and not presenti:
            raise ErroreApp(tr("Nel frattempo la settimana è cambiata. Guarda le nuove proposte e riprova."))
        if aggiunte:
            _salva(db, ISTANTANEE, istantanee)
    return jsonify(aggiunte=aggiunte, gia_presenti=presenti, non_trovate=assenti)


@api.delete("/coach/calendario")
def togli_dal_calendario():
    """Toglie le sedute del coach non svolte: quelle di una settimana, oppure una sola con `id`."""
    c = _corpo()
    s = storico()
    with archivio.database() as db:
        db.execute("BEGIN IMMEDIATE")
        d = _dati(db, s)
        if c.get("id") is not None:
            tolte = [p for p in d["piani"] if p["id"] == c["id"] and p["origine"] == "coach"]
            if not tolte:
                abort(404)
        else:
            lunedi = _lunedi(c.get("settimana"), d)
            settimana = [p for p in d["piani"] if lunedi.isoformat() <= p["data"] <= (lunedi + timedelta(days=6)).isoformat()]
            svolte = coach.abbina(settimana, d["attivita"])
            tolte = [p for p in settimana if p["origine"] == "coach" and p["id"] not in svolte]
        istantanee = _istantanee(db)
        for p in tolte:
            istantanee.setdefault(str(p["id"]), {**coach._dal_calendario(p, d), "stato": "in_calendario", "lingua": lingua.attuale()})
            db.execute("DELETE FROM pianificati WHERE id = ? AND origine = 'coach'", (p["id"],))
        if tolte:
            _salva(db, ISTANTANEE, istantanee)
    return jsonify(tolte=[p["id"] for p in tolte])


@api.post("/coach/calendario/ripristina")
def ripristina():
    """Annulla un'eliminazione: rimette le stesse sedute, con gli stessi id e le stesse chiavi."""
    codici = _corpo().get("ids")
    if not isinstance(codici, list) or not codici or any(isinstance(x, bool) or not isinstance(x, int) for x in codici):
        raise ErroreApp(tr("Nessuna seduta da rimettere."))
    with archivio.database() as db:
        db.execute("BEGIN IMMEDIATE")
        istantanee = _istantanee(db)
        presenti = {r["id"]: r["origine"] for r in db.execute("SELECT id, origine FROM pianificati")}
        occupate = {istantanee[str(i)]["chiave"] for i, o in presenti.items() if o == "coach" and str(i) in istantanee}
        rimesse = []
        for codice in dict.fromkeys(codici):
            x = istantanee.get(str(codice))
            if x and codice not in presenti and x["chiave"] not in occupate:
                rimesse.append(_scrivi(db, x, codice))
                occupate.add(x["chiave"])
    return jsonify(rimesse=rimesse)


# --- L'orologio --------------------------------------------------------------------------------

def _da_mandare(settimana: object) -> tuple[list[dict], dict, dict]:
    """Le sedute ancora da fare di quella settimana che hanno dei passi, con la scheda; il piano; i dati."""
    s = storico()
    with archivio.database() as db:
        d = _dati(db, s)
    p = _con_schede(coach.piano(d, _lunedi(settimana, d)), d, s)
    a = d["oggi"].isoformat()
    return [x for x in p["sedute"] if x["stato"] in ("proposta", "in_calendario") and x["data"] >= a and orologio.passi(x, p["zone"].get(x["sport"]))], p, d


def _scelte(chiavi: object, pronte: list[dict]) -> list[dict]:
    if not isinstance(chiavi, list) or not chiavi or len(chiavi) > 50 or any(not isinstance(k, str) for k in chiavi):
        raise ErroreApp(tr("Scegli almeno una seduta."))
    scelte = [x for x in pronte if x["chiave"] in chiavi]
    if len(scelte) != len(set(chiavi)):
        raise ErroreApp(tr("Nel frattempo la settimana è cambiata. Chiudi, guarda le sedute e riprova."))
    return scelte


def _file(settimana: object, chiavi: object) -> dict[str, bytes]:
    pronte, p, _ = _da_mandare(settimana)
    return {orologio.nome_file(x): orologio.file_fit(x, p["zone"].get(x["sport"])) for x in _scelte(chiavi, pronte)}


@api.get("/coach/orologio")
def guarda_orologio():
    """Le sedute che si possono mandare e a che punto è il collegamento senza fili."""
    pronte, _, d = _da_mandare(request.args.get("settimana"))
    try:
        fili = {**senza_fili.stato(d["oggi"]), "errore": None}
    except ErroreApp as e:  # senza rete la finestra si apre lo stesso
        fili = {"garmin": "ignoto", "inviate": {}, "errore": str(e)}
    limite = (d["oggi"] + timedelta(days=senza_fili.GIORNI_AVANTI)).isoformat()
    return jsonify(**fili, sedute=[{**{k: x[k] for k in ("chiave", "data", "titolo", "sport", "durata_s")}, "senza_fili": x["sport"] in senza_fili.tipi_intervals, "presto": x["data"] >= limite} for x in pronte])


@api.post("/coach/orologio")
def manda_all_orologio():
    """Senza fili, attraverso Intervals.icu."""
    c = _corpo()
    pronte, p, d = _da_mandare(c.get("settimana"))
    scelte = _scelte(c.get("chiavi"), [x for x in pronte if x["sport"] in senza_fili.tipi_intervals])
    da = max(d["oggi"], date.fromisoformat(p["settimana"]["inizio"]))
    soglie = {k: (v or {}).get("fc") for k, v in d["soglie"].items()}
    # Una seduta già svolta oggi resta: è nel piano, anche se non è più da mandare.
    nel_piano, fine = {x["chiave"] for x in p["sedute"]}, date.fromisoformat(p["settimana"]["fine"])
    esito = senza_fili.manda(scelte, nel_piano, p["zone"], soglie, da, fine)
    api_verdetto.ricorda_inviate(scelte, nel_piano, da, fine)
    return jsonify(esito)


@api.put("/coach/orologio/chiave")
def collega_senza_fili():
    return jsonify(garmin=senza_fili.collega(str(_corpo().get("chiave", ""))))


@api.delete("/coach/orologio/chiave")
def scollega_senza_fili():
    senza_fili.scollega()
    return jsonify(ok=True)


@api.get("/coach/orologio/cavo")
def guarda_cavo():
    return jsonify(orologio=orologio.collegato())


@api.post("/coach/orologio/cavo")
def manda_con_il_cavo():
    c = _corpo()
    pronte, p, d = _da_mandare(c.get("settimana"))
    scelte = _scelte(c.get("chiavi"), pronte)
    orologio.copia({orologio.nome_file(x): orologio.file_fit(x, p["zone"].get(x["sport"])) for x in scelte})
    api_verdetto.ricorda_inviate(scelte, {x["chiave"] for x in p["sedute"]}, max(d["oggi"], date.fromisoformat(p["settimana"]["inizio"])), date.fromisoformat(p["settimana"]["fine"]))
    return jsonify(mandate=len(scelte))


@api.get("/coach/orologio/file")
def scarica_allenamenti():
    """Gli stessi file da copiare a mano: uno solo così com'è, più di uno in uno zip."""
    file = _file(request.args.get("settimana"), request.args.getlist("chiave"))
    nome, dati = next(iter(file.items()))
    if len(file) > 1:
        pacco = io.BytesIO()
        with zipfile.ZipFile(pacco, "w") as z:
            for n, x in file.items():
                z.writestr(n, x)
        nome, dati = "allenamenti-coach.zip", pacco.getvalue()
    return Response(dati, mimetype="application/octet-stream", headers={"Content-Disposition": f'attachment; filename="{nome}"'})
