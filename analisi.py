"""Calcoli puri sugli allenamenti: niente database e niente rete."""

from __future__ import annotations

import math
from bisect import bisect_right
from collections import defaultdict
from datetime import date, timedelta
from operator import sub
from statistics import median

from lingua import tr

# Da aumentare quando cambia il risultato di `calcola`: la cache si rifà da sola.
VERSIONE = 1

SPORT = ("corsa", "bici", "nuoto", "cammino", "forza", "altro")

TIPI = {
    "running": ("corsa", "Corsa"), "street_running": ("corsa", "Corsa su strada"), "track_running": ("corsa", "Corsa in pista"),
    "trail_running": ("corsa", "Trail"), "treadmill_running": ("corsa", "Tapis roulant"), "indoor_running": ("corsa", "Corsa al coperto"),
    "virtual_run": ("corsa", "Corsa virtuale"), "ultra_run": ("corsa", "Ultramaratona"), "obstacle_run": ("corsa", "Corsa a ostacoli"),
    "cycling": ("bici", "Bici"), "road_biking": ("bici", "Bici da strada"), "mountain_biking": ("bici", "Mountain bike"),
    "gravel_cycling": ("bici", "Gravel"), "cyclocross": ("bici", "Ciclocross"), "indoor_cycling": ("bici", "Bici al coperto"),
    "virtual_ride": ("bici", "Bici virtuale"), "track_cycling": ("bici", "Bici in pista"), "downhill_biking": ("bici", "Bici in discesa"),
    "enduro_mtb": ("bici", "Enduro"), "bmx": ("bici", "BMX"), "recumbent_cycling": ("bici", "Bici reclinata"),
    "e_bike_fitness": ("bici", "Bici elettrica"), "e_bike_mountain": ("bici", "Mountain bike elettrica"), "e_enduro_mtb": ("bici", "Enduro elettrico"),
    "swimming": ("nuoto", "Nuoto"), "lap_swimming": ("nuoto", "Nuoto in piscina"), "open_water_swimming": ("nuoto", "Nuoto in acque libere"),
    "walking": ("cammino", "Camminata"), "casual_walking": ("cammino", "Passeggiata"), "speed_walking": ("cammino", "Camminata veloce"),
    "indoor_walking": ("cammino", "Camminata al coperto"), "hiking": ("cammino", "Escursione"), "rucking": ("cammino", "Camminata con zaino"),
    "strength_training": ("forza", "Forza"), "yoga": ("altro", "Yoga"), "pilates": ("altro", "Pilates"), "breathwork": ("altro", "Respirazione"),
    "indoor_cardio": ("altro", "Cardio"), "hiit": ("altro", "HIIT"), "elliptical": ("altro", "Ellittica"), "stair_climbing": ("altro", "Scale"),
    "indoor_rowing": ("altro", "Vogatore"), "rowing": ("altro", "Canottaggio"), "rowing_v2": ("altro", "Canottaggio"),
    "kayaking": ("altro", "Kayak"), "kayaking_v2": ("altro", "Kayak"), "stand_up_paddleboarding": ("altro", "SUP"),
    "stand_up_paddleboarding_v2": ("altro", "SUP"), "resort_skiing_snowboarding_ws": ("altro", "Sci o snowboard"),
    "resort_skiing": ("altro", "Sci alpino"), "resort_snowboarding": ("altro", "Snowboard"), "backcountry_skiing": ("altro", "Scialpinismo"),
    "cross_country_skiing_ws": ("altro", "Sci di fondo"), "skate_skiing_ws": ("altro", "Sci di fondo, tecnica libera"),
    "snow_shoe_ws": ("altro", "Ciaspole"), "mountaineering": ("altro", "Alpinismo"), "rock_climbing": ("altro", "Arrampicata"),
    "indoor_climbing": ("altro", "Arrampicata al coperto"), "bouldering": ("altro", "Boulder"), "multi_sport": ("altro", "Multisport"),
    "tennis": ("altro", "Tennis"), "tennis_v2": ("altro", "Tennis"), "padel": ("altro", "Padel"), "paddelball": ("altro", "Padel"),
    "soccer": ("altro", "Calcio"), "basketball": ("altro", "Basket"), "volleyball": ("altro", "Pallavolo"), "golf": ("altro", "Golf"),
    "boxing": ("altro", "Boxe"), "inline_skating": ("altro", "Pattinaggio"), "motorcycling": ("altro", "Moto"),
}
# Distanza simulata o stimata dal movimento, oppure motore: non vale per i record.
SENZA_RECORD = {
    "treadmill_running", "indoor_running", "virtual_run", "indoor_cycling", "virtual_ride",
    "e_bike_fitness", "e_bike_mountain", "e_enduro_mtb",
}

