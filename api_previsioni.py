"""Previsioni dei tempi di gara e gare in programma. I calcoli puri stanno in previsioni.py."""

from __future__ import annotations

import logging
import threading
from datetime import date, timedelta

from flask import Blueprint, abort, jsonify

import archivio
import previsioni as calcolo
from analisi import _s, numero
from api_analisi import Storico, _corpo, _data, oggi, storico, tabella_record
from archivio import ErroreApp
from lingua import tr

api = Blueprint("previsioni", __name__)

GARA_MIN_M, GARA_MAX_M = 400, 250_000


def _facoltativo(v: object, cosa: str) -> float | None:
    if v is None or v == "":
        return None
    n = numero(v)
    if n is None:
        raise ErroreApp(tr("{} deve essere un numero.", cosa))
    return n


def valida_gara(c: dict) -> dict:
    nome = c.get("nome")
    if not isinstance(nome, str) or not nome.strip():
        raise ErroreApp(tr("Scrivi il nome della gara."))
    if len(nome.strip()) > 120:
        raise ErroreApp(tr("Il nome della gara è troppo lungo: al massimo 120 caratteri."))
    data = _data(c.get("data"), tr("La data della gara"))
    if not 2000 <= data.year <= 2100:
        raise ErroreApp(tr("La data della gara non è plausibile: controlla l'anno."))
    distanza = numero(c.get("distanza_m"))
    if distanza is None or not GARA_MIN_M <= distanza <= GARA_MAX_M:
        raise ErroreApp(tr("La distanza deve essere tra 0,4 e 250 km."))
    salita = _facoltativo(c.get("dislivello_m"), tr("Il dislivello"))
    if salita is not None and not 0 <= salita <= distanza * 0.25:
        raise ErroreApp(tr("Il dislivello non è plausibile per questa distanza: servono i metri di salita in totale."))
    obiettivo = _facoltativo(c.get("tempo_obiettivo_s"), tr("Il tempo obiettivo"))
    # Da 2:00 al km (nessuno corre così a lungo) a 20:00 al km (camminata lenta).
    if obiettivo is not None and not 0.12 * distanza <= obiettivo <= 1.2 * distanza:
        raise ErroreApp(tr("Il tempo obiettivo non è plausibile per questa distanza: controlla ore, minuti e secondi."))
    return {"data": data.isoformat(), "nome": " ".join(nome.split()), "distanza_m": distanza, "dislivello_m": salita, "tempo_obiettivo_s": obiettivo}


def elenco_gare() -> list[dict]:
    """Tutte le gare, dalla più lontana nel passato; `giorni_mancanti` è negativo se già passata."""
    adesso = oggi()
    with archivio.database() as db:
        righe = db.execute("SELECT id, data, nome, distanza_m, dislivello_m, tempo_obiettivo_s FROM gare ORDER BY data, id").fetchall()
    return [{**dict(r), "giorni_mancanti": (_data(r["data"]) - adesso).days} for r in righe]


@api.get("/gare")
def gare():
    return jsonify(gare=elenco_gare())


@api.post("/gare")
def nuova_gara():
    corpo = _corpo()
    gara = valida_gara(corpo)
    # `ripristina`: chi annulla un'eliminazione può rimettere anche una gara già corsa.
    if _data(gara["data"]) < oggi() and corpo.get("ripristina") is not True:
        raise ErroreApp(tr("La data della gara è già passata: scegli oggi o un giorno futuro."))
    with archivio.database() as db:
        # La stessa gara inviata due volte resta una sola, con gli ultimi dislivello e obiettivo.
        uguale = db.execute("SELECT id FROM gare WHERE data = ? AND nome = ? AND distanza_m = ?", (gara["data"], gara["nome"], gara["distanza_m"])).fetchone()
        if uguale:
            codice = uguale["id"]
            db.execute("UPDATE gare SET dislivello_m = ?, tempo_obiettivo_s = ? WHERE id = ?", (gara["dislivello_m"], gara["tempo_obiettivo_s"], codice))
        else:
            codice = db.execute(
                "INSERT INTO gare(data, nome, distanza_m, dislivello_m, tempo_obiettivo_s) VALUES (?,?,?,?,?)", tuple(gara.values())
            ).lastrowid
    return jsonify(id=codice, **gara, giorni_mancanti=(_data(gara["data"]) - oggi()).days)


@api.delete("/gare/<int:codice>")
def elimina_gara(codice: int):
    with archivio.database() as db:
        if not db.execute("DELETE FROM gare WHERE id = ?", (codice,)).rowcount:
            abort(404)
    return jsonify(ok=True)


