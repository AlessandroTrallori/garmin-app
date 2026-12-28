"""Previsione dei tempi di gara: calcoli puri, niente database.

Tutto si lavora in logaritmi: un tempo sulla distanza D diventa il tempo equivalente sui 10 km (`y`) e viceversa,
con T(D) = T(10) · (D/10)^k. Così ogni corsa parla della stessa quantità e gli errori sono percentuali.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from datetime import date, timedelta

import analisi
from analisi import MARATONA, MEZZA
from lingua import tr, virgola

RIF = 10_000
DISTANZE = [(5000, "5 km"), (10_000, "10 km"), (MEZZA, "Mezza maratona"), (MARATONA, "Maratona")]

# --- Costanti del metodo (tutte raccontate in SPIEGAZIONI) -------------------------
ESPONENTE = 1.07        # Vickers e Vertosick 2016
ESPONENTE_SD = 0.02     # quanto cambia da persona a persona
OLTRE_MEZZA = 0.06      # esponente in più dopo la mezza: da qui i circa 10 minuti di ottimismo di Riegel in maratona
SFORZO_MIN_M = 3000     # Riegel vale da circa 3 minuti e mezzo in su, e sotto i 3 km pesano troppo GPS e partenza
CORREZIONE_FC = 0.85    # quota della distanza dalla soglia che diventa velocità: in gara il battito sale un po' di più
DUBBIO_FC = 0.35        # incertezza per ogni unità di correzione
INVECCHIA = 0.0007      # incertezza per ogni giorno di età
RECORD_FRESCO = 120     # giorni in cui un tempo resta un limite pieno
DISCESA_UTILE = 0.4     # quota del risparmio teorico in discesa che si riesce davvero a usare
METRI_PER_SALITA = 4    # metri piani che costa ogni metro di dislivello in un percorso ad anello
Z80 = 1.2816            # 80% dei casi dentro il margine
VELOCITA_MIN = 1.5      # m/s: sotto è cammino
FINESTRA = 120          # giorni che contano per la corsa più lunga e per le corse utili
CORSE_MINIME = 3
PASSO_GRIGLIA = 25      # metri


def costo_pendenza(i: float) -> float:
    """Metri piani equivalenti a un metro con pendenza `i` (Minetti 2002), con discese prudenti."""
    i = max(-0.3, min(0.3, i))
    c = 1 + (((((155.4 * i - 30.4) * i - 43.3) * i + 46.3) * i + 19.5) * i) / 3.6
    return c if c >= 1 else 1 - DISCESA_UTILE * (1 - c)


# --- Lettura di una traccia -----------------------------------------------------------

def _interpola(x: list, y: list, dove: Iterable[float]) -> list:
    """Valori di `y` nei punti `dove` (crescenti); None fuori dai dati."""
    risultato, j, n = [], 0, len(x)
    for v in dove:
        while j < n and x[j] < v:
            j += 1
        if j == n or (j == 0 and x[0] > v):
            risultato.append(None)
        elif j == 0:
            risultato.append(y[0])
        else:
            risultato.append(y[j - 1] + (y[j] - y[j - 1]) * (v - x[j - 1]) / (x[j] - x[j - 1]))
    return risultato


def _cumulati_fc(t: list, fc: list | None) -> tuple[list, list, list]:
    """(tempi, battiti·secondi, secondi con battito) cumulati: la media tra due istanti è una sottrazione."""
    tempi, somma, coperti = [t[0]], [0.0], [0.0]
    for i in range(len(t) - 1):
        dt = t[i + 1] - t[i]
        ok = fc is not None and fc[i] is not None and 30 <= fc[i] <= 230 and dt <= analisi.PAUSA_FC
        tempi.append(t[i + 1])
        somma.append(somma[-1] + (fc[i] * dt if ok else 0))
        coperti.append(coperti[-1] + (dt if ok else 0))
    return tempi, somma, coperti


def _quote(t: list, quota: list | None, dove: list) -> list | None:
    if quota is None:
        return None
    validi = [(a, q) for a, q in zip(t, quota) if q is not None and -500 < q < 9000]
    if len(validi) < 2 or len(validi) < 0.5 * len(t):
        return None
    q = _interpola([a for a, _ in validi], [b for _, b in validi], dove)
    primo = next((v for v in q if v is not None), None)
    for i, v in enumerate(q):  # estremi senza quota: si tiene l'ultima nota
        q[i] = primo = primo if v is None else v
    # Media su circa 100 m: toglie il rumore del barometro, che altrimenti sembrerebbe salita.
    cum = [0.0]
    for v in q:
        cum.append(cum[-1] + v)
    n = len(q)
    return [(cum[min(n, i + 3)] - cum[max(0, i - 2)]) / (min(n, i + 3) - max(0, i - 2)) for i in range(n)]


def leggi_traccia(flussi: dict) -> dict:
    """Ciò che serve alle previsioni e non dipende da soglie o date.

    `sforzi`: per ogni distanza il tratto migliore, {distanza_m, tempo_s, grezzo_s, discesa, eq, fc, pausa_s};
    `stabile`: media dei tratti a passo costante in piano, {distanza_m, tempo_s, velocita, fc}.
    """
    vuota = {"sforzi": [], "stabile": None, "lunga_m": 0}
    flussi = analisi.ordina_tempo(flussi)
    t, d = analisi.distanza_nel_tempo(flussi)
    if len(t) < 2:
        return vuota
    tempi = flussi["t"]
    c_t, c_fc, c_ok = _cumulati_fc(tempi, analisi.flusso(flussi, "fc"))
    griglie = []
    for ts, ds in analisi.tratti_validi(t, d, analisi.VELOCITA_MAX["corsa"]):
        n = int((ds[-1] - ds[0]) // PASSO_GRIGLIA)
        if n < 2:
            continue
        g_t = _interpola(ds, ts, [ds[0] + i * PASSO_GRIGLIA for i in range(n + 1)])
        fc = _interpola(c_t, c_fc, g_t)
        ok = _interpola(c_t, c_ok, g_t)
        quote = _quote(tempi, analisi.flusso(flussi, "quota"), g_t)
        eq = [0.0]
        for i in range(n):
            eq.append(eq[-1] + PASSO_GRIGLIA * (costo_pendenza((quote[i + 1] - quote[i]) / PASSO_GRIGLIA) if quote else 1))
        fermo = [0.0]
        for a, b in zip(g_t, g_t[1:]):  # più lento di 0,8 m/s: è una pausa, tolto il tempo di corsa di quei metri
            fermo.append(fermo[-1] + (b - a - PASSO_GRIGLIA / 2.5 if b - a > PASSO_GRIGLIA / 0.8 else 0))
        griglie.append({"n": n, "t": g_t, "fc": fc, "ok": ok, "quote": quote, "eq": eq, "fermo": fermo})
    if not griglie:
        return vuota
    lunga = max(g["n"] for g in griglie) * PASSO_GRIGLIA
    distanze = [x for x in (3000, 5000, 10_000, 15_000, MEZZA, 30_000, MARATONA) if x <= lunga]
    if lunga >= SFORZO_MIN_M and lunga not in distanze:
        distanze.append(lunga)
    minimi = {x: s for x, _, s in analisi.DISTANZE["corsa"]}
    sforzi = []
    for distanza in distanze:
        m = round(distanza / PASSO_GRIGLIA)
        scala = distanza / (m * PASSO_GRIGLIA)
        # Più veloce di un record del mondo prudente (circa 7 m/s sui 3 km): traccia sbagliata.
        minimo = max(minimi.get(distanza, 0), 755 * (distanza / 5000) ** 1.06)
        grezzo, corretto = None, None
        for g in griglie:
            g_t, eq = g["t"], g["eq"]
            for i in range(g["n"] - m + 1):
                s = g_t[i + m] - g_t[i]
                if s * scala < minimo:
                    continue
                if grezzo is None or s < grezzo[0]:
                    grezzo = (s, g, i)
                a = s * m * PASSO_GRIGLIA / (eq[i + m] - eq[i])
                if corretto is None or a < corretto[0]:
                    corretto = (a, g, i)
        if grezzo is None:
            continue
        s, g, i = grezzo
        discesa = max(0.0, (g["quote"][i] - g["quote"][i + m]) / (m * PASSO_GRIGLIA) * 1000) if g["quote"] else 0.0
        a, g, i = corretto
        # Nei primi due minuti il cuore sta ancora salendo: non dicono quanto era impegnativo il tratto.
        da = g["t"][i]
        if da < tempi[0] + 120:
            da = min(tempi[0] + 120, g["t"][i + m])
        da_fc, da_ok = _interpola(c_t, c_fc, [da])[0], _interpola(c_t, c_ok, [da])[0]
        battito, coperti = g["fc"][i + m] - da_fc, g["ok"][i + m] - da_ok
        sforzi.append({
            "distanza_m": distanza, "tempo_s": a * scala, "grezzo_s": s * scala, "discesa": discesa,
            "eq": (g["eq"][i + m] - g["eq"][i]) / (m * PASSO_GRIGLIA), "vero_s": (g["t"][i + m] - g["t"][i]) * scala,
            "fc": battito / coperti if coperti >= 0.7 * (g["t"][i + m] - da) and coperti > 60 else None,
            "pausa_s": g["fermo"][i + m] - g["fermo"][i],
        })
    return {"sforzi": sforzi, "stabile": _tratti_stabili(griglie, tempi[0]), "lunga_m": lunga}


def _tratti_stabili(griglie: list[dict], inizio: float) -> dict | None:
    """Chilometri a passo costante, in piano, dopo il riscaldamento: qui passo e battito si corrispondono."""
    m = 1000 // PASSO_GRIGLIA
    buoni = []
    for g in griglie:
        i = 0
        while i + m <= g["n"]:
            t, quote, ok, fc = g["t"], g["quote"], g["ok"], g["fc"]
            secondi = t[i + m] - t[i]
            buono = t[i] >= inizio + 480 and secondi < 1000 / VELOCITA_MIN and ok[i + m] - ok[i] >= 0.9 * secondi
            if buono and quote:
                salti = sum(abs(quote[j + 1] - quote[j]) for j in range(i, i + m))
                buono = abs(quote[i + m] - quote[i]) <= 15 and salti <= 25
            if buono:
                q = m // 4
                parti = [(t[i + j + q] - t[i + j], (fc[i + j + q] - fc[i + j]) / max(1e-9, ok[i + j + q] - ok[i + j])) for j in range(0, m, q)]
                passi, battiti = [p for p, _ in parti], [b for _, b in parti]
                buono = max(passi) <= 1.15 * min(passi) and max(battiti) - min(battiti) <= 8
            if buono:
                buoni.append((secondi, 1000 * secondi / (g["eq"][i + m] - g["eq"][i]), (fc[i + m] - fc[i]) / (ok[i + m] - ok[i])))
                i += m
            else:
                i += m // 4
    if len(buoni) < 2:
        return None
    corretti = sum(x[1] for x in buoni)
    totale = sum(x[0] for x in buoni)
    return {"distanza_m": 1000 * len(buoni), "tempo_s": totale, "velocita": 1000 * len(buoni) / corretti,
            "fc": sum(s * b for s, _, b in buoni) / totale}


def senza_traccia(distanza: float | None, tempo: float | None, fc: float | None, salita: float | None) -> dict:
    """Una corsa di cui si conoscono solo i totali."""
    if not distanza or not tempo or distanza < SFORZO_MIN_M or tempo < 755 * (distanza / 5000) ** 1.06:
        return {"sforzi": [], "stabile": None, "lunga_m": distanza or 0}
    eq = 1 + METRI_PER_SALITA * (salita or 0) / distanza
    return {"sforzi": [{"distanza_m": distanza, "tempo_s": tempo / eq, "grezzo_s": tempo, "vero_s": tempo, "discesa": 0.0, "eq": eq, "fc": fc,
                        "pausa_s": 0.0, "totali": True}], "stabile": None, "lunga_m": distanza}


# --- Stima ------------------------------------------------------------------------------

def _x(distanza: float) -> float:
    return math.log(distanza / RIF)


def log_tempo(theta: float, k: float, distanza: float) -> float:
    return theta + k * _x(distanza) + OLTRE_MEZZA * max(0.0, math.log(distanza / MEZZA))


def _rampa(v: float, da: float, a: float) -> float:
    v = max(0.0, min(1.0, (v - da) / (a - da)))
    return v * v * (3 - 2 * v)


def riferimenti(soglie: dict | None) -> dict | None:
    """Soglia e riposo per misurare l'impegno; None se la soglia non si conosce."""
    if not soglie or not soglie.get("fc"):
        return None
    fc, riposo = soglie["fc"], soglie.get("riposo")
    dubbio = 0.03 if analisi.stimata(soglie) else 0.01
    if riposo is None:
        riposo, dubbio = 0.33 * fc, dubbio + 0.02
    return {"fc": fc, "riposo": riposo, "dubbio": dubbio} if fc - riposo >= 40 else None


