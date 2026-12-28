"""Efficienza: quanto si va veloci a parità di battito. Calcoli puri, niente database.

Fonti dei numeri usati:
- pendenza in corsa: Minetti e altri 2002 (J Appl Physiol 93:1039) misura il costo in ossigeno; Strava 2017 («An improved GAP model»,
  circa 6 milioni di corse) misura l'effetto sul battito e in discesa trova un vantaggio molto minore. Qui conta il battito:
  si usa la curva ricavata da Strava nell'approssimazione di secondo grado pubblicata da Sci-DANI, 1 + 2,87 i + 15,2 i²;
- ritardo del battito: Hunt e altri 2015 (BioMed Eng OnLine), costante di tempo 57,6 s e guadagno 24,2 ± 8,3 bpm per m/s;
- EF e disaccoppiamento: Friel / TrainingPeaks, sforzi continui di almeno 20 minuti, soglia indicativa del 5%;
- tendenza: Theil 1950, Sen 1968, con la varianza allargata quando uscite vicine si somigliano (Yue e Wang 2004).
"""

from __future__ import annotations

import math
from bisect import bisect_left, bisect_right
from collections import defaultdict
from datetime import date, timedelta
from statistics import mean, median

import analisi

# Da aumentare quando cambia il risultato di `calcola`: la cache si rifà da sola.
VERSIONE = 1

PASSO = 5  # secondi tra due punti della griglia
BLOCCO = 12  # punti in un minuto
TAU = 57.6  # secondi: ritardo del battito rispetto allo sforzo
BUCO = 15  # secondi senza dati (o di sosta) oltre i quali il tratto si interrompe
RIPRESA = 120  # secondi scartati dopo ogni interruzione: circa due costanti di tempo
RISCALDAMENTO = (360, 900)  # minimo e massimo
PENDENZE = {"corsa": (-0.12, 0.15), "salita": (0.04, 0.15)}
FINESTRA_PENDENZA = {"corsa": 60, "salita": 100, "potenza": 60}  # metri prima e dopo
STABILITA = {"corsa": 0.15, "salita": 0.25, "potenza": 0.30}  # variazione massima dello sforzo in un minuto
MINUTI_UTILI = {"corsa": 10, "salita": 5, "potenza": 10}
PASSI_CAMMINO, VELOCITA_CAMMINO = 140, 1.9
VELOCITA_MASSIMA = {"corsa": 8.5, "bici": 28.0}

AL_CHIUSO = {"Tapis roulant", "Corsa al coperto", "Corsa virtuale", "Bici al coperto", "Bici virtuale"}
SENTIERO = {"Trail", "Ultramaratona", "Corsa a ostacoli", "Mountain bike", "Gravel", "Ciclocross", "Enduro", "Bici in discesa", "BMX"}
ELETTRICHE = {"Bici elettrica", "Mountain bike elettrica", "Enduro elettrico"}

FC_ZERO = 75  # battito a cui la retta battito-velocità arriva a zero: ricavato dal guadagno di Hunt a 150 bpm e 3 m/s
MEZZA_FASCIA = 10  # bpm attorno al battito di riferimento
MINUTI_FASCIA = 5
MINUTI_DERIVA = 60  # oltre un'ora il battito sale da solo: si confronta solo la prima
SETTIMANE_RECENTI = 6
GIORNI_TENDENZA = 182
USCITE_TENDENZA, DURATA_TENDENZA = 8, 42
USCITE_VALORE = 3
MINUTI_CURVA = 5
PASSO_FC = 5


def costo_pendenza(i: float) -> float:
    """Quante volte il battito «vede» la velocità reale quando la strada pende di i (0,05 = 5%)."""
    return 1 + 2.87 * i + 15.2 * i * i


def costo_minetti(i: float) -> float:
    """Costo in ossigeno rispetto al piano: serve al confronto nelle prove."""
    return (155.4 * i**5 - 30.4 * i**4 - 43.3 * i**3 + 46.3 * i**2 + 19.5 * i + 3.6) / 3.6


