"""Quali muscoli lavorano di più: stima da sport, durata, intensità ed esercizi di forza. Funzioni pure."""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import date

from analisi import _s, numero
from lingua import tr

# L'ordine è quello scritto nel modello 3D (static/ologramma/corpo.bin): non cambiarlo.
MUSCOLI = {
    "quadricipiti": ("Quadricipiti", "davanti alla coscia", "gambe", "Stendono il ginocchio: spingono sui pedali e reggono ogni appoggio."),
    "femorali": ("Femorali", "dietro alla coscia", "gambe", "Piegano il ginocchio e portano indietro la gamba a ogni passo."),
    "glutei": ("Glutei", "dietro al bacino", "gambe", "Estendono l'anca: danno spinta in salita e tengono fermo il bacino."),
    "polpacci": ("Polpacci", "dietro alla gamba", "gambe", "Spingono via il piede da terra e assorbono l'atterraggio."),
    "tibiali": ("Tibiali", "davanti alla gamba", "gambe", "Alzano la punta del piede e frenano l'appoggio."),
    "adduttori": ("Adduttori", "interno della coscia", "gambe", "Tengono la gamba in linea con il bacino."),
    "flessori_anca": ("Flessori dell'anca", "davanti al bacino", "gambe", "Portano avanti il ginocchio a ogni passo."),
    "addominali": ("Addominali", "davanti alla pancia", "centro", "Tengono fermo il busto mentre braccia e gambe si muovono."),
    "obliqui": ("Obliqui", "fianchi", "centro", "Controllano la rotazione del busto."),
    "lombari": ("Lombari", "parte bassa della schiena", "centro", "Tengono dritta la schiena, in sella e sotto carico."),
    "dorsali": ("Dorsali", "schiena, ai lati", "alto", "Tirano le braccia verso il corpo: sono il motore del nuoto e delle trazioni."),
    "trapezio": ("Trapezio", "collo e parte alta della schiena", "alto", "Muove e tiene ferme le scapole."),
    "deltoidi": ("Deltoidi", "spalle", "alto", "Alzano e ruotano le braccia."),
    "pettorali": ("Pettorali", "petto", "alto", "Spingono le braccia in avanti."),
    "bicipiti": ("Bicipiti", "davanti al braccio", "alto", "Piegano il gomito: lavorano quando si tira."),
    "tricipiti": ("Tricipiti", "dietro al braccio", "alto", "Stendono il gomito: lavorano quando si spinge."),
    "avambracci": ("Avambracci", "tra gomito e polso", "alto", "Muovono il polso e stringono la presa."),
}
GRUPPI = {"gambe": "Gambe e bacino", "centro": "Centro del corpo", "alto": "Parte alta"}

# Quanto lavora ogni muscolo in un minuto, da 0 a 1, rispetto al muscolo più impegnato della corsa.
# Sono ordini di grandezza scelti per l'app a partire dal gesto di ogni sport, non misure.
SPORT = {
    "corsa": {"polpacci": 1, "quadricipiti": .9, "femorali": .8, "glutei": .8, "flessori_anca": .65, "tibiali": .55, "adduttori": .45,
              "lombari": .35, "obliqui": .35, "addominali": .3, "deltoidi": .15, "trapezio": .1, "bicipiti": .1},
    "bici": {"quadricipiti": 1, "glutei": .75, "femorali": .55, "polpacci": .55, "flessori_anca": .4, "tibiali": .35, "adduttori": .3,
             "lombari": .3, "addominali": .2, "obliqui": .15, "avambracci": .15, "tricipiti": .15, "trapezio": .15, "deltoidi": .1},
    "nuoto": {"dorsali": 1, "deltoidi": .95, "tricipiti": .7, "pettorali": .65, "trapezio": .55, "avambracci": .5, "addominali": .5, "obliqui": .5,
              "lombari": .45, "bicipiti": .4, "glutei": .35, "quadricipiti": .35, "flessori_anca": .3, "femorali": .3, "polpacci": .2},
    "cammino": {"polpacci": .6, "glutei": .5, "tibiali": .5, "quadricipiti": .45, "femorali": .4, "flessori_anca": .35, "lombari": .3,
                "adduttori": .25, "addominali": .15, "obliqui": .15},
}

