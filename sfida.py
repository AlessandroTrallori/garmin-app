"""Confronto di due uscite sulla stessa strada, a parità di tempo trascorso. Calcoli puri.

Le due tracce non passano mai per gli stessi punti: si cerca il modo di percorrere la strada di A con i punti di B
sempre in avanti, così un incrocio o un secondo giro non fanno saltare da una parte all'altra del percorso.
Da lì i tempi si leggono sui contametri originali, dove le soste restano esatte.
"""

from __future__ import annotations

import math
from bisect import bisect_left, bisect_right
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import date

import analisi
import lingua
from archivio import ErroreApp
from lingua import tr, virgola

RAGGIO = 35.0  # metri tra le due tracce entro cui la strada è la stessa: due errori GPS sommati
BUCO = 150.0  # metri tra due punti GPS oltre i quali la strada in mezzo non si conosce
SOSTA = 15  # secondi da fermi oltre i quali è una sosta
FERMO = 0.5  # m/s
QUOTA_MINIMA = 0.3

ALTRA_STRADA = "Queste due uscite non hanno abbastanza strada in comune per una sfida."
VERSO_OPPOSTO = "Queste due uscite seguono la stessa strada in senso opposto: la sfida funziona solo nello stesso verso."
SENZA_GPS = "Per la sfida serve il percorso GPS di entrambe le uscite."


# --- Tracce ---------------------------------------------------------------------

@dataclass
class Pista:
    """Una traccia a passo regolare: nodi (lat, lng) con metri e tempo, più il contametri completo."""
    nodi: list[tuple[float, float, float]]  # lat, lng, metri
    rotti: set[int]  # nodi prima dei quali il GPS manca
    tempi: list[float]
    metri: list[float]
    passo: float

    @property
    def lunga(self) -> float:
        return self.nodi[-1][2] - self.nodi[0][2]


def interpola(xs: list, ys: list, x: float) -> float:
    """Valore di ys in x; fuori dai limiti vale l'estremo."""
    i = bisect_left(xs, x)
    if i == 0:
        return ys[0]
    if i == len(xs):
        return ys[-1]
    a, b = xs[i - 1], xs[i]
    return ys[i - 1] + (ys[i] - ys[i - 1]) * (x - a) / (b - a)


def ritaglia_nodi(punti: list[tuple[float, float, float]], passo: float) -> tuple[list, set[int]]:
    """Un nodo ogni `passo` metri di spostamento reale: il tremolio del GPS da fermi sparisce."""
    nodi, rotti = [punti[0]], set()
    for lat, lng, m in punti[1:]:
        a, b, m0 = nodi[-1]
        d = analisi.metri(a, b, lat, lng)
        if d < passo:
            continue
        if d > BUCO:
            rotti.add(len(nodi))
        elif d > 1.5 * passo:
            n = round(d / passo)
            nodi += [(a + (lat - a) * k / n, b + (lng - b) * k / n, m0 + (m - m0) * k / n) for k in range(1, n)]
        nodi.append((lat, lng, m))
    fine = punti[-1]
    if analisi.metri(*nodi[-1][:2], *fine[:2]) > 1:
        nodi.append(fine)
    return nodi, rotti


def punti_validi(flussi: dict) -> list[int]:
    """Indici dei punti GPS credibili, a piena risoluzione."""
    lat, lng, t = analisi.flusso(flussi, "lat"), analisi.flusso(flussi, "lng"), flussi.get("t") or []
    if not lat or not lng:
        return []
    buoni, scartati = [], 0
    for i, (a, b) in enumerate(zip(lat, lng)):
        if a is None or b is None or not (-85 < a < 85 and -180 <= b <= 180) or (a == 0 and b == 0):
            continue
        if buoni and scartati < 5:
            j = buoni[-1]
            if analisi.metri(lat[j], lng[j], a, b) > max(30, 40 * (t[i] - t[j])):
                scartati += 1
                continue
        buoni.append(i)
        scartati = 0
    return buoni


def passo_per(lunga: float) -> float:
    return min(30.0, max(8.0, lunga / 2500))


