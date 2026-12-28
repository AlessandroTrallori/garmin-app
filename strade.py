"""Strade, sentieri, verde e quote di una zona, dagli stessi riquadri di mappa che l'app usa come sfondo.

I riquadri (OpenStreetMap, nello schema OpenMapTiles) si scaricano una volta e restano in `dati/mappe.db`:
la rete percorribile si costruisce qui. Ai servizi arriva solo il numero del riquadro, mai un percorso.
"""

from __future__ import annotations

import gzip
import json
import math
import sqlite3
import struct
import threading
import time
import zlib
from array import array
from collections import defaultdict
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor

import requests

import archivio
from archivio import ErroreApp
from lingua import tr

INDICE = "https://tiles.openfreemap.org/planet"
QUOTE = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium"
ZOOM, LATO = 14, 4096  # riquadro di circa 1,7 km in Italia, diviso in 4096 unità
ZOOM_QUOTE = 12
SCADENZA = 180 * 86400  # le strade cambiano piano: si riscaricano dopo sei mesi
VERSIONE = 1
GIRO = 40_075_016.686
MONDO = LATO << ZOOM

PRIMARIA, SECONDARIA, TERZIARIA, MINORE, SERVIZIO, STERRATA, SENTIERO, PEDONALE, CICLABILE, SCALE, PIAZZA, IPPOVIA = range(1, 13)
CLASSI = {"primary": PRIMARIA, "secondary": SECONDARIA, "tertiary": TERZIARIA, "minor": MINORE, "service": SERVIZIO, "track": STERRATA}
SOTTOCLASSI = {"path": SENTIERO, "footway": PEDONALE, "cycleway": CICLABILE, "steps": SCALE, "pedestrian": PIAZZA, "bridleway": IPPOVIA}
NON_INDICATO, PAVIMENTATO, STERRATO = range(3)
NO_PIEDI, NO_BICI, SENSO_UNICO, PONTE, GALLERIA, BICI_SI, DIFFICILE = (1 << i for i in range(7))
VERDE, ACQUA, ABITATO = 1, 2, 4
GRANA = 64  # caselle per lato con cui si ricorda dov'è il verde: circa 26 m


# --- Coordinate -----------------------------------------------------------------

def unita(lng: float, lat: float) -> tuple[float, float]:
    """Coordinate intere della mappa del mondo: i riquadri vicini si toccano senza conversioni."""
    return (lng + 180) / 360 * MONDO, (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * MONDO


def gradi(x: float, y: float) -> tuple[float, float]:
    return x / MONDO * 360 - 180, math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / MONDO))))


def metri_unita(y: float) -> float:
    """Quanti metri misura un'unità a quella latitudine."""
    return GIRO * math.cos(math.radians(gradi(0, y)[1])) / MONDO


# --- Lettura dei riquadri vettoriali (Mapbox Vector Tile) --------------------------

def _varint(b: bytes, i: int) -> tuple[int, int]:
    valore = scorri = 0
    while True:
        c = b[i]
        i += 1
        valore |= (c & 127) << scorri
        if c < 128:
            return valore, i
        scorri += 7


def _campi(b: bytes, i: int, fine: int):
    """Campi di un messaggio protobuf: (numero, valore), con (inizio, fine) per quelli a lunghezza variabile."""
    while i < fine:
        chiave, i = _varint(b, i)
        tipo = chiave & 7
        if tipo == 0:
            v, i = _varint(b, i)
        elif tipo == 2:
            n, i = _varint(b, i)
            v = (i, i + n)
            i += n
        elif tipo == 5:
            v, i = struct.unpack_from("<f", b, i)[0], i + 4
        elif tipo == 1:
            v, i = struct.unpack_from("<d", b, i)[0], i + 8
        else:
            raise ValueError(tr("riquadro non leggibile"))
        yield chiave >> 3, v


def _numeri(b: bytes, i: int, fine: int) -> list[int]:
    esito = []
    while i < fine:
        v, i = _varint(b, i)
        esito.append(v)
    return esito


def _valore(b: bytes, i: int, fine: int) -> object:
    for n, v in _campi(b, i, fine):
        if n == 1:
            return b[v[0]:v[1]].decode("utf-8", "replace")
        if n == 6:
            return (v >> 1) ^ -(v & 1)
        if n == 7:
            return bool(v)
        if n == 4 and v >= 1 << 63:
            return v - (1 << 64)
        return v
    return None