# --- Dati per i calcoli ----------------------------------------------------------------

_letture: dict[int, tuple] = {}  # id -> (firma, lettura della traccia)
_lucchetto = threading.Lock()


def _lettura(r: dict) -> dict:
    """La traccia si legge una volta sola: la firma cambia se Garmin ne manda una nuova."""
    with archivio.database() as db:
        riga = db.execute("SELECT length(dati) FROM tracce WHERE id = ? AND stato = 'ok' AND dati IS NOT NULL", (r["id"],)).fetchone()
        firma = (str(archivio.FILE_DB), riga[0] if riga else None, r["distanza_m"], r["durata_s"], r["fc_media"], r["dislivello_m"])
        if _letture.get(r["id"], (None,))[0] == firma:
            return _letture[r["id"]][1]
        blob = db.execute("SELECT dati FROM tracce WHERE id = ?", (r["id"],)).fetchone()[0] if riga else None
    lettura = None
    if blob:
        try:
            lettura = calcolo.leggi_traccia(archivio.spacchetta(blob).get("flussi") or {})
        except Exception:
            logging.exception("Traccia non leggibile per le previsioni")
    if lettura is None or not lettura["lunga_m"]:
        lettura = calcolo.senza_traccia(r["distanza_m"], r["durata_s"], r["fc_media"], r["dislivello_m"])
    _letture[r["id"]] = (firma, lettura)
    return lettura


def prove(s: Storico) -> list[dict]:
    """Le corse all'aperto fino a oggi, lette e corrette. I tapis roulant hanno `_record` falso."""
    def crea():
        corse, adesso = [], oggi()
        with _lucchetto:
            for r in s.attivita:
                if r["sport"] == "corsa" and r["_record"] and r["_giorno"] and r["_giorno"] <= adesso:
                    lettura = _lettura(r)
                    # Il tempo dei record è cercato punto per punto: è un filo più preciso della griglia.
                    esatti = (s.calcoli.get(r["id"]) or {}).get("migliori") or {}
                    sforzi = [{**x, "grezzo_s": min(x["grezzo_s"], esatti.get(str(x["distanza_m"]), x["grezzo_s"]))} for x in lettura["sforzi"]]
                    corse.append({"id": r["id"], "giorno": r["_giorno"], "temperatura": r["_dettagli"]["temperatura_max"], "lettura": {**lettura, "sforzi": sforzi}})
        return calcolo.prove_corse(corse, calcolo.riferimenti(s.soglie["corsa"]))
    return s.memo(("previsioni", "prove", oggi()), crea)


def _volume(s: Storico, giorno: date) -> float:
    """Metri di corsa a settimana nelle ultime otto settimane."""
    return sum(r["distanza_m"] or 0 for r in s.attivita
               if r["sport"] == "corsa" and r["_giorno"] and 0 <= (giorno - r["_giorno"]).days < 56) / 8


def stima_attuale(s: Storico) -> tuple[dict | None, dict | None]:
    def crea():
        p = prove(s)
        verifica = calcolo.verifica(p)
        stima = calcolo.stima(p, oggi())
        if stima:
            stima["scala"] = calcolo.scala_margine(verifica)
        return stima, verifica
    return s.memo(("previsioni", "stima", oggi()), crea)


def _motivo(s: Storico, stima: dict | None) -> str:
    corse = [r for r in s.attivita if r["sport"] == "corsa" and r["_giorno"] and r["_giorno"] <= oggi()]
    if not corse:
        return tr("Non c'è ancora nessuna corsa. Ne servono tre all'aperto, di almeno 3 km e con la frequenza cardiaca.")
    recenti = [r for r in corse if (oggi() - r["_giorno"]).days <= calcolo.FINESTRA]
    if not recenti:
        return tr("Negli ultimi quattro mesi non ci sono corse: la forma di allora non dice quella di oggi. Ne servono tre nuove, di almeno 3 km.")
    if s.soglie["corsa"]["fc"] is None:
        return (tr("Manca la soglia cardiaca, quindi non si capisce quanto fossero impegnative le corse. "
                "Garmin la calcola da FC massima e a riposo: controllale nelle impostazioni di Garmin Connect."))
    if stima is None:
        return tr("Nessuna corsa recente adatta: servono corse all'aperto di almeno 3 km, con distanza e tempo.")
    n = stima["utili"]
    trovate = tr("non ce n'è ancora nessuna") if n == 0 else tr("per ora ce n'è una") if n == 1 else tr("per ora ce ne sono {}", n)
    return (tr("Servono almeno {} corse all'aperto di almeno 3 km con la frequenza cardiaca, negli ultimi quattro mesi: {}. In alternativa basta una corsa tirata di 5 km.", calcolo.CORSE_MINIME, trovate))


