"""Crea dati FINTI per provare l'app. Rifiuta di toccare i dati veri.

Uso: GARMIN_APP_DATI=/tmp/demo python strumenti/demo.py [poco]
«poco» crea tre mesi con poche attività, come chi ha appena iniziato.
"""

from __future__ import annotations

import json
import math
import os
import random
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import archivio  # noqa: E402

CENTRO = (41.9028, 12.4964)
PERCORSI = [  # nome, sport, km, metri di dislivello, forma
    ("Giro del parco", "running", 7.0, 55, 3),
    ("Lungofiume", "running", 10.2, 30, 5),
    ("Colli brevi", "trail_running", 12.5, 420, 7),
    ("Mezza di prova", "running", 21.3, 140, 11),
    ("Anello dei colli", "road_biking", 34.0, 480, 13),
    ("Pianura lunga", "road_biking", 62.0, 210, 17),
    ("Salita grande", "road_biking", 48.0, 1050, 19),
]


def tracciato(km: float, salita: float, seme: int) -> list[tuple[float, float, float, float]]:
    """Punti (dist, lat, lng, quota) di un anello irregolare lungo circa `km`."""
    caso = random.Random(seme)
    armoniche = [(n, caso.uniform(0.05, 0.38) / n**0.6, caso.uniform(0, math.tau)) for n in range(2, 9)]
    verso = caso.uniform(0, math.tau)
    n = 900
    forma = []
    for i in range(n + 1):
        a = math.tau * i / n
        r = 1 + sum(k * math.sin(m * a + f) for m, k, f in armoniche)
        forma.append((r * math.cos(a), r * math.sin(a)))
    x0, y0 = forma[0]
    forma = [((x - x0), (y - y0)) for x, y in forma]
    lunghezza = sum(math.dist(forma[i], forma[i + 1]) for i in range(n))
    scala = km * 1000 / lunghezza
    cime = [(caso.randint(1, 4), caso.uniform(0.3, 1), caso.uniform(0, math.tau)) for _ in range(4)]
    alt = [sum(k * (1 - math.cos(m * math.tau * i / n + f)) for m, k, f in cime) for i in range(n + 1)]
    guadagno = sum(max(0, alt[i + 1] - alt[i]) for i in range(n))
    punti, dist = [], 0.0
    for i, (x, y) in enumerate(forma):
        if i:
            dist += math.dist(forma[i - 1], forma[i]) * scala
        xr = (x * math.cos(verso) - y * math.sin(verso)) * scala
        yr = (x * math.sin(verso) + y * math.cos(verso)) * scala
        punti.append((dist, CENTRO[0] + yr / 111_320, CENTRO[1] + xr / (111_320 * math.cos(math.radians(CENTRO[0]))), 60 + alt[i] * salita / guadagno))
    return punti


def registra(punti, bici: bool, base_ms: float, caso: random.Random, potenza: bool) -> tuple[dict, list]:
    flussi = {k: [] for k in ("t", "dist", "lat", "lng", "quota", "fc", "cadenza", "velocita", "temperatura")}
    if potenza:
        flussi["potenza"] = []
    t = dist = 0.0
    fc, i, passo = 95.0, 0, 3
    totale, temperatura = punti[-1][0], caso.uniform(4, 27)
    rumore = 0.0
    while dist < totale:
        while i < len(punti) - 2 and punti[i + 1][0] < dist:
            i += 1
        a, b = punti[i], punti[i + 1]
        q = (dist - a[0]) / max(b[0] - a[0], 1e-6)
        pendenza = (b[3] - a[3]) / max(b[0] - a[0], 1)
        rumore = 0.93 * rumore + caso.gauss(0, 0.05)
        v = max(1.2, base_ms * (1 - pendenza * (7 if bici else 3.2) + rumore) * (1 - 0.04 * dist / totale))
        v = min(v, 17 if bici else 5.8)
        sforzo = v / base_ms * 0.6 + pendenza * 5 + 0.4
        fc += (min(188, 84 + 66 * sforzo + 10 * dist / totale) - fc) * 0.05 + caso.gauss(0, 0.5)
        for chiave, valore in (
            ("t", t), ("dist", round(dist, 1)), ("lat", round(a[1] + (b[1] - a[1]) * q, 6)), ("lng", round(a[2] + (b[2] - a[2]) * q, 6)),
            ("quota", round(a[3] + (b[3] - a[3]) * q, 1)), ("fc", round(fc)),
            ("cadenza", None if bici else round(158 + 8 * (v / base_ms - 1) + caso.gauss(0, 2))),
            ("velocita", round(v, 2)), ("temperatura", round(temperatura)),
        ):
            flussi[chiave].append(valore)
        if potenza:
            flussi["potenza"].append(round(max(120, 118 * v + 900 * max(pendenza, 0) + caso.gauss(0, 9))))
        t += passo
        dist += v * passo
    if bici:
        del flussi["cadenza"]
    giri, lungo = [], 5000 if bici else 1000
    da = 0
    for j in range(1, len(flussi["t"])):
        if flussi["dist"][j] >= (len(giri) + 1) * lungo or j == len(flussi["t"]) - 1:
            pezzo = slice(da, j + 1)
            quota = flussi["quota"][pezzo]
            tempo = flussi["t"][j] - flussi["t"][da]
            metri = flussi["dist"][j] - flussi["dist"][da]
            giri.append({
                "n": len(giri) + 1, "inizio_s": flussi["t"][da], "tempo_s": tempo, "distanza_m": round(metri, 1),
                "fc_media": round(sum(flussi["fc"][pezzo]) / len(quota)), "fc_max": max(flussi["fc"][pezzo]),
                "velocita_ms": round(metri / tempo, 3), "cadenza": None if bici else 160,
                "potenza_w": round(sum(flussi["potenza"][pezzo]) / len(quota)) if potenza else None,
                "dislivello_m": round(sum(max(0, quota[k + 1] - quota[k]) for k in range(len(quota) - 1)), 1),
            })
            da = j
    return flussi, giri