# Categoria di esercizio di Garmin: (nome, muscoli principali, muscoli che aiutano).
ESERCIZI = {
    "BENCH_PRESS": ("Panca", ["pettorali", "tricipiti"], ["deltoidi"]),
    "CALF_RAISE": ("Alzate sui polpacci", ["polpacci"], []),
    "CARRY": ("Trasporti", ["avambracci", "trapezio"], ["obliqui", "addominali", "glutei"]),
    "CHOP": ("Rotazioni del busto", ["obliqui"], ["addominali", "deltoidi"]),
    "CORE": ("Esercizi per il centro", ["addominali", "obliqui"], ["lombari"]),
    "CRUNCH": ("Crunch", ["addominali"], ["obliqui"]),
    "CURL": ("Curl", ["bicipiti"], ["avambracci"]),
    "DEADLIFT": ("Stacchi", ["glutei", "femorali", "lombari"], ["quadricipiti", "trapezio", "avambracci", "dorsali"]),
    "FLYE": ("Croci", ["pettorali"], ["deltoidi"]),
    "HIP_RAISE": ("Ponte per i glutei", ["glutei"], ["femorali", "lombari"]),
    "HIP_STABILITY": ("Stabilità dell'anca", ["glutei"], ["adduttori", "obliqui"]),
    "HIP_SWING": ("Slanci dell'anca", ["glutei", "femorali"], ["lombari"]),
    "HYPEREXTENSION": ("Estensioni della schiena", ["lombari"], ["glutei", "femorali"]),
    "LATERAL_RAISE": ("Alzate laterali", ["deltoidi"], ["trapezio"]),
    "LEG_CURL": ("Curl per i femorali", ["femorali"], ["polpacci"]),
    "LEG_RAISE": ("Alzate delle gambe", ["addominali", "flessori_anca"], ["obliqui"]),
    "LUNGE": ("Affondi", ["quadricipiti", "glutei"], ["femorali", "adduttori", "polpacci"]),
    "OLYMPIC_LIFT": ("Alzate olimpiche", ["quadricipiti", "glutei", "trapezio"], ["femorali", "lombari", "deltoidi"]),
    "PLANK": ("Plank", ["addominali"], ["obliqui", "lombari", "deltoidi"]),
    "PLYO": ("Salti", ["quadricipiti", "polpacci", "glutei"], ["femorali"]),
    "PULL_UP": ("Trazioni", ["dorsali", "bicipiti"], ["trapezio", "avambracci"]),
    "PUSH_UP": ("Piegamenti", ["pettorali", "tricipiti"], ["deltoidi", "addominali"]),
    "ROW": ("Rematori", ["dorsali", "trapezio"], ["bicipiti", "avambracci"]),
    "SHOULDER_PRESS": ("Spinte sopra la testa", ["deltoidi"], ["tricipiti", "trapezio"]),
    "SHOULDER_STABILITY": ("Stabilità della spalla", ["deltoidi", "trapezio"], []),
    "SHRUG": ("Scrollate", ["trapezio"], ["avambracci"]),
    "SIT_UP": ("Sit-up", ["addominali"], ["flessori_anca", "obliqui"]),
    "SQUAT": ("Squat", ["quadricipiti", "glutei"], ["adduttori", "femorali", "lombari"]),
    "TRICEPS_EXTENSION": ("Estensioni dei tricipiti", ["tricipiti"], []),
}
MINUTI_SERIE = 3.0  # una serie di forza vale, per il muscolo principale, come 3 minuti di corsa facile
AIUTO = 0.5  # i muscoli che aiutano valgono mezza serie
CARICO_FACILE = 45.0  # carico orario di un'uscita facile: qui l'intensità vale 1
INTENSITA = (0.7, 1.8)


def intensita(carico: float | None, durata_s: float | None) -> float:
    """1 per un'uscita facile, di più se la frequenza cardiaca è stata alta. Senza carico vale 1."""
    if not carico or not durata_s:
        return 1.0
    return min(INTENSITA[1], max(INTENSITA[0], carico / (durata_s / 3600) / CARICO_FACILE))


def esercizi(grezza: dict) -> list[dict]:
    """Gli esercizi di una seduta di forza: [{categoria, nome|None, serie, ripetizioni|None, peso_max_kg|None}]."""
    trovati = []
    for e in grezza.get("summarizedExerciseSets") or []:
        if not isinstance(e, dict):
            continue
        categoria = str(e.get("category") or "UNKNOWN").upper()
        serie, ripetizioni, peso = numero(e.get("sets")), numero(e.get("reps")), numero(e.get("maxWeight"))
        trovati.append({
            "categoria": categoria, "nome": ESERCIZI[categoria][0] if categoria in ESERCIZI else None,
            "serie": int(serie) if serie and serie > 0 else 1, "ripetizioni": int(ripetizioni) if ripetizioni and ripetizioni > 0 else None,
            "peso_max_kg": round(peso / 1000, 1) if peso and peso > 0 else None,
        })
    return trovati


def lavoro(attivita: dict) -> dict[str, float] | None:
    """Punti per muscolo di un'attività, o None se non si può attribuire."""
    if attivita["sport"] == "forza":
        punti: dict[str, float] = defaultdict(float)
        for e in attivita["esercizi"]:
            if e["nome"]:
                _, principali, aiuti = ESERCIZI[e["categoria"]]
                for m in principali:
                    punti[m] += e["serie"] * MINUTI_SERIE
                for m in aiuti:
                    punti[m] += e["serie"] * MINUTI_SERIE * AIUTO
        return dict(punti) or None
    quote = SPORT.get(attivita["sport"])
    if not quote or not attivita["durata_s"]:
        return None
    base = attivita["durata_s"] / 60 * intensita(attivita["carico"], attivita["durata_s"])
    return {m: base * q for m, q in quote.items()}


