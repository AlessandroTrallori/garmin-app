"""Le sedute del coach come file di allenamento Garmin (FIT), e la copia sull'orologio collegato con il cavo.

La Personal API di Garmin è in sola lettura: da lì non si può mandare niente. La strada aperta è il file di
allenamento nella cartella GARMIN/NewFiles dell'orologio, che lo importa da solo quando si stacca il cavo.
"""

from __future__ import annotations

import logging
import os
import re
import sys
import unicodedata
import zlib
from datetime import date, datetime, timezone
from pathlib import Path

from garmin_fit_sdk import Encoder, Profile

import mtp
import sedute
from archivio import ErroreApp
from lingua import tr

MESG = Profile["mesg_num"]
SPORT = {"corsa": ("running", "generic"), "bici": ("cycling", "generic"), "nuoto": ("swimming", "lap_swimming"),
         "cammino": ("walking", "generic"), "forza": ("training", "strength_training")}
FASE = {"riscaldamento": "warmup", "avvio molto facile": "warmup", "defaticamento": "cooldown", "recupero piano": "recovery"}
# Qui il battito parte basso o scende in ritardo: un limite farebbe solo suonare l'orologio.
SENZA_LIMITI = set(FASE)
# Tratti così brevi che il battito arriva quando sono finiti: vale lo sforzo, come dice la scheda.
BREVI = ("brevi", "salite", "vasche")
CATEGORIA = {"squat": "squat", "affondo": "lunge", "stacco": "deadlift", "ponte": "hip_raise", "spinta": "bench_press", "tirata": "row", "sopra": "shoulder_press",
             "trazione": "pull_up", "polpacci": "calf_raise", "plank": "plank", "laterale": "plank", "coleottero": "core"}
GRUPPO = {nome: "push_up" if nome.startswith("Piegamenti") else CATEGORIA[schema] for schema, modi in sedute.ESERCIZI.items() for nome, _ in modi.values()}
SEGNI = str.maketrans({"×": "x", "–": "-", "—": "-", "’": "'", "«": '"', "»": '"', "\u00a0": " "})


def _testo(t: str, massimo: int) -> str:
    """Testo che ogni orologio sa mostrare, tagliato a byte interi: i segni tipografici diventano semplici."""
    t = t.translate(SEGNI)
    while len(t.encode()) > massimo:
        t = t[:-1]
    return t.rstrip(" ,.")


# --- I passi ----------------------------------------------------------------------------------------

def _limiti(b: dict, s: dict, zone: list | None) -> tuple[int, int] | None:
    """Battiti minimo e massimo del passo; None = nessun limite sull'orologio, resta lo sforzo scritto."""
    if s["sport"] == "nuoto" or b["testo"] in SENZA_LIMITI or b["zona"] is None:
        return None
    if s.get("formato") in ("prova", "test_soglia"):  # sforzo massimo: il battito è ciò che si misura: un limite lo falserebbe
        return None
    if b["zona"] >= 3 and s.get("zona"):
        if s.get("formato") in BREVI:
            return None
        da, a = s["zona"]["fc_da"], s["zona"]["fc_a"]
        # Nel progressivo il primo tratto è una zona più giù di quella della seduta.
        if b["zona"] < s["zona"]["da"]:
            z = next((z for z in zone or [] if z["zona"] == b["zona"]), None)
            da, a = (z["da"], z["a"]) if z else (None, None)
    else:
        # Nei tratti facili conta non andare troppo forte: il minimo è l'inizio della zona 1.
        prima, z = (next((z for z in zone or [] if z["zona"] == k), None) for k in (1, b["zona"]))
        da, a = (prima["da"], z["a"]) if prima and z else (None, None)
    return (round(da), round(a)) if da and a and a > da else None