def _forme(comandi: list[int]) -> list[list[tuple[int, int]]]:
    parti, x, y, i = [], 0, 0, 0
    while i < len(comandi):
        c, n = comandi[i] & 7, comandi[i] >> 3
        i += 1
        if c == 7:
            if parti:
                parti[-1].append(parti[-1][0])
            continue
        for _ in range(n):
            dx, dy = comandi[i], comandi[i + 1]
            i += 2
            x += (dx >> 1) ^ -(dx & 1)
            y += (dy >> 1) ^ -(dy & 1)
            if c == 1:
                parti.append([(x, y)])
            elif not parti:
                raise ValueError(tr("riquadro non leggibile"))
            else:
                parti[-1].append((x, y))
    return parti


def leggi_riquadro(b: bytes, livelli: Iterable[str]) -> dict[str, list[tuple[dict, list]]]:
    """Solo i livelli richiesti: {livello: [(proprietà, parti)]}, coordinate in unità del riquadro."""
    if b[:2] == b"\x1f\x8b":
        b = gzip.decompress(b)
    esito = {}
    for n, v in _campi(b, 0, len(b)):
        if n != 3:
            continue
        nome, estensione, elementi, chiavi, valori = "", 4096, [], [], []
        for m, w in _campi(b, *v):
            if m == 1:
                nome = b[w[0]:w[1]].decode()
                if nome not in livelli:
                    break
            elif m == 2:
                elementi.append(w)
            elif m == 3:
                chiavi.append(b[w[0]:w[1]].decode())
            elif m == 4:
                valori.append(_valore(b, *w))
            elif m == 5:
                estensione = w
        if nome not in livelli:
            continue
        scala = LATO / estensione
        lista = esito.setdefault(nome, [])
        for e in elementi:
            etichette, comandi = [], []
            for m, w in _campi(b, *e):
                if m == 2:
                    etichette = _numeri(b, *w)
                elif m == 4:
                    comandi = _numeri(b, *w)
            forme = _forme(comandi)
            if scala != 1:
                forme = [[(round(x * scala), round(y * scala)) for x, y in f] for f in forme]
            lista.append(({chiavi[k]: valori[w] for k, w in zip(etichette[::2], etichette[1::2])}, forme))
    return esito


# --- Dal disegno alla rete ----------------------------------------------------------

def _ritaglia(punti: list, lato: int = LATO) -> list[list]:
    """Pezzi dentro il riquadro: il margine è ripetuto in quello accanto."""
    if all(0 <= x <= lato and 0 <= y <= lato for x, y in punti):
        return [punti]
    pezzi, attuale = [], []
    for (x0, y0), (x1, y1) in zip(punti, punti[1:]):
        dx, dy, a, b = x1 - x0, y1 - y0, 0.0, 1.0
        for p, q in ((-dx, x0), (dx, lato - x0), (-dy, y0), (dy, lato - y0)):
            if p == 0:
                if q < 0:
                    a, b = 1.0, 0.0
            elif p < 0:
                a = max(a, q / p)
            else:
                b = min(b, q / p)
        if a >= b:
            if attuale:
                pezzi.append(attuale)
            attuale = []
            continue
        da = (x0, y0) if a == 0 else (round(x0 + a * dx), round(y0 + a * dy))
        fino = (x1, y1) if b == 1 else (round(x0 + b * dx), round(y0 + b * dy))
        if not attuale or attuale[-1] != da:
            if attuale:
                pezzi.append(attuale)
            attuale = [da]
        if fino != da:
            attuale.append(fino)
        if b < 1:
            pezzi.append(attuale)
            attuale = []
    if attuale:
        pezzi.append(attuale)
    return [p for p in pezzi if len(p) > 1]


def _attributi(p: dict) -> tuple[int, int, int] | None:
    """(tipo, fondo, segni) di una strada percorribile a piedi o in bici, None se non lo è."""
    classe, sotto = p.get("class"), p.get("subclass")
    tipo = SOTTOCLASSI.get(sotto) if classe == "path" else CLASSI.get(classe)
    if tipo is None or p.get("indoor") or p.get("service") in ("driveway", "parking_aisle", "drive-through", "emergency_access"):
        return None
    si, no = ("yes", "designated", "permissive", "official"), ("no", "private")
    piedi, bici = p.get("foot"), p.get("bicycle")
    chiusa, segni = p.get("access") in ("no", "private", False), 0
    if piedi in no or (chiusa and piedi not in si):
        segni |= NO_PIEDI
    if bici in no or bici == "dismount" or (chiusa and bici not in si):
        segni |= NO_BICI
    if segni & NO_PIEDI and segni & NO_BICI:
        return None
    if bici in si:
        segni |= BICI_SI
    if p.get("oneway") in (1, -1):
        segni |= SENSO_UNICO
    segni |= {"bridge": PONTE, "tunnel": GALLERIA}.get(p.get("brunnel"), 0)
    scala = str(p.get("mtb_scale") or "")[:1]
    if scala.isdigit() and int(scala) >= 3:
        segni |= DIFFICILE
    return tipo, {"paved": PAVIMENTATO, "unpaved": STERRATO}.get(p.get("surface"), NON_INDICATO), segni