MEZZA, MARATONA, MIGLIO = 21097.5, 42195, 1609.344
NON_MOSTRATE = {MIGLIO}  # serve alle previsioni, ma chi corre in chilometri non lo cerca
# (distanza, etichetta, tempo sotto il quale il dato è impossibile: circa il record del mondo)
DISTANZE = {
    "corsa": [(400, "400 m", 43), (1000, "1 km", 131), (MIGLIO, "1 miglio", 222), (5000, "5 km", 755),
              (10000, "10 km", 1570), (MEZZA, "Mezza maratona", 3400), (MARATONA, "Maratona", 7230)],
    # In bici oltre 100 km/h di media non è plausibile su nessuna di queste distanze.
    "bici": [(km * 1000, f"{km} km", km * 36) for km in (5, 10, 20, 40, 100)],
}
VELOCITA_MAX = {"corsa": 12.0, "bici": 35.0, "cammino": 12.0, "nuoto": 4.0}  # m/s tra due punti
DURATE_POTENZA = (5, 10, 15, 30, 60, 120, 300, 600, 1200, 1800, 3600)
POTENZA_MAX = 2500
PAUSA_FC, PAUSA_POTENZA = 30, 10  # secondi senza dati oltre i quali il tratto non si conta


def numero(v: object) -> float | None:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        return None
    return v


def sport_e_tipo(chiave: str | None) -> tuple[str, str]:
    chiave = (chiave or "").lower()
    if chiave in TIPI:
        return TIPI[chiave]
    if "motor" not in chiave and "wheelchair" not in chiave:
        if "running" in chiave or chiave.endswith("_run"):
            return "corsa", tr("Corsa")
        if any(p in chiave for p in ("cycling", "biking", "bike", "_ride", "mtb", "gravel")):
            return "bici", tr("Bici")
        if "swim" in chiave:
            return "nuoto", tr("Nuoto")
        if "walk" in chiave or "hik" in chiave:
            return "cammino", tr("Camminata")
        if "strength" in chiave:
            return "forza", tr("Forza")
    return "altro", tr("Altra attività")


# --- Tracce -----------------------------------------------------------------