def _distacco(fc: float | None, secondi: float, rif: dict | None) -> float | None:
    """Quanto lo sforzo sta sotto un impegno massimo della stessa durata, in logaritmo. Negativo = sopra."""
    if fc is None or rif is None or fc <= rif["riposo"] + 10:
        return None
    attesa = (rif["fc"] - rif["riposo"]) * (secondi / 3600) ** -0.03  # un'ora alla soglia, un po' sopra se dura meno
    return math.log(attesa / (fc - rif["riposo"]))


def prove_corse(corse: list[dict], rif: dict | None) -> list[dict]:
    """Da ogni corsa {id, giorno, temperatura, lettura} le prove che porta, già corrette per l'impegno."""
    risultato = []
    for c in corse:
        sforzi = []
        for s in c["lettura"]["sforzi"]:
            if s["distanza_m"] / s["vero_s"] < VELOCITA_MIN:
                continue
            distacco = _distacco(s["fc"], s["vero_s"], rif)
            ignoto = distacco is None
            manca = 0.05 if ignoto else max(0.0, distacco)
            duro = 0.0 if ignoto else _rampa(math.exp(-distacco), 0.90, 0.97)
            caldo = 0.003 * max(0.0, (c.get("temperatura") or 0) - 20)
            sd = math.hypot(0.025, 0.07 if ignoto else DUBBIO_FC * manca, 0.5 * abs(math.log(s["eq"])), 0.5 * s["pausa_s"] / s["vero_s"],
                            caldo, 0.02 if s.get("totali") else 0)
            sforzi.append({
                "distanza_m": s["distanza_m"], "tempo_s": s["vero_s"], "fc": s["fc"], "x": _x(s["distanza_m"]),
                "lt": math.log(s["tempo_s"]) - CORREZIONE_FC * manca - OLTRE_MEZZA * max(0.0, math.log(s["distanza_m"] / MEZZA)),
                "limite": math.log(s["grezzo_s"]) - OLTRE_MEZZA * max(0.0, math.log(s["distanza_m"] / MEZZA)) + 0.01 * max(0.0, s["discesa"] - 3),
                "sd": sd, "duro": duro, "manca": manca, "ignoto": ignoto,
            })
        stabile, st = None, c["lettura"]["stabile"]
        distacco = _distacco(st["fc"], 3600, rif) if st else None
        if distacco is not None:
            v = st["velocita"] * math.exp(CORREZIONE_FC * distacco)
            stabile = {"distanza_m": st["distanza_m"], "tempo_s": st["tempo_s"], "fc": st["fc"], "x": _x(3600 * v), "manca": abs(distacco),
                       "sd": math.hypot(0.04, 0.05 / math.sqrt(st["distanza_m"] / 1000), 0.003 * max(0.0, (c.get("temperatura") or 0) - 20))}
        risultato.append({"id": c["id"], "giorno": c["giorno"], "sforzi": sforzi, "stabile": stabile, "lunga_m": c["lettura"]["lunga_m"]})
    # Ordine fisso: la somma dei decimali non deve dipendere da come arrivano i dati.
    return sorted(risultato, key=lambda p: (p["giorno"], p["id"]))