def esercizi_finti(caso: random.Random) -> list[dict]:
    """Come li manda Garmin: peso in grammi, durata in millisecondi. Uno ogni tanto non è riconosciuto."""
    scelti = caso.sample([("ROW", 24), ("PULL_UP", 0), ("PUSH_UP", 0), ("CURL", 10), ("TRICEPS_EXTENSION", 12), ("SQUAT", 40), ("SIT_UP", 0), ("HIP_RAISE", 0), ("FLYE", 8),
                          ("LUNGE", 16), ("PLANK", 0), ("SHOULDER_PRESS", 14), ("DEADLIFT", 45)], caso.randint(4, 6))
    righe = []
    for categoria, chili in [*scelti, *([("UNKNOWN", 0)] if caso.random() < 0.5 else [])]:
        serie = caso.randint(2, 4)
        ripetizioni = serie * caso.randint(8, 12)
        righe.append({"category": categoria, "sets": serie, "reps": ripetizioni, "duration": serie * 42_000, "maxWeight": chili * 1000, "volume": chili * 1000 * ripetizioni})
    return righe


_seconda = random.Random(21)  # a parte: così i dati finti già esistenti restano identici


def abitudini(giorno: date, giornaliero: dict, notte: dict, seduta: dict | None) -> None:
    """Orari del sonno, minuti attivi, stress per livelli, ossigeno: ciò che serve alla sezione Salute."""
    libero = giorno.weekday() >= 5
    inizio = _seconda.gauss(10 if not libero else 70, 38)  # minuti dalla mezzanotte
    fine = inizio + (notte["sleepTimeSeconds"] + notte["awakeSleepSeconds"]) / 60
    zero = int((datetime.combine(giorno, datetime.min.time()) - datetime(1970, 1, 1)).total_seconds() * 1000)
    notte.update(sleepStartTimestampLocal=str(zero + round(inizio * 60000)), sleepEndTimestampLocal=str(zero + round(fine * 60000)),
                 awakeCount=_seconda.randint(0, 4), averageSpO2Value=round(_seconda.gauss(95.5, 0.8), 1), averageRespirationValue=round(_seconda.gauss(14, 0.7), 1))
    passi = giornaliero["movement"]["steps"]
    recente = 1500 if (date.today() - giorno).days <= 34 else 0  # nella demo l'azione sui passi ha funzionato
    passi["value"] = recente + max(900, round(passi["value"] * (0.62 if giorno.weekday() in (0, 1, 2) else 0.86)))
    minuti = (seduta or {}).get("duration", 0) / 60
    giornaliero["intensityMinutes"] = {"goal": 150, "moderate": round(minuti * 0.45 + max(0, _seconda.gauss(4, 5))), "vigorous": round(minuti * 0.3)}
    giornaliero["calories"] = {"burnedActive": round(180 + minuti * 9)}
    medio = giornaliero["stress"]["avgLevel"]
    quote = {"rest": max(0.1, 0.75 - medio / 80), "low": 0.22, "medium": medio / 220, "high": medio / 700}
    for nome, quota in quote.items():
        giornaliero["stress"][{"rest": "restDurationInMillis"}.get(nome, f"{nome}StressDurationInMillis")] = round(quota * 16 * 3600 * 1000)