def _fonti(s: Storico, stima: dict) -> list[dict]:
    voci = [v for v in stima["fonti"] if v["limite"] or v["peso"] >= 0.02][:6]
    return [{
        "attivita_id": v["attivita_id"], "nome": s.per_id[v["attivita_id"]]["nome"], "data": v["giorno"].isoformat(), "distanza_m": round(v["distanza_m"]),
        "tempo_s": round(v["tempo_s"]), "peso": round(v["peso"], 3), "tipo": v["tipo"], "fc_media": round(v["fc"]) if v["fc"] else None,
        "impegno": round(v["impegno"], 2) if v["impegno"] is not None else None, "limite": v["limite"],
    } for v in voci]


def _record(s: Storico) -> dict:
    """Record per distanza, con una nota se il tempo non vale come limite (in discesa o vecchio)."""
    per_corsa = {p["id"]: p for p in prove(s)}
    letture = {codice: _letture.get(codice, (None, {"sforzi": []}))[1] for codice in per_corsa}
    risultato = {}
    for r in tabella_record(s, "corsa"):
        nota, giorni = None, (oggi() - _data(r["data"])).days
        for x in letture.get(r["attivita_id"], {"sforzi": []})["sforzi"]:
            if x["distanza_m"] == r["distanza_m"] and x["discesa"] > 3:
                nota = tr("in discesa, {} m ogni km", round(x['discesa']))
        if nota is None and giorni > calcolo.RECORD_FRESCO:
            nota = tr("di {} mesi fa", round(giorni / 30.4))
        risultato[r["distanza_m"]] = {"record_s": r["tempo_s"], "record_id": r["attivita_id"], "record_nota": nota}
    return risultato


def _distanze(s: Storico, stima: dict) -> tuple[list[dict], list[dict]]:
    """(previsioni, distanze non ancora sostenibili con il motivo)."""
    volume, record, fonti = _volume(s, oggi()), _record(s), _fonti(s, stima)
    si, no = [], []
    for distanza, etichetta in calcolo.DISTANZE:
        if manca := calcolo.manca_per(stima, distanza, volume):
            no.append({"distanza_m": distanza, "etichetta": etichetta, "motivo": manca})
            continue
        p = calcolo.prevedi(stima, distanza)
        si.append({"distanza_m": distanza, "etichetta": etichetta, **p, "passo_s_km": round(p["tempo_s"] / distanza * 1000, 1),
                   "record_s": None, "record_id": None, "record_nota": None, **record.get(distanza, {}), "fonti": fonti})
    return si, no


def _storia(s: Storico) -> list[dict]:
    """Una previsione alla settimana per l'ultimo anno, ognuna con le sole corse già fatte quel giorno."""
    elenco, adesso, tutte = [], oggi(), prove(s)
    for indietro in range(52, -1, -1):
        giorno = adesso - timedelta(days=7 * indietro)
        stima = calcolo.stima(tutte, giorno)
        if not calcolo.basta(stima):
            continue
        volume, tempi, margini = _volume(s, giorno), {}, {}
        for distanza, _ in calcolo.DISTANZE:
            if calcolo.manca_per(stima, distanza, volume) is None:
                p = calcolo.prevedi(stima, distanza)
                tempi[str(distanza)], margini[str(distanza)] = p["tempo_s"], [p["min_s"], p["max_s"]]
        if tempi:
            elenco.append({"data": giorno.isoformat(), "tempi": tempi, "margini": margini})
    return elenco


