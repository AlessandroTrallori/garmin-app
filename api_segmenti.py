"""API dei segmenti personali. Il riconoscimento dei passaggi sta in segmenti.py."""

from __future__ import annotations

import json
import logging
import threading
import time
from collections import Counter, OrderedDict

from flask import Blueprint, abort, jsonify, request

import analisi
import archivio
import segmenti
from analisi import _s, numero
from api_analisi import Storico, _corpo, storico
from archivio import ErroreApp
from lingua import tr, virgola

api = Blueprint("segmenti", __name__)

ATTESA = 3.0  # secondi: poi si risponde con i passaggi già trovati e `in_calcolo` dice quante tracce mancano
PUNTI_IN_MEMORIA = 2_000_000  # circa 100 MB: cinquecento uscite di un'ora
NOME_MASSIMO = 80

_lucchetto = threading.Lock()  # memorie qui sotto
_lavoro = threading.Lock()  # una ricerca alla volta: le altre trovano il lavoro fatto
_tracce: OrderedDict[int, tuple] = OrderedDict()  # id -> (firma, Traccia | None)
_anteprime: OrderedDict[tuple, dict] = OrderedDict()  # (file, attività, byte, da, a) -> {"dati", "sport", "gruppo", "ricerca", "passaggi"}
_ricerche: dict[tuple, segmenti.Ricerca] = {}  # (id, creato_il) del segmento
_salite: dict[tuple, list] = {}  # (id, firma) -> salite dell'attività
_eliminati: OrderedDict[int, tuple] = OrderedDict()  # ultimi segmenti tolti, per annullare


# --- Tracce e passaggi ----------------------------------------------------------------

def _gruppo(r: dict) -> list:
    """Si confrontano solo uscite dello stesso sport e dello stesso tipo: una bici elettrica non batte una bici."""
    return [r["sport"], r["_record"]]


def _firma(r: dict, byte: int) -> str:
    return f"{segmenti.VERSIONE}|{byte}|{r['sport']}|{int(r['_record'])}"


def _byte(db) -> dict[int, int]:
    return dict(db.execute("SELECT id, length(dati) FROM tracce WHERE stato = 'ok' AND dati IS NOT NULL"))


def _leggi_flussi(codice: int) -> tuple[dict | None, int]:
    with archivio.database() as db:
        riga = db.execute("SELECT dati FROM tracce WHERE id = ? AND stato = 'ok'", (codice,)).fetchone()
    if riga is None or riga["dati"] is None:
        return None, 0
    try:
        return archivio.spacchetta(riga["dati"]).get("flussi") or {}, len(riga["dati"])
    except Exception:
        logging.exception("Traccia illeggibile")
        return None, len(riga["dati"])


def _traccia(r: dict, byte: int) -> tuple[str, segmenti.Traccia | None]:
    """Traccia pronta e la sua firma vera: se nel frattempo è cambiata, la firma è quella nuova."""
    chiave, firma = (str(archivio.FILE_DB), r["id"]), _firma(r, byte)
    with _lucchetto:
        if chiave in _tracce and _tracce[chiave][0] == firma:
            _tracce.move_to_end(chiave)
            return _tracce[chiave]
    flussi, letti = _leggi_flussi(r["id"])
    try:
        pronta = segmenti.Traccia(flussi) if flussi else None
    except Exception:
        logging.exception("Traccia non confrontabile")
        pronta = None
    voce = (_firma(r, letti), pronta)
    with _lucchetto:
        _tracce[chiave] = voce
        _tracce.move_to_end(chiave)
        punti = sum(len(t) for _, t in _tracce.values() if t)
        while punti > PUNTI_IN_MEMORIA and len(_tracce) > 1:
            _, (_, vecchia) = _tracce.popitem(last=False)
            punti -= len(vecchia) if vecchia else 0
    return voce


def _candidate(s: Storico, ricerca: segmenti.Ricerca, gruppo: list) -> list[dict]:
    return [r for r in s.attivita if [r["sport"], r["_record"]] == gruppo and r["_giorno"] and (c := s.calcoli.get(r["id"])) and ricerca.possibile(c["celle"])]


def _cerca(ricerca: segmenti.Ricerca, r: dict, byte: int) -> tuple[str, list[dict]]:
    firma, traccia = _traccia(r, byte)
    try:
        return firma, ricerca.trova(traccia)
    except Exception:
        # Una traccia rovinata non deve bloccare le altre.
        logging.exception("Confronto non riuscito")
        return firma, []