# Salita in bici: gravità, rotolamento (0,005) e aria (CdA 0,35 m², 85 kg in tutto) senza vento.
def _watt_kg(v: float, i: float) -> float:
    return max(0.0, 9.81 * v * (i + 0.005) + 0.0025 * v**3)


def _al_sei_per_cento(w: float) -> float:
    """La velocità che su una salita regolare al 6% chiede gli stessi watt per chilo."""
    v = w / 0.638
    for _ in range(4):
        v -= (_watt_kg(v, 0.06) - w) / (0.638 + 0.0075 * v * v)
    return v


def gruppo(tipo: str) -> str:
    return "chiuso" if tipo in AL_CHIUSO else "sentiero" if tipo in SENTIERO else "strada"


# --- Dalla traccia ai minuti utili ---------------------------------------------

def _su_griglia(t: list, valori: list | None, n: int) -> list[float | None]:
    """Valori interpolati ogni PASSO secondi da t[0]; None dentro i buchi più lunghi di BUCO."""
    if not valori:
        return [None] * n
    punti = [(a, v) for a, v in zip(t, valori) if v is not None]
    if not punti:
        return [None] * n
    risultato, j, ultimo = [], 0, len(punti) - 1
    for k in range(n):
        ora = t[0] + k * PASSO
        while j < ultimo and punti[j + 1][0] <= ora:
            j += 1
        a, v = punti[j]
        if ora < a or (j == ultimo and ora > a):
            risultato.append(None)
        elif ora == a:
            risultato.append(v)
        else:
            b, w = punti[j + 1]
            risultato.append(v + (w - v) * (ora - a) / (b - a) if b - a <= BUCO else None)
    return risultato


def _pendenze(dist: list, quota: list, raggio: float) -> list[float | None]:
    """Pendenza di ogni punto: retta ai minimi quadrati sulla quota nei `raggio` metri prima e dopo."""
    buoni = [k for k in range(len(dist)) if dist[k] is not None and quota[k] is not None]
    risultato: list = [None] * len(dist)
    if len(buoni) < 3:
        return risultato
    d, q = [dist[k] for k in buoni], [quota[k] for k in buoni]
    q0 = q[0]
    somme = [(0.0, 0.0, 0.0, 0.0)]
    for x, y in zip(d, q):
        a, b, c, e = somme[-1]
        somme.append((a + x, b + y - q0, c + x * x, e + x * (y - q0)))
    for k, x in zip(buoni, d):
        i, j = bisect_left(d, x - raggio), bisect_right(d, x + raggio)
        n = j - i
        if n < 3 or d[j - 1] - d[i] < raggio:
            continue
        sx, sy, sxx, sxy = (somme[j][m] - somme[i][m] for m in range(4))
        varianza = sxx - sx * sx / n
        if varianza > 0:
            risultato[k] = (sxy - sx * sy / n) / varianza
    return risultato


def _scartato(motivo: str) -> dict:
    return {"motivo": motivo, "metodo": None, "blocchi": []}


