"""Segmenti personali: riconosce i passaggi su un tratto. Calcoli puri, niente database.

Il riferimento è la linea del tratto, con un punto ogni ~10 m e una breve coda prima e dopo i traguardi.
Per ogni attraversamento della partenza si segue la traccia lungo il riferimento: `s` sono i metri fatti sul tratto.
"""

from __future__ import annotations

import math
from array import array
from bisect import bisect_left, bisect_right
from statistics import median

import analisi
from archivio import ErroreApp
from lingua import tr

# Da aumentare quando cambia il risultato di `trova` o di `riferimento`: i passaggi salvati si rifanno da soli.
VERSIONE = 1

MINIMO = {"bici": 400}
MINIMO_ALTRI = 200
MASSIMO = 60_000
BORDO = 30  # m esclusi a inizio e fine attività: ogni uscita parte da un punto un po' diverso
CODA = 40  # m di riferimento oltre i traguardi
TOLLERANZA = 40  # m massimi dal riferimento
MEDIANA_MASSIMA = 22  # m: oltre, è un'altra strada
FUORI = 70  # m di seguito fuori tolleranza (errori del GPS)
BUCO_S, BUCO_M = 20, 100  # due punti più lontani di così in entrambi: segnale perso
QUOTE_LISCE = 30  # m prima e dopo


class Traccia:
    """Una traccia pronta per i confronti: solo punti GPS validi, con i metri percorsi mai decrescenti."""

    __slots__ = ("t", "lat", "lng", "dist", "misurata", "riquadri", "tempi", "fc", "potenza")

    def __init__(self, flussi: dict):
        flussi = analisi.ordina_tempo(flussi)
        t, lat, lng = flussi["t"], analisi.flusso(flussi, "lat"), analisi.flusso(flussi, "lng")
        tempi_d, metri_d = analisi.distanza_nel_tempo(flussi)
        self.misurata = analisi.flusso(flussi, "dist") is not None
        self.t, self.lat, self.lng, self.dist = array("d"), array("d"), array("d"), array("d")
        self.tempi = array("d", t)
        self.fc, self.potenza = (_senza_vuoti(analisi.flusso(flussi, k)) for k in ("fc", "potenza"))
        self.riquadri = []
        if not lat or not lng or not tempi_d:
            return
        j, n = 0, len(tempi_d)
        for ora, a, b in zip(t, lat, lng):
            if a is None or b is None or not (-85 < a < 85 and -180 <= b <= 180) or (a == 0 and b == 0):
                continue
            while j < n and tempi_d[j] < ora:
                j += 1
            if j == n or (j == 0 and tempi_d[0] > ora):
                metri = metri_d[-1] if j else metri_d[0]
            elif tempi_d[j] == ora:
                metri = metri_d[j]
            else:
                q = (ora - tempi_d[j - 1]) / (tempi_d[j] - tempi_d[j - 1])
                metri = metri_d[j - 1] + q * (metri_d[j] - metri_d[j - 1])
            self.t.append(ora)
            self.lat.append(a)
            self.lng.append(b)
            self.dist.append(metri)
        self._togli_salti()
        # Riquadri di 64 punti: dicono subito quali pezzi passano vicino a un traguardo.
        for i in range(0, len(self.t) - 1, 64):
            la, ln = self.lat[i:i + 65], self.lng[i:i + 65]
            self.riquadri.append((min(la), max(la), min(ln), max(ln), i))

    def _togli_salti(self) -> None:
        """Toglie i punti isolati finiti lontano: i metri percorsi, o la velocità, dicono che sono impossibili."""
        def salto(i: int, j: int) -> bool:
            m = analisi.metri(self.lat[i], self.lng[i], self.lat[j], self.lng[j])
            return m > (1.5 * (self.dist[j] - self.dist[i]) if self.misurata else 40 * (self.t[j] - self.t[i])) + 40

        i = 1
        while i < len(self.t) - 1:
            if salto(i - 1, i) and salto(i, i + 1) and not salto(i - 1, i + 1):
                for serie in (self.t, self.lat, self.lng, self.dist):
                    del serie[i]
            else:
                i += 1

    def __len__(self) -> int:
        return len(self.t)

    def media(self, quale: str, da: float, a: float) -> int | None:
        """Media pesata sul tempo tra due istanti; None se il dato copre meno di metà del tratto."""
        valori = getattr(self, quale)
        if valori is None or a <= da:
            return None
        t, somma, visti = self.tempi, 0.0, 0.0
        for i in range(max(0, bisect_right(t, da) - 1), min(len(t) - 1, bisect_left(t, a))):
            secondi = min(a, t[i + 1]) - max(da, t[i])
            if secondi > 0 and valori[i] == valori[i] and t[i + 1] - t[i] <= analisi.PAUSA_FC:
                somma += valori[i] * secondi
                visti += secondi
        return round(somma / visti) if visti >= (a - da) / 2 and somma > 0 else None