def _elenco_salvati() -> list[dict]:
    with archivio.database() as db:
        righe = db.execute("SELECT * FROM segmenti ORDER BY id").fetchall()
    salvati = []
    for r in righe:
        dati = json.loads(r["dati"])
        salvati.append({**{k: r[k] for k in ("id", "nome", "sport", "attivita_id", "da_m", "a_m", "creato_il")}, "dati": dati})
    return salvati


def _ricerca(seg: dict) -> segmenti.Ricerca:
    chiave = (str(archivio.FILE_DB), seg["id"], seg["creato_il"], seg["da_m"], seg["a_m"])
    if chiave not in _ricerche:
        if len(_ricerche) > 500:
            _ricerche.clear()
        _ricerche[chiave] = segmenti.Ricerca(seg["dati"], seg["sport"])
    return _ricerche[chiave]


def _passaggi(s: Storico, salvati: list[dict], prima_id: int | None = None) -> tuple[dict[int, dict[int, list]], int]:
    """{segmento: {attività: passaggi}} e quante tracce restano da confrontare.

    Le attività nuove si agganciano qui: manca la loro riga in `passaggi`, oppure la firma non torna.
    """
    if not salvati:
        return {}, 0
    ids = tuple((x["id"], x["creato_il"]) for x in salvati)
    pronto = getattr(s, "_segmenti", None)
    if pronto and pronto[0] == ids:
        return pronto[1], 0
    fine = time.monotonic() + ATTESA
    mio = _lavoro.acquire(timeout=ATTESA)
    try:
        with archivio.database() as db:
            byte = _byte(db)
            righe = {(r["segmento_id"], r["attivita_id"]): (r["firma"], r["dati"]) for r in db.execute("SELECT * FROM passaggi")}
        risultato, da_fare, buone = {}, [], set()
        for seg in salvati:
            ricerca, trovati = _ricerca(seg), {}
            for r in _candidate(s, ricerca, seg["dati"]["gruppo"]):
                if r["id"] not in byte:
                    continue
                chiave = (seg["id"], r["id"])
                buone.add(chiave)
                if chiave in righe and righe[chiave][0] == _firma(r, byte[r["id"]]):
                    if passaggi := json.loads(righe[chiave][1]):
                        trovati[r["id"]] = passaggi
                else:
                    da_fare.append((r["id"] != prima_id, chiave, ricerca, r))
            risultato[seg["id"]] = trovati
        # Raggruppate per attività, così ogni traccia si apre una volta sola; prima quella chiesta, poi le più recenti.
        posto = {r["id"]: i for i, r in enumerate(s.attivita)}
        da_fare.sort(key=lambda x: (x[0], posto[x[1][1]]))
        nuove, fatte = [], 0
        for _, chiave, ricerca, r in da_fare if mio else ():
            if time.monotonic() > fine:
                break
            firma, passaggi = _cerca(ricerca, r, byte[r["id"]])
            nuove.append((*chiave, firma, json.dumps(passaggi, separators=(",", ":"))))
            fatte += 1
            if passaggi:
                risultato[chiave[0]][chiave[1]] = passaggi
        _salva(nuove, [c for c in righe if c not in buone and c[0] in risultato] if mio and not s.mancanti else [])
    finally:
        if mio:
            _lavoro.release()
    mancano = len({x[1][1] for x in da_fare[fatte:]})
    if not mancano:
        s._segmenti = (ids, risultato)
    return risultato, mancano


def _salva(nuove: list[tuple], vecchie: list[tuple]) -> None:
    if not nuove and not vecchie:
        return
    with archivio.database() as db:
        # Il segmento può essere stato eliminato durante la ricerca: niente righe orfane.
        db.executemany(
            """INSERT INTO passaggi(segmento_id, attivita_id, firma, dati) SELECT ?, ?, ?, ? WHERE EXISTS (SELECT 1 FROM segmenti WHERE id = ?)
               ON CONFLICT(segmento_id, attivita_id) DO UPDATE SET firma = excluded.firma, dati = excluded.dati""", [(*riga, riga[0]) for riga in nuove])
        db.executemany("DELETE FROM passaggi WHERE segmento_id = ? AND attivita_id = ?", vecchie)


# --- Forma delle risposte ---------------------------------------------------------------