def _media(valori: list[tuple[float, float]]) -> float:
    return sum(w * v for w, v in valori) / sum(w for w, _ in valori)


def _corsa_in_una(p: dict, eta: int) -> dict | None:
    """Gli sforzi della stessa corsa sono lo stesso sforzo visto a distanze diverse: contano come uno solo."""
    if not p["sforzi"]:
        return None
    pesi = [((0.05 + 0.95 * s["duro"]) / s["sd"] ** 2, s) for s in p["sforzi"]]
    # Domina il tratto lungo e impegnativo: il parziale di una gara non è un massimale.
    interni = [(w * w * s["distanza_m"] ** 2, s) for w, s in pesi]
    m = lambda campo: _media([(w, s[campo]) for w, s in interni])  # noqa: E731
    return {"x": m("x"), "lt": m("lt"), "duro": m("duro"), "manca": m("manca"), "ignoto": m("ignoto"),
            "sd": math.hypot(m("sd"), INVECCHIA * eta), "vetrina": max(interni, key=lambda v: (v[0], v[1]["distanza_m"]))[1]}


def stima(prove: list[dict], giorno: date) -> dict | None:
    """Tempo equivalente sui 10 km (`theta`, logaritmo) con la sua incertezza, usando solo le corse fino a `giorno`."""
    passate = [(p, (giorno - p["giorno"]).days) for p in prove if p["giorno"] <= giorno]
    recenti = [p for p, eta in passate if eta <= FINESTRA]
    if not recenti:
        return None
    a = [(p, eta, u) for p, eta in passate if (u := _corsa_in_una(p, eta))]
    b = [(p, eta, p["stabile"]) for p, eta in passate if p["stabile"]]
    if not a and not b:
        return None

    # Esponente: parte da 1,07 e si sposta solo se ci sono sforzi duri su distanze diverse.
    duri = [(u["duro"] / u["sd"] ** 2, u) for _, _, u in a if u["duro"] > 0]
    k, k_sd = ESPONENTE, ESPONENTE_SD
    if duri and sum(w for w, _ in duri) > 0:
        mx, mt = _media([(w, u["x"]) for w, u in duri]), _media([(w, u["lt"]) for w, u in duri])
        sxx = sum(w * (u["x"] - mx) ** 2 for w, u in duri)
        sxy = sum(w * (u["x"] - mx) * (u["lt"] - mt) for w, u in duri)
        precisione = 1 / ESPONENTE_SD**2
        k, k_sd = (ESPONENTE * precisione + sxy) / (precisione + sxx), (precisione + sxx) ** -0.5
        k = max(1.02, min(1.15, k))

    parti, pesi_corse = [], {}
    if a:
        voci = [(p, u, u["lt"] - k * u["x"], (0.05 + 0.95 * u["duro"]) / u["sd"] ** 2) for p, _, u in a]
        minimo = min(y for _, _, y, _ in voci)
        # Le corse più veloci dicono di più di ciò che si sa fare: la media pende verso di loro, con dolcezza.
        interni = [(w * math.exp(-12 * (y - minimo)), p, u, y) for p, u, y, w in voci]
        totale = sum(v[0] for v in interni)
        y = minimo - math.log(sum(w * math.exp(-12 * (y - minimo)) for _, _, y, w in voci) / sum(w for _, _, _, w in voci)) / 12
        manca = sum(w * u["manca"] for w, _, u, _ in interni) / totale
        ignoto = sum(w * u["ignoto"] for w, _, u, _ in interni) / totale
        durezza = sum(w * u["duro"] for w, _, u, _ in interni) / totale
        n_eff = totale**2 / sum(v[0] ** 2 for v in interni)
        sd2 = sum((v[0] / totale) ** 2 * v[2]["sd"] ** 2 for v in interni) + 0.015**2 + (DUBBIO_FC * manca) ** 2 + (0.04 * ignoto) ** 2
        parti.append({"y": y, "sd2": sd2, "duro": durezza, "n": n_eff, "x": sum(w * u["x"] for w, _, u, _ in interni) / totale,
                      "voci": [(w / totale, p, u["vetrina"], "sforzo") for w, p, u, _ in interni]})
    if b:
        voci = [(1 / (s["sd"] ** 2 + (INVECCHIA * eta) ** 2), p, s, math.log(3600) - k * s["x"]) for p, eta, s in b]
        totale = sum(v[0] for v in voci)
        manca = sum(w * s["manca"] for w, _, s, _ in voci) / totale
        sd2 = 1 / totale + 0.03**2 + (DUBBIO_FC * manca) ** 2
        parti.append({"y": sum(w * y for w, _, _, y in voci) / totale, "sd2": sd2, "duro": 0.0, "n": totale**2 / sum(v[0] ** 2 for v in voci),
                      "x": sum(w * s["x"] for w, _, s, _ in voci) / totale, "voci": [(w / totale, p, s, "passo_fc") for w, p, s, _ in voci]})

    somma = sum(1 / q["sd2"] for q in parti)
    quote = [1 / q["sd2"] / somma for q in parti]
    theta = sum(w * q["y"] for w, q in zip(quote, parti))
    varianza = sum(w * w * q["sd2"] for w, q in zip(quote, parti))
    if len(parti) == 2:
        # I due metodi usano entrambi il battito: finché gli sforzi non sono duri sbagliano insieme.
        comune = 0.6 * (1 - parti[0]["duro"])
        varianza += 2 * quote[0] * quote[1] * comune * math.sqrt(parti[0]["sd2"] * parti[1]["sd2"])
        varianza += quote[0] * quote[1] * (parti[0]["y"] - parti[1]["y"]) ** 2
    durezza = sum(w * q["duro"] for w, q in zip(quote, parti))
    varianza += (0.04 * (1 - 0.7 * durezza)) ** 2 / sum(w * q["n"] for w, q in zip(quote, parti))
    ferma = min(60, max(0, min(eta for _, eta in passate) - 7))
    varianza += (0.001 * ferma) ** 2

    # Un tempo già corso è un limite: la previsione non può essere più lenta. Dopo quattro mesi il limite si allenta.
    vincolo = None
    for p, eta in passate:
        for s in p["sforzi"]:
            y = s["limite"] - k * s["x"] + INVECCHIA * max(0, eta - RECORD_FRESCO)
            if vincolo is None or y < vincolo[0]:
                vincolo = (y, p, s)
    legato = vincolo is not None and vincolo[0] < theta
    if legato:
        varianza += (0.5 * (theta - vincolo[0])) ** 2
        theta = vincolo[0]

    for w, q in zip(quote, parti):
        for v, p, s, tipo in q["voci"]:
            voce = pesi_corse.setdefault(p["id"], {"peso": 0.0, "massimo": -1.0, "giorno": p["giorno"], "attivita_id": p["id"]})
            voce["peso"] += w * v
            if w * v > voce["massimo"]:
                voce.update(massimo=w * v, tipo=tipo, distanza_m=s["distanza_m"], tempo_s=s["tempo_s"], fc=s["fc"],
                            impegno=math.exp(-s["manca"]) if not s.get("ignoto") else None, limite=False)
    if legato:
        p, s = vincolo[1], vincolo[2]
        voce = pesi_corse.setdefault(p["id"], {"peso": 0.0, "massimo": 0.0, "giorno": p["giorno"], "attivita_id": p["id"]})
        voce.update(tipo="sforzo", distanza_m=s["distanza_m"], tempo_s=s["tempo_s"], fc=s["fc"],
                    impegno=None if s["ignoto"] else math.exp(-s["manca"]), limite=True)
    return {
        "theta": theta, "varianza": varianza, "k": k, "k_sd": k_sd, "duro": durezza,
        "x": sum(w * q["x"] for w, q in zip(quote, parti)), "lunga_m": max(p["lunga_m"] for p in recenti),
        "utili": sum(bool(p["stabile"] or any(not s["ignoto"] for s in p["sforzi"])) for p in recenti),
        "duri": sum(any(s["duro"] >= 0.5 for s in p["sforzi"]) for p in recenti),
        "fonti": sorted(pesi_corse.values(), key=lambda v: (not v["limite"], -v["peso"], v["attivita_id"])),
        "quota_sforzi": quote[0] if a else 0.0, "scala": 1.0,
    }