def metri(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Distanza approssimata tra due punti vicini."""
    x = (lng2 - lng1 + 180) % 360 - 180
    return math.hypot(lat2 - lat1, x * math.cos(math.radians((lat1 + lat2) / 2))) * 111_195


def flusso(flussi: dict, nome: str) -> list | None:
    """Il flusso, solo se è lungo quanto il tempo e ha almeno un valore."""
    f, t = flussi.get(nome), flussi.get("t")
    if not isinstance(f, list) or not isinstance(t, list) or len(f) != len(t) or all(v is None for v in f):
        return None
    return f


def ordina_tempo(flussi: dict) -> dict:
    """Toglie i punti senza tempo o con un tempo che torna indietro."""
    t = flussi.get("t")
    if not isinstance(t, list):
        return {"t": []}
    buoni, ultimo = [], -math.inf
    for i, v in enumerate(t):
        if v is not None and v > ultimo:
            buoni.append(i)
            ultimo = v
    pari = {k: v for k, v in flussi.items() if isinstance(v, list) and len(v) == len(t)}
    if len(buoni) == len(t):
        return pari
    return {k: [v[i] for i in buoni] for k, v in pari.items()}


def distanza_nel_tempo(flussi: dict) -> tuple[list, list]:
    """(tempi, metri percorsi) solo dove la distanza c'è, mai decrescente."""
    t, d = flussi.get("t") or [], flusso(flussi, "dist")
    if d is None:
        lat, lng = flusso(flussi, "lat"), flusso(flussi, "lng")
        if not lat or not lng:
            return [], []
        d, somma, prima = [], 0.0, None
        for a, b in zip(lat, lng):
            if a is None or b is None:
                d.append(None)
                continue
            if prima:
                somma += metri(*prima, a, b)
            prima = (a, b)
            d.append(somma)
    tempi, dist, ultimo = [], [], 0
    for a, b in zip(t, d):
        if b is not None:
            ultimo = max(ultimo, b)
            tempi.append(a)
            dist.append(ultimo)
    return tempi, dist


def tratti_validi(t: list, d: list, velocita_max: float) -> list[tuple[list, list]]:
    """Spezza dove la velocità tra due punti è impossibile: nessun record attraversa quel salto."""
    tagli = [i for i in range(1, len(t)) if d[i] - d[i - 1] > velocita_max * (t[i] - t[i - 1])]
    limiti = [0, *tagli, len(t)]
    return [(t[a:b], d[a:b]) for a, b in zip(limiti, limiti[1:]) if b - a > 1]


def tempo_migliore(t: list, d: list, distanza: float) -> float | None:
    """Tempo minimo per coprire `distanza` di seguito, interpolando gli estremi. O(n)."""
    n = len(t)
    if n < 2 or d[-1] - d[0] < distanza:
        return None
    migliore = math.inf
    # Il minimo ha sempre un estremo su un punto misurato: basta provare le due partenze.
    j = 1
    for i in range(n):
        fine = d[i] + distanza
        while j < n and d[j] < fine:
            j += 1
        if j == n:
            break
        a = d[j - 1]
        tempo = t[j - 1] + (t[j] - t[j - 1]) * (fine - a) / (d[j] - a) - t[i]
        if tempo < migliore:
            migliore = tempo
    i = 0
    for j in range(1, n):
        inizio = d[j] - distanza
        if inizio < d[0]:
            continue
        while d[i + 1] <= inizio:
            i += 1
        a = d[i]
        tempo = t[j] - (t[i] + (t[i + 1] - t[i]) * (inizio - a) / (d[i + 1] - a))
        if tempo < migliore:
            migliore = tempo
    return migliore


def sforzi_migliori(flussi: dict, sport: str) -> dict[str, float]:
    if sport not in DISTANZE:
        return {}
    tratti = tratti_validi(*distanza_nel_tempo(flussi), VELOCITA_MAX[sport])
    risultati = {}
    for distanza, _, minimo in DISTANZE[sport]:
        tempi = [x for t, d in tratti if (x := tempo_migliore(t, d, distanza)) is not None]
        if tempi and min(tempi) >= minimo:
            risultati[str(distanza)] = round(min(tempi), 1)
    return risultati


def curva_potenza(flussi: dict) -> dict[str, int]:
    """Potenza media più alta per ogni durata, su una griglia di un secondo."""
    t, p = flussi.get("t") or [], flusso(flussi, "potenza")
    if not p:
        return {}
    tratti, energia, ultimo_dato = [], [0.0], None
    for i in range(len(t) - 1):
        w = p[i] if p[i] is not None and 0 <= p[i] <= POTENZA_MAX else None
        if w is not None:
            ultimo_dato = t[i]
        # Un buco breve vale 0 W (stima prudente), uno lungo interrompe il tratto.
        if ultimo_dato is None or t[i + 1] - ultimo_dato > PAUSA_POTENZA:
            if len(energia) > 1:
                tratti.append(energia)
            energia, ultimo_dato = [0.0], None
            continue
        e = energia[-1]
        w = w or 0
        passi = round(t[i + 1]) - round(t[i])
        energia.extend([e + w * k for k in range(1, passi + 1)])
    if len(energia) > 1:
        tratti.append(energia)
    curva = {}
    for durata in DURATE_POTENZA:
        valori = [max(map(sub, e[durata:], e)) for e in tratti if len(e) > durata]
        if valori and max(valori) > 0:
            curva[str(durata)] = round(max(valori) / durata)
    return curva


def istogramma_fc(flussi: dict) -> dict[str, float]:
    """Secondi passati a ogni battito: da qui si ricavano zone e carico con qualunque soglia."""
    t, fc = flussi.get("t") or [], flusso(flussi, "fc")
    if not fc:
        return {}
    secondi = defaultdict(float)
    for a, b, battiti in zip(t, t[1:], fc):
        if battiti is not None and 30 <= battiti <= 240 and b - a <= PAUSA_FC:
            secondi[round(battiti)] += b - a
    return {str(k): round(v, 1) for k, v in sorted(secondi.items())}


def parziali_km(flussi: dict, sport: str) -> list[dict]:
    if sport not in ("corsa", "bici", "cammino"):
        return []
    t, d = distanza_nel_tempo(flussi)
    if len(t) < 2 or d[-1] - d[0] < 100:
        return []
    fc, quota = flusso(flussi, "fc"), flusso(flussi, "quota")
    tempi = flussi["t"]
    tagli, soglia = [(t[0], d[0])], d[0] + 1000
    for i in range(1, len(t)):
        while d[i] >= soglia:
            q = (soglia - d[i - 1]) / (d[i] - d[i - 1])
            tagli.append((t[i - 1] + q * (t[i] - t[i - 1]), soglia))
            soglia += 1000
    if d[-1] - tagli[-1][1] >= 10:
        tagli.append((t[-1], d[-1]))
    fine = [x[0] for x in tagli[1:]]
    battiti, durate = [0.0] * len(fine), [0.0] * len(fine)
    salita, viste = [0.0] * len(fine), [False] * len(fine)
    riferimento = None
    for i, ora in enumerate(tempi):
        k = min(bisect_right(fine, ora), len(fine) - 1)
        if fc and fc[i] is not None and i + 1 < len(tempi) and tempi[i + 1] - ora <= PAUSA_FC:
            battiti[k] += fc[i] * (tempi[i + 1] - ora)
            durate[k] += tempi[i + 1] - ora
        if quota and quota[i] is not None:
            viste[k] = True
            # Le oscillazioni sotto 1 m sono rumore del sensore.
            if riferimento is None:
                riferimento = quota[i]
            elif abs(quota[i] - riferimento) >= 1:
                salita[k] += max(0, quota[i] - riferimento)
                riferimento = quota[i]
    return [
        {
            "n": k + 1, "distanza_m": round(tagli[k + 1][1] - tagli[k][1], 1), "tempo_s": round(tagli[k + 1][0] - tagli[k][0], 1),
            "fc_media": round(battiti[k] / durate[k]) if durate[k] else None,
            "dislivello_m": round(salita[k], 1) if viste[k] else None,
        }
        for k in range(len(fine))
    ]


# --- Mappe ------------------------------------------------------------------

def punti_gps(flussi: dict) -> list[tuple[float, float]]:
    """Punti (lat, lng) senza buchi e senza salti impossibili, al massimo circa 1500."""
    lat, lng = flusso(flussi, "lat"), flusso(flussi, "lng")
    if not lat or not lng:
        return []
    passo = max(1, len(lat) // 1500)
    indici = list(range(0, len(lat), passo))
    if indici[-1] != len(lat) - 1:
        indici.append(len(lat) - 1)
    t = flussi["t"]
    punti, ultimo_t, scartati = [], 0, 0
    for i in indici:
        a, b = lat[i], lng[i]
        if a is None or b is None or not (-85 < a < 85 and -180 <= b <= 180) or (a == 0 and b == 0):
            continue
        if punti and scartati < 5 and metri(*punti[-1], a, b) > 60 * (t[i] - ultimo_t):
            scartati += 1
            continue
        punti.append((a, b))
        ultimo_t, scartati = t[i], 0
    return punti


def importanza(xy: list[tuple[float, float]]) -> list[float]:
    """Douglas-Peucker in un solo passaggio: a quale tolleranza sparisce ogni punto (metri)."""
    pesi = [0.0] * len(xy)
    pesi[0] = pesi[-1] = math.inf
    pila = [(0, len(xy) - 1, math.inf)]
    while pila:
        a, b, tetto = pila.pop()
        if b - a < 2:
            continue
        ax, ay = xy[a]
        dx, dy = xy[b][0] - ax, xy[b][1] - ay
        quadrato = dx * dx + dy * dy
        massimo, dove = -1.0, a + 1
        for i in range(a + 1, b):
            px, py = xy[i][0] - ax, xy[i][1] - ay
            if quadrato:
                q = (px * dx + py * dy) / quadrato
                if q > 0:
                    if q > 1:
                        q = 1
                    px -= q * dx
                    py -= q * dy
            distanza = px * px + py * py
            if distanza > massimo:
                massimo, dove = distanza, i
        peso = min(tetto, math.sqrt(massimo))
        pesi[dove] = peso
        if peso > 1:  # sotto un metro il dettaglio non serve
            pila += [(a, dove, peso), (dove, b, peso)]
    return pesi


def _scegli(pesi: list[float], massimo: int, tolleranza: float) -> list[int]:
    scelti = [i for i, p in enumerate(pesi) if p >= tolleranza]
    if len(scelti) > massimo:
        scelti = sorted(sorted(scelti, key=lambda i: -pesi[i])[:massimo])
    return scelti


ZOOM_CELLE = 18  # riquadri di mappa: circa 110 m di lato


def cella(lat: float, lng: float) -> tuple[float, float]:
    n = 1 << ZOOM_CELLE
    return (lng + 180) / 360 * n, (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n


def geometria(flussi: dict) -> dict:
    vuota = {"linea": None, "miniatura": None, "celle": None, "partenza": None}
    punti = punti_gps(flussi)
    if len(punti) < 2:
        return vuota
    lat0, lng0 = punti[0]
    kx = 111_195 * math.cos(math.radians(lat0))
    xy = [((b - lng0) * kx, (a - lat0) * 111_195) for a, b in punti]
    xs, ys = [p[0] for p in xy], [p[1] for p in xy]
    x0, y0 = min(xs), min(ys)
    larghezza, altezza = max(xs) - x0, max(ys) - y0
    lato = max(larghezza, altezza)
    if lato < 30:  # fermo sul posto: è solo rumore del GPS
        return vuota
    pesi = importanza(xy)
    linea = [[round(punti[i][1], 5), round(punti[i][0], 5)] for i in _scegli(pesi, 300, 3)]
    mx, my = (lato - larghezza) / 2, (lato - altezza) / 2
    miniatura = [
        [round((xy[i][0] - x0 + mx) / lato, 3), round(1 - (xy[i][1] - y0 + my) / lato, 3)]
        for i in _scegli(pesi, 60, lato / 250)
    ]
    celle, prima = set(), None
    for a, b in punti:
        x, y = cella(a, b)
        if prima:
            passi = int(max(abs(x - prima[0]), abs(y - prima[1])) * 4)
            if 0 < passi <= 40:  # oltre 1 km senza segnale non si inventa la strada
                for k in range(1, passi + 1):
                    celle.add((int(prima[0] + (x - prima[0]) * k / (passi + 1)) << ZOOM_CELLE) + int(prima[1] + (y - prima[1]) * k / (passi + 1)))
        celle.add((int(x) << ZOOM_CELLE) + int(y))
        prima = (x, y)
    return {"linea": linea, "miniatura": miniatura, "celle": sorted(celle), "partenza": [lat0, lng0]}


def calcola(flussi: dict, sport: str, con_record: bool = True) -> dict:
    """Tutto ciò che si ricava da una traccia e non dipende dalle soglie della persona."""
    flussi = ordina_tempo(flussi)
    return {
        "isto": istogramma_fc(flussi),
        "migliori": sforzi_migliori(flussi, sport) if con_record else {},
        "potenza": curva_potenza(flussi) if sport in ("corsa", "bici") else {},
        **geometria(flussi),
    }


def riduci(flussi: dict, massimo: int = 2000) -> dict:
    n = len(flussi.get("t") or [])
    if n <= massimo:
        return flussi
    indici = [round(i * (n - 1) / (massimo - 1)) for i in range(massimo)]
    return {k: [v[i] for i in indici] for k, v in flussi.items()}


# --- Soglie, zone e carico ----------------------------------------------------

NOMI_ZONE = {"corsa": "RUNNING", "bici": "CYCLING", "nuoto": "SWIMMING"}


def genere(impostazioni: object) -> str | None:
    """Cerca il genere nelle impostazioni di Garmin, ovunque si trovi."""
    if isinstance(impostazioni, dict):
        for chiave, valore in impostazioni.items():
            if chiave.lower() in ("gender", "sex") and isinstance(valore, str):
                if valore.upper() in ("MALE", "FEMALE"):
                    return valore.upper()
            if trovato := genere(valore):
                return trovato
    return None


def stimata(soglia: dict) -> bool:
    """Vero se la soglia non è misurata: l'origine comincia con «stima» (in inglese «estimate»)."""
    return str(soglia.get("origine") or "").startswith(("stima", "estimate"))


def soglie(zone_fc: object, impostazioni: object, fc_max_viste: list[float], fc_riposo_viste: list[float],
           soglia_attivita: float | None = None, misurate: object = None) -> dict[str, dict]:
    """Per ogni sport: riposo, massima, soglia, zone e da dove arrivano. `misurate` = {sport: {"fc", "data"}} dai test."""
    misurate = misurate if isinstance(misurate, dict) else {}
    elenco = [z for z in zone_fc if isinstance(z, dict)] if isinstance(zone_fc, list) else []
    per_nome = {z.get("sport") or "DEFAULT": z for z in reversed(elenco)}
    base = per_nome.get("DEFAULT", {})
    viste = sorted((v for v in fc_max_viste if 100 <= v <= 230), reverse=True)
    sesso = genere(impostazioni)
    risultato = {}
    for sport in ("tutti", *SPORT):
        zona = per_nome.get(NOMI_ZONE.get(sport, ""), base)

        def leggi(campo: str, minimo: int, massimo: int, zona=zona) -> float | None:
            for fonte in (zona, base):
                v = numero(fonte.get(campo))
                if v is not None and minimo <= v <= massimo:
                    return v
            return None

        massima, origine_max = leggi("maxHeartRateUsed", 120, 230), tr("FC massima di Garmin")
        if massima is None and len(viste) >= 10:
            # La terza più alta: una singola lettura sbagliata non sposta la stima.
            massima, origine_max = viste[2], tr("FC massima stimata dalle tue attività")
        riposo = leggi("restingHeartRateUsed", 25, 110)
        if riposo is None and fc_riposo_viste:
            riposo = round(median(fc_riposo_viste))
        fc, origine = leggi("lactateThresholdHeartRateUsed", 90, 220), tr("misurata o impostata in Garmin")
        if fc is None and soglia_attivita and 90 <= soglia_attivita <= 220:
            fc, origine = soglia_attivita, tr("rilevata da Garmin durante un'attività")
        if fc is None and massima and riposo is not None:
            fc = round(riposo + 0.85 * (massima - riposo))
            origine = tr("stima: riposo + 85% della riserva ({})", origine_max)
        elif fc is None and massima:
            fc, origine = round(0.89 * massima), tr("stima: 89% della massima ({})", origine_max)
        provata = misurate.get(sport) if isinstance(misurate.get(sport), dict) else {}
        if (x := numero(provata.get("fc"))) and 90 <= x <= 220 and (riposo is None or x > riposo) and (massima is None or x < massima):
            fc, origine = round(x), tr("misurata con il tuo test del {}", "/".join(str(provata.get("data", ""))[:10].split("-")[::-1]))
        if fc is not None and riposo is None:
            origine += tr("; FC a riposo assente, carico calcolato con il metodo semplice")
        valida = fc is not None and (riposo is None or riposo < fc) and (massima is None or riposo is None or riposo < massima)
        if not valida:
            fc = None
        if riposo is not None and massima is None and fc is not None:
            massima = round(riposo + (fc - riposo) / 0.85)

        limiti = [numero(zona.get(f"zone{i}Floor")) for i in range(1, 6)]
        metodo = tr("Zone impostate in Garmin")
        if None in limiti or any(a >= b for a, b in zip(limiti, limiti[1:])):
            limiti = [round(massima * q) for q in (0.5, 0.6, 0.7, 0.8, 0.9)] if massima else None
            metodo = tr("Zone stimate dal 50% al 90% della massima ({})", origine_max)
        risultato[sport] = {
            "fc": fc, "origine": origine if fc is not None else tr("non disponibile: mancano FC massima e soglia"),
            "riposo": riposo, "massima": massima, "b": 1.67 if sesso == "FEMALE" else 1.92,
            "limiti": limiti, "metodo": metodo if limiti else tr("Zone non disponibili: Garmin non le fornisce e manca la FC massima"),
        }
    return risultato


def carico_orario(fc: float, s: dict) -> float:
    """Punti di carico per un'ora a questa FC: 100 alla soglia."""
    if s["riposo"] is None or s["massima"] is None:
        return 100 * (fc / s["fc"]) ** 2
    riserva = s["massima"] - s["riposo"]
    x = min(1.1, max(0.0, (fc - s["riposo"]) / riserva))
    r = (s["fc"] - s["riposo"]) / riserva
    return 100 * x * math.exp(s["b"] * x) / (r * math.exp(s["b"] * r))


def carico(isto: dict | None, fc_media: float | None, durata_s: float | None, s: dict) -> float | None:
    if s["fc"] is None:
        return None
    letti = sum(isto.values()) if isto else 0
    # Con la fascia assente per più di un quinto del tempo la media di Garmin è più completa.
    if letti >= 60 and (not durata_s or not fc_media or letti >= 0.8 * durata_s):
        return round(sum(sec * carico_orario(int(bpm), s) for bpm, sec in isto.items()) / 3600, 1)
    if fc_media and durata_s:
        return round(durata_s / 3600 * carico_orario(fc_media, s), 1)
    return None


def secondi_zone(isto: dict | None, limiti: list | None) -> list[float] | None:
    if not isto or not limiti:
        return None
    zone = [0.0] * 5
    for bpm, sec in isto.items():
        if k := bisect_right(limiti, int(bpm)):
            zone[k - 1] += sec
    return [round(z) for z in zone]


def intervalli_zone(s: dict) -> list[dict]:
    limiti = s["limiti"]
    if not limiti:
        return []
    fine = [x - 1 for x in limiti[1:]] + [s["massima"] if s["massima"] and s["massima"] >= limiti[4] else None]
    return [{"zona": i + 1, "da": limiti[i], "a": fine[i]} for i in range(5)]


def polarizzazione(zone: list[float]) -> dict | None:
    totale = sum(zone)
    if not totale:
        return None
    return {"facile": round((zone[0] + zone[1]) / totale, 3), "media": round(zone[2] / totale, 3), "dura": round((zone[3] + zone[4]) / totale, 3)}


# --- Forma --------------------------------------------------------------------

def andamento_forma(carichi: list[float], ctl: float = 0.0, atl: float = 0.0) -> list[tuple[float, float, float]]:
    """(CTL, ATL, TSB) di ogni giorno; TSB usa i valori della sera prima."""
    risultato = []
    for c in carichi:
        tsb = ctl - atl
        ctl += (c - ctl) / 42
        atl += (c - atl) / 7
        risultato.append((ctl, atl, tsb))
    return risultato


def stato_forma(tsb: float, giorni: int) -> str:
    if giorni < 42:
        return tr("Storico ancora breve")
    if tsb > 25:
        return tr("Riposo lungo")
    if tsb > 5:
        return tr("Freschezza")
    if tsb >= -10:
        return tr("In equilibrio")
    if tsb >= -30:
        return tr("Carico intenso")
    return tr("Carico molto alto")


# --- Periodi --------------------------------------------------------------------

MESI = ("gen", "feb", "mar", "apr", "mag", "giu", "lug", "ago", "set", "ott", "nov", "dic")


def inizio_periodo(g: date, periodo: str) -> date:
    if periodo == "settimana":
        return g - timedelta(days=g.weekday())
    return g.replace(day=1) if periodo == "mese" else g.replace(month=1, day=1)


def periodo_dopo(g: date, periodo: str) -> date:
    if periodo == "settimana":
        return g + timedelta(days=7)
    if periodo == "mese":
        return (g.replace(day=1) + timedelta(days=32)).replace(day=1)
    return date(g.year + 1, 1, 1)


def etichetta_periodo(g: date, periodo: str) -> str:
    if periodo == "anno":
        return str(g.year)
    if periodo == "mese":
        return f"{tr(MESI[g.month - 1])} {g.year}"
    fine = g + timedelta(days=6)
    return f"{g.day}–{fine.day} {tr(MESI[fine.month - 1])}" if g.month == fine.month else f"{g.day} {tr(MESI[g.month - 1])} – {fine.day} {tr(MESI[fine.month - 1])}"


def finestre_confronto(oggi: date, periodo: str) -> tuple[date, date, int]:
    """Inizio del periodo in corso, inizio di quello di confronto, stesso numero di giorni per entrambi."""
    attuale = inizio_periodo(oggi, periodo)
    precedente = inizio_periodo(attuale - timedelta(days=1), periodo)
    giorni = (oggi - attuale).days + 1
    # Il 31 marzo febbraio non basta: si parte prima, senza sovrapporsi al periodo in corso.
    return attuale, min(precedente, attuale - timedelta(days=giorni)), giorni


# --- Percorsi -------------------------------------------------------------------

SOMIGLIANZA_MINIMA = 0.55


def raggruppa_percorsi(uscite: list[dict]) -> list[list[dict]]:
    """Gruppi di uscite sullo stesso percorso. Ogni uscita ha id, sport, distanza_m, partenza, celle (set).

    Si confronta con la prima uscita del gruppo; l'indice sulla partenza evita i confronti inutili.
    """
    gruppi, indice = [], defaultdict(list)
    for u in uscite:
        lat, lng = u["partenza"]
        x, y = (int(v) >> 2 for v in cella(lat, lng))
        migliore, trovato = 0.0, None
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for g in indice.get((u["sport"], x + dx, y + dy), ()):
                    primo = g[0]
                    if abs(u["distanza_m"] - primo["distanza_m"]) > 0.08 * primo["distanza_m"]:
                        continue
                    if metri(lat, lng, *primo["partenza"]) > 300:
                        continue
                    comuni = len(u["celle"] & primo["celle"])
                    s = comuni / (len(u["celle"]) + len(primo["celle"]) - comuni)
                    if s >= SOMIGLIANZA_MINIMA and s > migliore:
                        migliore, trovato = s, g
        if trovato is None:
            trovato = []
            gruppi.append(trovato)
            indice[u["sport"], x, y].append(trovato)
        trovato.append(u)
    return gruppi


# --- Spiegazioni ------------------------------------------------------------------

def _s(titolo: str, breve: str, formula: str, dati: str, limiti: str) -> dict:
    return {"titolo": titolo, "breve": breve, "formula": formula, "dati": dati, "limiti": limiti}


SPIEGAZIONI = {
    "carico": _s(
        "Carico dell'allenamento",
        "Un numero che unisce durata e intensità: 100 equivale a un'ora alla tua soglia.",
        "Per ogni secondo: x = (FC − FC a riposo) ÷ (FC massima − FC a riposo). Si sommano i valori x · e^(b·x) e si divide per quanto varrebbe "
        "un'ora alla soglia, poi si moltiplica per 100. È il TRIMP di Banister, con b = 1,92 (1,67 per le donne).",
        "La frequenza cardiaca della traccia. Se la traccia manca o ha FC per meno dell'80% della durata, la FC media dell'attività.",
        "Senza frequenza cardiaca il carico resta vuoto: non viene inventato. Con la sola FC media il valore è un po' più basso del reale. "
        "Se Garmin non indica il genere si usa b = 1,92. Se manca la FC a riposo si usa un metodo più semplice: ore × (FC ÷ soglia)² × 100. "
        "Per la forza la frequenza cardiaca descrive male lo sforzo.",
    ),
    "ctl": _s(
        "Forma di fondo (CTL)",
        "Quanto allenamento hai fatto, in media, nelle ultime settimane.",
        "CTL di oggi = CTL di ieri + (carico di oggi − CTL di ieri) ÷ 42.",
        "Il carico di ogni giorno, dalla prima attività scaricata. I giorni senza attività valgono 0.",
        "Parte da zero, quindi nei primi 42 giorni è troppo bassa e poco affidabile. Le attività senza frequenza cardiaca non vengono contate. "
        "Misura quanto ti alleni, non quanto vai forte.",
    ),
    "atl": _s(
        "Fatica recente (ATL)",
        "Quanto allenamento hai fatto, in media, negli ultimi giorni.",
        "ATL di oggi = ATL di ieri + (carico di oggi − ATL di ieri) ÷ 7.",
        "Il carico di ogni giorno. I giorni senza attività valgono 0.",
        "Vede solo gli allenamenti con frequenza cardiaca: lavoro, sonno e stress non entrano nel calcolo.",
    ),
    "tsb": _s(
        "Freschezza (TSB)",
        "La differenza tra forma di fondo e fatica recente: sopra zero hai più riposo del solito.",
        "TSB di oggi = CTL di ieri − ATL di ieri. Oltre 25: riposo lungo; da 5 a 25: freschezza; da −10 a 5: in equilibrio; "
        "da −30 a −10: carico intenso; sotto −30: carico molto alto.",
        "CTL e ATL della sera prima. La proiezione suppone 14 giorni di riposo completo.",
        "Le fasce sono convenzioni generali, non misure su di te, e non sono un parere medico. Nei primi 42 giorni è poco affidabile.",
    ),
    "zone": _s(
        "Zone di frequenza cardiaca",
        "Quanto tempo passi a ogni livello di sforzo, dalla zona 1 (molto facile) alla 5 (massimo).",
        "Ogni secondo della traccia va nella zona che contiene la sua frequenza cardiaca.",
        "I limiti delle zone impostati in Garmin, anche diversi per sport se li hai configurati. Se mancano: 50, 60, 70, 80 e 90% della FC massima.",
        "Contano solo le attività con traccia e frequenza cardiaca. Il tempo sotto la zona 1 e le pause oltre 30 secondi sono esclusi. "
        "Vengono usati i limiti di oggi anche per le attività vecchie. Il sensore da polso può sbagliare, soprattutto negli scatti.",
    ),
    "polarizzazione": _s(
        "Distribuzione dell'intensità",
        "Come si divide il tempo tra facile, medio e duro.",
        "Facile = zone 1 e 2; media = zona 3; dura = zone 4 e 5. Ogni quota è divisa per il tempo totale nelle zone.",
        "Gli stessi secondi del grafico delle zone.",
        "Dipende da come sono impostate le zone. Non esiste una divisione giusta per tutti.",
    ),
    "record": _s(
        "Record",
        "Il tempo più breve in cui hai coperto una distanza, in qualunque punto di un'attività.",
        "Si cerca il tratto continuo più veloce lungo esattamente quella distanza, calcolando i punti intermedi. Le pause contano nel tempo.",
        "Distanza e tempo delle tracce di corsa e bici. La corsa comprende il trail.",
        "Sono esclusi tapis roulant, attività virtuali e bici elettriche. I tratti con salti GPS impossibili sono scartati. "
        "Una gara che il GPS misura un po' più corta non compare. Discese e vento a favore non sono corretti. "
        "La medaglia indica le attività che hanno un record ancora imbattuto.",
    ),
    "curva_potenza": _s(
        "Curva di potenza",
        "La potenza media più alta che hai tenuto per ogni durata, da 5 secondi a 60 minuti.",
        "Per ogni durata si cerca il tratto continuo con la potenza media più alta.",
        "I watt registrati nella traccia, da un sensore o stimati dall'orologio.",
        "La potenza di corsa e quella in bici si calcolano in modi diversi: non confrontarle tra loro. "
        "I buchi fino a 10 secondi valgono 0 watt; quelli più lunghi interrompono il tratto. Valori oltre 2500 W sono scartati.",
    ),
    "percorsi": _s(
        "Percorsi ripetuti",
        "Le uscite fatte sulla stessa strada, per confrontare i tempi.",
        "Due uscite sono sullo stesso percorso se hanno lo stesso sport, distanza simile (entro l'8%), partenza entro 300 m e almeno il 55% "
        "dei riquadri di mappa in comune (circa 110 m di lato).",
        "Posizione GPS e distanza delle attività.",
        "Il verso non conta: lo stesso giro fatto al contrario è lo stesso percorso. Piccole varianti possono finire insieme. "
        "I tempi sono quelli dell'intera attività.",
    ),
    "recupero": _s(
        "Recupero",
        "Sonno, variabilità cardiaca, FC a riposo e stress: confronta gli ultimi giorni con il tuo solito.",
        "Media degli ultimi 7 giorni, accanto alla media dei 28 giorni precedenti.",
        "Le misure giornaliere di Garmin. Servono almeno 3 giorni con dati negli ultimi 7 e 7 nei 28 precedenti; per peso e VO₂max ne basta uno.",
        "Sono stime dell'orologio, non misure mediche. I giorni in cui non l'hai indossato restano vuoti. "
        "Non c'è un voto unico, perché nasconderebbe da dove arriva.",
    ),
    "soglia": _s(
        "Frequenza alla soglia",
        "Più o meno la frequenza cardiaca che riesci a tenere per un'ora al massimo impegno.",
        "Si usa la soglia di Garmin. Se manca: FC a riposo + 85% della differenza tra FC massima e a riposo; senza FC a riposo, l'89% della massima.",
        "Zone cardiache e soglia di Garmin. Se manca la FC massima, la terza più alta tra le tue attività (servono almeno 10 attività).",
        "Quando è una stima può sbagliare di parecchi battiti, e con lei il carico. Una soglia misurata in Garmin rende tutto più preciso.",
    ),
    "passo_km": _s(
        "Tempo per chilometro",
        "Quanto hai impiegato per ogni chilometro.",
        "Per ogni chilometro: tempo alla fine − tempo all'inizio, calcolando il punto esatto tra due misure.",
        "Distanza, tempo, frequenza cardiaca e quota della traccia. L'ultimo tratto può essere più corto di 1 km.",
        "Le pause contano nel tempo. Salite e discese non sono corrette. Le variazioni di quota sotto 1 m sono ignorate, "
        "quindi la somma può differire dal dislivello di Garmin.",
    ),
}
