"""Percorsi nuovi: abitudini, ricerca sulla rete delle strade, voto e descrizione. Solo calcoli, niente rete né database."""

from __future__ import annotations

import heapq
import math
import random
import re
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from statistics import median

from lingua import tr, virgola
from strade import (
    CICLABILE,
    DIFFICILE,
    GALLERIA,
    IPPOVIA,
    MINORE,
    PAVIMENTATO,
    PEDONALE,
    PIAZZA,
    PONTE,
    PRIMARIA,
    SCALE,
    SECONDARIA,
    SENTIERO,
    SERVIZIO,
    STERRATA,
    STERRATO,
    TERZIARIA,
    Quote,
    Rete,
    metri_unita,
    unita,
)

# k = metri in piano che costano quanto un metro di salita. A piedi 8 (regola di Naismith, riveduta da Scarf);
# in bici 15 è una stima prudente, perché la discesa restituisce solo in parte.
ATTIVITA = {
    "corsa": {"nome": "Corsa", "sport": "corsa", "bici": False, "k": 8, "velocita": 2.8, "distanza": 6000, "raggio": 7000},
    "trail": {"nome": "Trail", "sport": "corsa", "bici": False, "k": 8, "velocita": 2.5, "distanza": 9000, "raggio": 8000},
    "bici": {"nome": "Bici da strada", "sport": "bici", "bici": True, "k": 15, "velocita": 6.4, "distanza": 30000, "raggio": 15000},
    "gravel": {"nome": "Gravel e MTB", "sport": "bici", "bici": True, "k": 15, "velocita": 4.7, "distanza": 22000, "raggio": 13000},
    "camminata": {"nome": "Camminata", "sport": "cammino", "bici": False, "k": 8, "velocita": 1.35, "distanza": 5000, "raggio": 5000},
    "trekking": {"nome": "Trekking", "sport": "cammino", "bici": False, "k": 8, "velocita": 1.2, "distanza": 10000, "raggio": 8000},
}
PARTICOLARI = {"Trail": "trail", "Ultramaratona": "trail", "Mountain bike": "gravel", "Gravel": "gravel", "Ciclocross": "gravel", "Enduro": "gravel",
               "Mountain bike elettrica": "gravel", "Enduro elettrico": "gravel", "Bici in discesa": "gravel", "Escursione": "trekking"}
GENERALI = {"corsa": "corsa", "bici": "bici", "cammino": "camminata"}

# Quanto «costa» un metro di ogni strada: sotto 1 attira, sopra 1 allontana. Assente = non ci si passa.
COSTI = {
    "corsa": {PRIMARIA: 3.2, SECONDARIA: 2.3, TERZIARIA: 1.5, MINORE: 1, SERVIZIO: 1.2, STERRATA: 1, SENTIERO: 1.1, PEDONALE: 0.95, CICLABILE: 0.85, SCALE: 3, PIAZZA: 0.9, IPPOVIA: 1.1},
    "trail": {PRIMARIA: 4, SECONDARIA: 3, TERZIARIA: 2.2, MINORE: 1.5, SERVIZIO: 1.4, STERRATA: 0.75, SENTIERO: 0.65, PEDONALE: 1.2, CICLABILE: 1.2, SCALE: 1.8, PIAZZA: 1.4, IPPOVIA: 0.7},
    "bici": {PRIMARIA: 2.8, SECONDARIA: 1.7, TERZIARIA: 0.95, MINORE: 1.1, SERVIZIO: 1.8, CICLABILE: 1, PIAZZA: 3, STERRATA: 6},
    "gravel": {PRIMARIA: 3.2, SECONDARIA: 2.2, TERZIARIA: 1.25, MINORE: 1.05, SERVIZIO: 1.2, CICLABILE: 0.9, PIAZZA: 2.5, STERRATA: 0.7, SENTIERO: 1.5, PEDONALE: 1.5},
    "camminata": {PRIMARIA: 3.5, SECONDARIA: 2.5, TERZIARIA: 1.6, MINORE: 1.1, SERVIZIO: 1.2, STERRATA: 0.85, SENTIERO: 0.85, PEDONALE: 0.85, CICLABILE: 0.95, SCALE: 1.5, PIAZZA: 0.8, IPPOVIA: 0.9},
    "trekking": {PRIMARIA: 4.5, SECONDARIA: 3.3, TERZIARIA: 2.4, MINORE: 1.6, SERVIZIO: 1.5, STERRATA: 0.7, SENTIERO: 0.55, PEDONALE: 1, CICLABILE: 1.3, SCALE: 1.3, PIAZZA: 1.4, IPPOVIA: 0.65},
}
TIPI = {
    "nuovo": "Tutto nuovo", "variante": "Variante di un tuo giro", "sfida": "Per mettersi alla prova", "natura": "Nel verde", "destinazione": "Con una meta",
}
TERRENI = {"asfalto": "Asfalto", "sterrato": "Sterrato", "sentieri": "Sentieri", "misto": "Misto"}
DIFFICOLTA = {"facile": "Facile", "media": "Media", "impegnativa": "Impegnativa", "molto": "Molto impegnativa"}
MOTIVI = {"lungo": "Troppo lungo", "salita": "Troppa salita", "traffico": "Strade trafficate", "fondo": "Fondo non adatto", "zona": "Zona che non interessa"}
VENTI = ("nord", "nord-est", "est", "sud-est", "sud", "sud-ovest", "ovest", "nord-ovest")
FUORISTRADA = ("trail", "gravel", "trekking")
GRIGLIA = 32  # unità: caselle di circa 14 m per ricordare dove si è già passati


def attivita_di(r: dict) -> str | None:
    """La voce dell'esplorazione a cui appartiene un'attività, None se non si fa all'aperto su strade."""
    return PARTICOLARI.get(r["tipo"]) or GENERALI.get(r["sport"])


# --- Dove si è già passati ----------------------------------------------------------------

def caselle(punti: list[tuple[float, float]]) -> frozenset[tuple[int, int]]:
    """Caselle toccate da una traccia di (lat, lng), con quelle accanto: il GPS sbaglia di qualche metro."""
    esito, prima = set(), None
    for lat, lng in punti:
        x, y = (v / GRIGLIA for v in unita(lng, lat))
        passi = int(max(abs(x - prima[0]), abs(y - prima[1])) * 1.5) + 1 if prima else 1
        if passi > 60:  # quasi un chilometro senza segnale: non si inventa la strada
            passi, prima = 1, (x, y)
        a, b = prima or (x, y)
        for k in range(1, passi + 1):
            esito.add((int(a + (x - a) * k / passi), int(b + (y - b) * k / passi)))
        prima = (x, y)
    return frozenset((x + i, y + j) for x, y in esito for i in (-1, 0, 1) for j in (-1, 0, 1))