def calcola(flussi: dict, sport: str, tipo: str) -> dict:
    """Minuti utili di un'uscita: {metodo, blocchi: [[secondi, fc, valore, velocità reale, pendenza, temperatura]], …}.

    `valore` è ciò che il battito sta «vedendo»: velocità riportata in piano (corsa), velocità equivalente su una salita al 6%
    (bici senza potenza) o watt (bici con potenza), già ritardati come il battito.
    """
    if tipo in ELETTRICHE:
        return _scartato("elettrica")
    flussi = analisi.ordina_tempo(flussi)
    t = flussi["t"]
    if len(t) < 10 or t[-1] - t[0] < 600:
        return _scartato("breve")
    if not analisi.flusso(flussi, "fc"):
        return _scartato("senza_fc")
    watt = analisi.flusso(flussi, "potenza") if sport == "bici" else None
    if watt and sum(1 for w in watt if w) < 0.3 * len(watt):
        watt = None
    metodo = "potenza" if watt else "salita" if sport == "bici" else "corsa"
    if tipo in AL_CHIUSO and metodo != "potenza":
        return _scartato("chiuso")
    if t[-1] - t[0] > 200_000:  # un orologio impazzito non deve riempire la memoria
        return _scartato("illeggibile")

    n = int((t[-1] - t[0]) // PASSO) + 1
    fc = _su_griglia(t, [v if v is not None and 50 <= v <= 225 else None for v in flussi["fc"]], n)
    tempi, metri = analisi.distanza_nel_tempo(flussi)
    dist = _su_griglia([t[0], *tempi], [None, *metri], n) if len(tempi) > 1 else [None] * n
    quota = _su_griglia(t, analisi.flusso(flussi, "quota"), n)
    if tipo == "Corsa in pista":
        quota = [0.0] * n
    cadenza = _su_griglia(t, analisi.flusso(flussi, "cadenza"), n)
    temperatura = _su_griglia(t, analisi.flusso(flussi, "temperatura"), n)
    potenza = _su_griglia(t, watt, n)
    if metodo != "potenza":
        if all(v is None for v in dist):
            return _scartato("senza_distanza")
        if all(v is None for v in quota):
            return _scartato("senza_quota")
    pendenza = _pendenze(dist, quota, FINESTRA_PENDENZA[metodo])
    minima, massima = PENDENZE.get(metodo, (-1, 1))
    tetto, alfa = VELOCITA_MASSIMA["bici" if sport == "bici" else "corsa"], 1 - math.exp(-PASSO / TAU)

    velocita: list = [None] * n
    for k in range(1, n):
        if dist[k] is not None and dist[k - 1] is not None:
            velocita[k] = (dist[k] - dist[k - 1]) / PASSO
    velocita[0] = velocita[1]

    # Per ogni punto: sforzo e se è utilizzabile.
    sforzo: list = [None] * n
    utile = [False] * n
    for k in range(n):
        v, i = velocita[k], pendenza[k]
        if metodo == "potenza":
            w = potenza[k]
            sforzo[k] = w if w is not None and 0 <= w <= analisi.POTENZA_MAX else None
            utile[k] = sforzo[k] is not None and fc[k] is not None and not (tipo not in AL_CHIUSO and v is not None and v < 1)
            continue
        if v is None or i is None or v > tetto:
            continue
        dentro = minima <= i <= massima
        i = min(max(i, -0.3), 0.3)
        if metodo == "salita":
            sforzo[k] = _watt_kg(v, i)
            fermo = v < 1
        else:
            sforzo[k] = v * costo_pendenza(i)
            passi = cadenza[k]
            fermo = v < 0.5 or (passi < PASSI_CAMMINO if passi is not None else sforzo[k] < VELOCITA_CAMMINO)
        utile[k] = dentro and not fermo and fc[k] is not None

    # Il battito segue lo sforzo in ritardo: si ritarda lo sforzo allo stesso modo.
    visto: list = [None] * n
    y, vuoti = None, 0
    for k in range(n):
        x = sforzo[k]
        if x is None:
            vuoti += 1
            if vuoti * PASSO >= BUCO:
                y = None
        else:
            vuoti = 0
            y = x if y is None else y + alfa * (x - y)
        visto[k] = y

    # Le interruzioni di pochi secondi contano (le assorbe il ritardo); quelle lunghe tolgono anche la ripresa.
    valido, k = [True] * n, 0
    while k < n:
        if utile[k]:
            k += 1
            continue
        j = k
        while j < n and not utile[j]:
            j += 1
        if (j - k) * PASSO >= BUCO or k == 0:
            for m in range(k, min(n, j + RIPRESA // PASSO)):
                valido[m] = False
        k = j

    # Riscaldamento: finché il battito non arriva vicino al livello del resto dell'uscita.
    minimo, massimo = (x // PASSO for x in RISCALDAMENTO)
    a_regime = [v for v in fc[min(minimo * 2, n // 2):] if v is not None]
    inizio = n
    if a_regime:
        livello, inizio = median(a_regime) - 8, min(massimo, n)
        for k in range(minimo, min(massimo, n)):
            ultimi = [v for v in fc[k - 6:k] if v is not None]
            if ultimi and mean(ultimi) >= livello:
                inizio = k
                break

    blocchi, k, instabili, copiati = [], inizio, 0, 0
    while k + BLOCCO <= n:
        rotto = next((m for m in range(k + BLOCCO - 1, k - 1, -1) if not valido[m] or fc[m] is None or visto[m] is None), None)
        if rotto is not None:
            k = rotto + 1
            continue
        pezzo = slice(k, k + BLOCCO)
        valori = visto[pezzo]
        medio = mean(valori)
        if medio <= 0 or max(valori) - min(valori) > STABILITA[metodo] * medio:
            instabili += 1
            k += BLOCCO
            continue
        battiti = mean(fc[pezzo])
        passi = [c for c in cadenza[pezzo] if c is not None]
        if passi and abs(mean(passi) - battiti) < 1.5 and sport == "corsa":
            copiati += 1
        v = [x for x in velocita[pezzo] if x is not None]
        i = [x for x in pendenza[pezzo] if x is not None]
        gradi = [x for x in temperatura[pezzo] if x is not None]
        blocchi.append([
            k * PASSO, round(battiti, 1), round(_al_sei_per_cento(medio) if metodo == "salita" else medio, 1 if metodo == "potenza" else 4),
            round(mean(v), 3) if v else None, round(mean(i), 4) if i else None, round(mean(gradi), 1) if gradi else None,
        ])
        k += BLOCCO

    # Alcuni sensori da polso leggono i passi al posto dei battiti: i due numeri coincidono quasi sempre.
    if blocchi and copiati > 0.6 * len(blocchi):
        return _scartato("fc_copiata")
    if len(blocchi) < MINUTI_UTILI[metodo]:
        return {**_scartato("senza_salita" if metodo == "salita" else "pochi_minuti"), "metodo": metodo}
    return {"motivo": None, "metodo": metodo, "blocchi": blocchi, "instabili": instabili, "disaccoppiamento": _disaccoppiamento(blocchi, metodo)}


def ef(blocchi: list) -> float:
    return mean(b[2] for b in blocchi) / mean(b[1] for b in blocchi)


def _disaccoppiamento(blocchi: list, metodo: str) -> float | None:
    """Quanto cala l'EF dalla prima alla seconda metà, in %. Solo sforzi continui e regolari di almeno 30 minuti."""
    if metodo == "salita":
        return None
    durata = blocchi[-1][0] + 60 - blocchi[0][0]
    if durata < 1800 or len(blocchi) * 60 < 0.75 * durata:
        return None
    meta = blocchi[0][0] + durata / 2
    prima, dopo = [b for b in blocchi if b[0] + 30 < meta], [b for b in blocchi if b[0] + 30 >= meta]
    if min(len(prima), len(dopo)) < 10:
        return None
    # Se il ritmo cambia molto non è deriva del battito: è un'altra andatura.
    if abs(mean(b[2] for b in dopo) / mean(b[2] for b in prima) - 1) > 0.08:
        return None
    return round(100 * (1 - ef(dopo) / ef(prima)), 1)


# --- Velocità a un battito fisso --------------------------------------------------

def _della_prima_ora(u: dict) -> list:
    inizio = u["blocchi"][0][0]
    return [b for b in u["blocchi"] if b[0] - inizio < MINUTI_DERIVA * 60]


def _in_fascia(u: dict, fc: float) -> list:
    return [b for b in _della_prima_ora(u) if abs(b[1] - fc) <= MEZZA_FASCIA]


def guadagno(uscite: list[dict]) -> float:
    """Battiti in più per ogni unità di velocità (o watt) in più.

    Si parte dal valore tipico degli studi (incertezza 35%) e lo si sposta verso quello personale
    quanto lo permettono i dati: pendenza dentro le uscite, tolta la deriva col tempo.
    """
    tutti = [b for u in uscite for b in _della_prima_ora(u)]
    tipico = max(20.0, mean(b[1] for b in tutti) - FC_ZERO) / mean(b[2] for b in tutti)
    xx = xt = tt = xy = ty = yy = 0.0
    n = 0
    for u in uscite:
        b = _della_prima_ora(u)
        mx, mt, my = mean(r[2] for r in b), mean(r[0] for r in b), mean(r[1] for r in b)
        for r in b:
            x, t, y = r[2] - mx, (r[0] - mt) / 60, r[1] - my
            xx, xt, tt, xy, ty, yy = xx + x * x, xt + x * t, tt + t * t, xy + x * y, ty + t * y, yy + y * y
        n += len(b) - 1
    base = xx * tt - xt * xt
    if n < 20 or base <= 1e-9 * max(xx * tt, 1e-12):
        return tipico
    k = (xy * tt - ty * xt) / base
    deriva = (ty * xx - xy * xt) / base
    residuo = max(0.0, yy - k * xy - deriva * ty) / (n - 2)
    # Minuti vicini si somigliano: valgono circa un quarto di minuti indipendenti.
    varianza = 4 * residuo * tt / base + (0.1 * tipico) ** 2
    prima = (0.35 * tipico) ** 2
    stima = (k / varianza + tipico / prima) / (1 / varianza + 1 / prima)
    return min(2 * tipico, max(0.5 * tipico, stima))


def a_battito(u: dict, fc: float, k: float) -> float | None:
    """Il valore dell'uscita riportato esattamente al battito fc, se ci sono abbastanza minuti lì vicino."""
    vicini = _in_fascia(u, fc)
    if len(vicini) < MINUTI_FASCIA:
        return None
    v = mean(b[2] for b in vicini) + (fc - mean(b[1] for b in vicini)) / k
    return v if v > 0 else None


def battiti_possibili(uscite: list[dict]) -> list[dict]:
    """Battiti di riferimento tra cui scegliere, con uscite e minuti nella fascia."""
    voci = []
    for fc in range(90, 206, PASSO_FC):
        minuti = [len(v) for u in uscite if len(v := _in_fascia(u, fc)) >= MINUTI_FASCIA]
        if minuti:
            voci.append({"fc": fc, "uscite": len(minuti), "minuti": sum(minuti)})
    migliori = max((v["uscite"] for v in voci), default=0)
    # Agli estremi restano poche uscite particolari: un confronto lì direbbe poco.
    return [v for v in voci if v["uscite"] >= min(USCITE_VALORE, migliori)]


# --- Tendenza ---------------------------------------------------------------------

def theil_sen(x: list[float], y: list[float]) -> tuple[float, float, float] | None:
    """(pendenza, minimo, massimo) con intervallo al 95%. None se l'intervallo non è calcolabile."""
    n = len(x)
    pendenze = sorted((y[j] - y[i]) / (x[j] - x[i]) for i in range(n) for j in range(i + 1, n) if x[i] != x[j])
    if n < 4 or not pendenze:
        return None
    centro = median(pendenze)
    # Uscite vicine che si somigliano (stanchezza, meteo della settimana) valgono meno di altrettante prove indipendenti.
    livello = median(b - centro * a for a, b in zip(x, y))
    ordine = sorted(range(n), key=lambda i: x[i])
    residui = [y[i] - centro * x[i] - livello for i in ordine]
    media = mean(residui)
    residui = [r - media for r in residui]
    totale = sum(r * r for r in residui)
    fattore = 1.0
    if totale > 0:
        # Somiglianza tra uscite consecutive, corretta per la distorsione dei campioni piccoli (Marriott e Pope 1954).
        r = sum(a * b for a, b in zip(residui, residui[1:])) / totale
        r = min(0.9, max(0.0, (r + 2 / n) / (1 - 4 / n))) if n > 4 else 0.0
        fattore = (1 + r) / (1 - r) - 2 * r * (1 - r**n) / (n * (1 - r) ** 2)
    varianza = n * (n - 1) * (2 * n + 5) / 18 * fattore
    c = 1.96 * math.sqrt(varianza) + 1
    basso, alto = math.floor((len(pendenze) - c) / 2), math.ceil((len(pendenze) + c) / 2)
    if basso < 0 or alto >= len(pendenze):
        return None
    return centro, pendenze[basso], pendenze[alto]


def _tendenza(punti: list[tuple[date, float]], oggi: date) -> dict | None:
    """Variazione percentuale tra la prima e l'ultima uscita degli ultimi sei mesi."""
    recenti = [(g, v) for g, v in punti if 0 <= (oggi - g).days < GIORNI_TENDENZA]
    if len(recenti) < USCITE_TENDENZA or (recenti[-1][0] - recenti[0][0]).days < DURATA_TENDENZA:
        return None
    inizio, fine = recenti[0][0], recenti[-1][0]
    x, y = [(g - inizio).days for g, _ in recenti], [math.log(v) for _, v in recenti]
    esito = theil_sen(x, y)
    if esito is None:
        return None
    durata = (fine - inizio).days
    pct = [round(100 * (math.exp(s * durata) - 1), 1) for s in esito]
    x0, y0 = median(x), median(b - esito[0] * a for a, b in zip(x, y))
    centro = y0 + esito[0] * x0
    # Incertezza della tendenza più quella del livello: la fascia non si chiude mai su un punto.
    scarto = 1.4826 * median(abs(b - centro - esito[0] * (a - x0)) for a, b in zip(x, y))
    livello = 1.96 * 1.25 * scarto / math.sqrt(len(x))
    fascia = []
    for q in range(13):
        a = durata * q / 12
        valore = centro + esito[0] * (a - x0)
        sotto, sopra = sorted((s - esito[0]) * (a - x0) for s in esito[1:])
        basso, alto = valore - math.hypot(sotto, livello), valore + math.hypot(sopra, livello)
        fascia.append({"data": (inizio + timedelta(days=round(a))).isoformat(), "valore": round(math.exp(valore), 4),
                       "min": round(math.exp(basso), 4), "max": round(math.exp(alto), 4)})
    return {"variazione_pct": pct[0], "min_pct": pct[1], "max_pct": pct[2], "da": inizio.isoformat(), "a": fine.isoformat(), "n": len(recenti),
            "riconoscibile": esito[1] > 0 or esito[2] < 0, "fascia": fascia}


def _contesto(uscite: list[dict]) -> dict:
    """Temperatura e salita, primo terzo contro ultimo terzo della tendenza: altre spiegazioni possibili."""
    risultato = {}
    for campo, chiave in (("temperatura", "temperatura"), ("salita_m_km", "salita_m_km")):
        noti = [u[campo] for u in uscite if u[campo] is not None]
        terzo = len(noti) // 3
        risultato[chiave] = {"prima": round(mean(noti[:terzo]), 1), "adesso": round(mean(noti[-terzo:]), 1)} if terzo and len(noti) >= 0.8 * len(uscite) else None
    return risultato


# --- Tutto insieme --------------------------------------------------------------------

def _curva(uscite: list[dict], oggi: date) -> list[dict]:
    confine = oggi - timedelta(days=7 * SETTIMANE_RECENTI)
    fasce: dict = defaultdict(lambda: {"recente": [], "prima": []})
    for u in uscite:
        eta = (oggi - u["giorno"]).days
        if eta < 0 or eta >= GIORNI_TENDENZA:
            continue
        periodo = "recente" if u["giorno"] > confine else "prima"
        for b in _della_prima_ora(u):
            fasce[PASSO_FC * math.floor(b[1] / PASSO_FC + 0.5)][periodo].append((u["id"], b[2]))
    curva = []
    for fc in sorted(fasce):
        periodi = {}
        for nome, righe in fasce[fc].items():
            if len(righe) >= MINUTI_CURVA:
                periodi[nome] = {"valore": round(mean(v for _, v in righe), 4), "minuti": len(righe), "uscite": len({i for i, _ in righe})}
        if periodi:
            curva.append({"fc": fc, "periodi": periodi})
    return curva


def riassumi(uscite: list[dict], oggi: date, fc: int | None = None) -> dict:
    """Uscite utili dello stesso tipo, dalla più vecchia: {id, giorno, blocchi, disaccoppiamento, …}."""
    vuoto = {"uscite": [], "tendenza": None, "a_battito": None, "adesso": None, "curva": [], "battiti": [], "mancano": {"uscite": USCITE_TENDENZA, "giorni": DURATA_TENDENZA},
             "contesto": None}
    if not uscite:
        return vuoto
    battiti = battiti_possibili(uscite)
    if fc is None and battiti:
        recenti = [u for u in uscite if (oggi - u["giorno"]).days < GIORNI_TENDENZA] or uscite
        conteggi = {v["fc"]: (v["uscite"], v["minuti"]) for v in battiti_possibili(recenti)}
        fc = max(battiti, key=lambda v: (*conteggi.get(v["fc"], (0, 0)), -v["fc"]))["fc"]
    k = guadagno(uscite[-150:])
    righe, punti = [], []
    for u in uscite:
        b = u["blocchi"]
        reali, gradi = [r[3] for r in b if r[3] is not None], [r[5] for r in b if r[5] is not None]
        v = a_battito(u, fc, k) if fc else None
        valore = mean(r[2] for r in b)
        righe.append({
            "id": u["id"], "data": u["giorno"].isoformat(), "nome": u["nome"], "ef": round(60 * ef(b), 3) if u["metodo"] != "potenza" else round(ef(b), 3),
            "fc_media": round(mean(r[1] for r in b)), "velocita_ms": round(mean(reali), 3) if reali else None, "valore": round(valore, 3),
            "velocita_corretta_ms": None if u["metodo"] == "potenza" else round(valore, 3), "disaccoppiamento": u["disaccoppiamento"],
            "temperatura": round(mean(gradi)) if len(gradi) >= len(b) / 2 else None, "salita_m_km": u["salita_m_km"], "minuti_utili": len(b),
            "a_battito": round(v, 4) if v else None,
        })
        if v:
            punti.append((u["giorno"], v, len(_in_fascia(u, fc)), righe[-1]))
    tendenza = _tendenza([(g, v) for g, v, *_ in punti], oggi)
    nel_periodo = [p for p in punti if 0 <= (oggi - p[0]).days < GIORNI_TENDENZA]
    ultime = [p for p in nel_periodo if (oggi - p[0]).days < 7 * SETTIMANE_RECENTI]
    # Con poche uscite recenti si torna indietro fino ad averne tre: le date restano dichiarate.
    if len(ultime) < USCITE_VALORE:
        ultime = nel_periodo[-USCITE_VALORE:]
    adesso = None
    if len(ultime) >= USCITE_VALORE:
        valori = [p[1] for p in ultime]
        adesso = {"valore": round(median(valori), 4), "min": round(min(valori), 4), "max": round(max(valori), 4), "uscite": len(valori),
                  "da": ultime[0][0].isoformat(), "a": ultime[-1][0].isoformat()}
    durata = (nel_periodo[-1][0] - nel_periodo[0][0]).days if nel_periodo else 0
    mancano = None if tendenza else {"uscite": max(0, USCITE_TENDENZA - len(nel_periodo)), "giorni": max(0, DURATA_TENDENZA - durata)}
    return {
        "uscite": righe, "tendenza": tendenza, "adesso": adesso, "curva": _curva(uscite, oggi), "battiti": battiti, "mancano": mancano,
        "a_battito": {"fc": fc, "punti": [{"id": r["id"], "data": g.isoformat(), "valore": round(v, 4), "n": n} for g, v, n, r in punti]} if fc else None,
        "contesto": _contesto([p[3] for p in nel_periodo]) if tendenza else None,
    }