def _classifica(s: Storico, trovati: dict[int, list]) -> list[dict]:
    """Tutti i passaggi dal più veloce, con la posizione (a pari tempo, pari posizione)."""
    tutti = []
    for codice, passaggi in trovati.items():
        if r := s.per_id.get(codice):
            for p in passaggi:
                tutti.append({"attivita_id": codice, "nome": r["nome"], "data": r["_giorno"].isoformat(), "inizio": r["inizio"], "posizione": 0, **p})
    tutti.sort(key=lambda p: (p["tempo_s"], p["inizio"], p["inizio_s"]))
    for i, p in enumerate(tutti):
        p["posizione"] = tutti[i - 1]["posizione"] if i and p["tempo_s"] == tutti[i - 1]["tempo_s"] else i + 1
    return tutti


def _voce(seg: dict, classifica: list[dict]) -> dict:
    dati = seg["dati"]
    breve = lambda p: {k: p[k] for k in ("attivita_id", "data", "tempo_s")}  # noqa: E731
    voce = {
        "id": seg.get("id"), "nome": seg.get("nome"), "sport": seg["sport"], "attivita_id": seg["attivita_id"], "da_m": dati["da_m"], "a_m": dati["a_m"],
        **{k: dati[k] for k in ("distanza_m", "dislivello_m", "pendenza", "linea", "quota")}, "n": len(classifica), "migliore": None, "ultimo": None, "storia": [],
    }
    if classifica:
        cronologia = sorted(classifica, key=lambda p: (p["inizio"], p["inizio_s"]))
        ultimo, migliore = cronologia[-1], classifica[0]
        voce["migliore"] = breve(migliore)
        voce["ultimo"] = {**breve(ultimo), "posizione": ultimo["posizione"], "distacco_s": round(ultimo["tempo_s"] - migliore["tempo_s"], 1)}
        voce["storia"] = [[p["data"], p["tempo_s"]] for p in cronologia]
    return voce


def _cerca_segmento(codice: int) -> dict:
    return next((x for x in _elenco_salvati() if x["id"] == codice), None) or abort(404)


# --- Lettura -------------------------------------------------------------------------------

@api.get("/segmenti")
def elenco():
    quale = request.args.get("attivita")
    if quale is not None:
        try:
            quale = int(quale)
        except ValueError:
            raise ErroreApp(tr("L'attività indicata non è valida.")) from None
    s, salvati = storico(), _elenco_salvati()
    trovati, mancano = _passaggi(s, salvati, quale)
    voci = []
    for seg in salvati:
        classifica = _classifica(s, trovati.get(seg["id"], {}))
        voce = _voce(seg, classifica)
        if quale is not None:
            campi = ("tempo_s", "posizione", "inizio_s", "fine_s", "da_m", "a_m")
            voce["qui"] = sorted(({k: p[k] for k in campi} for p in classifica if p["attivita_id"] == quale), key=lambda p: p["inizio_s"])
            if not voce["qui"]:
                continue
        voci.append(voce)
    voci.sort(key=lambda v: (v["ultimo"]["data"] if v["ultimo"] else "", v["id"]), reverse=True)
    return jsonify(segmenti=voci, in_calcolo=len(s.mancanti) + mancano)


@api.get("/segmenti/<int:codice>")
def dettaglio(codice: int):
    seg, s = _cerca_segmento(codice), storico()
    salvati = _elenco_salvati()
    trovati, mancano = _passaggi(s, salvati)
    classifica = _classifica(s, trovati.get(codice, {}))
    return jsonify(**_voce(seg, classifica), passaggi=classifica, in_calcolo=len(s.mancanti) + mancano)


# --- Creazione, modifica, eliminazione ------------------------------------------------------

def _tratto(c: dict) -> tuple[int, float, float]:
    codice, da, a = c.get("attivita_id"), numero(c.get("da_m")), numero(c.get("a_m"))
    if isinstance(codice, bool) or not isinstance(codice, int):
        raise ErroreApp(tr("Manca l'attività da cui prendere il tratto."))
    if da is None or a is None or da < 0 or a > 1e7:
        raise ErroreApp(tr("L'inizio e la fine del tratto non sono validi."))
    if a <= da:
        raise ErroreApp(tr("La fine del tratto deve venire dopo l'inizio."))
    return codice, float(da), float(a)


def _nome(v: object) -> str:
    if not isinstance(v, str) or not (nome := " ".join(v.split())):
        raise ErroreApp(tr("Dai un nome al segmento."))
    if len(nome) > NOME_MASSIMO:
        raise ErroreApp(tr("Il nome è troppo lungo: al massimo {} caratteri.", NOME_MASSIMO))
    return nome