def main() -> None:
    if not os.environ.get("GARMIN_APP_DATI"):
        sys.exit("Imposta GARMIN_APP_DATI con una cartella di prova.")
    if archivio.FILE_DB.exists() and archivio.leggi_profilo("demo") is not True:
        sys.exit("Questa cartella contiene già dati non di prova: mi fermo.")
    archivio.prepara()
    caso = random.Random(7)
    tracciati = [tracciato(p[2], p[3], p[4]) for p in PERCORSI]
    oggi, ora = date.today(), archivio.adesso()
    attivita, tracce, salute = [], [], []
    forma, stanchezza = 0.0, 0.0
    poco = "poco" in sys.argv
    for indietro in range(88 if poco else 430, -1, -1):
        giorno = oggi - timedelta(days=indietro)
        pausa = 200 < indietro < 222  # un periodo di stop realistico
        carico = 0.0
        if not pausa and not (poco and 25 < indietro < 55) and caso.random() < (0.38 if poco else 1) * (0.62 if giorno.weekday() in (1, 3, 5, 6) else 0.16):
            quando = datetime.combine(giorno, datetime.min.time()) + timedelta(hours=caso.choice([7, 12, 18]), minutes=caso.randint(0, 59))
            codice = 9_000_000_000 + indietro
            comune = {"activityId": codice, "startTimeLocal": quando.strftime("%Y-%m-%d %H:%M:%S"),
                      "startTimeGMT": (quando - timedelta(hours=1)).strftime("%Y-%m-%d %H:%M:%S")}
            if caso.random() < 0.14:
                secondi = caso.randint(2400, 4200)
                attivita.append({**comune, "activityName": "Forza", "activityType": {"typeKey": "strength_training"}, "distance": 0.0,
                                 "duration": secondi, "movingDuration": secondi, "averageHR": caso.randint(98, 118), "maxHR": caso.randint(135, 152), "calories": secondi / 10,
                                 "summarizedExerciseSets": esercizi_finti(random.Random(codice))})
                carico = 25
            else:
                scelto = caso.choices(range(len(PERCORSI)), [9, 6, 3, 1, 5, 2, 2])[0]
                nome, tipo, _, _, _ = PERCORSI[scelto]
                bici = "biking" in tipo
                base = (7.0 if bici else 3.05) * (1 + min(forma, 60) / 420) * caso.uniform(0.95, 1.05)
                flussi, giri = registra(tracciati[scelto], bici, base, caso, potenza=not bici)
                quota, fc, secondi = flussi["quota"], flussi["fc"], flussi["t"][-1]
                salita = sum(max(0, b - a) for a, b in zip(quota, quota[1:]))
                attivita.append({
                    **comune, "activityName": nome, "activityType": {"typeKey": tipo}, "distance": flussi["dist"][-1],
                    "duration": secondi, "movingDuration": secondi, "elapsedDuration": secondi + 40, "elevationGain": salita, "elevationLoss": salita,
                    "minElevation": min(quota), "maxElevation": max(quota), "averageSpeed": flussi["dist"][-1] / secondi, "maxSpeed": max(flussi["velocita"]),
                    "averageHR": sum(fc) / len(fc), "maxHR": max(fc), "calories": secondi / 5.5, "startLatitude": flussi["lat"][0], "startLongitude": flussi["lng"][0],
                    "hasPolyline": True, "locationName": "Roma", "aerobicTrainingEffect": 3.1, "anaerobicTrainingEffect": 0.8,
                    "minTemperature": flussi["temperatura"][0], "maxTemperature": flussi["temperatura"][0] + 3, "vO2MaxValue": round(44 + forma / 12),
                    **({} if bici else {"averageRunningCadenceInStepsPerMinute": 159.0, "avgPower": sum(flussi["potenza"]) / len(fc), "normPower": sum(flussi["potenza"]) / len(fc) * 1.03}),
                })
                tracce.append((codice, "ok", archivio.impacca({"flussi": flussi, "giri": giri}), ora))
                carico = secondi / 60 * 1.05
        forma += (carico - forma) / 42
        stanchezza += (carico - stanchezza) / 7
        if indietro > 330 or caso.random() < 0.05:  # storico salute più corto e con buchi
            continue
        g = giorno.isoformat()
        hrv = 58 + forma * 0.12 - stanchezza * 0.17 + caso.gauss(0, 4)
        riposo = 54 - forma * 0.06 + stanchezza * 0.06 + caso.gauss(0, 1.2)
        sonno = caso.gauss(25800, 3000)
        giornaliero = {"calendarDate": g, "movement": {"steps": {"value": round(caso.gauss(8200, 2600) + carico * 60), "goal": 8000}},
                       "heartRate": {"restingValue": round(riposo), "minValue": round(riposo - 3), "maxValue": 165},
                       "stress": {"avgLevel": round(max(12, caso.gauss(32, 7)))},
                       "bodyBattery": {"minValue": round(max(5, caso.gauss(22, 7))), "maxValue": round(min(100, caso.gauss(84, 9)))}}
        notte = {"calendarDate": g, "sleepTimeSeconds": round(sonno), "deepSleepSeconds": round(sonno * 0.19), "lightSleepSeconds": round(sonno * 0.59),
                 "remSleepSeconds": round(sonno * 0.22), "awakeSleepSeconds": round(abs(caso.gauss(1500, 900))),
                 "sleepScores": {"overall": {"value": round(min(98, max(35, sonno / 330 + caso.gauss(0, 6))))}}}
        variabilita = {"calendarDate": g, "lastNightAvg": round(hrv), "weeklyAvg": round(hrv), "status": "BALANCED" if hrv > 50 else "UNBALANCED",
                       "baseline": {"lowUpper": 46, "balancedLow": 50, "balancedUpper": 66}}
        abitudini(giorno, giornaliero, notte, attivita[-1] if carico else None)
        righe = [("giornaliero", giornaliero), ("sonno", notte), ("hrv", variabilita)]
        if indietro % 9 == 0:
            righe.append(("vo2max", {"generic": {"calendarDate": g, "vo2MaxValue": round(44 + forma / 12), "vo2MaxPreciseValue": round(44 + forma / 12, 1)}}))
        if indietro % 12 == 0:
            righe.append(("peso", {"calendarDate": g, "weight": round(70000 + caso.gauss(0, 500))}))
        salute += [(g, fonte, json.dumps(dati), ora) for fonte, dati in righe]

    with archivio.database() as db:
        for tabella in ("attivita", "tracce", "salute", "calcoli", "pianificati", "obiettivi"):
            db.execute(f"DELETE FROM {tabella}")
        db.executemany("INSERT INTO attivita VALUES (?,?,?,?)", [(a["activityId"], a["startTimeLocal"], json.dumps(a), ora) for a in attivita])
        db.executemany("INSERT INTO tracce VALUES (?,?,?,?)", tracce)
        db.executemany("INSERT INTO salute VALUES (?,?,?,?)", salute)
        db.executemany("INSERT INTO pianificati(data, sport, titolo, durata_s, distanza_m) VALUES (?,?,?,?,?)",
                       [((oggi + timedelta(days=n)).isoformat(), *resto) for n, *resto in ((1, "corsa", "Fondo lento", 3000, 8000), (4, "bici", "Uscita lunga", 7200, 60000), (-2, "corsa", "Ripetute", 2700, None))])
        db.executemany("INSERT INTO obiettivi(sport, metrica, periodo, valore) VALUES (?,?,?,?)",
                       [("corsa", "distanza_m", "mese", 100_000), ("tutti", "uscite", "settimana", 4), ("bici", "distanza_m", "anno", 1_500_000)])
    archivio.salva_profilo("zone_fc", [{"sport": "DEFAULT", "trainingMethod": "HR_MAX", "zone1Floor": 97, "zone2Floor": 117, "zone3Floor": 136,
                                        "zone4Floor": 156, "zone5Floor": 175, "maxHeartRateUsed": 195, "restingHeartRateUsed": 50}])
    if not poco:
        import api_salute
        import salute as motore
        with archivio.database() as db:
            db.executescript(api_salute.TABELLE)
            db.execute("DELETE FROM salute_azioni")
            db.execute("DELETE FROM salute_diario")
            vuoto = motore.Periodo({}, [], oggi)
            for codice, chiave, base, da, a in ((1, "caffe", 1445, 130, 85), (2, "passi", 5300, 34, None), (3, "luce", None, 9, None)):
                azione = motore.azione(chiave, base, 0, vuoto)
                azione["giorni"] = motore._giorni_adatti(chiave, azione["volte"], vuoto)
                db.execute("INSERT INTO salute_azioni VALUES (?,?,0,?,?,?,?,?)", (codice, chiave, json.dumps(azione, ensure_ascii=False), base, (oggi - timedelta(days=da)).isoformat(),
                           (oggi - timedelta(days=a)).isoformat() if a else None, "chiusa" if a else "attiva"))
                if chiave != "passi":
                    db.executemany("INSERT INTO salute_diario VALUES (?,?,?)", [(codice, (oggi - timedelta(days=i)).isoformat(), int(_seconda.random() < 0.85)) for i in range(a or 1, da + 1)])
        archivio.salva_profilo("salute_risposte", {"sedere": "tante", "luce": "poca", "caffe": "15", "alcol": "0"})
    archivio.salva_profilo("demo", True)
    print(f"{len(attivita)} attività finte, {len(tracce)} tracce, {len(salute)} misure in {archivio.DATI}")


if __name__ == "__main__":
    main()