def _senza_vuoti(valori: list | None) -> array | None:
    return None if valori is None else array("f", (math.nan if v is None else v for v in valori))


def _buco(traccia: Traccia, i: int, j: int) -> bool:
    return traccia.t[j] - traccia.t[i] > BUCO_S and analisi.metri(traccia.lat[i], traccia.lng[i], traccia.lat[j], traccia.lng[j]) > BUCO_M


# --- Il riferimento ---------------------------------------------------------------

def riferimento(flussi: dict, da_m: float, a_m: float, sport: str) -> dict:
    """La linea del tratto con quote e misure, pronta da salvare. Rifiuta con un messaggio i tratti inadatti."""
    traccia = Traccia(flussi)
    if len(traccia) < 2 or traccia.dist[-1] - traccia.dist[0] < 1:
        raise ErroreApp(tr("Questa attività non ha un percorso GPS: per un segmento serve una traccia sulla mappa."))
    da, a = max(da_m, traccia.dist[0] + BORDO), min(a_m, traccia.dist[-1] - BORDO)
    lunghezza, minimo = a - da, MINIMO.get(sport, MINIMO_ALTRI)
    if lunghezza < minimo:
        margine = tr(" I primi e gli ultimi {} m dell'attività non contano.", BORDO) if a_m - da_m >= minimo else ""
        raise ErroreApp(tr("Il tratto è troppo corto: servono almeno {} m{}.{}", minimo, tr(' in bici') if sport == 'bici' else '', margine))
    if lunghezza > MASSIMO:
        raise ErroreApp(tr("Il tratto è troppo lungo: al massimo {} km.", MASSIMO // 1000))

    i0, i1 = bisect_right(traccia.dist, da) - 1, bisect_left(traccia.dist, a)
    persi, estremi = 0.0, False
    for i in range(max(0, i0), min(i1, len(traccia) - 1)):
        if _buco(traccia, i, i + 1):
            persi += min(a, traccia.dist[i + 1]) - max(da, traccia.dist[i])
            estremi |= i == i0 or i + 1 == i1
    if estremi or persi > 0.15 * lunghezza:
        raise ErroreApp(tr("In questo tratto il GPS si è interrotto: scegli un inizio e una fine dove la traccia è continua."))

    base = 10 if lunghezza <= 20_000 else 20
    n = max(1, round(lunghezza / base))
    passo = lunghezza / n
    prima = min(math.ceil(CODA / passo), int((da - traccia.dist[0]) / passo + 1e-6))
    dopo = min(math.ceil(CODA / passo), int((traccia.dist[-1] - a) / passo + 1e-6))
    punti, j = [], 0
    for k in range(-prima, n + dopo + 1):
        d = da + k * passo
        while j < len(traccia) - 2 and traccia.dist[j + 1] < d:
            j += 1
        largo = traccia.dist[j + 1] - traccia.dist[j]
        q = min(1.0, max(0.0, (d - traccia.dist[j]) / largo)) if largo > 0 else 0.0
        punti.append((traccia.lat[j] + q * (traccia.lat[j + 1] - traccia.lat[j]), traccia.lng[j] + q * (traccia.lng[j + 1] - traccia.lng[j])))
    # Una lisciatura leggera toglie il tremolio senza tagliare le curve.
    lisci = [punti[0], *(tuple((p[c] + 2 * q[c] + r[c]) / 4 for c in (0, 1)) for p, q, r in zip(punti, punti[1:], punti[2:])), punti[-1]]

    lat0, kx = lisci[prima][0], math.cos(math.radians(lisci[prima][0]))
    xy = [(p[1] * kx * 111_195, (p[0] - lat0) * 111_195) for p in lisci[prima:prima + n + 1]]
    if max(math.dist(xy[0], p) for p in xy) < 50:
        raise ErroreApp(tr("In questo tratto la posizione quasi non cambia: scegline uno in movimento."))
    scelti = analisi._scegli(analisi.importanza(xy), 300, 1.5)
    quota = profilo(flussi, da, passo, n)
    return {
        "passo": passo, "prima": prima, "n": n, "rif": [[round(p[0], 6), round(p[1], 6)] for p in lisci],
        "da_m": round(da, 1), "a_m": round(a, 1), "distanza_m": round(lunghezza, 1),
        "linea": [[round(lisci[prima + i][1], 6), round(lisci[prima + i][0], 6)] for i in scelti],
        "quota": quota, "dislivello_m": round(salita([q for _, q in quota]), 1) if quota else None,
        "pendenza": round(100 * (quota[-1][1] - quota[0][1]) / lunghezza, 1) if quota else None,
    }


def quote_lisce(flussi: dict, da: float, passo: float, n: int, raggio: float) -> list[float] | None:
    """Quota media intorno a ogni punto della griglia da + k·passo; None se la quota manca in buona parte."""
    flussi = analisi.ordina_tempo(flussi)
    alt = analisi.flusso(flussi, "quota")
    if not alt:
        return None
    tempi, metri = analisi.distanza_nel_tempo(flussi)
    dove = dict(zip(tempi, metri))
    d, q = [], []
    for ora, v in zip(flussi["t"], alt):
        if v is not None and ora in dove and (not d or dove[ora] > d[-1]):
            d.append(dove[ora])
            q.append(v)
    if len(d) < 2 or d[0] > da + 100 or d[-1] < da + n * passo - 100:
        return None
    fine, j, griglia = n + 2 * math.ceil(raggio / passo), 0, []
    k0 = -math.ceil(raggio / passo)
    for k in range(k0, k0 + fine + 1):
        x = min(d[-1], max(d[0], da + k * passo))
        while j < len(d) - 2 and d[j + 1] < x:
            j += 1
        if d[j + 1] - d[j] > 300 and 0 <= k <= n:
            return None
        griglia.append(q[j] + (q[j + 1] - q[j]) * min(1.0, max(0.0, (x - d[j]) / (d[j + 1] - d[j]))))
    largo, somme = -2 * k0 + 1, [0.0]
    for v in griglia:
        somme.append(somme[-1] + v)
    return [(somme[k + largo] - somme[k]) / largo for k in range(n + 1)]


def profilo(flussi: dict, da: float, passo: float, n: int) -> list[list[float]]:
    lisce = quote_lisce(flussi, da, passo, n, QUOTE_LISCE)
    if lisce is None:
        return []
    ogni = max(1, math.ceil(n / 300))
    indici = [*range(0, n, ogni), n]
    if len(indici) > 2 and indici[-1] - indici[-2] < ogni / 2:
        del indici[-2]
    return [[round(k * passo, 1), round(lisce[k], 1)] for k in indici]


def salita(quote: list[float], soglia: float = 1.0) -> float:
    """Metri saliti; le oscillazioni sotto soglia sono rumore del sensore."""
    su, fondo, cima = 0.0, quote[0], quote[0]
    for q in quote:
        if q > cima:
            cima = q
        elif cima - q >= soglia:
            if cima - fondo >= soglia:
                su += cima - fondo
            fondo = cima = q
        if q < fondo:
            fondo = cima = q
    return su + (cima - fondo if cima - fondo >= soglia else 0)


# --- Ricerca dei passaggi ------------------------------------------------------------

class Ricerca:
    """Il riferimento in metri piani, da confrontare con molte tracce."""

    def __init__(self, dati: dict, sport: str):
        self.sport, self.passo, self.prima, self.n = sport, dati["passo"], dati["prima"], dati["n"]
        self.lunghezza = dati["distanza_m"]
        rif = dati["rif"]
        self.lat0, self.lng0 = rif[self.prima]
        self.ky = 111_195.0
        self.kx = self.ky * math.cos(math.radians(sum(p[0] for p in rif) / len(rif)))
        self.x = [self._gradi(p[1] - self.lng0) * self.kx for p in rif]
        self.y = [(p[0] - self.lat0) * self.ky for p in rif]
        self.inizio, self.fine = self._traguardo(self.prima), self._traguardo(self.prima + self.n)
        # Un campione ogni ~100 m, con le celle vicine: scarta quasi tutte le attività senza aprirne la traccia.
        ogni = max(1, round(100 / self.passo))
        indici = sorted({*range(self.prima, self.prima + self.n, ogni), self.prima + self.n})
        z = analisi.ZOOM_CELLE
        self.zone = []
        for i in indici:
            cx, cy = (int(v) for v in analisi.cella(*rif[i]))
            self.zone.append(frozenset(((cx + dx) << z) + cy + dy for dx in (-1, 0, 1) for dy in (-1, 0, 1)))

    @staticmethod
    def _gradi(v: float) -> float:
        return (v + 180) % 360 - 180

    def _traguardo(self, i: int) -> tuple[float, float, float, float]:
        """Punto e direzione di marcia, misurata circa 20 m prima e dopo."""
        largo = max(1, round(20 / self.passo))
        a, b = max(0, i - largo), min(len(self.x) - 1, i + largo)
        dx, dy = self.x[b] - self.x[a], self.y[b] - self.y[a]
        if math.hypot(dx, dy) < 5:  # inversione proprio sul traguardo: vale la direzione dentro il tratto
            a, b = (i, b) if i == self.prima else (a, i)
            dx, dy = self.x[b] - self.x[a], self.y[b] - self.y[a]
        norma = math.hypot(dx, dy) or 1.0
        return self.x[i], self.y[i], dx / norma, dy / norma

    def possibile(self, celle: frozenset | None) -> bool:
        if not celle or celle.isdisjoint(self.zone[0]) or celle.isdisjoint(self.zone[-1]):
            return False
        mancanti, ammesse = 0, len(self.zone) // 4
        for zona in self.zone:
            if celle.isdisjoint(zona):
                mancanti += 1
                if mancanti > ammesse:
                    return False
        return True

    # Un attraversamento: (indice del punto prima, frazione del tratto fino al punto dopo)
    def _partenze(self, traccia: Traccia) -> list[tuple[int, float]]:
        x0, y0, tx, ty = self.inizio
        margine_lat, margine_lng = TOLLERANZA / self.ky, TOLLERANZA / self.kx
        lng0, trovate, ultimo = self.lng0, [], len(traccia) - 1
        for sud, nord, ovest, est, da in traccia.riquadri:
            if sud > self.lat0 + margine_lat or nord < self.lat0 - margine_lat:
                continue
            if est - ovest < 180 and (ovest > lng0 + margine_lng or est < lng0 - margine_lng):
                continue
            prima = None
            for i in range(da, min(da + 65, ultimo + 1)):
                x, y = self._gradi(traccia.lng[i] - lng0) * self.kx - x0, (traccia.lat[i] - self.lat0) * self.ky - y0
                u, v = x * tx + y * ty, y * tx - x * ty
                if prima is not None and prima[0] < 0 <= u:
                    f = -prima[0] / (u - prima[0])
                    if abs(prima[1] + f * (v - prima[1])) <= TOLLERANZA and not _buco(traccia, i - 1, i):
                        trovate.append((i - 1, f))
                prima = (u, v)
        return trovate

    def _proietta(self, x: float, y: float, atteso: float, da: float, a: float, peso: float) -> tuple[float, float]:
        """(s, distanza) del punto del riferimento più vicino tra `da` e `a`; a parità vince quello atteso."""
        X, Y, passo, prima = self.x, self.y, self.passo, self.prima
        i0 = max(0, int(da / passo) + prima)
        i1 = min(len(X) - 1, int(a / passo) + 1 + prima)
        if i0 >= i1:
            i0 = max(0, min(i0, len(X) - 2))
            i1 = i0 + 1
        meglio, dove = math.inf, i0
        for i in range(i0, i1 + 1):
            dx, dy, ds = X[i] - x, Y[i] - y, (i - prima) * passo - atteso
            costo = dx * dx + dy * dy + peso * ds * ds
            if costo < meglio:
                meglio, dove = costo, i
        migliore, s = math.inf, 0.0
        for i in (dove - 1, dove):
            if 0 <= i < len(X) - 1:
                ax, ay = X[i], Y[i]
                bx, by = X[i + 1] - ax, Y[i + 1] - ay
                q = bx * bx + by * by
                q = min(1.0, max(0.0, ((x - ax) * bx + (y - ay) * by) / q)) if q else 0.0
                d = math.hypot(ax + q * bx - x, ay + q * by - y)
                if d < migliore:
                    migliore, s = d, (i + q - prima) * passo
        return s, migliore

    def trova(self, traccia: Traccia | None) -> list[dict]:
        """Tutti i passaggi della traccia, in ordine di tempo."""
        if traccia is None or len(traccia) < 3:
            return []
        per_arrivo = {}
        for i, f in self._partenze(traccia):
            if (p := self._segui(traccia, i, f)) is not None:
                # Chi aspetta in partenza può oscillare sulla linea: vale l'ultimo attraversamento.
                per_arrivo[p["_arrivo"]] = p
        passaggi = []
        for _, p in sorted(per_arrivo.items()):
            # In un giro completo l'arrivo e la nuova partenza quasi coincidono: una piccola sovrapposizione è normale.
            if passaggi and p["inizio_s"] < passaggi[-1]["fine_s"] - 0.1 * passaggi[-1]["tempo_s"]:
                continue
            passaggi.append(p)
        for p in passaggi:
            del p["_arrivo"]
            p["velocita_ms"] = round(self.lunghezza / p["tempo_s"], 3)
            p["fc_media"], p["potenza_w"] = traccia.media("fc", p["inizio_s"], p["fine_s"]), traccia.media("potenza", p["inizio_s"], p["fine_s"])
        return passaggi

    def _segui(self, traccia: Traccia, i: int, f: float) -> dict | None:
        L, dist, lat, lng = self.lunghezza, traccia.dist, traccia.lat, traccia.lng
        kx, ky, lat0, lng0, n = self.kx, self.ky, self.lat0, self.lng0, len(traccia)
        x0, y0, tx, ty = self.inizio

        def piano(j: int) -> tuple[float, float]:
            return self._gradi(lng[j] - lng0) * kx, (lat[j] - lat0) * ky

        x, y = piano(i)
        s = max(-self.prima * self.passo, (x - x0) * tx + (y - y0) * ty)
        px, py, buono = x, y, i  # ultimo punto entro la tolleranza
        inizio_d = dist[i] + f * (dist[i + 1] - dist[i])
        s_max, dist_max = s, dist[i]
        scarti, visti = [], [(i, s)]
        fuori_totale, fuori_ora = 0.0, 0
        arrivo, anticipo = None, s - dist[i]  # metri sul tratto meno metri dell'attività, seguiti con calma
        for j in range(i + 1, n):
            x, y = piano(j)
            corda = math.hypot(x - px, y - py)
            fatti = dist[j] - dist[buono] if traccia.misurata else corda
            # I metri percorsi distinguono l'andata dal ritorno sulla stessa strada, anche vicino all'inversione.
            atteso = min(s + 1.6 * fatti + 60, max(s - fatti - 30, dist[j] + anticipo)) if traccia.misurata else s + fatti
            nuovo, lontano = self._proietta(x, y, atteso, s - fatti - 30, s + 1.6 * fatti + 60, 0.05 / (1 + fatti / 50))
            if lontano > TOLLERANZA:
                fuori_ora += 1
                # Con punti radi quello dopo l'arrivo può essere già lontano dalla coda: conta dove taglia il traguardo.
                if L - s < 1.6 * fatti + 40 and (q := self._taglia(px, py, x, y)) is not None and not _buco(traccia, buono, j):
                    arrivo = (buono, q)
                    buono = j
                    break
                if fuori_ora > 1 and fatti > FUORI + 2 * fatti / fuori_ora:
                    return None
                continue
            avanti = nuovo - s
            if fuori_ora:
                if avanti > FUORI + 2 * fatti / fuori_ora:
                    return None
                fuori_totale += max(0.0, avanti) * fuori_ora / (fuori_ora + 1)
                if fuori_totale > max(100, 0.12 * L):
                    return None
            elif avanti > 1.3 * fatti + 65:
                return None  # scorciatoia
            if j == buono + 1 and _buco(traccia, buono, j):
                # Il pezzo mancante vale solo se i metri percorsi tornano con quelli del riferimento.
                if avanti > max(400, 0.25 * L) or abs(avanti - fatti) > 0.1 * avanti + 25 or nuovo >= L:
                    return None
            if s < L <= nuovo:
                arrivo = (buono, (L - s) / (nuovo - s))
            scarti.append(lontano)
            visti.append((j, nuovo))
            anticipo += min(1.0, fatti / 100) * (nuovo - dist[j] - anticipo)
            s, px, py, buono, fuori_ora = nuovo, x, y, j, 0
            if arrivo:
                break
            if s > s_max:
                s_max, dist_max = s, dist[j]
            elif dist[j] - dist_max > 300:
                return None  # tornato indietro
            if dist[j] - inizio_d > 1.2 * L + 80:
                return None
        if arrivo is None or median(scarti) > MEDIANA_MASSIMA:
            return None
        k, g = arrivo
        j = buono
        fine_d = dist[k] + g * (dist[j] - dist[k])
        if not 0.85 * L - 20 <= fine_d - inizio_d <= 1.2 * L + 80:
            return None

        prima, dopo = self._intorno(traccia, piano, i, -1), self._intorno(traccia, piano, j, 1)
        vicini = sorted([*prima, *(v for v in visti if v[1] <= CODA)])
        inizio, da_m = self._istante(traccia, vicini, 0.0, i, i + 1, f, False)
        vicini = [*(v for v in visti if v[1] >= L - CODA), *dopo]
        fine, a_m = self._istante(traccia, vicini, L, k, j, g, True)
        inizio, fine = self._senza_soste(traccia, inizio, da_m, 1), self._senza_soste(traccia, fine, a_m, -1)
        if fine - inizio < L / analisi.VELOCITA_MAX.get(self.sport, 35.0):
            return None
        return {"tempo_s": round(fine - inizio, 1), "inizio_s": round(inizio, 1), "fine_s": round(fine, 1),
                "da_m": round(da_m, 1), "a_m": round(a_m, 1), "_arrivo": j}

    def _taglia(self, ax: float, ay: float, bx: float, by: float) -> float | None:
        """A che frazione del passo da A a B si attraversa l'arrivo, nel verso giusto e vicino al punto."""
        x0, y0, tx, ty = self.fine
        ua, ub = (ax - x0) * tx + (ay - y0) * ty, (bx - x0) * tx + (by - y0) * ty
        if ua >= 3 or ub < 0 or ub <= ua:
            return None
        f = max(0.0, -ua / (ub - ua))
        x, y = ax + f * (bx - ax) - x0, ay + f * (by - ay) - y0
        return f if abs(y * tx - x * ty) <= TOLLERANZA else None

    def _intorno(self, traccia: Traccia, piano, da: int, verso: int) -> list[tuple[int, float]]:
        """I punti appena fuori dal tratto, finché stanno sulla coda del riferimento."""
        g, risultato, i = (0.0 if verso < 0 else self.lunghezza), [], da + verso
        fine = -self.prima * self.passo if verso < 0 else (len(self.x) - 1 - self.prima) * self.passo
        while 0 <= i < len(traccia) and abs(traccia.dist[i] - traccia.dist[da]) < CODA and abs(traccia.t[i] - traccia.t[da]) < 60:
            x, y = piano(i)
            atteso = g + verso * abs(traccia.dist[i] - traccia.dist[da])
            s, lontano = self._proietta(x, y, atteso, min(g, fine), max(g, fine), 0.05)
            if lontano > TOLLERANZA or abs(s - fine) < 0.5:
                break
            risultato.append((i, s))
            i += verso
        return risultato

    @staticmethod
    def _senza_soste(traccia: Traccia, ora: float, metri: float, verso: int) -> float:
        """Una sosta a meno di 15 m da un traguardo resta fuori: il GPS non sa dire da che parte della linea è."""
        def quando(m: float) -> float | None:
            if not traccia.dist[0] < m < traccia.dist[-1]:
                return None
            k = bisect_right(traccia.dist, m) if verso > 0 else bisect_left(traccia.dist, m)
            return traccia.t[k - 1] + (traccia.t[k] - traccia.t[k - 1]) * (m - traccia.dist[k - 1]) / (traccia.dist[k] - traccia.dist[k - 1])

        vicino, lontano = quando(metri + verso * 15), quando(metri + verso * 60)
        if vicino is None or lontano is None:
            return ora
        normale = abs(lontano - vicino) / 3
        return vicino - verso * normale if abs(vicino - ora) > normale + 10 else ora

    @staticmethod
    def _istante(traccia: Traccia, vicini: list, g: float, i: int, j: int, f: float, arrivo: bool) -> tuple[float, float]:
        """Istante e metri dell'attività al traguardo `g`.

        Un solo punto GPS sbaglia di alcuni metri: si usano tutti quelli vicini, legati tra loro dai metri percorsi.
        """
        metri = traccia.dist[i] + f * (traccia.dist[j] - traccia.dist[i])
        durata = traccia.t[j] - traccia.t[i]
        if durata > BUCO_S:
            # Una sosta proprio sulla linea resta fuori dal tempo.
            k = min(len(traccia) - 1, j + 1) if not arrivo else max(0, i - 1)
            a, b = (j, k) if not arrivo else (k, i)
            v = (traccia.dist[b] - traccia.dist[a]) / (traccia.t[b] - traccia.t[a]) if traccia.t[b] > traccia.t[a] else 0
            durata = min(durata, abs(traccia.dist[j] - traccia.dist[i]) / max(1.0, v))
            return (traccia.t[i] + f * durata if arrivo else traccia.t[j] - (1 - f) * durata), metri
        grezzo = traccia.t[i] + f * durata
        if not traccia.misurata or len(vicini) < 3:
            return grezzo, metri
        stima = sum(traccia.dist[k] - (s - g) for k, s in vicini) / len(vicini)
        stima = min(metri + 15, max(metri - 15, stima))
        primo, ultimo = max(0, vicini[0][0] - 1), min(len(traccia) - 1, vicini[-1][0] + 1)
        if not traccia.dist[primo] <= stima <= traccia.dist[ultimo]:
            return grezzo, metri
        # Da fermi i metri non cambiano: la partenza è l'ultimo istante utile, l'arrivo il primo.
        k = bisect_left(traccia.dist, stima, primo, ultimo + 1) if arrivo else bisect_right(traccia.dist, stima, primo, ultimo + 1)
        k = min(ultimo, max(primo + 1, k))
        largo = traccia.dist[k] - traccia.dist[k - 1]
        q = min(1.0, max(0.0, (stima - traccia.dist[k - 1]) / largo)) if largo > 0 else (0.0 if arrivo else 1.0)
        if traccia.t[k] - traccia.t[k - 1] > BUCO_S:
            return grezzo, metri
        return traccia.t[k - 1] + q * (traccia.t[k] - traccia.t[k - 1]), stima


# --- Suggerimenti ----------------------------------------------------------------------

# (lunghezza minima in m, pendenza media minima, dislivello minimo in m)
SALITE = {"bici": (800, 0.03, 30), "corsa": (400, 0.03, 15), "cammino": (400, 0.05, 25)}
RIPETUTI = {"bici": (1000, 5000), "corsa": (500, 2000), "cammino": (500, 2000)}  # lunghezza minima e massima
LONTANO_DA_CASA = 100  # m: i suggerimenti stanno lontani da partenza e arrivo


def _cella(lat: float, lng: float) -> int:
    x, y = analisi.cella(lat, lng)
    return (int(x) << analisi.ZOOM_CELLE) + int(y)


def salite(flussi: dict, sport: str) -> list[dict]:
    """Le salite vere di un'attività: {da_m, a_m, dislivello_m, pendenza, cella a metà}."""
    if sport not in SALITE or len(traccia := Traccia(flussi)) < 2:
        return []
    passo, (minima, pendenza, dislivello) = 25, SALITE[sport]
    da = traccia.dist[0] + LONTANO_DA_CASA
    n = int((traccia.dist[-1] - LONTANO_DA_CASA - da) / passo)
    if n * passo < minima or (q := quote_lisce(flussi, da, passo, n, 50)) is None:
        return []
    pezzi, fondo, cima = [], 0, 0
    for k in range(1, n + 1):
        if q[k] > q[cima]:
            cima = k
        # Una discesa vera chiude la salita; un piccolo avvallamento no.
        elif q[cima] - q[k] > max(6, 0.12 * (q[cima] - q[fondo])):
            pezzi.append((fondo, cima))
            fondo = cima = k
        if q[k] <= q[fondo] and cima <= k and q[cima] - q[fondo] < 6:
            fondo = cima = k
    pezzi.append((fondo, cima))
    trovate = []
    for a, b in pezzi:
        # Dentro il pezzo resta la parte che sale davvero: si tolgono i falsipiani agli estremi.
        meglio, inizio, fine, somma, parte = 0.0, a, a, 0.0, a
        for k in range(a + 1, b + 1):
            somma += q[k] - q[k - 1] - pendenza * 0.6 * passo
            if somma <= 0:
                somma, parte = 0.0, k
            elif somma > meglio:
                meglio, inizio, fine = somma, parte, k
        lungo, su = (fine - inizio) * passo, q[fine] - q[inizio]
        if lungo >= minima and su >= dislivello and su / lungo >= pendenza:
            j = min(len(traccia) - 1, bisect_left(traccia.dist, da + (inizio + fine) / 2 * passo))
            trovate.append({"da_m": round(da + inizio * passo), "a_m": round(da + fine * passo), "dislivello_m": round(su, 1),
                            "pendenza": round(100 * su / lungo, 1), "cella": _cella(traccia.lat[j], traccia.lng[j])})
    return trovate


def tratti_ripetuti(traccia: Traccia, conta: dict[int, int], centro: int, sport: str) -> list[tuple[float, float, set[int]]]:
    """I pezzi della traccia dove si passa più spesso, come (da_m, a_m, celle).

    Uno intorno alla cella `centro`, la più battuta; uno dove si passa almeno quanto nel resto dell'uscita.
    Le celle non distinguono due strade vicine: quante volte si passa davvero lo dice la ricerca.
    """
    minima, massima = RIPETUTI[sport]
    passo = 50
    da, celle, j = traccia.dist[0], [], 0
    n = int((traccia.dist[-1] - da) / passo)
    for k in range(n + 1):
        d = da + k * passo
        while j < len(traccia) - 2 and traccia.dist[j + 1] < d:
            j += 1
        celle.append(_cella(traccia.lat[j], traccia.lng[j]))
    # Il rumore sposta un punto nella cella accanto: vale il massimo dei vicini lungo la strada.
    grezze = [conta.get(c, 0) for c in celle]
    volte = [max(grezze[max(0, k - 2):k + 3]) for k in range(n + 1)]
    bordo, pezzi = math.ceil(LONTANO_DA_CASA / passo), []
    for soglia, ovunque in ((0.7 * conta[centro], False), (max(2, median(grezze)), True)):
        k, meglio = 0, None
        while k <= n:
            if volte[k] < soglia:
                k += 1
                continue
            fine = k
            # Poche decine di metri mancanti sono un angolo di cella saltato, non la fine del tratto comune.
            while (avanti := next((x for x in range(fine + 1, min(n, fine + 4) + 1) if volte[x] >= soglia), None)) is not None:
                fine = avanti
            a, b = max(bordo, k), min(n - bordo, fine)
            if (ovunque or centro in celle[k:fine + 1]) and (meglio is None or b - a > meglio[1] - meglio[0]):
                meglio = (a, b)
            k = fine + 1
        if meglio and (meglio[1] - meglio[0]) * passo >= minima:
            a, b = meglio
            if (b - a) * passo > massima:
                mezzo = (a + b) // 2
                a, b = mezzo - massima // passo // 2, mezzo + massima // passo // 2
            pezzi.append((da + a * passo, da + b * passo, set(celle[a:b + 1])))
    return pezzi


def sovrapposti(a: list, b: list, metri: float = 30) -> float:
    """Quota (0..1) del riferimento più corto che sta sull'altro. `a` e `b` sono liste [lat, lng]."""
    if len(a) > len(b):
        a, b = b, a
    ky = 111_195.0
    kx = ky * math.cos(math.radians(a[0][0]))
    piani = [((p[1] - a[0][1]) * kx, (p[0] - a[0][0]) * ky) for p in b]
    griglia = {}
    for x, y in piani:
        griglia.setdefault((int(x // metri), int(y // metri)), []).append((x, y))
    dentro = prove = 0
    for p in a[::max(1, len(a) // 60)]:
        x, y = (p[1] - a[0][1]) * kx, (p[0] - a[0][0]) * ky
        cx, cy = int(x // metri), int(y // metri)
        prove += 1
        dentro += any(math.dist((x, y), q) <= metri for dx in (-1, 0, 1) for dy in (-1, 0, 1) for q in griglia.get((cx + dx, cy + dy), ()))
    return dentro / prove