def _prepara(s: Storico, codice: int, da: float, a: float) -> dict:
    """Riferimento e passaggi già trovati di un tratto non ancora salvato."""
    r = s.per_id.get(codice)
    if r is None:
        raise ErroreApp(tr("Questa attività non c'è più."))
    with archivio.database() as db:
        riga = db.execute("SELECT length(dati) FROM tracce WHERE id = ? AND stato = 'ok'", (codice,)).fetchone()
    chiave = (str(archivio.FILE_DB), codice, riga[0] if riga else None, round(da), round(a))
    with _lucchetto:
        if chiave in _anteprime:
            _anteprime.move_to_end(chiave)
            return _anteprime[chiave]
    flussi, _ = _leggi_flussi(codice)
    if not flussi:
        raise ErroreApp(tr("Questa attività non ha una traccia: per un segmento serve un percorso GPS."))
    dati = {**segmenti.riferimento(flussi, da, a, r["sport"]), "gruppo": _gruppo(r)}
    voce = {"dati": dati, "sport": r["sport"], "attivita_id": codice, "ricerca": segmenti.Ricerca(dati, r["sport"]), "passaggi": {}}
    with _lucchetto:
        voce = _anteprime.setdefault(chiave, voce)
        while len(_anteprime) > 60:
            _anteprime.popitem(last=False)
    return voce


def _completa(s: Storico, voce: dict, attesa: float) -> tuple[dict[int, list], int]:
    """Cerca i passaggi di un'anteprima entro il tempo dato: quelli già trovati restano."""
    fine = time.monotonic() + attesa
    with archivio.database() as db:
        byte = _byte(db)
    candidate = [r for r in _candidate(s, voce["ricerca"], voce["dati"]["gruppo"]) if r["id"] in byte]
    candidate.sort(key=lambda r: r["id"] != voce["attivita_id"])
    trovati, mancano = {}, 0
    for r in candidate:
        noto = voce["passaggi"].get(r["id"])
        if noto is None or noto[0] != _firma(r, byte[r["id"]]):
            if time.monotonic() > fine:
                mancano += 1
                continue
            noto = voce["passaggi"][r["id"]] = _cerca(voce["ricerca"], r, byte[r["id"]])
        if noto[1]:
            trovati[r["id"]] = noto[1]
    return trovati, mancano


@api.post("/segmenti/anteprima")
def anteprima():
    codice, da, a = _tratto(_corpo())
    s = storico()
    voce = _prepara(s, codice, da, a)
    trovati, mancano = _completa(s, voce, ATTESA)
    classifica = _classifica(s, trovati)
    return jsonify(**_voce(voce, classifica), passaggi=classifica, in_calcolo=len(s.mancanti) + mancano)


@api.post("/segmenti")
def nuovo():
    c = _corpo()
    # Annulla dopo un'eliminazione: torna lo stesso segmento, anche se l'attività di partenza non c'è più.
    if (vecchio := c.get("ripristina")) is not None:
        with _lucchetto:
            tolto = _eliminati.get(vecchio) if isinstance(vecchio, int) else None
        if tolto:
            with archivio.database() as db:
                db.execute("INSERT INTO segmenti(id, nome, sport, attivita_id, da_m, a_m, dati, creato_il) VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(id) DO NOTHING", tolto)
            with _lucchetto:
                _eliminati.pop(vecchio, None)
            return jsonify(id=tolto[0], nome=tolto[1])
    nome, (codice, da, a) = _nome(c.get("nome")), _tratto(c)
    s = storico()
    voce = _prepara(s, codice, da, a)
    dati = voce["dati"]
    riga = (nome, voce["sport"], codice, dati["da_m"], dati["a_m"], json.dumps(dati, separators=(",", ":")), archivio.adesso())
    with archivio.database() as db:
        db.execute("BEGIN IMMEDIATE")
        uguale = db.execute("SELECT nome FROM segmenti WHERE attivita_id = ? AND ABS(da_m - ?) < 5 AND ABS(a_m - ?) < 5", (codice, dati["da_m"], dati["a_m"])).fetchone()
        if uguale:
            raise ErroreApp(tr("Questo tratto è già tra i segmenti: «{}».", uguale['nome']))
        nuovo_id = db.execute("INSERT INTO segmenti(nome, sport, attivita_id, da_m, a_m, dati, creato_il) VALUES (?,?,?,?,?,?,?)", riga).lastrowid
        # I passaggi visti nell'anteprima non si cercano di nuovo.
        db.executemany("INSERT INTO passaggi(segmento_id, attivita_id, firma, dati) VALUES (?,?,?,?)",
                       [(nuovo_id, k, firma, json.dumps(p, separators=(",", ":"))) for k, (firma, p) in list(voce["passaggi"].items())])
    return jsonify(id=nuovo_id, nome=nome)