def _somma(attivita: list[dict]) -> dict[str, float]:
    totale: dict[str, float] = defaultdict(float)
    for a in attivita:
        for m, p in (lavoro(a) or {}).items():
            totale[m] += p
    return totale


def riassunto(attivita: list[dict], prima: list[dict], oggi: date) -> dict:
    """`attivita` e `prima` (periodo precedente di pari durata): {id, giorno, nome, sport, durata_s, carico, esercizi}."""
    per_sport: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    ultima: dict[str, dict] = {}
    serie_per: dict[str, Counter] = defaultdict(Counter)
    usate, escluse, serie, ignote = 0, Counter(), 0, 0
    for a in sorted(attivita, key=lambda x: x["giorno"]):
        for e in a["esercizi"]:
            serie += e["serie"]
            if not e["nome"]:
                ignote += e["serie"]
                continue
            for m in ESERCIZI[e["categoria"]][1] + ESERCIZI[e["categoria"]][2]:
                serie_per[m][e["nome"]] += e["serie"]
        punti = lavoro(a)
        if punti is None:
            escluse["forza" if a["sport"] == "forza" else "altro" if a["sport"] not in SPORT else "durata"] += 1
            continue
        usate += 1
        for m, p in punti.items():
            per_sport[m][a["sport"]] += p
            if p >= 0.4 * max(punti.values()):
                ultima[m] = {"id": a["id"], "nome": a["nome"], "data": a["giorno"].isoformat(), "giorni_fa": (oggi - a["giorno"]).days}
    totali = {m: sum(per_sport[m].values()) if m in per_sport else 0.0 for m in MUSCOLI}
    massimo, somma, passato = max(totali.values()), sum(totali.values()), _somma(prima)
    muscoli = []
    for m, (nome, dove, gruppo, azione) in MUSCOLI.items():
        p, vecchio = totali[m], passato.get(m, 0.0)
        muscoli.append({
            "chiave": m, "nome": nome, "dove": tr(dove), "gruppo": gruppo, "azione": azione, "punti": round(p, 1), "uso": round(p / massimo, 4) if massimo else 0,
            "per_sport": {s: round(v / p, 3) for s, v in sorted(per_sport[m].items(), key=lambda x: -x[1])} if p else {},
            "variazione": round(p / vecchio - 1, 3) if vecchio >= 5 else None,
            "ultima": ultima.get(m), "esercizi": [{"nome": n, "serie": k} for n, k in serie_per[m].most_common(4)],
        })
    gruppi = [{"chiave": g, "nome": n, "quota": round(sum(totali[m] for m in MUSCOLI if MUSCOLI[m][2] == g) / somma, 3) if somma else 0} for g, n in GRUPPI.items()]
    ordine = sorted(MUSCOLI, key=lambda m: -totali[m]) if massimo else []
    return {
        "muscoli": muscoli, "ordine": ordine, "gruppi": gruppi, "poco_usati": [m for m in reversed(ordine) if totali[m] < 0.12 * massimo],
        "copertura": {"attivita": len(attivita), "usate": usate, "senza_esercizi": escluse["forza"], "sport_non_previsto": escluse["altro"], "senza_durata": escluse["durata"],
                      "senza_intensita": sum(1 for a in attivita if a["sport"] in SPORT and a["durata_s"] and not a["carico"]),
                      "serie": serie, "serie_ignote": ignote},
    }


def leggi_esercizi(testo: str) -> list[dict]:
    return esercizi(json.loads(testo))


SPIEGAZIONI = {
    "muscoli": _s(
        "Muscoli più usati",
        "Una stima di quanto lavoro è toccato a ogni zona del corpo nel periodo scelto. La zona più usata vale 100, le altre sono in proporzione.",
        "Corsa, bici, nuoto e cammino: minuti × intensità × parte del muscolo in quel gesto (per esempio, in bici quadricipiti 1 e glutei 0,75).\n"
        "Intensità: 1 per un'uscita facile, fino a 1,8 se la frequenza cardiaca è stata alta, almeno 0,7.\n"
        "Forza: ogni serie vale 3 punti per i muscoli principali dell'esercizio e 1,5 per quelli che aiutano.",
        "Durata, sport e frequenza cardiaca delle attività; per la forza, il tipo di esercizio e il numero di serie registrati dall'orologio.",
        "Garmin non misura i singoli muscoli: le proporzioni tra muscoli sono una scelta dell'app, ragionata sul gesto di ogni sport, e non una misura su di te. "
        "Il confronto tra una serie di forza e un minuto di corsa è una convenzione. Salite, tecnica e pesi sollevati non entrano nel conto. "
        "Gli esercizi che l'orologio non ha riconosciuto restano fuori e sono segnalati. Destra e sinistra sono sempre uguali: i dati non le distinguono.",
    ),
}