def _prova(s: Storico, stima: dict | None, distanze: list[dict]) -> dict:
    """Il test che stringerebbe di più il margine, con il guadagno calcolato."""
    come = tr("Dopo 15 minuti facili, corri {} km in piano al ritmo più veloce che riesci a tenere costante, con la fascia o l'orologio ben stretto. ")
    if not distanze:
        return {"consigliata": True, "distanza_m": 5000, "testo": come.format(5) + tr("Da sola basta per la prima previsione.")}
    lunga = 5000 if stima["lunga_m"] >= 5000 else 3000
    dopo = calcolo.con_prova(prove(s), stima, oggi(), lunga)
    effetto = [{"distanza_m": d["distanza_m"], "prima_pct": d["margine_pct"], "dopo_pct": min(d["margine_pct"], calcolo.prevedi(dopo, d["distanza_m"])["margine_pct"])}
               for d in distanze]
    guadagno = max(e["prima_pct"] - e["dopo_pct"] for e in effetto)
    vicina = next((g for g in elenco_gare() if 0 <= g["giorni_mancanti"] <= 10), None)
    if vicina:
        return {"consigliata": False, "distanza_m": lunga, "effetto": effetto,
                "testo": tr("«{}» è vicina: niente test adesso, sarà la gara a dire il tempo vero.", vicina['nome'])}
    if guadagno < 1:
        return {"consigliata": False, "distanza_m": lunga, "effetto": effetto,
                "testo": tr("Per ora un test non serve: negli ultimi mesi c'è già almeno uno sforzo impegnativo e il margine cambierebbe poco.")}
    return {"consigliata": True, "distanza_m": lunga, "effetto": effetto, "testo": come.format(lunga // 1000) + tr("Scegli un giorno di gambe fresche.")}


def previsione_gara(s: Storico, stima: dict | None, g: dict) -> dict:
    """La gara con il tempo previsto; tutto `null`, con il motivo, se i dati non bastano."""
    voce = {k: g[k] for k in ("id", "nome", "data", "distanza_m", "dislivello_m", "tempo_obiettivo_s", "giorni_mancanti")}
    vuota = {"tempo_s": None, "min_s": None, "max_s": None, "passo_s_km": None, "affidabilita": None, "differenza_s": None, "giudizio": None}
    if not calcolo.basta(stima):
        return {**voce, **vuota, "motivo": tr("Non ci sono ancora abbastanza corse per una previsione.")}
    if manca := calcolo.manca_per(stima, g["distanza_m"], _volume(s, oggi())):
        return {**voce, **vuota, "motivo": manca}
    salita = g["dislivello_m"] or 0
    p = calcolo.prevedi(stima, g["distanza_m"], salita, g["giorni_mancanti"])
    piano = calcolo.prevedi(stima, g["distanza_m"], 0, g["giorni_mancanti"])
    voluto, giudizio = g["tempo_obiettivo_s"], None
    if voluto is not None:
        giudizio = "oltre_il_margine" if voluto < p["min_s"] else "alla_portata" if voluto >= p["tempo_s"] else "ambizioso"
    return {**voce, **{k: p[k] for k in ("tempo_s", "min_s", "max_s", "margine_pct", "affidabilita")}, "passo_s_km": round(p["tempo_s"] / g["distanza_m"] * 1000, 1),
            "salita_s": p["tempo_s"] - piano["tempo_s"], "differenza_s": None if voluto is None else round(p["tempo_s"] - voluto), "giudizio": giudizio, "motivo": None}


def _corsa_la_gara(s: Storico, g: dict) -> dict:
    """Gara passata: la corsa di quel giorno con quella distanza, se c'è."""
    trovata = min((r for r in s.attivita if r["sport"] == "corsa" and r["_giorno"] and r["_giorno"].isoformat() == g["data"]
                   and r["distanza_m"] and r["durata_s"] and abs(r["distanza_m"] / g["distanza_m"] - 1) <= 0.08),
                  key=lambda r: abs(r["distanza_m"] - g["distanza_m"]), default=None)
    return {**g, "attivita_id": trovata["id"] if trovata else None, "risultato_s": trovata["durata_s"] if trovata else None}


@api.get("/previsioni")
def previsioni():
    s = storico()
    stima, verifica = stima_attuale(s)
    pronta = calcolo.basta(stima)
    distanze, future = _distanze(s, stima) if pronta else ([], [])
    gare = elenco_gare()
    soglia = s.soglie["corsa"]
    return jsonify(
        distanze=distanze, non_ancora=future,
        motivo=None if distanze else (future[0]["motivo"] if future else _motivo(s, stima)),
        metodo={
            "esponente": round(stima["k"], 3) if pronta else calcolo.ESPONENTE,
            "origine": "personale" if pronta and stima["k_sd"] < 0.9 * calcolo.ESPONENTE_SD else "predefinito",
            "quota_sforzi": round(stima["quota_sforzi"], 2) if pronta else None, "sforzi_duri": stima["duri"] if stima else 0,
            "corse_utili": stima["utili"] if stima else 0, "piu_lunga_m": round(stima["lunga_m"]) if stima else None,
            "soglia_fc": soglia["fc"], "soglia_origine": soglia["origine"],
        },
        storia=s.memo(("previsioni", "storia", oggi()), lambda: _storia(s)) if pronta else [],
        prova=_prova(s, stima, distanze),
        verifica={k: v for k, v in verifica.items() if k != "somma_z2"} if verifica else None,
        gare=[previsione_gara(s, stima, g) for g in gare if g["giorni_mancanti"] >= 0],
        gare_passate=[_corsa_la_gara(s, g) for g in reversed(gare) if g["giorni_mancanti"] < 0],
        in_calcolo=len(s.mancanti),
    )


SPIEGAZIONI = {
    "previsione": _s(
        "Tempo di gara previsto",
        "Il tempo più probabile oggi, in piano e con temperatura mite, ricavato dalle tue corse e da quanto erano impegnative.",
        "Due stime diverse, unite dando più peso alla più sicura.\n"
        "1. Sforzi: il tratto più veloce di ogni corsa (da 3 km in su). Se il battito era vicino alla soglia vale quasi come una gara; "
        "se era tranquillo il tempo viene accorciato in base a quanto margine restava, e pesa poco.\n"
        "2. Passo e battito: nei chilometri regolari e in piano si calcola che passo avresti alla soglia, cioè il ritmo sostenibile per circa un'ora.\n"
        "Da una distanza all'altra si passa con la formula di Riegel: tempo × (distanza ÷ distanza nota)^k, con k = 1,07. "
        "Il valore diventa personale solo quando ci sono sforzi duri su distanze diverse, e anche allora si sposta poco. Oltre la mezza k sale di 0,06.",
        "Le corse all'aperto, con distanza, battito e quota; FC a soglia e a riposo. Le corse contano sempre meno con il passare dei giorni. "
        "Fonti: Vickers e Vertosick 2016 (2.303 persone, PMC5000509): Riegel va bene fino alla mezza, ma in maratona è troppo ottimista di almeno "
        "10 minuti per metà di chi corre. Selley e colleghi 1995: in gara su 10 e 21 km il battito sta intorno al 90% del massimo. "
        "Minetti e colleghi 2002 per il costo di salite e discese.",
        "Non conosce sonno, alimentazione, vento e motivazione. Un battito letto male dal polso può spostare la stima. "
        "Tapis roulant, salti del GPS e tempi impossibili sono scartati. Un record recente è un limite: la previsione non è mai più lenta, "
        "salvo se il record era in discesa. Dopo quattro mesi il limite si allenta poco a poco. Non è un parere medico.",
    ),
    "margine_previsione": _s(
        "Margine della previsione",
        "La fascia in cui il tempo dovrebbe cadere circa 8 volte su 10.",
        "Si sommano le incertezze: differenze tra le corse, quanto erano lontane dallo sforzo massimo, età dei dati, disaccordo tra i due metodi, "
        "distanza mai provata, settimane di stop, variabilità del giorno di gara. Affidabilità buona fino a ±5%, media fino a ±10%, bassa oltre.",
        "Le stesse corse della previsione. Se in passato gli errori sono stati più grandi del previsto, il margine si allarga da solo.",
        "È una stima dichiarata, non una garanzia: è stata tarata su atleti simulati, perché servono molte gare per misurarla su una persona sola. "
        "Su una distanza mai avvicinata in allenamento cresce di più dal lato lento. Una gara calda può andare oltre: qui il caldo non è previsto.",
    ),
    "previsione_gara": _s(
        "Previsione per una gara",
        "Il tempo previsto per quella distanza, corretto per la salita e per i giorni che mancano.",
        "Ogni metro di dislivello vale 4 metri di piano in più: 200 m di salita equivalgono a 800 m. Il margine cresce di metà di questa correzione "
        "e un po' per ogni giorno che manca.",
        "Distanza, dislivello e data della gara, più la previsione di oggi. La regola dei 4 metri viene dalla curva di Minetti e colleghi 2002 per pendenze "
        "intorno al 5%, contando solo il 40% del vantaggio teorico in discesa.",
        "Vale per un percorso che torna più o meno alla quota di partenza, su fondo regolare. Su sentieri tecnici o pendenze forti il tempo vero sarà più alto. "
        "Non prevede i miglioramenti dei prossimi allenamenti.",
    ),
    "passaggi_gara": _s(
        "Passaggi al chilometro",
        "A che tempo passare a ogni chilometro per arrivare con il tempo scelto.",
        "Passo costante: tempo finale × chilometro ÷ distanza. «Centrale» è la previsione; «prudente» e «ambiziosa» stanno a metà strada tra la previsione "
        "e i due estremi del margine.",
        "La previsione per la distanza scelta.",
        "Il percorso è considerato piano e misurato bene. L'orologio in gara segna spesso qualche metro in più: fidati dei cartelli dei chilometri.",
    ),
}
