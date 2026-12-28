"""Riquadri di mappa FINTI per le prove senza internet: una città a scacchiera con un bosco, un fiume e una collina."""

from __future__ import annotations

import math
import struct
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import strade  # noqa: E402

LATO = strade.LATO
PASSO = 512  # unità tra due vie: circa 220 m


def _varint(n: int) -> bytes:
    esito = b""
    while n > 127:
        esito += bytes([n & 127 | 128])
        n >>= 7
    return esito + bytes([n])


def _campo(n: int, corpo: bytes) -> bytes:
    return _varint(n << 3 | 2) + _varint(len(corpo)) + corpo


def _comandi(forma: list, tipo: int) -> bytes:
    zig = lambda v: v << 1 if v >= 0 else -v * 2 - 1  # noqa: E731
    punti = forma[:-1] if tipo == 3 else forma
    numeri, x, y = [], 0, 0
    for i, (a, b) in enumerate(punti):
        if i == 0:
            numeri.append(1 << 3 | 1)
        elif i == 1:
            numeri.append((len(punti) - 1) << 3 | 2)
        numeri += [zig(a - x), zig(b - y)]
        x, y = a, b
    if tipo == 3:
        numeri.append(1 << 3 | 7)
    return b"".join(map(_varint, numeri))


def riquadro(livelli: dict[str, list[tuple[dict, int, list]]]) -> bytes:
    """Codifica {livello: [(proprietà, tipo 1 punto | 2 linea | 3 area, forma)]}."""
    tutto = b""
    for nome, elementi in livelli.items():
        chiavi, valori, corpo = [], [], b""
        for proprieta, tipo, forma in elementi:
            etichette = b""
            for k, v in proprieta.items():
                if k not in chiavi:
                    chiavi.append(k)
                if v not in valori:
                    valori.append(v)
                etichette += _varint(chiavi.index(k)) + _varint(valori.index(v))
            corpo += _campo(2, _campo(2, etichette) + _varint(3 << 3) + _varint(tipo) + _campo(4, _comandi(forma, tipo)))
        for k in chiavi:
            corpo += _campo(3, k.encode())
        for v in valori:
            corpo += _campo(4, _campo(1, v.encode()) if isinstance(v, str) else _varint(6 << 3) + _varint(v << 1 if v >= 0 else -v * 2 - 1))
        tutto += _campo(3, _varint(15 << 3) + _varint(2) + _campo(1, nome.encode()) + corpo + _varint(5 << 3) + _varint(LATO))
    return tutto


def citta(x: int, y: int) -> bytes:
    """Vie ogni 512 unità, come linee intere: gli incroci non hanno vertici comuni, come nei riquadri veri."""
    strade_, m = [], 64  # m: margine ripetuto nel riquadro accanto
    dispari = (x + y) % 2 == 1
    for i in range(LATO // PASSO):
        v = i * PASSO + PASSO // 2
        if dispari:
            verticale, orizzontale = ({"class": "path", "subclass": "path"}, {"class": "track", "surface": "unpaved"})
        else:
            verticale = {"class": "secondary", "surface": "paved"} if i == 4 else {"class": "minor", "surface": "paved"}
            orizzontale = {"class": "minor"} if i % 3 else {"class": "path", "subclass": "cycleway", "surface": "paved"}
        strade_ += [(verticale, 2, [(v, -m), (v, LATO + m)]), (orizzontale, 2, [(-m, v), (LATO + m, v)])]
    strade_ += [({"class": "motorway"}, 2, [(-m, 100), (LATO + m, 3900)]), ({"class": "service", "service": "driveway"}, 2, [(300, 300), (400, 300)]),
                ({"class": "rail", "subclass": "rail"}, 2, [(0, 1000), (LATO, 1000)])]
    livelli = {
        "transportation": strade_,
        "transportation_name": [({"class": "minor", "name": f"Via {x % 100}-{i}"}, 2, [(i * PASSO + PASSO // 2, -m), (i * PASSO + PASSO // 2, LATO + m)]) for i in range(8)],
        "place": [({"class": "suburb", "name": f"Quartiere {x % 100}.{y % 100}"}, 1, [(2048, 2048)])],
    }
    if dispari:
        livelli["landcover"] = [({"class": "wood"}, 3, [(-m, -m), (LATO + m, -m), (LATO + m, LATO + m), (-m, LATO + m), (-m, -m)])]
        livelli["mountain_peak"] = [({"class": "peak", "name": f"Monte {x % 100}.{y % 100}", "ele": 320}, 1, [(2300, 2300)])]
    else:
        livelli["landuse"] = [({"class": "residential"}, 3, [(0, 0), (LATO, 0), (LATO, LATO), (0, LATO), (0, 0)])]
        livelli["waterway"] = [({"class": "river", "name": "Fiume"}, 2, [(0, 3000), (LATO, 3000)])]
        livelli["poi"] = [({"class": "railway", "subclass": "station", "name": f"Stazione {x % 100}.{y % 100}"}, 1, [(3000, 1000)]),
                          ({"class": "attraction", "subclass": "viewpoint"}, 1, [(800, 800)])]
    return riquadro(livelli)


def altezza(x: float, y: float) -> float:
    return 100 + 60 * math.sin(x / 5000) * math.cos(y / 6100)


def quote(x: int, y: int) -> bytes:
    """PNG delle quote, nella codifica Terrarium."""
    lato = strade.MONDO >> strade.ZOOM_QUOTE
    righe = b""
    for r in range(256):
        righe += b"\0"
        for c in range(256):
            v = round((altezza((x + (c + 0.5) / 256) * lato, (y + (r + 0.5) / 256) * lato) + 32768) * 256)
            righe += bytes((v >> 16, v >> 8 & 255, v & 255))
    pezzo = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))  # noqa: E731
    return b"\x89PNG\r\n\x1a\n" + pezzo(b"IHDR", struct.pack(">IIBBBBB", 256, 256, 8, 2, 0, 0, 0)) + pezzo(b"IDAT", zlib.compress(righe)) + pezzo(b"IEND", b"")


def scarica(_sessione, indirizzo: str) -> bytes:
    """Prende il posto di strade._scarica."""
    if indirizzo == strade.INDICE:
        return b'{"tiles": ["https://tiles.openfreemap.org/prova/{z}/{x}/{y}.pbf"]}'
    x, y = (int(p.split(".")[0]) for p in indirizzo.split("/")[-2:])
    return citta(x, y) if indirizzo.endswith(".pbf") else quote(x, y)