def basta(s: dict | None) -> bool:
    """Tre corse utili recenti, oppure almeno uno sforzo davvero impegnativo."""
    return s is not None and (s["utili"] >= CORSE_MINIME or s["duri"] >= 1)


def manca_per(s: dict, distanza: float, volume_settimana: float) -> str | None:
    """None se la distanza è sostenibile, altrimenti che cosa manca."""
    if distanza < 1500:
        return tr("Sotto 1,5 km contano di più velocità pura e partenza: questo metodo non vale.")
    if distanza > 1.05 * MARATONA:
        return tr("Oltre la maratona pesano alimentazione, sonno e terreno: questo metodo non vale.")
    serve = max(SFORZO_MIN_M, 0.45 * distanza)
    if distanza > 1.2 * MEZZA:
        serve = 21_000 * min(1.0, distanza / MARATONA + 0.25)
        if volume_settimana < 25_000:
            return (tr("Serve una base di almeno 25 km a settimana nelle ultime otto: ora la media è {} km.", _it(volume_settimana / 1000))
                    + (tr(" E una corsa di almeno {} km.", _it(serve / 1000)) if s["lunga_m"] < serve else ""))
    if s["lunga_m"] < serve:
        return tr("Serve una corsa di almeno {} km negli ultimi quattro mesi: la più lunga è di {} km.", _it(serve / 1000), _it(s['lunga_m'] / 1000))
    return None