def pista(flussi: dict, passo: float | None = None) -> Pista | None:
    """`flussi` già in ordine di tempo (analisi.ordina_tempo)."""
    buoni = punti_validi(flussi)
    tempi, metri = analisi.distanza_nel_tempo(flussi)
    if len(buoni) < 10 or len(tempi) < 2 or metri[-1] - metri[0] < 100:
        return None
    t, lat, lng = flussi["t"], flussi["lat"], flussi["lng"]
    passo = passo or passo_per(metri[-1] - metri[0])
    nodi, rotti = ritaglia_nodi([(lat[i], lng[i], interpola(tempi, metri, t[i])) for i in buoni], passo)
    return Pista(nodi, rotti, tempi, metri, passo) if len(nodi) > 5 else None


def pista_da_linea(linea: list, passo: float) -> Pista | None:
    """Solo la forma, da una linea [[lng, lat], …]: basta per sapere quanta strada è in comune."""
    punti, m = [], 0.0
    for lng, lat in linea:
        if punti:
            m += analisi.metri(*punti[-1][:2], lat, lng)
        punti.append((lat, lng, m))
    # Qui i segmenti lunghi sono rettilinei semplificati, non buchi: si riempiono prima.
    fitti = punti[:1]
    for p in punti[1:]:
        q = fitti[-1]
        n = max(1, math.ceil((p[2] - q[2]) / (BUCO / 2)))
        fitti += [tuple(x + (y - x) * k / n for x, y in zip(q, p)) for k in range(1, n + 1)]
    nodi, rotti = ritaglia_nodi(fitti, passo)
    return Pista(nodi, rotti, [], [], passo) if len(nodi) > 5 else None


# --- Allineamento -----------------------------------------------------------------

@dataclass
class Intesa:
    """Coppie (metri di A, metri di B) dello stesso punto di strada, entrambe crescenti."""
    a: list[float]
    b: list[float]
    coperti: float  # metri di A dove le due tracce coincidono davvero


def _direzioni(xy: list[tuple[float, float]], passo: float) -> list[tuple[float, float]]:
    """Verso di marcia in ogni nodo, su una corda di almeno 40 m: il rumore del GPS non la gira."""
    fine, k, esito = len(xy) - 1, max(1, round(20 / passo)), []
    for i in range(len(xy)):
        (x0, y0), (x1, y1) = xy[max(0, i - k)], xy[min(fine, i + k)]
        d = math.hypot(x1 - x0, y1 - y0) or 1
        esito.append(((x1 - x0) / d, (y1 - y0) / d))
    return esito