@api.patch("/segmenti/<int:codice>")
def rinomina(codice: int):
    nome = _nome(_corpo().get("nome"))
    with archivio.database() as db:
        if not db.execute("UPDATE segmenti SET nome = ? WHERE id = ?", (nome, codice)).rowcount:
            abort(404)
    return jsonify(id=codice, nome=nome)


@api.delete("/segmenti/<int:codice>")
def elimina(codice: int):
    with archivio.database() as db:
        db.execute("BEGIN IMMEDIATE")
        riga = db.execute("SELECT id, nome, sport, attivita_id, da_m, a_m, dati, creato_il FROM segmenti WHERE id = ?", (codice,)).fetchone() or abort(404)
        db.execute("DELETE FROM passaggi WHERE segmento_id = ?", (codice,))
        db.execute("DELETE FROM segmenti WHERE id = ?", (codice,))
    with _lucchetto:
        _eliminati[codice] = tuple(riga)
        while len(_eliminati) > 50:
            _eliminati.popitem(last=False)
    return jsonify(ok=True)


# --- Suggerimenti ------------------------------------------------------------------------------


def _suggerimenti(s: Storico, salvati: list[dict]) -> tuple[list[dict], int]:
    fine = time.monotonic() + ATTESA
    with archivio.database() as db:
        byte = _byte(db)
    uscite = [r for r in s.attivita if r["sport"] in segmenti.SALITE and r["_record"] and r["_giorno"] and r["id"] in byte
              and (c := s.calcoli.get(r["id"])) and c["celle"]]
    file, mancano, proposte = str(archivio.FILE_DB), 0, []

    # Salite: di ogni uscita si leggono una volta sola e restano in memoria.
    for r in uscite:
        chiave = (file, r["id"], _firma(r, byte[r["id"]]))
        if chiave not in _salite:
            if time.monotonic() > fine - 1:
                mancano += 1
                continue
            flussi, _ = _leggi_flussi(r["id"])
            try:
                _salite[chiave] = segmenti.salite(flussi or {}, r["sport"])
            except Exception:
                logging.exception("Salite non leggibili")
                _salite[chiave] = []
        proposte += [{**x, "r": r, "tipo": "salita"} for x in _salite[chiave]]

    gia = [(x["sport"], x["dati"]["rif"]) for x in salvati]
    scelti: list[dict] = []

    def prova(p: dict) -> bool:
        """Aggiunge la proposta se il tratto è valido e non ripete uno già scelto."""
        nonlocal mancano
        r = p["r"]
        try:
            voce = _prepara(s, r["id"], p["da_m"], p["a_m"])
        except ErroreApp:
            return False
        dati = voce["dati"]
        if any(sport == r["sport"] and segmenti.sovrapposti(dati["rif"], rif) > 0.35 for sport, rif in gia):
            return False
        trovati, resto = _completa(s, voce, max(0.0, fine - time.monotonic()))
        mancano += resto
        n = sum(map(len, trovati.values()))
        if not n or (p["tipo"] == "ripetuto" and n < 2 and not resto):
            return False
        gia.append((r["sport"], dati["rif"]))
        volte, dove = tr("{} passaggi", n) if n > 1 else tr("un passaggio"), virgola(f"{dati['da_m'] / 1000:.1f}")
        motivo = tr("{} m di salita, {}", round(p['dislivello_m']), volte) if p["tipo"] == "salita" else volte
        nome = tr("{}, {}dal km {}", r['nome'][:50], tr('salita ') if p['tipo'] == 'salita' else '', dove)
        scelti.append({
            "attivita_id": r["id"], "da_m": dati["da_m"], "a_m": dati["a_m"], "motivo": motivo, "tipo": p["tipo"], "sport": r["sport"], "nome": nome,
            **{k: dati[k] for k in ("distanza_m", "dislivello_m", "pendenza", "linea", "quota")}, "n": n,
        })
        return True

    def strada(p: dict) -> float:
        """Metri percorsi in tutto su un tratto, sommando i passaggi veri."""
        try:
            passaggi, _ = _completa(s, _prepara(s, p["r"]["id"], p["da_m"], p["a_m"]), max(0.0, fine - time.monotonic()))
        except ErroreApp:
            return 0
        return sum(map(len, passaggi.values())) * (p["a_m"] - p["da_m"])

    # Prima le salite dove si passa di più: le celle bastano per una stima, i passaggi veri li conta `prova`.
    conta = {sport: Counter(c for r in uscite if r["sport"] == sport for c in s.calcoli[r["id"]]["celle"]) for sport in segmenti.SALITE}
    presi = 0
    for p in sorted(proposte, key=lambda p: -conta[p["r"]["sport"]][p["cella"]] * p["dislivello_m"])[:60]:
        presi += prova(p)
        if presi == 4:
            break

    for sport, volte in conta.items():
        coperte: set[int] = set()
        trovati, lato = 0, 1 << analisi.ZOOM_CELLE
        # Le celle più battute sono spesso vicino a casa, dove il tratto comune è troppo corto: si prova più lontano.
        for _ in range(60):
            if trovati == 2 or time.monotonic() > fine:
                break
            centro = max((c for c in volte if c not in coperte), key=lambda c: (volte[c], c), default=None)
            if centro is None or volte[centro] < 2:
                break
            coperte.update(centro + dx * lato + dy for dx in (-1, 0, 1) for dy in (-1, 0, 1))
            r = next(r for r in uscite if r["sport"] == sport and centro in s.calcoli[r["id"]]["celle"])
            traccia = _traccia(r, byte[r["id"]])[1]
            pezzi = segmenti.tratti_ripetuti(traccia, volte, centro, sport) if traccia and len(traccia) > 2 else []
            for p in sorted(({"da_m": da, "a_m": a, "celle": celle, "r": r, "tipo": "ripetuto"} for da, a, celle in pezzi), key=strada, reverse=True):
                coperte |= p["celle"]
                if prova(p):
                    trovati += 1
                    coperte |= s.calcoli[r["id"]]["celle"]  # il prossimo su un altro percorso
                    break
    return sorted(scelti, key=lambda x: -x["n"])[:8], mancano