def _it(v: float) -> str:
    testo = f"{v:.1f}".rstrip("0").rstrip(".")
    return virgola(testo)


def prevedi(s: dict, distanza: float, salita: float = 0, giorni: int = 0) -> dict:
    """Tempo previsto con margine 80% per una distanza, con il suo dislivello, tra `giorni` giorni."""
    piani = distanza + METRI_PER_SALITA * salita
    centro = log_tempo(s["theta"], s["k"], piani)
    lontano = max(0.0, math.log(piani / max(s["lunga_m"], SFORZO_MIN_M)))
    comune = (s["varianza"] + 0.02**2 + (s["k_sd"] * (_x(piani) - s["x"])) ** 2 + (0.05 * max(0.0, math.log(piani / MEZZA)) / math.log(2)) ** 2
              + (0.5 * METRI_PER_SALITA * salita / piani) ** 2 + (0.0004 * min(max(giorni, 0), 180)) ** 2)
    # Una distanza mai avvicinata in allenamento di solito va peggio, non meglio: il margine cresce più dal lato lento.
    sotto = Z80 * s["scala"] * math.sqrt(comune + (0.03 * lontano) ** 2)
    sopra = Z80 * s["scala"] * math.sqrt(comune + (0.08 * lontano) ** 2)
    ampiezza = (math.exp(sopra) - math.exp(-sotto)) / 2
    return {
        "tempo_s": round(math.exp(centro)), "min_s": math.floor(math.exp(centro - sotto)), "max_s": math.ceil(math.exp(centro + sopra)),
        "margine_pct": round(100 * ampiezza, 1), "affidabilita": "buona" if ampiezza <= 0.05 else "media" if ampiezza <= 0.10 else "bassa",
    }


