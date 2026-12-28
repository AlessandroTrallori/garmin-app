"""Legge il file originale di un'attività (ZIP con dentro un FIT) e ne ricava flussi e giri."""

from __future__ import annotations

import io
import zipfile
from datetime import datetime, timedelta

from garmin_fit_sdk import Decoder, Stream

from lingua import tr

MAX_ZIP = 64 * 1024 * 1024
MAX_FIT = 40 * 1024 * 1024
MAX_FILE_NELLO_ZIP = 100
GRADI = 180 / 2**31  # da semicircles
# Il FIT conta i cicli di una gamba sola: per i passi si raddoppia.
A_PIEDI = {"running", "walking", "hiking", "transition"}
FLUSSI = ("dist", "lat", "lng", "quota", "fc", "cadenza", "potenza", "velocita", "temperatura")


class FileIlleggibile(Exception):
    """Il file non è uno ZIP/FIT valido o supera i limiti."""


class ZipIlleggibile(FileIlleggibile):
    """È rovinato lo ZIP: conviene riscaricarlo."""


def leggi(contenuto: bytes) -> dict | None:
    """Restituisce {"flussi", "giri"}, oppure None se non c'è nessuna registrazione."""
    fit = _estrai(contenuto)
    if fit is None:
        return None
    try:
        messaggi, errori = Decoder(Stream.from_byte_array(bytearray(fit))).read(enable_crc_check=False)
        punti = _punti(messaggi.get("record_mesgs", []))
        # Un file troncato (orologio scarico) resta utile per la parte leggibile.
        if not punti:
            if errori:
                raise FileIlleggibile(tr("FIT non valido"))
            return None
        return _converti(messaggi, punti)
    except FileIlleggibile:
        raise
    except Exception as errore:
        raise FileIlleggibile(tr("FIT non valido ({})", type(errore).__name__)) from None


def _estrai(contenuto: bytes) -> bytes | None:
    """Il FIT più grande dentro lo ZIP, letto in memoria e con un tetto alla dimensione."""
    if len(contenuto) > MAX_ZIP:
        raise FileIlleggibile(tr("File troppo grande"))
    if contenuto[8:12] == b".FIT":
        return contenuto
    try:
        with zipfile.ZipFile(io.BytesIO(contenuto)) as archivio_zip:
            voci = archivio_zip.infolist()
            if len(voci) > MAX_FILE_NELLO_ZIP:
                raise FileIlleggibile(tr("Troppi file nello ZIP"))
            voci = [v for v in voci if v.filename.lower().endswith(".fit")]
            if not voci:
                return None
            voce = max(voci, key=lambda v: v.file_size)
            if voce.file_size > MAX_FIT:
                raise FileIlleggibile(tr("File troppo grande"))
            with archivio_zip.open(voce) as file:
                dati = file.read(MAX_FIT + 1)  # la dimensione dichiarata può essere falsa
    except FileIlleggibile:
        raise
    except Exception as errore:
        raise ZipIlleggibile(tr("ZIP non valido ({})", type(errore).__name__)) from None
    if len(dati) > MAX_FIT:
        raise FileIlleggibile(tr("File troppo grande"))
    return dati