@api.get("/segmenti/suggeriti")
def suggeriti():
    s, salvati = storico(), _elenco_salvati()
    chiave = tuple((x["id"], x["creato_il"]) for x in salvati)
    pronto = getattr(s, "_suggeriti", None)
    if not pronto or pronto[0] != chiave:
        voci, mancano = _suggerimenti(s, salvati)
        pronto = (chiave, voci, mancano)
        if not mancano:
            s._suggeriti = pronto
    return jsonify(suggeriti=pronto[1], in_calcolo=len(s.mancanti) + pronto[2])


SPIEGAZIONI: dict = {
    "segmenti": _s(
        "Segmenti",
        "Un tratto di strada scelto da te: l'app trova tutte le volte che l'hai percorso e mette in fila i tempi.",
        "Un passaggio vale se attraversa l'inizio e la fine nello stesso verso, resta entro 40 m dalla linea del tratto (di solito molto meno: "
        "in mezzo al passaggio il distacco non supera 22 m) e copre una distanza simile. "
        "Il tempo è quello tra i due attraversamenti, calcolato anche tra un punto GPS e l'altro. "
        "Più passaggi nella stessa uscita contano tutti. Pendenza = differenza di quota tra fine e inizio ÷ lunghezza.",
        "Posizione, distanza e tempo delle tracce, in tutto lo storico dello stesso sport. Bici elettrica e allenamenti virtuali si confrontano solo tra loro. "
        "Quota lisciata su 60 m.",
        "Le soste dentro il tratto contano nel tempo; quelle a meno di 15 m dall'inizio o dalla fine no. "
        "Il GPS sbaglia di alcuni metri, quindi differenze di uno o due secondi di corsa possono essere solo rumore. Due strade parallele a meno di circa 25 m non si distinguono. "
        f"Se il segnale manca all'inizio o alla fine, il passaggio non si conta. Servono almeno {segmenti.MINIMO_ALTRI} m ({segmenti.MINIMO['bici']} m in bici) "
        f"e i primi e gli ultimi {segmenti.BORDO} m di un'attività restano fuori.",
    ),
}