def _passo(testo: str, durata_s: int | None, limiti: tuple[int, int] | None = None, intensita: str = "active", note: str | None = None, gruppo: str | None = None) -> dict:
    p = {"wkt_step_name": _testo(testo, 48), "duration_type": "time" if durata_s else "open", "duration_value": durata_s * 1000 if durata_s else 0, "intensity": intensita}
    # I battiti si scrivono con 100 in più: sotto, il formato li legge come percentuali della massima.
    p |= {"target_type": "heart_rate", "target_value": 0, "custom_target_value_low": limiti[0] + 100, "custom_target_value_high": limiti[1] + 100} if limiti else {"target_type": "open", "target_value": 0}
    if note:
        p["notes"] = _testo(note, 200)
    if gruppo:
        p["exercise_category"] = gruppo
    return p


def _ripetizione(da: int, volte: int) -> dict:
    return {"duration_type": "repeat_until_steps_cmplt", "duration_value": da, "target_type": "open", "target_value": volte}


def _raccogli(passi: list[dict]) -> list[dict]:
    """Le coppie uguali di fila («3 min forti, 2 min piano») diventano un solo «ripeti»: alcuni orologi accettano pochi passi."""
    esito, i = [], 0
    while i < len(passi):
        coppia, n = passi[i:i + 2], 1
        while len(coppia) == 2 and passi[i + 2 * n:i + 2 * n + 2] == coppia:
            n += 1
        if n > 1:
            inizio = len(esito)
            esito += [*coppia, _ripetizione(inizio, n)]
            i += 2 * n
        else:
            esito.append(passi[i])
            i += 1
    return esito


def _forza(s: dict) -> list[dict]:
    scheda = s.get("scheda") or {}
    pausa = scheda.get("pausa_s")
    passi = [_passo(tr("riscaldamento"), s["struttura"][0]["durata_s"] if s.get("struttura") else 300, intensita="warmup", note=". ".join(scheda.get("riscaldamento") or []))]
    for e in scheda.get("esercizi") or []:
        inizio = len(passi)
        # La serie finisce con il tasto LAP: le ripetizioni sono un intervallo e non le decide l'orologio.
        passi.append(_passo(f"{tr(e['nome'])}, {e['ripetizioni']}", None, note=f"{e['ripetizioni']}. {tr(e['come'])}", gruppo=GRUPPO.get(e["nome"])))
        if pausa:
            passi.append(_passo(tr("pausa"), pausa, intensita="rest"))
        if e["serie"] > 1:
            passi.append(_ripetizione(inizio, e["serie"]))
    return passi


def passi(s: dict, zone: list | None = None) -> list[dict]:
    """I passi della seduta, uguali al disegno del coach: stesse durate, stesso ordine."""
    if s["sport"] == "forza":
        return _forza(s)
    esito, alterna = [], (s.get("scheda") or {}).get("corri_cammina")
    sforzo = tr("Sforzo {}", s["sensazione"]) if s.get("sensazione") else None
    for b in s.get("struttura") or []:
        limiti = _limiti(b, s, zone)
        if alterna and b["testo"] == "facile e regolare":
            corri, cammina = (60 * x for x in alterna)
            resto = b["durata_s"]
            while resto > 0:
                esito.append(_passo(tr("corsa lenta"), min(corri, resto), None, note=sforzo))
                if (resto := resto - corri) > 0:
                    esito.append(_passo(tr("cammino"), min(cammina, resto), intensita="recovery"))
                    resto -= cammina
            continue
        duro = (b["zona"] or 0) >= 3
        esito.append(_passo(tr(b["testo"]), b["durata_s"], limiti, "interval" if duro else FASE.get(b["testo"], "active"), sforzo if duro or b["testo"] not in FASE else None))
    return _raccogli(esito)


# --- Il file ------------------------------------------------------------------------------------------

def nome_file(s: dict, adesso: datetime | None = None) -> str:
    """«coach-2026-01-05-soglia-074500.fit». L'ora lo rende unico: alcuni orologi scartano in silenzio un nome già visto."""
    base = unicodedata.normalize("NFKD", s["chiave"]).encode("ascii", "ignore").decode()
    return f"coach-{re.sub(r'[^a-z0-9]+', '-', base.lower()).strip('-')}-{adesso or datetime.now():%H%M%S}.fit"