def allinea(a: Pista, b: Pista) -> Intesa | None:
    """Il tratto comune più lungo, con B proiettato sulla strada di A sempre in avanti."""
    lat0, lng0 = a.nodi[0][:2]
    kx = 111_195 * math.cos(math.radians(lat0))
    piano = lambda p: ((p[1] - lng0) * kx, (p[0] - lat0) * 111_195)  # noqa: E731
    xa, xb = [piano(p) for p in a.nodi], [piano(p) for p in b.nodi]
    da, db = _direzioni(xa, a.passo), _direzioni(xb, b.passo)
    lato = 2 * RAGGIO
    griglia = defaultdict(set)
    for i in range(1, len(xa)):
        if i in a.rotti:
            continue
        (x0, y0), (x1, y1) = xa[i - 1], xa[i]
        for k in (0, 0.5, 1):
            griglia[int((x0 + (x1 - x0) * k) // lato), int((y0 + (y1 - y0) * k) // lato)].add(i)

    def candidati(j: int) -> list[tuple[float, float]]:
        """(metri di A, distanza) nel punto più vicino di ogni passaggio diverso di A."""
        x, y = xb[j]
        cx, cy = int(x // lato), int(y // lato)
        vicini = sorted({i for u in (-1, 0, 1) for v in (-1, 0, 1) for i in griglia.get((cx + u, cy + v), ())})
        trovati, scorso = [], None
        for i in vicini:
            (x0, y0), (x1, y1) = xa[i - 1], xa[i]
            dx, dy = x1 - x0, y1 - y0
            q = min(1.0, max(0.0, ((x - x0) * dx + (y - y0) * dy) / (dx * dx + dy * dy or 1)))
            d = math.hypot(x0 + q * dx - x, y0 + q * dy - y)
            if d > RAGGIO or da[i][0] * db[j][0] + da[i][1] * db[j][1] < 0.5:
                continue
            m0, m1 = a.nodi[i - 1][2], a.nodi[i][2]
            posto = (m0 + (m1 - m0) * q, d)
            if trovati and i - scorso <= 2:
                if d < trovati[-1][1]:
                    trovati[-1] = posto
            else:
                trovati.append(posto)
            scorso = i
        return trovati

    # Ogni catena è (punti, metri di A, metri di B, catena precedente). Restare indietro non costa, saltare sì.
    vive: list[tuple] = []
    migliore: tuple | None = None
    for j, (_, _, mb) in enumerate(b.nodi):
        nuove = []
        for ma, d in candidati(j):
            premio, scelta = 1 - 0.7 * (d / RAGGIO) ** 2, None
            punti = premio - ma * 1e-6  # a parità di tutto, il primo passaggio
            for c in vive:
                avanti = ma - c[1]
                if avanti < -12:
                    continue
                p = c[0] + premio - min(6.0, abs(avanti - (mb - c[2])) / 25)
                if p > punti:
                    punti, scelta = p, c
            nuove.append((punti, ma, mb, scelta))
        if nuove:
            vive = sorted(vive + nuove, key=lambda c: -c[0])
            tenute: list[tuple] = []
            for c in vive:
                if all(abs(c[1] - x[1]) > 30 for x in tenute):
                    tenute.append(c)
                    if len(tenute) == 14:
                        break
            vive = tenute
            if migliore is None or vive[0][0] > migliore[0]:
                migliore = vive[0]
    coppie = []
    while migliore:
        coppie.append((migliore[1], migliore[2]))
        migliore = migliore[3]
    coppie.reverse()
    return _pezzo_migliore(coppie, min(a.lunga, b.lunga)) if len(coppie) > 5 else None


def _liscia(x: list[float], y: list[float], raggio: float) -> list[float]:
    """Media nella finestra x ± raggio, dopo aver tolto la tendenza di fondo: così agli estremi non si sposta."""
    n, mx, my = len(x), sum(x) / len(x), sum(y) / len(y)
    varianza = sum((u - mx) ** 2 for u in x)
    # Su un pezzo corto la tendenza sarebbe solo rumore.
    m = sum((u - mx) * (v - my) for u, v in zip(x, y)) / varianza if x[-1] - x[0] > 6 * raggio else 0.0
    somme = [0.0]
    for u, v in zip(x, y):
        somme.append(somme[-1] + v - m * u)
    esito, i, j = [], 0, 0
    for u in x:
        while x[i] < u - raggio:
            i += 1
        while j < n and x[j] <= u + raggio:
            j += 1
        esito.append((somme[j] - somme[i]) / (j - i) + m * u)
    return esito


def _pezzo_migliore(coppie: list, lunga: float) -> Intesa | None:
    """Se uno dei due taglia o allunga molto, il tempo dopo non è più confrontabile: resta il pezzo più lungo."""
    tolleranza, pezzi = max(120.0, 0.05 * lunga), [[coppie[0]]]
    for p, q in zip(coppie, coppie[1:]):
        if abs((q[0] - p[0]) - (q[1] - p[1])) > tolleranza:
            pezzi.append([])
        pezzi[-1].append(q)

    def coperti(pezzo: list) -> float:
        return sum(q[0] - p[0] for p, q in zip(pezzo, pezzo[1:]) if q[0] - p[0] <= 90 and q[1] - p[1] <= 90)

    pezzo = max(pezzi, key=coperti)
    # Una coda isolata oltre una lunga deviazione non vale come tratto comune.
    for verso in (1, -1):
        while True:
            fila = pezzo[::verso]
            taglio = next((k for k in range(1, len(fila)) if abs(fila[k][0] - fila[k - 1][0]) > 400), None)
            if taglio and coperti(sorted(fila[:taglio])) < 0.5 * abs(fila[taglio][0] - fila[taglio - 1][0]):
                pezzo = sorted(fila[taglio:])
            else:
                break
    if len(pezzo) < 5:
        return None
    # Lo scarto tra i due contametri cambia piano: la media su 300 m toglie il rumore del GPS lungo la strada.
    scarti, inizio = [], 0
    for i in range(1, len(pezzo) + 1):
        if i == len(pezzo) or pezzo[i][1] - pezzo[i - 1][1] > 90 or abs(pezzo[i][0] - pezzo[i][1] - pezzo[i - 1][0] + pezzo[i - 1][1]) > 40:
            scarti += _liscia([p[1] for p in pezzo[inizio:i]], [p[0] - p[1] for p in pezzo[inizio:i]], 150)
            inizio = i
    ma, mb = [], []
    for (_, m), s in zip(pezzo, scarti):
        if not ma or (m > mb[-1] + 0.5 and m + s > ma[-1] + 0.5):
            ma.append(m + s)
            mb.append(m)
    return Intesa(ma, mb, coperti(pezzo)) if len(ma) > 4 else None


def _al_contrario(p: Pista) -> Pista:
    fine, n = p.nodi[-1][2], len(p.nodi)
    return Pista([(a, b, fine - m) for a, b, m in reversed(p.nodi)], {n - i for i in p.rotti}, [], [], p.passo)


def intesa_o_errore(a: Pista | None, b: Pista | None) -> Intesa:
    if a is None or b is None:
        raise ErroreApp(SENZA_GPS)
    minimo = max(150.0, min(400.0, 0.6 * min(a.lunga, b.lunga)))

    def basta(x: Intesa | None) -> bool:
        return x is not None and x.coperti >= minimo and x.coperti >= QUOTA_MINIMA * min(a.lunga, b.lunga)

    diritta = allinea(a, b)
    if basta(diritta):
        return diritta
    inversa = allinea(a, _al_contrario(b))
    raise ErroreApp(VERSO_OPPOSTO if basta(inversa) else ALTRA_STRADA)


def quota_comune(a: Pista, b: Pista) -> float:
    """Parte dell'uscita più lunga che le due hanno in comune, nello stesso verso: 0..1."""
    x = allinea(a, b)
    return min(1.0, x.coperti / max(a.lunga, b.lunga, 1)) if x else 0.0


# --- Distacco ------------------------------------------------------------------------

def _cronometro(p: Pista, da: float, a: float):
    """Tempo d'arrivo a ogni metro, da 0 quando si lascia il punto `da`."""
    k = bisect_right(p.metri, da)  # l'attesa prima di partire non conta
    if 0 < k < len(p.metri):
        q = (da - p.metri[k - 1]) / (p.metri[k] - p.metri[k - 1])
        via = p.tempi[k - 1] + q * (p.tempi[k] - p.tempi[k - 1])
    else:
        via = p.tempi[min(k, len(p.tempi) - 1)]
    fine = interpola(p.metri, p.tempi, a)
    return via, fine, lambda m: min(fine, max(via, interpola(p.metri, p.tempi, m))) - via


def soste(p: Pista, da: float, a: float) -> list[tuple[float, float, list[tuple[float, float]]]]:
    """(metri, secondi, intervalli di tempo da fermi) di ogni sosta di almeno 15 s tra `da` e `a`."""
    trovate: list[list] = []
    for t0, t1, m0, m1 in zip(p.tempi, p.tempi[1:], p.metri, p.metri[1:]):
        if m0 < da + 3 or m1 > a - 1 or (m1 - m0) >= FERMO * (t1 - t0):
            continue
        # Un buco del GPS con strada in mezzo non è una sosta.
        if m1 - m0 > 25:
            continue
        if trovate and t0 - trovate[-1][2][-1][1] <= 5 and m0 - trovate[-1][0] <= 12:
            trovate[-1][1] += t1 - t0
            trovate[-1][2].append((t0, t1))
        else:
            trovate.append([m0, t1 - t0, [(t0, t1)]])
    return [(m, round(s, 1), fermi) for m, s, fermi in trovate if s >= SOSTA]


def togli_soste(flussi: dict, p: Pista, ferme: list) -> tuple[dict, Pista]:
    """Le stesse tracce con l'orologio fermo durante le soste: i metri e la strada non cambiano."""
    fermi = [x for _, _, intervalli in ferme for x in intervalli]
    if not fermi:
        return flussi, p
    inizi, tolti = [x[0] for x in fermi], [0.0]
    for t0, t1 in fermi:
        tolti.append(tolti[-1] + t1 - t0)

    def orologio(t: float) -> float:
        k = bisect_right(inizi, t)
        return t - tolti[k] + (max(0.0, fermi[k - 1][1] - t) if k else 0.0)

    return {**flussi, "t": [orologio(t) for t in flussi["t"]]}, replace(p, tempi=[orologio(t) for t in p.tempi])


def nome_giorno(g: date, anno: bool = False) -> str:
    """«Il 12 dic», «L'8 gen 2025»."""
    return f"{'L’' if g.day in (1, 8, 11) else 'Il '}{g.day}{'º' if g.day == 1 else ''} {analisi.MESI[g.month - 1]}{f' {g.year}' if anno else ''}" if lingua.attuale() == "it" else f"{g.day} {tr(analisi.MESI[g.month - 1])}{f' {g.year}' if anno else ''}"


def nomi_uscite(a: str | None, b: str | None) -> tuple[str, str]:
    """Come chiamare le due uscite nelle frasi, da due date ISO con l'ora."""
    if not a or not b:
        return tr("La prima uscita"), tr("La seconda uscita")
    if a[:10] == b[:10]:
        return tr("L’uscita delle {}", a[11:16]), tr("L’uscita delle {}", b[11:16])
    ga, gb = date.fromisoformat(a[:10]), date.fromisoformat(b[:10])
    return nome_giorno(ga, ga.year != gb.year), nome_giorno(gb, ga.year != gb.year)


def _spezza(y: list[float], massimo: int = 8) -> list[int]:
    """Nodi dove la pendenza della curva cambia davvero: spezzata migliore, con un costo per ogni pezzo."""
    n = len(y)
    peso = n * (0.35 + 0.015 * (max(y) - min(y))) ** 2

    def errore(i: int, j: int) -> float:
        m = (y[j] - y[i]) / (j - i)
        return sum((y[k] - y[i] - m * (k - i)) ** 2 for k in range(i + 1, j))

    minimo = max(2, n // 40)
    costi = {(i, j): errore(i, j) for i in range(n) for j in range(i + minimo, n)}
    righe = [{0: (0.0, -1)}]
    for _ in range(massimo):
        prima, ora = righe[-1], {}
        for j in range(minimo, n):
            scelte = [(prima[i][0] + costi[i, j] + peso, i) for i in prima if (i, j) in costi]
            if scelte:
                ora[j] = min(scelte)
        righe.append(ora)
    k = min((k for k in range(1, len(righe)) if n - 1 in righe[k]), key=lambda k: righe[k][n - 1][0])
    nodi, j = [n - 1], n - 1
    while k:
        j = righe[k][j][1]
        nodi.append(j)
        k -= 1
    return nodi[::-1]


def _km(m: float) -> str:
    return virgola(f"{m / 1000:.1f}")


def _secondi(s: float) -> str:
    s = round(abs(s))
    return f"{s} s" if s < 60 else tr("{} min", s // 60) + (f" {s % 60} s" if s % 60 else "")


def svolte(distacco: list[list[float]], quota, fermate: dict, nomi: tuple[str, str]) -> list[dict]:
    """I tratti che hanno deciso la sfida, in ordine di strada. Le soste stanno per conto loro, non dentro un tratto."""
    ferme_tutte = [(m, x) for m, x in fermate["b"]] + [(m, -x) for m, x in fermate["a"]]
    # Nei pochi metri di una sosta il tempo sale a gradino: lì la curva senza soste si unisce dritta.
    punti = [(m, s - sum(x for q, x in ferme_tutte if q < m)) for m, s in distacco
             if m in (0, distacco[-1][0]) or not any(q - 5 < m < q + 30 for q, _ in ferme_tutte)]
    xs, ys = [p[0] for p in punti], [p[1] for p in punti]
    lunga = xs[-1]
    n = min(120, max(12, round(lunga / 25)))
    griglia = [lunga * i / n for i in range(n + 1)]
    y = [interpola(xs, ys, m) for m in griglia]
    ampiezza = max(p[1] for p in distacco) - min(p[1] for p in distacco)
    nodi, tratti = _spezza(y), [(max(0, m - 40), min(lunga, m + 40), x if k == "b" else -x, x) for k in "ab" for m, x in fermate[k] if x >= max(SOSTA, 0.12 * ampiezza)]
    for i, j in zip(nodi, nodi[1:]):
        da, a, s = griglia[i], griglia[j], y[j] - y[i]
        if abs(s) >= max(3.0, 0.12 * ampiezza):
            tratti.append((da, a, s, 0))
    esito = []
    for da, a, s, ferme in sorted(sorted(tratti, key=lambda x: -abs(x[2]))[:6]):
        chi = "a" if s > 0 else "b"
        nome, contro = nomi if s > 0 else nomi[::-1]
        su = giu = 0.0
        passi = [q for k in range(13) if (q := quota(da + (a - da) * k / 12)) is not None]
        for p, q in zip(passi, passi[1:]):
            su, giu = su + max(0, q - p), giu + max(0, p - q)
        dove = ""
        if len(passi) > 6:
            netto = (passi[-1] - passi[0]) / (a - da)
            if netto >= 0.015 and giu < 0.3 * su:
                dove = tr(" in salita")
            elif netto <= -0.015 and su < 0.3 * giu:
                dove = tr(" in discesa")
            elif su + giu < 0.008 * (a - da):
                dove = tr(" in piano")
        testo = tr("{} si ferma {}", contro, _secondi(ferme)) if ferme else tr("{} guadagna {}{}", nome, _secondi(s), dove)
        esito.append({"da_m": round(da, 1), "a_m": round(a, 1), "secondi": round(s, 1), "chi": chi, "sosta": bool(ferme),
                      "tratto": tr("km {}", _km((da + a) / 2)) if ferme else tr("km {}–{}", _km(da), _km(a)), "testo": testo})
    return esito


def _traccia(flussi: dict, p: Pista, via: float, fine: float, strada, inizio: float, massimo: int = 2000) -> dict:
    """I flussi dentro il tratto comune, con t da 0 e `strada` = metri lungo la strada di A."""
    buoni, t = punti_validi(flussi), flussi["t"]
    tb, lat, lng = [t[i] for i in buoni], [flussi["lat"][i] for i in buoni], [flussi["lng"][i] for i in buoni]
    istanti = sorted({via, *(x for x in t if via < x < fine), fine})
    if len(istanti) > massimo:
        passo = (len(istanti) - 1) / (massimo - 1)
        istanti = [istanti[round(i * passo)] for i in range(massimo)]
    metri = [interpola(p.tempi, p.metri, x) for x in istanti]

    def campo(nome: str, cifre: int) -> list | None:
        f = analisi.flusso(flussi, nome)
        if not f:
            return None
        esito = []
        for x in istanti:
            i = min(bisect_left(t, x), len(t) - 1)
            v = f[i] if f[i] is not None or not i else f[i - 1]
            esito.append(None if v is None else round(v, cifre))
        return esito

    altri = {k: v for k, c in (("quota", 1), ("fc", 0), ("velocita", 2)) if (v := campo(k, c))}
    return {
        "t": [round(x - via, 2) for x in istanti], "dist": [round(m - inizio, 1) for m in metri], "strada": [round(strada(m), 1) for m in metri],
        "lat": [round(interpola(tb, lat, x), 6) for x in istanti], "lng": [round(interpola(tb, lng, x), 6) for x in istanti], **altri,
    }


def confronta(flussi_a: dict, flussi_b: dict, nomi: tuple[str, str] = (tr("La prima uscita"), tr("La seconda uscita")), conta_soste: bool = True) -> dict:
    """Tutta la sfida, tranne i dati generali delle due uscite. Metri = strada di A dall'inizio del tratto comune.

    Senza contare le soste l'orologio di ognuna si ferma quando si ferma l'uscita."""
    fa, fb = analisi.ordina_tempo(flussi_a), analisi.ordina_tempo(flussi_b)
    a, b = pista(fa), pista(fb)
    x = intesa_o_errore(a, b)
    da, a_m, da_b, a_b = x.a[0], x.a[-1], x.b[0], x.b[-1]
    lunga = a_m - da
    ferme_a, ferme_b = soste(a, da, a_m), soste(b, da_b, a_b)
    fermi_a, fermi_b = sum(s for _, s, _ in ferme_a), sum(s for _, s, _ in ferme_b)
    if not conta_soste:
        (fa, a), (fb, b) = togli_soste(fa, a, ferme_a), togli_soste(fb, b, ferme_b)
        ferme_a = ferme_b = []
    via_a, fine_a, crono_a = _cronometro(a, da, a_m)
    via_b, fine_b, crono_b = _cronometro(b, da_b, a_b)
    if fine_a - via_a < 20 or fine_b - via_b < 20:
        raise ErroreApp(ALTRA_STRADA)

    n = min(700, max(40, round(lunga / 10)))
    metri = {lunga * i / n for i in range(n + 1)}
    ferme_a = [(m - da, s) for m, s, _ in ferme_a]
    ferme_b = [(interpola(x.b, x.a, m) - da, s) for m, s, _ in ferme_b]
    for m, _ in ferme_a + ferme_b:  # il gradino di una sosta resta verticale
        metri |= {min(lunga, max(0.0, m + d)) for d in (-0.5, 1.5)}
    distacco = [[round(m, 1), round(crono_b(interpola(x.a, x.b, m + da)) - crono_a(m + da), 2)] for m in sorted(metri)]
    distacco[0][1] = 0.0

    quote = analisi.flusso(fa, "quota")
    pieni = [(t, q) for t, q in zip(fa["t"], quote or []) if q is not None]
    tempi_q, valori_q = [p[0] for p in pieni], [p[1] for p in pieni]
    quota = (lambda m: interpola(tempi_q, valori_q, interpola(a.metri, a.tempi, m + da))) if pieni else (lambda m: None)

    deviazioni = []
    for i in range(1, len(x.a)):
        su_a, su_b = x.a[i] - x.a[i - 1], x.b[i] - x.b[i - 1]
        if max(su_a, su_b) > 150:
            deviazioni.append({"da_m": round(x.a[i - 1] - da, 1), "a_m": round(x.a[i] - da, 1), "in_piu_b_m": round(su_b - su_a, 1)})
    secondi = distacco[-1][1]
    altro = secondi + (fermi_a - fermi_b) * (1 if conta_soste else -1)
    esito = lambda s: "pari" if abs(s) < 1 else "a" if s > 0 else "b"  # noqa: E731
    return {
        "comune": {"da_m": round(da, 1), "a_m": round(a_m, 1), "distanza_m": round(lunga, 1), "quota_a": round(min(1, lunga / a.lunga), 3),
                   "quota_b": round(min(1, (a_b - da_b) / b.lunga), 3), "da_b_m": round(da_b, 1), "a_b_m": round(a_b, 1)},
        "tracce": {
            "a": _traccia(fa, a, via_a, fine_a, lambda m: min(lunga, max(0.0, m - da)), da),
            "b": _traccia(fb, b, via_b, fine_b, lambda m: min(lunga, max(0.0, interpola(x.b, x.a, m) - da)), da_b),
        },
        "distacco": distacco,
        "esito": {"vincitore": esito(secondi), "secondi": round(abs(secondi), 1), "tempo_a_s": round(fine_a - via_a, 1), "tempo_b_s": round(fine_b - via_b, 1),
                  "soste_a_s": round(fermi_a, 1), "soste_b_s": round(fermi_b, 1),
                  "conta_soste": conta_soste, "altrimenti": {"vincitore": esito(altro), "secondi": round(abs(altro), 1)} if fermi_a or fermi_b else None},
        "svolte": svolte(distacco, quota, {"a": ferme_a, "b": ferme_b}, nomi),
        "soste": {k: [{"m": round(m, 1), "secondi": s} for m, s in v] for k, v in (("a", ferme_a), ("b", ferme_b))},
        "deviazioni": deviazioni,
    }