CASELLA = 96
VICINO = 3  # unità: poco più di un metro


def annoda(linee: list[tuple[list, object, tuple]]) -> list[tuple[list, tuple]]:
    """Divide le linee (punti, piano, attributi) a ogni incrocio.

    Nei riquadri le linee uguali sono unite e semplificate, quindi un incrocio può non avere un vertice comune.
    Ponti e gallerie, su un altro piano, si collegano solo alle estremità.
    """
    griglia = defaultdict(list)
    for i, (punti, _, _) in enumerate(linee):
        for j, ((x0, y0), (x1, y1)) in enumerate(zip(punti, punti[1:])):
            passi = max(abs(x1 - x0), abs(y1 - y0)) // (CASELLA // 2) + 1
            for c in {(int(x0 + (x1 - x0) * k / passi) // CASELLA, int(y0 + (y1 - y0) * k / passi) // CASELLA) for k in range(passi + 1)}:
                griglia[c].append((i, j))
    aggiunte = defaultdict(list)

    for i, (punti, piano, _) in enumerate(linee):
        for x, y in (punti[0], punti[-1]):
            visti = set()
            for cx in {(x - VICINO) // CASELLA, (x + VICINO) // CASELLA}:
                for cy in {(y - VICINO) // CASELLA, (y + VICINO) // CASELLA}:
                    for k, j in griglia.get((cx, cy), ()):
                        if k == i or linee[k][1] != piano or (k, j) in visti:
                            continue
                        visti.add((k, j))
                        (ax, ay), (bx, by) = linee[k][0][j], linee[k][0][j + 1]
                        if (x, y) in ((ax, ay), (bx, by)):
                            continue
                        dx, dy = bx - ax, by - ay
                        t = min(1, max(0, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy)))
                        if (ax + t * dx - x) ** 2 + (ay + t * dy - y) ** 2 <= VICINO**2:
                            aggiunte[k, j].append((t, (x, y)))

    visti = set()
    for voci in griglia.values():
        for a in range(len(voci) - 1):
            i, j = voci[a]
            (ax, ay), (bx, by) = linee[i][0][j], linee[i][0][j + 1]
            for b in range(a + 1, len(voci)):
                k, m = voci[b]
                if i == k or linee[i][1] != linee[k][1]:
                    continue
                (cx, cy), (ex, ey) = linee[k][0][m], linee[k][0][m + 1]
                if max(ax, bx) < min(cx, ex) or max(cx, ex) < min(ax, bx) or max(ay, by) < min(cy, ey) or max(cy, ey) < min(ay, by):
                    continue
                rx, ry, sx, sy = bx - ax, by - ay, ex - cx, ey - cy
                det = rx * sy - ry * sx
                if not det:
                    continue
                t, u = ((cx - ax) * sy - (cy - ay) * sx) / det, ((cx - ax) * ry - (cy - ay) * rx) / det
                if 0 <= t <= 1 and 0 <= u <= 1 and (i, j, k, m) not in visti:
                    visti.add((i, j, k, m))
                    p = (round(ax + t * rx), round(ay + t * ry))
                    aggiunte[i, j].append((t, p))
                    aggiunte[k, m].append((u, p))

    complete = []
    for i, (punti, piano, attributi) in enumerate(linee):
        nuovi = [punti[0]]
        for j in range(len(punti) - 1):
            for _, p in sorted(aggiunte.get((i, j), ())):
                if p != nuovi[-1]:
                    nuovi.append(p)
            if punti[j + 1] != nuovi[-1]:
                nuovi.append(punti[j + 1])
        complete.append((nuovi, piano, attributi))
    passaggi, estremi = defaultdict(int), set()
    for punti, piano, _ in complete:
        estremi.update((punti[0], punti[-1]))
        for p in punti:
            passaggi[piano, p] += 1
    tratti = []
    for punti, piano, attributi in complete:
        inizio = 0
        for i in range(1, len(punti)):
            if i == len(punti) - 1 or punti[i] in estremi or passaggi[piano, punti[i]] > 1:
                if i > inizio:
                    tratti.append((punti[inizio:i + 1], attributi))
                inizio = i
    return tratti


def _riempi(griglia: bytearray, anelli: list, segno: int) -> None:
    """Colora le caselle con il centro dentro il poligono; gli anelli interni restano vuoti."""
    passo = LATO / GRANA
    lati = [(a, b) for anello in anelli for a, b in zip(anello, anello[1:]) if a[1] != b[1]]
    tagli = defaultdict(list)
    for (x0, y0), (x1, y1) in lati:
        if y0 > y1:
            x0, y0, x1, y1 = x1, y1, x0, y0
        for r in range(max(0, math.ceil(y0 / passo - 0.5)), min(GRANA, math.ceil(y1 / passo - 0.5))):
            tagli[r].append(x0 + (x1 - x0) * ((r + 0.5) * passo - y0) / (y1 - y0))
    for r, xs in tagli.items():
        xs.sort()
        for a, b in zip(xs[::2], xs[1::2]):
            for c in range(max(0, math.ceil(a / passo - 0.5)), min(GRANA, math.ceil(b / passo - 0.5))):
                griglia[r * GRANA + c] |= segno


def _terreno(livelli: dict) -> bytearray:
    griglia = bytearray(GRANA * GRANA)
    for livello, segno, classi in (("landcover", VERDE, ("wood", "grass", "wetland")), ("park", VERDE, None), ("landuse", ABITATO, ("residential", "industrial", "commercial", "retail", "suburb", "quarter", "neighbourhood"))):
        for p, forme in livelli.get(livello, ()):
            # I campi coltivati non contano come verde: boschi, prati, zone umide e parchi sì.
            if classi is None or p.get("class") in classi:
                _riempi(griglia, forme, segno)
    acqua = bytearray(GRANA * GRANA)
    for p, forme in livelli.get("water", ()):
        if p.get("class") != "swimming_pool" and p.get("brunnel") != "tunnel":
            _riempi(acqua, forme, 1)
    passo = LATO / GRANA
    for p, forme in livelli.get("waterway", ()):
        if p.get("class") in ("river", "canal", "stream") and p.get("brunnel") != "tunnel":
            for f in forme:
                for (x0, y0), (x1, y1) in zip(f, f[1:]):
                    n = int(max(abs(x1 - x0), abs(y1 - y0)) / passo) + 1
                    for k in range(n + 1):
                        c, r = int((x0 + (x1 - x0) * k / n) // passo), int((y0 + (y1 - y0) * k / n) // passo)
                        if 0 <= c < GRANA and 0 <= r < GRANA:
                            acqua[r * GRANA + c] = 1
    for i, si in enumerate(acqua):
        if si:
            r, c = divmod(i, GRANA)
            for rr in range(max(0, r - 1), min(GRANA, r + 2)):
                for cc in range(max(0, c - 1), min(GRANA, c + 2)):
                    griglia[rr * GRANA + cc] |= ACQUA
    return griglia


LUOGHI_POI = {("railway", "station"): "stazione", ("railway", "halt"): "stazione", ("attraction", "viewpoint"): "belvedere",
              ("park", "park"): "parco", ("castle", "castle"): "castello", ("castle", "ruins"): "castello"}
LUOGHI_ABITATI = ("town", "village", "suburb", "quarter", "neighbourhood", "hamlet", "isolated_dwelling")


def _nome(p: dict) -> str | None:
    return p.get("name:it") or p.get("name") or p.get("name:latin")


def rete_del_riquadro(b: bytes) -> dict:
    """Tratti e luoghi di un riquadro, pronti da salvare."""
    livelli = leggi_riquadro(b, {"transportation", "transportation_name", "landcover", "landuse", "park", "water", "waterway", "place", "poi", "mountain_peak"})
    linee = []
    for p, forme in livelli.get("transportation", ()):
        attributi = _attributi(p)
        if attributi is None:
            continue
        piano = (p.get("brunnel") if p.get("brunnel") in ("bridge", "tunnel") else None, p.get("layer") or 0)
        for f in forme:
            f = [q for i, q in enumerate(f) if not i or q != f[i - 1]]
            if len(f) < 2 or (len(f) > 3 and f[0] == f[-1] and attributi[0] == PIAZZA):
                continue  # le piazze disegnate come aree non sono strade
            if p.get("oneway") == -1:
                f.reverse()
            linee += [(pezzo, piano, attributi) for pezzo in _ritaglia(f)]
    nomi, vie = [], {}
    for p, forme in livelli.get("transportation_name", ()):
        nome = _nome(p)
        if not nome:
            continue
        if nome not in vie:
            vie[nome] = len(nomi)
            nomi.append(nome)
    vicinanze = {}
    for p, forme in livelli.get("transportation_name", ()):
        for f in forme if _nome(p) else ():
            for (x0, y0), (x1, y1) in zip(f, f[1:]):
                n = int(max(abs(x1 - x0), abs(y1 - y0)) / 16) + 1
                for k in range(n + 1):
                    vicinanze.setdefault((round(x0 + (x1 - x0) * k / n) >> 4, round(y0 + (y1 - y0) * k / n) >> 4), vie[_nome(p)])
    griglia, passo, tratti = _terreno(livelli), LATO // GRANA, []
    for punti, (tipo, fondo, segni) in annoda(linee):
        conta, totale, votati = [0, 0, 0], 0, defaultdict(int)
        for (x0, y0), (x1, y1) in zip(punti, punti[1:]):
            n = int(math.hypot(x1 - x0, y1 - y0) / 48) + 1
            for k in range(n):
                x, y = x0 + (x1 - x0) * (k + 0.5) / n, y0 + (y1 - y0) * (k + 0.5) / n
                v = griglia[min(GRANA - 1, int(y) // passo) * GRANA + min(GRANA - 1, int(x) // passo)]
                totale += 1
                for i in range(3):
                    conta[i] += v >> i & 1
                for d in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
                    nome = vicinanze.get(((int(x) >> 4) + d[0], (int(y) >> 4) + d[1]))
                    if nome is not None:
                        votati[nome] += 1
                        break
        nome = max(votati, key=votati.get) if votati else None
        if nome is not None and votati[nome] < totale / 2:
            nome = None
        tratti.append([[v for p in punti for v in p], tipo, fondo, segni, *(round(c / totale, 2) for c in conta), nome])
    luoghi = []
    for livello, tipo in (("place", None), ("poi", None), ("mountain_peak", "cima")):
        for p, forme in livelli.get(livello, ()):
            nome = _nome(p)
            if livello == "place":
                tipo = p.get("class") if p.get("class") in LUOGHI_ABITATI else None
            elif livello == "poi":
                tipo = LUOGHI_POI.get((p.get("class"), p.get("subclass")))
            if not tipo or not forme or not (nome or tipo == "belvedere"):
                continue
            x, y = forme[0][0]
            if 0 <= x < LATO and 0 <= y < LATO:
                luoghi.append([tipo, nome, x, y, p.get("ele")])
    return {"tratti": tratti, "nomi": nomi, "luoghi": luoghi}


# --- Quote ----------------------------------------------------------------------------

def leggi_png(b: bytes) -> tuple[int, int, int, bytearray]:
    """(larghezza, altezza, canali, byte) di un PNG a 8 bit senza interlacciamento."""
    if b[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("non è un PNG")
    i, dati, w, h, canali = 8, b"", 0, 0, 0
    while i < len(b):
        n, tipo = struct.unpack_from(">I4s", b, i)
        corpo = b[i + 8:i + 8 + n]
        i += n + 12
        if tipo == b"IHDR":
            w, h, bit, colore, _, _, intreccio = struct.unpack(">IIBBBBB", corpo)
            canali = {2: 3, 6: 4}.get(colore, 0)
            if bit != 8 or not canali or intreccio:
                raise ValueError(tr("PNG non previsto"))
        elif tipo == b"IDAT":
            dati += corpo
    grezzi, riga = zlib.decompress(dati), w * canali
    esito, prima = bytearray(), bytearray(riga)
    for r in range(h):
        filtro, q = grezzi[r * (riga + 1)], bytearray(grezzi[r * (riga + 1) + 1:(r + 1) * (riga + 1)])
        if filtro == 1:
            for x in range(canali, riga):
                q[x] = (q[x] + q[x - canali]) & 255
        elif filtro == 2:
            q = bytearray([(a + c) & 255 for a, c in zip(q, prima)])
        elif filtro == 3:
            for x in range(riga):
                q[x] = (q[x] + ((q[x - canali] if x >= canali else 0) + prima[x]) // 2) & 255
        elif filtro == 4:
            for x in range(riga):
                a, c = (q[x - canali], prima[x - canali]) if x >= canali else (0, 0)
                s = prima[x]
                pa, pb, pc = abs(s - c), abs(a - c), abs(a + s - 2 * c)
                q[x] = (q[x] + (a if pa <= pb and pa <= pc else s if pb <= pc else c)) & 255
        esito += q
        prima = q
    return w, h, canali, esito


def quote_del_riquadro(b: bytes) -> bytes:
    """Quote in quarti di metro, 256 x 256."""
    w, h, c, p = leggi_png(b)
    if (w, h) != (256, 256):
        raise ValueError(tr("riquadro delle quote non previsto"))
    return array("h", [max(-8000, round((p[i] * 256 + p[i + 1] + p[i + 2] / 256 - 32768) * 4)) for i in range(0, len(p), c)]).tobytes()


# --- Magazzino locale -------------------------------------------------------------------

_lucchetto = threading.Lock()
_indirizzo: tuple[float, str] | None = None
INTESTAZIONI = {"User-Agent": "app-allenamenti-locale/1.0"}
SENZA_RETE = "Per cercare percorsi nuovi serve internet: la prima volta l'app scarica le strade della zona."


def _db() -> sqlite3.Connection:
    archivio.DATI.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(archivio.DATI / "mappe.db", timeout=30)
    db.execute("CREATE TABLE IF NOT EXISTS riquadri (tipo TEXT, x INTEGER, y INTEGER, versione INTEGER, dati BLOB, quando REAL, PRIMARY KEY (tipo, x, y))")
    return db


def _scarica(sessione: requests.Session, indirizzo: str) -> bytes | None:
    for tentativo in range(3):
        try:
            r = sessione.get(indirizzo, timeout=25, headers=INTESTAZIONI)
            if r.status_code in (204, 404):
                return None  # mare aperto o zona senza dati
            if r.status_code == 200:
                return r.content
            if r.status_code not in (429, 500, 502, 503, 504):
                raise ErroreApp(tr("Il servizio delle mappe ha risposto con un errore ({}). Riprova più tardi.", r.status_code))
        except requests.RequestException:
            if tentativo == 2:
                raise ErroreApp(SENZA_RETE) from None
        time.sleep(1.5 * (tentativo + 1))
    raise ErroreApp(tr("Il servizio delle mappe è troppo occupato. Riprova tra qualche minuto."))


def _modello(sessione: requests.Session) -> str:
    """L'indirizzo dei riquadri cambia a ogni aggiornamento della mappa: si legge dall'indice."""
    global _indirizzo
    if _indirizzo is None or time.time() - _indirizzo[0] > 3600:
        try:
            modello = json.loads(_scarica(sessione, INDICE) or b"{}")["tiles"][0]
        except (ValueError, KeyError, IndexError):
            raise ErroreApp(tr("Il servizio delle mappe ha risposto in modo inatteso. Riprova più tardi.")) from None
        if not modello.startswith("https://tiles.openfreemap.org/"):
            raise ErroreApp(tr("Il servizio delle mappe ha cambiato indirizzo: serve un aggiornamento dell'app."))
        _indirizzo = (time.time(), modello)
    return _indirizzo[1]


def riquadri(tipo: str, quali: list[tuple[int, int]], avanti: Callable[[int, int], None] | None = None) -> dict[tuple[int, int], bytes]:
    """Riquadri già elaborati («strade» o «quote»); quelli mancanti si scaricano, al massimo quattro alla volta."""
    db, esito, scaduti = _db(), {}, {}
    try:
        for q in quali:
            riga = db.execute("SELECT dati, quando FROM riquadri WHERE tipo = ? AND x = ? AND y = ? AND versione = ?", (tipo, *q, VERSIONE)).fetchone()
            if riga:
                (esito if tipo == "quote" or time.time() - riga[1] < SCADENZA else scaduti)[q] = riga[0]
        mancanti = [q for q in quali if q not in esito]
        if mancanti:
            with requests.Session() as sessione, ThreadPoolExecutor(4) as squadra:
                try:
                    if tipo == "strade":
                        modello = _modello(sessione)
                        prendi = lambda q: _scarica(sessione, modello.format(z=ZOOM, x=q[0], y=q[1]))  # noqa: E731
                    else:
                        prendi = lambda q: _scarica(sessione, f"{QUOTE}/{ZOOM_QUOTE}/{q[0]}/{q[1]}.png")  # noqa: E731
                    for i in range(0, len(mancanti), 8):
                        gruppo = mancanti[i:i + 8]
                        for q, b in zip(gruppo, squadra.map(prendi, gruppo)):
                            try:
                                dati = (zlib.compress(json.dumps(rete_del_riquadro(b), separators=(",", ":"), ensure_ascii=False).encode()) if tipo == "strade"
                                        else zlib.compress(quote_del_riquadro(b))) if b else b""
                            except (ValueError, IndexError, struct.error, zlib.error, EOFError, OSError):
                                raise ErroreApp(tr("Un riquadro di mappa non si legge. Riprova più tardi.")) from None
                            db.execute("INSERT OR REPLACE INTO riquadri VALUES (?, ?, ?, ?, ?, ?)", (tipo, *q, VERSIONE, dati, time.time()))
                            esito[q] = dati
                        db.commit()
                        if avanti:
                            avanti(min(len(mancanti), i + 8), len(mancanti))
                except ErroreApp:
                    # Una mappa vecchia è meglio di nessuna mappa, se c'è tutta.
                    if any(q not in esito and q not in scaduti for q in quali):
                        raise
                    esito = {**scaduti, **esito}
    finally:
        db.close()
    return esito


class Quote:
    """Quota del terreno in un punto (modello pubblico, un valore ogni 27 m circa in Italia)."""

    def __init__(self, limiti: tuple[float, float, float, float], avanti: Callable[[int, int], None] | None = None):
        lato = MONDO >> ZOOM_QUOTE
        x0, y0, x1, y1 = (int(v // lato) for v in limiti)
        quali = [(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]
        self._dati = {q: array("h", zlib.decompress(b)) for q, b in riquadri("quote", quali, avanti).items() if b}
        self._passo = lato / 256

    def _pixel(self, c: int, r: int) -> float | None:
        dati = self._dati.get((c >> 8, r >> 8))
        return None if dati is None else dati[(r & 255) * 256 + (c & 255)] / 4

    def __call__(self, x: float, y: float) -> float | None:
        c, r = x / self._passo - 0.5, y / self._passo - 0.5
        ic, ir = math.floor(c), math.floor(r)
        a, b, d, e = self._pixel(ic, ir), self._pixel(ic + 1, ir), self._pixel(ic, ir + 1), self._pixel(ic + 1, ir + 1)
        if a is None or b is None or d is None or e is None:
            return a
        fc, fr = c - ic, r - ir
        return (a * (1 - fc) + b * fc) * (1 - fr) + (d * (1 - fc) + e * fc) * fr


# --- La rete di una zona ------------------------------------------------------------------

class Rete:
    """Grafo delle strade: i tratti stanno in liste parallele, una voce per tratto."""

    def __init__(self) -> None:
        self.nodi: list[tuple[int, int]] = []
        self.da: list[int] = []
        self.a: list[int] = []
        self.punti: list[list[tuple[int, int]]] = []
        self.metri: list[float] = []
        self.tipo: list[int] = []
        self.fondo: list[int] = []
        self.segni: list[int] = []
        self.verde: list[float] = []
        self.acqua: list[float] = []
        self.abitato: list[float] = []
        self.nome: list[str | None] = []
        self.luoghi: list[tuple] = []  # (tipo, nome, x, y, quota)
        self.vicini: list[list[tuple[int, int]]] = []
        self._caselle: dict | None = None

    def nodi_vicini(self, x: float, y: float, raggio: float) -> list[tuple[float, int]]:
        """Nodi entro `raggio` unità, dal più vicino."""
        lato = 512
        if self._caselle is None:
            self._caselle = defaultdict(list)
            for i, (a, b) in enumerate(self.nodi):
                if self.vicini[i]:
                    self._caselle[a // lato, b // lato].append(i)
        trovati = []
        for cx in range(int((x - raggio) // lato), int((x + raggio) // lato) + 1):
            for cy in range(int((y - raggio) // lato), int((y + raggio) // lato) + 1):
                for i in self._caselle.get((cx, cy), ()):
                    d = math.hypot(self.nodi[i][0] - x, self.nodi[i][1] - y)
                    if d <= raggio:
                        trovati.append((d, i))
        return sorted(trovati)


def ammesso(tipo: int, segni: int, bici: bool) -> bool:
    if not bici:
        return not segni & NO_PIEDI
    if segni & NO_BICI or tipo in (SCALE, IPPOVIA):
        return False
    return tipo != PEDONALE or bool(segni & BICI_SI)


def componi(pezzi: dict[tuple[int, int], dict], bici: bool) -> Rete:
    """Unisce i riquadri, cuce i bordi e toglie i vicoli ciechi, che in un giro obbligano a tornare indietro."""
    g, indice, bordi, padre = Rete(), {}, defaultdict(list), []

    def nodo(p: tuple[int, int], q: tuple[int, int]) -> int:
        i = indice.get(p)
        if i is None:
            i = indice[p] = len(g.nodi)
            g.nodi.append(p)
            padre.append(i)
        for asse in (0, 1):
            if p[asse] % LATO == 0:
                bordi[asse, p[asse]].append((p[1 - asse], q, i))
        return i

    def capo(i: int) -> int:
        while padre[i] != i:
            padre[i] = padre[padre[i]]
            i = padre[i]
        return i

    for q, pezzo in pezzi.items():
        ox, oy = q[0] * LATO, q[1] * LATO
        for piatti, tipo, fondo, segni, verde, acqua, abitato, nome in pezzo["tratti"]:
            if not ammesso(tipo, segni, bici):
                continue
            punti = [(x + ox, y + oy) for x, y in zip(piatti[::2], piatti[1::2])]
            g.da.append(nodo(punti[0], q))
            g.a.append(nodo(punti[-1], q))
            g.punti.append(punti)
            g.metri.append(sum(math.dist(a, b) for a, b in zip(punti, punti[1:])) * metri_unita(punti[0][1]))
            for lista, v in ((g.tipo, tipo), (g.fondo, fondo), (g.segni, segni), (g.verde, verde), (g.acqua, acqua), (g.abitato, abitato),
                             (g.nome, None if nome is None else pezzo["nomi"][nome])):
                lista.append(v)
        g.luoghi += [(tipo, nome, x + ox, y + oy, quota) for tipo, nome, x, y, quota in pezzo["luoghi"]]
    for voci in bordi.values():
        voci.sort()
        for (p0, q0, i), (p1, q1, j) in zip(voci, voci[1:]):
            if q0 != q1 and p1 - p0 <= 4:
                padre[capo(i)] = capo(j)
    g.vicini = [[] for _ in g.nodi]
    for e in range(len(g.da)):
        a, b = g.da[e], g.a[e] = capo(g.da[e]), capo(g.a[e])
        if a != b or g.metri[e] > 60:
            g.vicini[a].append((b, e))
            g.vicini[b].append((a, e))
    pila = [i for i, v in enumerate(g.vicini) if len(v) == 1]
    while pila:
        i = pila.pop()
        if len(g.vicini[i]) != 1:
            continue
        j, e = g.vicini[i].pop()
        g.vicini[j] = [v for v in g.vicini[j] if v[1] != e]
        if len(g.vicini[j]) == 1:
            pila.append(j)
    if bici:
        for i, v in enumerate(g.vicini):
            g.vicini[i] = [(j, e) for j, e in v if not g.segni[e] & SENSO_UNICO or (g.da[e] == i and g.a[e] == j)]
    return g


_reti: dict[tuple, tuple[Rete, Quote]] = {}


def zona(lng: float, lat: float, raggio_m: float, bici: bool, avanti: Callable[[str, int, int], None] | None = None) -> tuple[Rete, Quote]:
    """Rete e quote entro `raggio_m` da un punto. Le ultime due zone restano in memoria."""
    x, y = unita(lng, lat)
    r = raggio_m / metri_unita(y)
    cerchio = [(cx, cy) for cx in range(int((x - r) // LATO), int((x + r) // LATO) + 1) for cy in range(int((y - r) // LATO), int((y + r) // LATO) + 1)
               if math.hypot(max(cx * LATO - x, 0, x - (cx + 1) * LATO), max(cy * LATO - y, 0, y - (cy + 1) * LATO)) <= r]
    chiave = (tuple(cerchio), bici)
    with _lucchetto:
        if chiave in _reti:
            return _reti[chiave]
        strade = riquadri("strade", cerchio, lambda n, t: avanti and avanti(tr("Scarico le strade della zona"), n, t))
        limiti = (min(c[0] for c in cerchio) * LATO, min(c[1] for c in cerchio) * LATO, (max(c[0] for c in cerchio) + 1) * LATO, (max(c[1] for c in cerchio) + 1) * LATO)
        quote = Quote(limiti, lambda n, t: avanti and avanti(tr("Scarico le quote"), n, t))
        if avanti:
            avanti(tr("Collego strade e sentieri"), 0, 0)
        rete = componi({q: json.loads(zlib.decompress(b)) for q, b in strade.items() if b}, bici)
        while len(_reti) > 1:
            del _reti[next(iter(_reti))]
        _reti[chiave] = (rete, quote)
        return rete, quote