def _punti(registrazioni: list[dict]) -> list[tuple[datetime, dict]]:
    """Registrazioni in ordine di tempo, una sola per istante."""
    per_istante: dict[datetime, dict] = {}
    for r in registrazioni:
        istante = r.get("timestamp")
        if isinstance(istante, datetime):
            per_istante.setdefault(istante, {}).update({k: v for k, v in r.items() if v is not None})
    if not per_istante:
        return []
    istanti = sorted(per_istante)
    # Un orologio non ancora regolato può scrivere i primi punti con una data di anni prima.
    centro = istanti[len(istanti) // 2]
    return [(i, per_istante[i]) for i in istanti if abs(i - centro) <= timedelta(days=5)]


def _numero(valore: object, minimo: float, massimo: float) -> float | None:
    if isinstance(valore, bool) or not isinstance(valore, (int, float)):
        return None
    return valore if minimo <= valore <= massimo else None


def _primo(messaggio: dict, nomi: tuple[str, ...], minimo: float, massimo: float) -> float | None:
    for nome in nomi:
        valore = _numero(messaggio.get(nome), minimo, massimo)
        if valore is not None:
            return valore
    return None


def _tondo(valore: float | None, cifre: int = 0) -> float | None:
    if valore is None:
        return None
    valore = round(valore, cifre)
    return int(valore) if valore == int(valore) else valore


def _cadenza(valore: object, frazione: object, sport: str | None) -> float | None:
    intera = _numero(valore, 0, 254)
    if intera is None:
        return None
    totale = intera + (_numero(frazione, 0, 1) or 0)
    return _tondo(totale * (2 if sport in A_PIEDI else 1), 1)


def _sessioni(messaggi: dict) -> list[tuple[datetime | None, str | None]]:
    """Inizio e sport di ogni parte: più di una nel multisport."""
    trovate = [
        (s["start_time"], s.get("sport"))
        for s in messaggi.get("session_mesgs", [])
        if isinstance(s.get("start_time"), datetime)
    ]
    if trovate:
        return sorted(trovate, key=lambda s: s[0])
    for m in [*messaggi.get("sport_mesgs", []), *messaggi.get("lap_mesgs", [])]:
        if m.get("sport"):
            return [(None, m["sport"])]
    return [(None, None)]


def _converti(messaggi: dict, punti: list[tuple[datetime, dict]]) -> dict:
    zero = punti[0][0]
    sessioni = _sessioni(messaggi)
    flussi: dict[str, list] = {"t": [], **{nome: [] for nome in FLUSSI}}
    parte, base, ultima_dist = 0, 0.0, 0.0
    nuova_parte = False
    for istante, r in punti:
        while parte + 1 < len(sessioni) and istante >= sessioni[parte + 1][0]:
            parte, nuova_parte = parte + 1, True
        dist = _numero(r.get("distance"), 0, 1e7)
        if dist is not None:
            # Nel multisport la distanza può ripartire da zero a ogni parte.
            if nuova_parte and dist + base < ultima_dist:
                base = ultima_dist
            nuova_parte = False
            ultima_dist = dist = dist + base

        lat, lng = _numero(r.get("position_lat"), -(2**30), 2**30), _numero(r.get("position_long"), -(2**31), 2**31)
        if lat is None or lng is None or (lat == 0 and lng == 0):
            lat = lng = None
        valori = {
            "dist": _tondo(dist, 2),
            "lat": None if lat is None else round(lat * GRADI, 6),
            "lng": None if lng is None else round(lng * GRADI, 6),
            "quota": _tondo(_primo(r, ("enhanced_altitude", "altitude"), -499, 12000), 1),
            "fc": _numero(r.get("heart_rate"), 20, 250),
            "cadenza": _cadenza(r.get("cadence"), r.get("fractional_cadence"), sessioni[parte][1]),
            "potenza": _numero(r.get("power"), 0, 5000),
            "velocita": _tondo(_primo(r, ("enhanced_speed", "speed"), 0, 150), 3),
            "temperatura": _numero(r.get("temperature"), -60, 80),
        }
        flussi["t"].append(_tondo((istante - zero).total_seconds(), 1))
        for nome, valore in valori.items():
            flussi[nome].append(valore)
    return {
        "flussi": {n: v for n, v in flussi.items() if n == "t" or any(x is not None for x in v)},
        "giri": _giri(messaggi.get("lap_mesgs", []), zero, sessioni),
    }


def _giri(messaggi: list[dict], zero: datetime, sessioni: list) -> list[dict]:
    giri = []
    for m in messaggi:
        tempo = _primo(m, ("total_timer_time", "total_elapsed_time"), 0.001, 1e6)
        if tempo is None:
            continue
        inizio = m.get("start_time")
        if not isinstance(inizio, datetime):
            fine = m.get("timestamp")
            if not isinstance(fine, datetime):
                continue
            inizio = fine - timedelta(seconds=_numero(m.get("total_elapsed_time"), 0, 1e6) or tempo)
        inizio_s = (inizio - zero).total_seconds()
        if abs(inizio_s) > 5 * 86400:
            continue
        sport = m.get("sport") or next((s for da, s in reversed(sessioni) if da is None or da <= inizio), None)
        distanza = _numero(m.get("total_distance"), 0, 1e7)
        velocita = _primo(m, ("enhanced_avg_speed", "avg_speed"), 0, 150)
        if velocita is None and distanza:
            velocita = distanza / tempo
        giri.append({
            "inizio_s": _tondo(max(0.0, inizio_s), 1),
            "tempo_s": _tondo(tempo, 1),
            "distanza_m": _tondo(distanza, 2),
            "fc_media": _numero(m.get("avg_heart_rate"), 20, 250),
            "fc_max": _numero(m.get("max_heart_rate"), 20, 250),
            "velocita_ms": _tondo(velocita, 3),
            "cadenza": _cadenza(m.get("avg_cadence"), m.get("avg_fractional_cadence"), sport),
            "potenza_w": _numero(m.get("avg_power"), 0, 5000),
            "dislivello_m": _numero(m.get("total_ascent"), 0, 30000),
        })
    giri.sort(key=lambda g: g["inizio_s"])
    return [{"n": n, **g} for n, g in enumerate(giri, 1)]