def file_fit(s: dict, zone: list | None = None, adesso: datetime | None = None) -> bytes:
    elenco = passi(s, zone)
    if not elenco:
        raise ErroreApp(tr("«{}» non ha una struttura da mandare all'orologio.", s["titolo"]))
    sport, tipo = SPORT[s["sport"]]
    giorno = date.fromisoformat(s["data"])
    e = Encoder()
    e.write_mesg({"mesg_num": MESG["FILE_ID"], "type": "workout", "manufacturer": "development", "product": 0,
                  "serial_number": zlib.crc32(s["chiave"].encode()) or 1, "time_created": adesso or datetime.now(timezone.utc)})
    e.write_mesg({"mesg_num": MESG["WORKOUT"], "wkt_name": _testo(f"{giorno.day:02d}/{giorno.month:02d} {tr(s['titolo'])}", 40), "sport": sport, "sub_sport": tipo, "num_valid_steps": len(elenco)})
    for i, p in enumerate(elenco):
        e.write_mesg({"mesg_num": MESG["WORKOUT_STEP"], "message_index": i, **p})
    return bytes(e.close())


# --- L'orologio collegato -------------------------------------------------------------------------------

def _dischi() -> list[Path]:
    if sys.platform == "win32":
        return [Path(f"{x}:/") for x in "DEFGHIJKLMNOPQRSTUVWXYZ"]
    basi = [Path("/Volumes")] if sys.platform == "darwin" else [Path("/media") / os.environ.get("USER", ""), Path("/run/media") / os.environ.get("USER", "")]
    dischi = []
    for base in basi:
        try:
            dischi += sorted(base.iterdir())
        except OSError:
            pass
    return dischi


def _disco() -> dict | None:
    """L'orologio che si presenta come un disco: {nome, cartella}. Si riconosce da GarminDevice.xml, che solo i Garmin hanno."""
    for disco in _dischi():
        for nome in ("GARMIN", "Garmin"):
            cartella = disco / nome
            try:
                with open(cartella / "GarminDevice.xml", "rb") as f:
                    scritto = f.read(20_000).decode("utf-8", "replace")
            except OSError:
                continue
            m = re.search(r"<Description>([^<]{1,60})</Description>", scritto)
            return {"nome": m[1].strip() if m else "Garmin", "cartella": cartella}
    return None


def collegato() -> str | None:
    """Il nome dell'orologio attaccato al cavo, oppure None."""
    disco = _disco()
    return disco["nome"] if disco else mtp.collegato()


def copia(file: dict[str, bytes]) -> None:
    """Mette i file in GARMIN/NewFiles e controlla che siano arrivati interi. Non sostituisce e non cancella niente."""
    arrivati: list[str] = []
    try:
        if disco := _disco():
            arrivo = disco["cartella"] / "NewFiles"
            arrivo.mkdir(exist_ok=True)
            for nome, dati in file.items():
                with open(arrivo / nome, "xb") as f:
                    f.write(dati)
                    f.flush()
                    os.fsync(f.fileno())
                if (arrivo / nome).read_bytes() != dati:
                    raise mtp.ErroreMtp("copia-incompleta")
                arrivati.append(nome)
        elif mtp.collegato():
            mtp.copia(file, arrivati.append)
        else:
            raise ErroreApp(tr("Non vedo l'orologio. Collegalo al computer con il suo cavo e riprova."))
    except (OSError, mtp.ErroreMtp) as e:
        logging.warning("Copia sull'orologio: %s", e)
        if getattr(e, "occupato", False):
            raise ErroreApp(tr("Un altro programma sta usando l'orologio. Chiudi Garmin Express o OpenMTP, stacca e riattacca il cavo, poi riprova.")) from None
        if arrivati:
            raise ErroreApp(tr("La copia si è fermata: {} su {} sono già sull'orologio. Stacca e riattacca il cavo, poi manda solo le altre.", len(arrivati), len(file))) from None
        raise ErroreApp(tr("La copia sull'orologio non è riuscita. Sbloccalo, stacca e riattacca il cavo, poi riprova.")) from None