def verifica(prove: list[dict]) -> dict | None:
    """Prova retrospettiva: ogni sforzo duro previsto con le sole corse dei giorni prima."""
    casi = []
    for p in prove:
        u = _corsa_in_una(p, 0)
        if not u or u["duro"] < 0.5:
            continue
        s = stima(prove, p["giorno"] - timedelta(days=1))
        if not basta(s) or manca_per(s, u["vetrina"]["distanza_m"], 1e9):
            continue
        distanza = RIF * math.exp(u["x"])
        previsto = prevedi(s, distanza)
        errore = u["lt"] + OLTRE_MEZZA * max(0.0, math.log(distanza / MEZZA)) - math.log(previsto["tempo_s"])
        sd = math.log(previsto["max_s"] / previsto["min_s"]) / 2 / Z80
        casi.append((errore, sd))
    if not casi:
        return None
    return {"n": len(casi), "dentro": sum(abs(e) <= Z80 * sd for e, sd in casi),
            "errore_medio_pct": round(100 * sum(abs(e) for e, _ in casi) / len(casi), 1), "scarto_pct": round(100 * sum(e for e, _ in casi) / len(casi), 1),
            "somma_z2": sum((e / sd) ** 2 for e, sd in casi)}


def scala_margine(v: dict | None) -> float:
    """Se in passato gli errori sono stati più grandi del previsto il margine si allarga; mai si stringe."""
    if not v:
        return 1.0
    return max(1.0, math.sqrt((10 + v["somma_z2"]) / (10 + v["n"])))


def con_prova(prove: list[dict], s: dict, giorno: date, distanza: float) -> dict:
    """La stima che si avrebbe dopo un test tirato oggi, corso proprio nel tempo previsto."""
    lt = s["theta"] + s["k"] * _x(distanza)
    finto = {"distanza_m": distanza, "tempo_s": math.exp(lt), "fc": None, "x": _x(distanza), "lt": lt, "limite": lt, "sd": 0.025,
             "duro": 1.0, "manca": 0.0, "ignoto": False}
    nuova = stima([*prove, {"id": -1, "giorno": giorno, "sforzi": [finto], "stabile": None, "lunga_m": distanza}], giorno)
    return {**nuova, "scala": s["scala"], "lunga_m": s["lunga_m"]}