def campioni(punti: list[tuple[float, float]], passo: float = 40) -> list[tuple[float, float]]:
    """Punti a distanza regolare (unità) lungo una linea."""
    esito, resto = [punti[0]], passo
    for (x0, y0), (x1, y1) in zip(punti, punti[1:]):
        lungo = math.hypot(x1 - x0, y1 - y0)
        while lungo and resto <= lungo:
            esito.append((x0 + (x1 - x0) * resto / lungo, y0 + (y1 - y0) * resto / lungo))
            resto += passo
        resto -= lungo
    return esito


def quota_dentro(punti: list[tuple[float, float]], dove: Iterable) -> float:
    c = campioni(punti)
    return sum((int(x) // GRIGLIA, int(y) // GRIGLIA) in dove for x, y in c) / len(c)


def usi(rete: Rete, passaggi: dict) -> list[int]:
    """Quante uscite sono passate su ogni tratto (0 = mai): il valore centrale lungo il tratto."""
    esito = []
    for punti in rete.punti:
        n = sorted(passaggi.get((int(x) // GRIGLIA, int(y) // GRIGLIA), 0) for x, y in campioni(punti, 30))
        esito.append(n[int(len(n) * 0.4)])
    return esito


# --- Abitudini --------------------------------------------------------------------------------

def _quartili(v: list[float]) -> dict | None:
    v = sorted(x for x in v if x is not None)
    if not v:
        return None
    return {"da": v[len(v) // 4], "tipica": median(v), "a": v[min(len(v) - 1, (3 * len(v)) // 4)], "massima": v[-1]}


def partenze(uscite: list[dict]) -> list[dict]:
    """Punti da cui si parte, a gruppi di 500 m, dal più frequente."""
    gruppi: list[dict] = []
    for u in uscite:
        lat, lng = u["partenza"]
        for g in gruppi:
            if math.hypot((lng - g["lng"]) * math.cos(math.radians(lat)), lat - g["lat"]) * 111_320 < 500:
                g["n"] += 1
                break
        else:
            gruppi.append({"lat": lat, "lng": lng, "n": 1})
    return sorted(gruppi, key=lambda g: -g["n"])


def abitudini(uscite: list[dict], attivita: str) -> dict:
    """Da ogni uscita: distanza_m, durata_s, dislivello_m, partenza e arrivo (lat, lng). Dalla più recente."""
    def anello(u: dict) -> bool:
        (a, b), (c, d) = u["partenza"], u["arrivo"]
        return math.hypot((d - b) * math.cos(math.radians(a)), c - a) * 111_320 < max(300, 0.08 * u["distanza_m"])

    recenti = uscite[:60]
    k = ATTIVITA[attivita]["k"]
    velocita = [(u["distanza_m"] + k * (u["dislivello_m"] or 0)) / u["durata_s"] for u in recenti if u["durata_s"]]
    return {
        "n": len(uscite), "distanza_m": _quartili([u["distanza_m"] for u in recenti]), "durata_s": _quartili([u["durata_s"] for u in recenti]),
        "dislivello_m": _quartili([u["dislivello_m"] for u in recenti]),
        "salita_m_km": median(s) if (s := [u["dislivello_m"] / u["distanza_m"] * 1000 for u in recenti if u["dislivello_m"] is not None]) else None,
        "anelli": sum(map(anello, recenti)) / len(recenti) if recenti else None,
        "velocita_piana_ms": median(velocita) if velocita else None,
        "sforzo_m": median(s) if (s := [u["distanza_m"] + k * (u["dislivello_m"] or 0) for u in recenti]) else None,
        "sforzo_massimo_m": max(s, default=None),
    }


def verso(x0: float, y0: float, x: float, y: float) -> int:
    """Settore 0..7 (nord, nord-est, …) della direzione da un punto a un altro."""
    return round(math.degrees(math.atan2(x - x0, y0 - y)) / 45) % 8


def esplorato(rete: Rete, usati: list[int], x: float, y: float, raggio_m: float, attivita: str) -> dict:
    """Quanta parte delle strade adatte, intorno a un punto, è già stata percorsa: in tutto e per direzione."""
    fatti, totali, u = [0.0] * 8, [0.0] * 8, metri_unita(y)
    for e, punti in enumerate(rete.punti):
        px, py = punti[len(punti) // 2]
        if math.hypot(px - x, py - y) * u <= raggio_m and fattore(attivita, rete.tipo[e], rete.fondo[e], rete.segni[e]):
            s = verso(x, y, px, py)
            totali[s] += rete.metri[e]
            fatti[s] += rete.metri[e] if usati[e] else 0
    return {"raggio_m": raggio_m, "quota": sum(fatti) / sum(totali) if sum(totali) else None, "strade_m": round(sum(totali)), "percorse_m": round(sum(fatti)),
            "direzioni": [{"nome": tr(VENTI[i]), "strade_m": round(totali[i]), "percorse_m": round(fatti[i])} for i in range(8)]}


def terreno_percorso(rete: Rete, usati: list[int]) -> dict | None:
    """Su che fondo si è passati, pesando ogni strada per il numero di passaggi."""
    somma = Counter()
    for e, n in enumerate(usati):
        if n:
            somma[fondo_di(rete, e)] += rete.metri[e] * n
    totale = sum(somma.values())
    return {k: round(v / totale, 3) for k, v in somma.items()} if totale > 1000 else None


# --- Strade ammesse e costi -----------------------------------------------------------------------

def fattore(attivita: str, tipo: int, fondo: int, segni: int, terreno: str | None = None) -> float | None:
    base = COSTI[attivita].get(tipo)
    if base is None or (attivita == "gravel" and segni & DIFFICILE):
        return None
    if attivita == "bici":
        if tipo == STERRATA and fondo != PAVIMENTATO:
            return None
        if tipo == STERRATA:
            base = 1.3
        if fondo == STERRATO:
            base *= 5
    elif fondo == STERRATO and tipo in (MINORE, SERVIZIO, CICLABILE, PEDONALE) and attivita != "corsa":
        base *= 0.8
    if terreno:
        naturale = tipo in (STERRATA, SENTIERO, IPPOVIA) and fondo != PAVIMENTATO or fondo == STERRATO
        sentiero = tipo in (SENTIERO, IPPOVIA) and fondo != PAVIMENTATO
        base *= {"asfalto": 5 if naturale else 1, "sterrato": 0.55 if naturale else 1.5, "sentieri": 0.45 if sentiero else 0.8 if naturale else 1.7,
                 "misto": 0.75 if naturale else 1.05}[terreno]
    return base


def fondo_di(rete: Rete, e: int) -> str:
    """Il fondo come lo dice la mappa: se manca non si indovina, salvo per sentieri e sterrate."""
    t, f = rete.tipo[e], rete.fondo[e]
    if f == PAVIMENTATO:
        return "asfalto"
    if t in (SENTIERO, IPPOVIA):
        return "sentiero"
    if f == STERRATO or t == STERRATA:
        return "sterrato"
    return "non_indicato"


class Ricerca:
    """Una zona, un'attività e una partenza: prepara i costi e trova percorsi."""

    def __init__(self, rete: Rete, quote: Quote, attivita: str, usati: list[int], partenza: tuple[float, float], vietate: list[tuple[float, float, float]] = (),
                 terreno: str | None = None):
        self.rete, self.quote, self.attivita, self.usati, self.profilo = rete, quote, attivita, usati, ATTIVITA[attivita]
        self.x, self.y = unita(*partenza)
        self.u = metri_unita(self.y)
        self.base = [None if (f := fattore(attivita, rete.tipo[e], rete.fondo[e], rete.segni[e], terreno)) is None else rete.metri[e] * f for e in range(len(rete.metri))]
        for lng, lat, raggio in vietate:
            zx, zy = unita(lng, lat)
            r = raggio / metri_unita(zy)
            for e, punti in enumerate(rete.punti):
                if self.base[e] is not None and any(math.hypot(px - zx, py - zy) <= r for px, py in campioni(punti)):
                    self.base[e] = None
        self.inizio, self.lontananza, self.costo = None, {}, {}
        for d, i in rete.nodi_vicini(self.x, self.y, 1200 / self.u)[:60]:
            # Si parte dalla rete principale, non da un cortile isolato.
            raggiunti = self._distanze(i)
            if len(raggiunti) > max(30, len(rete.nodi) * 0.02) or (self.inizio is None and len(raggiunti) > 30):
                if len(raggiunti) > len(self.lontananza):
                    self.inizio, self.lontananza = i, raggiunti
                break
        self.nodi = [i for i in self.lontananza if len(rete.vicini[i]) > 1]
        self.fascino = {}

    def _distanze(self, da: int) -> dict[int, float]:
        base, metri, vicini, fatti, coda = self.base, self.rete.metri, self.rete.vicini, {}, [(0.0, 0.0, da)]
        while coda:
            c, m, i = heapq.heappop(coda)
            if i in fatti:
                continue
            fatti[i] = m
            for j, e in vicini[i]:
                if j not in fatti and base[e] is not None:
                    heapq.heappush(coda, (c + base[e], m + metri[e], j))
        return fatti

    def costi(self, nuovo: float, verde: float) -> list[float | None]:
        """nuovo: quanto si evitano le strade note (0 = per niente). verde: quanto attira la natura (0..1)."""
        chiave = (nuovo, verde)
        if chiave not in self.costo:
            r = self.rete
            self.costo[chiave] = [None if b is None else b * (1 + nuovo * min(1, n / 3 + 0.4 if n else 0)) * (1 - verde * 0.45 * max(v, 0.8 * a) + verde * 0.3 * ab)
                                  for b, n, v, a, ab in zip(self.base, self.usati, r.verde, r.acqua, r.abitato)]
        return self.costo[chiave]

    def cammino(self, da: int, a: int, costi: list, extra: dict[int, float], vietati: Iterable[int] = ()) -> list[tuple[int, int]] | None:
        """Tratti (indice, nodo di arrivo) del cammino meno costoso."""
        vicini, fatti, coda, prima = self.rete.vicini, set(), [(0.0, da)], {da: (0.0, None, None)}
        while coda:
            c, i = heapq.heappop(coda)
            if i in fatti:
                continue
            if i == a:
                esito = []
                while i != da:
                    _, i0, e = prima[i]
                    esito.append((e, i))
                    i = i0
                return esito[::-1]
            fatti.add(i)
            for j, e in vicini[i]:
                if j in fatti or (w := costi[e]) is None or e in vietati:
                    continue
                w = c + (w * extra[e] if e in extra else w)
                if j not in prima or w < prima[j][0]:
                    prima[j] = (w, i, e)
                    heapq.heappush(coda, (w, j))
        return None

    def attraversa(self, tappe: list[int], costi: list, extra: dict[int, float] | None = None) -> list[tuple[int, int]] | None:
        """Unisce le tappe evitando di ripassare sugli stessi tratti; le andate e ritorno cieche spariscono."""
        tutto, extra = [], dict(extra or {})
        for da, a in zip(tappe, tappe[1:]):
            if da == a:
                continue
            pezzo = self.cammino(da, a, costi, extra)
            if pezzo is None:
                return None
            for e, j in pezzo:
                extra[e] = extra.get(e, 1) * 4.5
                if tutto and tutto[-1][0] == e and (len(tutto) == 1 or tutto[-2][1] == j):
                    tutto.pop()
                else:
                    tutto.append((e, j))
        return tutto or None

    def lungo(self, tratti: list[tuple[int, int]]) -> float:
        return sum(self.rete.metri[e] for e, _ in tratti)

    def settori_naturali(self) -> list[float]:
        """Per ogni direzione, quanta parte delle strade raggiungibili è sterrata, sentiero o nel verde."""
        naturali, totali, r = [0.0] * 8, [1.0] * 8, self.rete
        for e, b in enumerate(self.base):
            if b is not None and r.da[e] in self.lontananza:
                s = verso(self.x, self.y, *r.punti[e][0])
                totali[s] += r.metri[e]
                naturali[s] += r.metri[e] * max(r.verde[e], r.acqua[e], fondo_di(r, e) in ("sterrato", "sentiero"))
        return [(n / t) ** 1.5 + 0.01 for n, t in zip(naturali, totali)]

    def _attrattiva(self, i: int, verde: float) -> float:
        r, v, fuori = self.rete, self.rete.vicini[i], self.attivita in FUORISTRADA
        return sum((fuori and 1.5 * (fondo_di(r, e) in ("sterrato", "sentiero"))) + (0 if self.usati[e] else 1) + (0.5 + 2 * verde) * max(r.verde[e], r.acqua[e]) - (0.4 + verde) * r.abitato[e] for _, e in v) / len(v)

    def tappa(self, x: float, y: float, raggio: float, verde: float, caso: random.Random) -> int | None:
        vicini = [i for _, i in self.rete.nodi_vicini(x, y, raggio) if i in self.lontananza and len(self.rete.vicini[i]) > 1]
        if not vicini:
            return None
        return max(caso.sample(vicini, min(10, len(vicini))), key=lambda i: self._attrattiva(i, verde))

    def anello(self, metri: float, direzione: float, costi: list, verde: float, caso: random.Random, prove: int = 4) -> list[tuple[int, int]] | None:
        """Giro lungo circa `metri` che si allarga verso `direzione` (radianti da nord, in senso orario)."""
        quante, giro, schiaccia = caso.choice((2, 3, 3)), caso.choice((-1, 1)), caso.uniform(0.75, 1.25)
        r, migliore, scarto, seme = metri / (2 * math.pi * 1.28) / self.u, None, math.inf, caso.random()
        x0, y0 = self.rete.nodi[self.inizio]
        for _ in range(prove):
            mio, tappe = random.Random(seme), [self.inizio]
            for k in range(1, quante + 1):
                a = math.pi + giro * 2 * math.pi * k / (quante + 1)
                # Cerchio che passa dalla partenza, ruotato verso la direzione scelta.
                avanti, lato = r * (1 + math.cos(a)), r * math.sin(a) * schiaccia
                t = self.tappa(x0 + avanti * math.sin(direzione) + lato * math.cos(direzione), y0 - avanti * math.cos(direzione) + lato * math.sin(direzione), max(r * 0.32, 150 / self.u), verde, mio)
                if t is not None and t != tappe[-1]:
                    tappe.append(t)
            if len(tappe) < 2:
                r *= 0.7
                continue
            tratti = self.attraversa([*tappe, self.inizio], costi)
            if not tratti:
                r *= 0.75
                continue
            fatto = self.lungo(tratti)
            if abs(fatto / metri - 1) < scarto:
                migliore, scarto = tratti, abs(fatto / metri - 1)
            if scarto < 0.05:
                break
            r *= min(1.7, max(0.55, metri / fatto))
        return migliore

    def linea(self, meta: int, metri: float, costi: list, verde: float, caso: random.Random) -> list[tuple[int, int]] | None:
        """Da qui a una meta, allungando con una tappa di lato se la via diretta è corta."""
        diretto = self.attraversa([self.inizio, meta], costi)
        if not diretto or self.lungo(diretto) > metri * 0.88:
            return diretto
        (x0, y0), (x1, y1) = self.rete.nodi[self.inizio], self.rete.nodi[meta]
        d, migliore = math.hypot(x1 - x0, y1 - y0), diretto
        alto = math.sqrt(max(0, (metri / 1.25 / self.u) ** 2 - d * d)) / 2
        for segno in caso.sample((-1, 1), 2):
            t = self.tappa((x0 + x1) / 2 - segno * (y1 - y0) / (d or 1) * alto, (y0 + y1) / 2 + segno * (x1 - x0) / (d or 1) * alto, max(alto * 0.4, 150 / self.u), verde, caso)
            tratti = self.attraversa([self.inizio, t, meta], costi) if t is not None else None
            if tratti and abs(self.lungo(tratti) - metri) < abs(self.lungo(migliore) - metri):
                migliore = tratti
        return migliore

    def sulla_traccia(self, linea: list[tuple[float, float]], dove: frozenset) -> list[tuple[int, int]] | None:
        """La traccia di un'uscita (lng, lat) riportata sulle strade della mappa."""
        interi = [unita(*p) for p in linea]
        punti, tappe = [*campioni(interi, 700 / self.u)[1:], interi[-1]], [self.inizio]
        chiuso = math.dist(interi[0], interi[-1]) * self.u < 300
        for x, y in punti:
            vicino = next((i for _, i in self.rete.nodi_vicini(x, y, 90 / self.u) if i in self.lontananza), None)
            if vicino is not None and vicino not in tappe[-1:]:
                tappe.append(vicino)
        if chiuso and tappe[-1] != self.inizio:
            tappe.append(self.inizio)
        if len(tappe) < 4:
            return None
        extra = {}
        for e, p in enumerate(self.rete.punti):
            if self.base[e] is not None and (int(p[0][0]) // GRIGLIA, int(p[0][1]) // GRIGLIA) in dove and quota_dentro(p, dove) >= 0.7:
                extra[e] = 0.15
        tutto = []
        for da, a in zip(tappe, tappe[1:]):
            for e, j in self.cammino(da, a, self.base, extra) or []:
                if tutto and tutto[-1][0] == e:
                    tutto.pop()
                else:
                    tutto.append((e, j))
        return tutto or None

    def variante(self, giro: list[tuple[int, int]], metri: float, costi: list, caso: random.Random) -> tuple[list[tuple[int, int]], float] | None:
        """Tiene una parte del giro noto e ne sostituisce un'altra passando da una tappa fuori strada. Restituisce anche i metri prima della deviazione."""
        somme, n = [0.0], len(giro)
        for e, _ in giro:
            somme.append(somme[-1] + self.rete.metri[e])
        lungo = somme[-1]
        da, tolto = caso.uniform(0.08, 0.5) * lungo, caso.uniform(0.3, 0.5) * lungo
        i = next(k for k, s in enumerate(somme) if s >= da)
        j = next((k for k, s in enumerate(somme) if s >= da + tolto), n)
        if not 0 < i < j <= n:
            return None
        a, b = giro[i - 1][1], giro[j - 1][1]
        nodi = self.rete.nodi
        (xa, ya), (xb, yb), (xm, ym) = nodi[a], nodi[b], nodi[giro[(i + j) // 2][1] if (i + j) // 2 < n else b]
        spinta = caso.uniform(0.12, 0.3) * lungo / self.u
        ang = caso.uniform(0, 2 * math.pi)
        t = self.tappa((xa + xb + xm) / 3 + spinta * math.cos(ang), (ya + yb + ym) / 3 + spinta * math.sin(ang), spinta * 0.6, 0.4, caso)
        if t is None:
            return None
        extra = {e: 5.0 for e, _ in giro}
        nuovo = self.attraversa([a, t, b], costi, extra)
        if not nuovo:
            return None
        tutto = []
        for e, v in [*giro[:i], *nuovo, *giro[j:]]:
            if tutto and tutto[-1][0] == e:
                tutto.pop()
            else:
                tutto.append((e, v))
        return (tutto, somme[i]) if tutto else None


# --- Dal percorso ai suoi numeri --------------------------------------------------------------------

PASSO_QUOTE = 30  # m


def linea_di(rete: Rete, tratti: list[tuple[int, int]]) -> list[tuple[int, int]]:
    punti: list[tuple[int, int]] = []
    for e, arrivo in tratti:
        p = rete.punti[e] if rete.a[e] == arrivo and (rete.da[e] != arrivo or not punti or math.dist(punti[-1], rete.punti[e][0]) <= math.dist(punti[-1], rete.punti[e][-1])) else rete.punti[e][::-1]
        punti += p[1:] if punti and math.dist(punti[-1], p[0]) < 6 else p
    return punti


def salita(quote: list[float], soglia: float = 4) -> float:
    """Dislivello positivo ignorando gli ondeggiamenti sotto `soglia` metri."""
    totale, basso, alto = 0.0, quote[0], quote[0]
    for q in quote[1:]:
        if q > alto:
            alto = q
        elif alto - q >= soglia:
            totale += alto - basso if alto - basso >= soglia else 0
            basso = alto = q
        if q < basso:
            basso = alto = q
    return totale + (alto - basso if alto - basso >= soglia else 0)


def quote_lungo(punti: list[tuple[float, float]], quote: Quote, coperti: list[tuple[float, float]] = ()) -> list[tuple[float, float]] | None:
    """[(metri, quota)] ogni 30 m, lisciate su 150 m; su ponti e in galleria si unisce ingresso e uscita."""
    u = metri_unita(punti[0][1])
    c = campioni(punti, PASSO_QUOTE / u)
    grezze = [None if any(a <= i * PASSO_QUOTE <= b for a, b in coperti) else quote(x, y) for i, (x, y) in enumerate(c)]
    noti = [i for i, q in enumerate(grezze) if q is not None]
    if len(noti) < 2 or len(noti) < 0.7 * len(grezze):
        return None
    k = 0
    for i, q in enumerate(grezze):
        while k < len(noti) - 1 and noti[k + 1] <= i:
            k += 1
        if q is None:
            a, b = noti[k], noti[min(k + 1, len(noti) - 1)]
            grezze[i] = grezze[a] if a >= i or a == b else grezze[a] + (grezze[b] - grezze[a]) * (i - a) / (b - a)
    lisce = [sum(pezzo) / len(pezzo) for i in range(len(grezze)) if (pezzo := grezze[max(0, i - 2):i + 3])]
    return [(i * PASSO_QUOTE, round(q, 1)) for i, q in enumerate(lisce)]


def curve_strette(punti: list[tuple[float, float]]) -> int:
    c, n = campioni(punti, 60), 0
    for a, b, d in zip(c, c[1:], c[2:]):
        svolta = abs(math.atan2(d[1] - b[1], d[0] - b[0]) - math.atan2(b[1] - a[1], b[0] - a[0]))
        n += min(svolta, 2 * math.pi - svolta) > 1.0
    return n


class Metro:
    """Quello che serve per misurare un percorso su chi lo farà: velocità, livello e correzione delle quote."""

    def __init__(self, attivita: str, abitudini: dict, correzione: float = 1.0, velocita: float | None = None, origine: str = "uscite"):
        self.attivita, self.profilo, self.correzione = attivita, ATTIVITA[attivita], correzione
        self.velocita = velocita or abitudini["velocita_piana_ms"] or self.profilo["velocita"]
        self.origine = origine if velocita or abitudini["velocita_piana_ms"] else "generica"
        self.abituale, self.massimo = abitudini["sforzo_m"], abitudini["sforzo_massimo_m"]

    def durata(self, metri: float, su: float | None) -> float:
        return (metri + self.profilo["k"] * (su or 0)) / self.velocita

    def difficolta(self, metri: float, su: float | None, tecnico: float) -> str:
        """Rispetto al livello di chi si allena; senza storico, rispetto a un'uscita comune di quello sport."""
        sforzo = (metri + self.profilo["k"] * (su or 0)) * (1 + 0.25 * tecnico)
        rapporto = sforzo / (self.abituale or self.profilo["distanza"] * 1.1)
        if self.massimo and rapporto > 1.2 and sforzo > self.massimo * 1.5:
            return "molto"
        return "facile" if rapporto <= 0.8 else "media" if rapporto <= 1.25 else "impegnativa" if rapporto <= 1.8 else "molto"


def misura(ric: Ricerca, tratti: list[tuple[int, int]], metro: Metro) -> dict | None:
    """Numeri verificabili di un percorso. I tratti ripetuti contano una volta sola nella novità."""
    rete, m = ric.rete, 0.0
    fondi, somme, coperti, visti, ripetuti = Counter(), Counter(), [], set(), 0.0
    for e, _ in tratti:
        l = rete.metri[e]
        fondi[fondo_di(rete, e)] += l
        somme["verde"] += l * max(rete.verde[e], 0)
        somme["acqua"] += l * rete.acqua[e]
        somme["natura"] += l * max(rete.verde[e], rete.acqua[e])
        somme["abitato"] += l * rete.abitato[e]
        somme["trafficate"] += l * (rete.tipo[e] in (PRIMARIA, SECONDARIA))
        somme["protette"] += l * (rete.tipo[e] in (PEDONALE, CICLABILE, PIAZZA, STERRATA, SENTIERO, IPPOVIA))
        somme["tecnico"] += l * bool(rete.segni[e] & DIFFICILE or rete.tipo[e] == SENTIERO)
        if e in visti:
            ripetuti += l
        elif not ric.usati[e]:
            somme["nuovi"] += l
        visti.add(e)
        if rete.segni[e] & (PONTE | GALLERIA):
            coperti.append((m - 20, m + l + 20))
        m += l
    if m < 500:
        return None
    punti = linea_di(rete, tratti)
    profilo = quote_lungo(punti, ric.quote, coperti)
    su = giu = None
    if profilo:
        valori = [q for _, q in profilo]
        su, giu = (round(salita(v) * metro.correzione) for v in (valori, valori[::-1]))
    q = lambda k: round(somme[k] / m, 3)  # noqa: E731
    sterrati, sentieri = (fondi["sterrato"] + fondi["sentiero"]) / m, fondi["sentiero"] / m
    return {
        "distanza_m": round(m), "dislivello_m": su, "discesa_m": giu, "durata_s": round(metro.durata(m, su)), "difficolta": metro.difficolta(m, su, q("tecnico")),
        "terreno": "sentieri" if sentieri >= 0.45 else "sterrato" if sterrati >= 0.6 else "asfalto" if sterrati <= 0.15 else "misto",
        "naturale": round(sterrati, 3), "fondi_m": {k: round(v) for k, v in fondi.items()}, "nuovo": round(somme["nuovi"] / (m - ripetuti), 3), "nuovi_m": round(somme["nuovi"]), "ripetuto": round(ripetuti / m, 3),
        **{k: q(k) for k in ("verde", "acqua", "natura", "abitato", "trafficate", "protette")},
        "trafficate_m": round(somme["trafficate"]), "curve_km": round(curve_strette(punti) / m * 1000, 1), "profilo": profilo, "punti": punti,
        "quota_max_m": round(max(q for _, q in profilo)) if profilo else None, "tratti": tratti,
    }


# --- Gusti imparati -----------------------------------------------------------------------------------

GUSTI = {  # caratteristica -> (centro, ampiezza, detto quando piace di più, detto quando piace di meno)
    "natura": (0.35, 0.3, "più natura", "meno natura"),
    "sterrati": (0.3, 0.3, "più sterrato e sentieri", "più asfalto"),
    "salita": (15, 12, "più salita", "meno salita"),
    "trafficate": (0.08, 0.1, "strade principali senza problemi", "meno strade principali"),
    "lunghezza": (1.0, 0.3, "giri più lunghi", "giri più corti"),
    "nuovo": (0.7, 0.25, "più strade mai fatte", "più strade conosciute"),
}


def caratteri(p: dict, tipica_m: float) -> dict[str, float]:
    """Le caratteristiche di un percorso su una scala comune, da circa -1 a 1."""
    f = p["fondi_m"]
    valori = {"natura": p["natura"], "sterrati": (f.get("sterrato", 0) + f.get("sentiero", 0)) / p["distanza_m"], "salita": (p["dislivello_m"] or 0) / p["distanza_m"] * 1000,
              "trafficate": p["trafficate"], "lunghezza": p["distanza_m"] / tipica_m, "nuovo": p["nuovo"]}
    return {k: max(-1.5, min(1.5, (v - GUSTI[k][0]) / GUSTI[k][1])) for k, v in valori.items()}


MOTIVO_GUSTO = {"lungo": "lunghezza", "salita": "salita", "traffico": "trafficate"}


def impara(giudizi: list[tuple[dict, float, str | None]]) -> dict[str, float]:
    """Pesi da -1 a 1 da (caratteri, voto, motivo): ogni giudizio sposta i pesi di poco, un motivo preciso sposta soprattutto quello."""
    pesi = dict.fromkeys(GUSTI, 0.0)
    for c, voto, motivo in giudizi:
        preciso = MOTIVO_GUSTO.get(motivo)
        for k in pesi:
            if preciso:
                spinta = -0.35 if k == preciso else 0
            elif motivo == "fondo" and k == "sterrati":
                spinta = -0.35 * (1 if c[k] >= 0 else -1)
            elif motivo:
                spinta = 0
            else:
                spinta = 0.14 * voto * c[k]
            pesi[k] = max(-1, min(1, pesi[k] * 0.98 + spinta))
    return pesi


def racconta_gusti(pesi: dict[str, float]) -> list[str]:
    return [GUSTI[k][2 if v > 0 else 3] for k, v in sorted(pesi.items(), key=lambda x: -abs(x[1])) if abs(v) >= 0.12]


# --- Voto e scelta ---------------------------------------------------------------------------------------

def voto(p: dict, attivita: str, tipo: str, metri: float, su_atteso: float | None, pesi: dict[str, float], tipica_m: float) -> float:
    """Quanto è buona una proposta del suo tipo. Le voci sono spiegate nella pagina."""
    v = -2.2 * min(1, abs(p["distanza_m"] / metri - 1) / 0.35)
    v -= 3.0 * max(0, p["ripetuto"] - 0.05) + (1.2 if tipo != "sfida" else 0.6) * p["trafficate"] * (1.0 if p["bici"] else 1.6)
    v -= 0.05 * max(0, p["curve_km"] - 6)
    v += {"nuovo": 1.8, "variante": 0.6, "sfida": 0.9, "natura": 0.9, "destinazione": 1.0}[tipo] * p["nuovo"]
    v += {"natura": 2.4}.get(tipo, 0.7) * p["natura"] + 0.4 * p["protette"] + (2.2 if attivita in FUORISTRADA else 0.2) * p["naturale"]
    if su_atteso is not None and p["dislivello_m"] is not None:
        v -= 0.9 * min(1, abs(p["dislivello_m"] - su_atteso) / max(60, su_atteso))
    if tipo == "sfida" and p["dislivello_m"] is not None:
        v += min(0.8, p["dislivello_m"] / p["distanza_m"] * 20)
    c = caratteri(p, tipica_m)
    return v + 0.45 * max(-2, min(2, sum(pesi.get(k, 0) * c[k] for k in c)))


def impronta(p: dict) -> frozenset:
    """Caselle toccate, senza quelle accanto: serve a dire quanto due proposte si somigliano."""
    return frozenset((int(x) // (GRIGLIA * 2), int(y) // (GRIGLIA * 2)) for x, y in campioni(p["punti"], 40))


def somiglianza(a: frozenset, b: frozenset) -> float:
    return len(a & b) / min(len(a), len(b)) if a and b else 0.0


def rispetta(p: dict, f: dict) -> list[str]:
    """Filtri che una proposta non rispetta (lista vuota = va bene)."""
    fuori = []
    for campo, chiave, scala in (("distanza", "distanza_m", 1000), ("dislivello", "dislivello_m", 1), ("durata", "durata_s", 60)):
        da, a = f.get(f"{campo}_min"), f.get(f"{campo}_max")
        if da is None and a is None:
            continue
        v = p[chiave]
        if v is None or (da is not None and v < da * scala) or (a is not None and v > a * scala):
            fuori.append(campo)
    if f.get("difficolta") and p["difficolta"] not in f["difficolta"]:
        fuori.append("difficolta")
    if f.get("terreno") and p["terreno"] != f["terreno"]:
        fuori.append("terreno")
    if f.get("forma") and p["forma"] != f["forma"]:
        fuori.append("forma")
    return fuori


def bersaglio(f: dict, metro: Metro, tipica: float, su_km: float | None) -> tuple[float, float, float]:
    """(minimo, centro, massimo) della distanza da cercare, unendo i filtri di distanza e durata con le abitudini."""
    su_km = su_km or 0
    if f.get("dislivello_min") is not None or f.get("dislivello_max") is not None:
        lati = [x for x in (f.get("dislivello_min"), f.get("dislivello_max")) if x is not None]
        su_km = sum(lati) / len(lati) / max(1, tipica / 1000)
    al_km = metro.durata(1000, su_km)
    da = max([1000.0, *(x for x in (f.get("distanza_min") and f["distanza_min"] * 1000, f.get("durata_min") and f["durata_min"] * 60 / al_km * 1000) if x)])
    a = min([metro.profilo["raggio"] * 4.4, *(x for x in (f.get("distanza_max") and f["distanza_max"] * 1000, f.get("durata_max") and f["durata_max"] * 60 / al_km * 1000) if x)])
    if da > a:
        da = a * 0.85
    centro = tipica if da <= tipica <= a else (da + min(a, da * 1.35)) / 2 if tipica < da else (a + max(da, a * 0.75)) / 2
    return da, centro, a


# --- Nomi e descrizioni -------------------------------------------------------------------------------------

PESO_LUOGO = {"cima": 5, "belvedere": 3.5, "castello": 4, "parco": 2.4, "hamlet": 2.6, "village": 3, "suburb": 2.8, "quarter": 2.8, "neighbourhood": 2.6, "town": 2.2, "isolated_dwelling": 1.2}


def luoghi_vicini(rete: Rete, punti: list[tuple[float, float]], u: float) -> list[dict]:
    """Luoghi con un nome toccati dal percorso, in ordine di passaggio."""
    c, trovati = campioni(punti, 80 / u), []
    griglia = defaultdict(list)
    for i, (x, y) in enumerate(c):
        griglia[int(x * u) // 500, int(y * u) // 500].append(i)
    for tipo, nome, x, y, quota in rete.luoghi:
        # Ciò che sta alla partenza si vede ogni giorno, e i belvedere in cima a una torre non sono sul percorso.
        if tipo != "stazione" and math.hypot(x - punti[0][0], y - punti[0][1]) * u < 600 or tipo == "belvedere" and nome and re.search(r"\b(torre|sommità|campanile|terrazza)\b", nome, re.I):
            continue
        if tipo == "parco" and not re.match(r"(parco|villa|bosco|oasi|giardini)\b", nome, re.I):
            continue
        raggio = {"cima": 130, "belvedere": 70, "stazione": 200, "castello": 150, "parco": 160}.get(tipo, 420)
        cx, cy = int(x * u) // 500, int(y * u) // 500
        vicini = [(math.hypot(c[i][0] - x, c[i][1] - y) * u, i) for a in (-1, 0, 1) for b in (-1, 0, 1) for i in griglia.get((cx + a, cy + b), ())]
        if vicini and (d := min(vicini))[0] <= raggio:
            trovati.append({"tipo": tipo, "nome": nome, "quota": quota, "m": round(d[1] * 80), "x": x, "y": y})
    unici = {}
    for t in sorted(trovati, key=lambda t: t["m"]):
        unici.setdefault((t["tipo"], t["nome"]), t)
    return list(unici.values())


def battezza(p: dict, tipo: str, x0: float, y0: float, usati: set[str], meta: str | None = None, base: str | None = None) -> str:
    """Un titolo dal luogo più caratteristico e più lontano; senza luoghi, dalla direzione."""
    lontano = max(math.hypot(x - x0, y - y0) for x, y in p["punti"])
    px, py = max(p["punti"], key=lambda q: math.hypot(q[0] - x0, q[1] - y0))
    vento = VENTI[verso(x0, y0, px, py)]
    candidati = sorted((l for l in p["luoghi"] if l["nome"] and l["tipo"] in PESO_LUOGO), key=lambda l: -PESO_LUOGO[l["tipo"]] - 3 * math.hypot(l["x"] - x0, l["y"] - y0) / lontano)
    forme = []
    if meta:
        forme.append(tr("Fino alla stazione {}", re.sub(r'^stazione( ferroviaria)?( di)? ', '', meta, flags=re.I)) if p["meta"]["stazione"] else tr("Fino a {}", meta))
    for l in candidati:
        forme.append({"variante": tr("Variante da {}", l['nome']), "sfida": tr("Il giro lungo di {}", l['nome']), "natura": tr("Il verde di {}", l['nome']), "destinazione": tr("Verso {}", l['nome'])}.get(tipo, tr("Anello di {}", l['nome'])))
    articolo = tr("a {}", vento)
    forme += [{"variante": tr("Variante {}", articolo), "sfida": tr("Giro lungo {}", articolo), "natura": tr("Il verde {}", articolo), "destinazione": tr("Traversata {}", articolo)}.get(tipo, tr("Anello {}", articolo))]
    for t in forme:
        if t not in usati:
            usati.add(t)
            return t
    n = 2
    while f"{forme[-1]} {n}" in usati:
        n += 1
    usati.add(f"{forme[-1]} {n}")
    return f"{forme[-1]} {n}"


def _km(m: float) -> str:
    return virgola(f"{m / 1000:.1f} km") if m >= 950 else f"{round(m / 50) * 50} m"


def _elenco(voci: list[str]) -> str:
    voci = [tr(v) for v in voci]
    return voci[0] if len(voci) == 1 else tr("{} e {}", ', '.join(voci[:-1]), voci[-1])


def descrivi(p: dict, rete: Rete) -> str:
    """Frasi costruite solo con dati della mappa e delle quote."""
    m, frasi = p["distanza_m"], []
    strade_ = Counter()
    for e, _ in p["tratti"]:
        if rete.nome[e]:
            strade_[rete.nome[e]] += rete.metri[e]
    vie = [n for n, l in strade_.most_common(3) if l > max(250, m * 0.05)]
    nomi = list(dict.fromkeys(l["nome"] for l in sorted(p["luoghi"], key=lambda l: -PESO_LUOGO.get(l["tipo"], 0))[:6] if l["nome"] and l["tipo"] in PESO_LUOGO))[:3]
    if nomi:
        frasi.append(tr("Tocca {}.", _elenco(nomi)))
    if vie:
        frasi.append(tr("Tratti principali: {}.", _elenco(vie)))
    if p["verde"] >= 0.25:
        frasi.append(tr("{} tra boschi, prati o parchi.", _km(p['verde'] * m)))
    if p["acqua"] >= 0.12:
        frasi.append(tr("{} vicino all'acqua.", _km(p['acqua'] * m)))
    belvedere = [l for l in p["luoghi"] if l["tipo"] == "belvedere"]
    if belvedere:
        frasi.append(tr("Passa da un punto panoramico segnato sulla mappa.") if len(belvedere) == 1 else tr("Passa da {} punti panoramici segnati sulla mappa.", len(belvedere)))
    if p["trafficate_m"] >= 200:
        frasi.append(tr("Attenzione: {} su strade principali o provinciali.", _km(p['trafficate_m'])))
    if not frasi:
        frasi.append(tr("Strade secondarie e tranquille, senza luoghi particolari segnati sulla mappa."))
    return " ".join(frasi)


def perche(p: dict, tipo: str, tipica_m: float | None, base: dict | None, pesi: dict[str, float]) -> list[str]:
    """Le ragioni concrete della proposta, la prima è la principale."""
    voci = []
    if tipo == "variante" and base:
        voci.append(tr("Parte come «{}», poi dopo {} cambia strada: {} mai percorsi.", base['nome'], _km(base['da_m']), _km(p['nuovi_m'])))
    elif p["nuovo"] >= 0.995:
        voci.append(tr("Nessuno di questi tratti compare nelle tue uscite."))
    elif p["nuovi_m"] >= 100:
        voci.append(tr("{} su {} mai percorsi.", _km(p['nuovi_m']), _km(p['distanza_m'])))
    if tipica_m:
        scarto = p["distanza_m"] / tipica_m - 1
        voci.append(tr("Lunghezza simile alle tue uscite abituali.") if abs(scarto) <= 0.12 else tr("{}% più {} della tua uscita tipica.", abs(round(scarto * 100)), tr('lungo') if scarto > 0 else tr('corto')))
    if tipo == "natura":
        voci.append(tr("{}% nel verde o vicino all'acqua.", round(p['natura'] * 100)))
    gusti = caratteri(p, tipica_m or p["distanza_m"])
    concordi = [GUSTI[k][2 if v > 0 else 3] for k, v in pesi.items() if abs(v) >= 0.12 and gusti[k] * v > 0.05]
    if concordi:
        voci.append(tr("In linea con i tuoi giudizi: {}.", _elenco(concordi[:2])))
    return voci


# --- La ricerca intera -----------------------------------------------------------------------------------------

def cerca(ric: Ricerca, metro: Metro, filtri: dict, tipica_m: float, su_km: float | None, pesi: dict[str, float], basi: list[dict], evitare: list[tuple[frozenset, float]],
          caso: random.Random, forme_usate: set[str] | None = None, avanti: Callable[[int, int], None] | None = None, quante: int = 7, settori: list[float] | None = None) -> tuple[list[dict], dict]:
    """Le proposte migliori e diverse tra loro. `basi`: uscite abituali {id, nome, linea, caselle}. `evitare`: (impronta, somiglianza massima).

    Restituisce anche quali filtri hanno scartato i candidati, per spiegare un elenco vuoto."""
    da, centro, a = bersaglio(filtri, metro, tipica_m, su_km)
    ha_distanza = any(filtri.get(k) is not None for k in ("distanza_min", "distanza_max", "durata_min", "durata_max"))
    lungo = min(a, centro * 1.35) if not ha_distanza else min(a, max(centro * 1.15, a * 0.92))
    forma, candidati, scarti = filtri.get("forma"), defaultdict(list), Counter()
    su_atteso = None
    if filtri.get("dislivello_min") is not None or filtri.get("dislivello_max") is not None:
        su_atteso = sum(x for x in (filtri.get("dislivello_min"), filtri.get("dislivello_max")) if x is not None) / sum(filtri.get(k) is not None for k in ("dislivello_min", "dislivello_max"))
    ripieghi: list[dict] = []

    def aggiungi(tipo: str, tratti: list | None, metri: float, **extra) -> None:
        p = misura(ric, tratti, metro) if tratti else None
        if not p:
            return
        p.update(tipo=tipo, bici=metro.profilo["bici"], **extra)
        chiuso = math.dist(p["punti"][0], p["punti"][-1]) * ric.u < 60
        p["forma"] = "anello" if chiuso else "linea"
        if p["ripetuto"] > (0.22 if tipo == "sfida" else 0.18) or (tipo == "nuovo" and p["nuovo"] < 0.55) or (tipo == "variante" and not 0.2 <= p["nuovo"] <= 0.85) or (tipo == "natura" and p["natura"] < 0.25):
            scarti["qualita"] += 1
            return
        p["impronta"] = impronta(p)
        if any(somiglianza(p["impronta"], altra) > limite for altra, limite in evitare):
            scarti["gia_viste"] += 1
            return
        p["voto"] = voto(p, metro.attivita, tipo, metri, su_atteso if su_atteso is not None or tipo == "sfida" or su_km is None else su_km * p["distanza_m"] / 1000, pesi, tipica_m)
        fuori = rispetta(p, filtri)
        if fuori:
            scarti.update(fuori)
            ripieghi.append(p)
        else:
            candidati[tipo].append(p)

    lavori: list[tuple[str, int]] = []
    if forma != "linea":
        lavori += [("nuovo", 24), ("natura", 14), ("sfida", 14)]
        if basi:
            lavori.append(("variante", 24))
    if forma != "anello":
        lavori.append(("destinazione", 24 if forma == "linea" else 8))
    totale, fatto = sum(n for _, n in lavori), 0
    pesi_settori, naturali = settori or [1.0] * 8, ric.settori_naturali()
    if metro.attivita in FUORISTRADA:
        pesi_settori = [a * b for a, b in zip(pesi_settori, naturali)]
    mete = _mete(ric, centro, da, a, caso) if forma != "anello" else []
    for tipo, n in lavori:
        giri = None
        if tipo == "variante":
            giri = [(b, g) for b in basi[:4] if (g := ric.sulla_traccia(b["linea"], b["caselle"]))]
        for k in range(n):
            fatto += 1
            if avanti:
                avanti(fatto, totale)
            settore = caso.choices(range(8), naturali if tipo == "natura" else pesi_settori)[0]
            direzione = math.radians(settore * 45 + caso.uniform(-22, 22))
            if tipo == "nuovo":
                metri = min(a, max(da, centro * caso.uniform(0.9, 1.1)))
                aggiungi(tipo, ric.anello(metri, direzione, ric.costi(1.6, 0.25), 0.25, caso), metri)
            elif tipo == "natura":
                metri = min(a, max(da, centro * caso.uniform(0.85, 1.15)))
                aggiungi(tipo, ric.anello(metri, direzione, ric.costi(0.5, 1.0), 1.0, caso), metri)
            elif tipo == "sfida":
                aggiungi(tipo, ric.anello(lungo, direzione, ric.costi(0.9, 0.4), 0.4, caso), lungo)
            elif tipo == "variante" and giri:
                b, giro = giri[k % len(giri)]
                esito = ric.variante(giro, centro, ric.costi(1.2, 0.35), caso)
                if esito:
                    aggiungi(tipo, esito[0], ric.lungo(giro) if not ha_distanza else centro, base={"id": b["id"], "nome": b["nome"], "da_m": round(esito[1])})
            elif tipo == "destinazione" and mete:
                nodo, nome, stazione = mete[k % len(mete)]
                metri = min(a, max(da, centro * caso.uniform(0.9, 1.1)))
                aggiungi(tipo, ric.linea(nodo, metri, ric.costi(1.0, 0.5), 0.5, caso), metri, meta={"nome": nome, "stazione": stazione})

    quote = {"nuovo": 2, "variante": 2, "natura": 1, "sfida": 1, "destinazione": 1 if forma != "linea" else quante}
    scelte: list[dict] = []

    def prendi(gruppo: list[dict], massimo: int, soglia: float) -> None:
        for p in sorted(gruppo, key=lambda p: -p["voto"]):
            if massimo <= 0 or len(scelte) >= quante:
                return
            if p not in scelte and all(somiglianza(p["impronta"], s["impronta"]) < soglia for s in scelte):
                scelte.append(p)
                massimo -= 1

    for tipo in ("nuovo", "variante", "natura", "sfida", "destinazione"):
        prendi(candidati[tipo], quote[tipo], 0.5)
    prendi([p for g in candidati.values() for p in g], quante, 0.45)
    usati = set(forme_usate or ())
    for p in scelte:
        completa(p, ric, tipica_m if metro.abituale else None, pesi, usati)
    vicino = max(ripieghi, key=lambda p: (-len(rispetta(p, filtri)), p["voto"]), default=None)
    info = {"scarti": dict(scarti), "vicino": {k: vicino[k] for k in ("distanza_m", "dislivello_m", "durata_s", "difficolta", "terreno")} if vicino else None}
    return scelte, info


def completa(p: dict, ric: Ricerca, tipica_m: float | None, pesi: dict[str, float], usati: set[str]) -> None:
    x0, y0 = ric.rete.nodi[ric.inizio]
    p["luoghi"] = luoghi_vicini(ric.rete, p["punti"], ric.u)
    p["titolo"] = battezza(p, p["tipo"], x0, y0, usati, (p.get("meta") or {}).get("nome"))
    p["descrizione"] = descrivi(p, ric.rete)
    p["perche"] = perche(p, p["tipo"], tipica_m, p.get("base"), pesi)
    if (p.get("meta") or {}).get("stazione"):
        p["perche"].append(tr("Arriva a una stazione: per tornare controlla gli orari dei treni."))
    elif p["forma"] == "linea":
        p["perche"].append(tr("Arrivo lontano dalla partenza: serve un modo per tornare."))


def _mete(ric: Ricerca, centro: float, da: float, a: float, caso: random.Random) -> list[tuple[int, str, bool]]:
    """Arrivi possibili: prima le stazioni, poi paesi, cime e luoghi con un nome."""
    trovate = []
    for tipo, nome, x, y, _ in ric.rete.luoghi:
        if not nome or tipo not in ("stazione", "village", "town", "hamlet", "cima", "castello"):
            continue
        d = math.hypot(x - ric.x, y - ric.y) * ric.u
        if not 0.35 * da <= d <= a * 0.85 or d < centro * 0.35:
            continue
        nodo = next((i for _, i in ric.rete.nodi_vicini(x, y, 350 / ric.u) if i in ric.lontananza), None)
        if nodo is not None and ric.lontananza[nodo] <= a * 1.02:
            trovate.append((tipo != "stazione", caso.random(), nodo, nome, tipo == "stazione"))
    return [(nodo, nome, stazione) for _, _, nodo, nome, stazione in sorted(trovate)[:8]]
