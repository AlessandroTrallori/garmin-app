"""Percorsi, chiave Garmin e database locale."""

from __future__ import annotations

import json
import os
import sqlite3
import zlib
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

CARTELLA = Path(__file__).resolve().parent
# GARMIN_APP_DATI serve solo alle prove, per non toccare i dati veri.
_DATI_PROVA = os.environ.get("GARMIN_APP_DATI")
DATI = Path(_DATI_PROVA) if _DATI_PROVA else CARTELLA / "dati"
FILE_ENV = DATI / ".env" if _DATI_PROVA else CARTELLA / ".env"
FILE_DB = DATI / "garmin.db"
FILE_TOKEN = DATI / "token.json"
CARTELLA_FIT = DATI / "fit"
NOME_CHIAVE = "GARMIN_PERSONAL_API_KEY"

SCHEMA = """
CREATE TABLE IF NOT EXISTS attivita (
    id INTEGER PRIMARY KEY, inizio TEXT, dati_garmin TEXT NOT NULL, scaricata_il TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS attivita_inizio ON attivita(inizio);
CREATE TABLE IF NOT EXISTS tracce (
    id INTEGER PRIMARY KEY, stato TEXT NOT NULL, dati BLOB, letta_il TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS salute (
    giorno TEXT NOT NULL, fonte TEXT NOT NULL, dati_garmin TEXT NOT NULL, scaricata_il TEXT NOT NULL,
    PRIMARY KEY (giorno, fonte));
CREATE TABLE IF NOT EXISTS profilo (chiave TEXT PRIMARY KEY, dati TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS calcoli (id INTEGER PRIMARY KEY, versione INTEGER NOT NULL, dati TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS pianificati (
    id INTEGER PRIMARY KEY AUTOINCREMENT, data TEXT NOT NULL, sport TEXT NOT NULL, titolo TEXT NOT NULL,
    durata_s REAL, distanza_m REAL, note TEXT);
CREATE TABLE IF NOT EXISTS obiettivi (
    id INTEGER PRIMARY KEY AUTOINCREMENT, sport TEXT NOT NULL, metrica TEXT NOT NULL,
    periodo TEXT NOT NULL, valore REAL NOT NULL);
CREATE TABLE IF NOT EXISTS gare (
    id INTEGER PRIMARY KEY AUTOINCREMENT, data TEXT NOT NULL, nome TEXT NOT NULL, distanza_m REAL NOT NULL,
    dislivello_m REAL, tempo_obiettivo_s REAL);
CREATE TABLE IF NOT EXISTS segmenti (
    id INTEGER PRIMARY KEY AUTOINCREMENT, nome TEXT NOT NULL, sport TEXT NOT NULL, attivita_id INTEGER NOT NULL,
    da_m REAL NOT NULL, a_m REAL NOT NULL, dati TEXT NOT NULL, creato_il TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS passaggi (
    segmento_id INTEGER NOT NULL, attivita_id INTEGER NOT NULL, firma TEXT NOT NULL, dati TEXT NOT NULL,
    PRIMARY KEY (segmento_id, attivita_id));
CREATE TABLE IF NOT EXISTS diario (
    attivita_id INTEGER PRIMARY KEY, giorno TEXT NOT NULL, dati TEXT NOT NULL, scritto_il TEXT NOT NULL);
"""


class ErroreApp(Exception):
    """Errore con un messaggio già pronto da mostrare."""


def adesso() -> str:
    return datetime.now().isoformat(timespec="seconds")


@contextmanager
def database() -> Iterator[sqlite3.Connection]:
    """Connessione con salvataggio automatico alla fine del blocco."""
    DATI.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(FILE_DB, timeout=30)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA journal_mode=WAL")
        with db:
            yield db
    finally:
        db.close()


def prepara() -> None:
    with database() as db:
        db.executescript(SCHEMA)
        # Colonne aggiunte dopo la prima versione: se un allenamento l'ha proposto il coach e in che lingua è scritto.
        presenti = {r["name"] for r in db.execute("PRAGMA table_info(pianificati)")}
        for colonna in ("origine", "lingua"):
            if colonna not in presenti:
                db.execute(f"ALTER TABLE pianificati ADD COLUMN {colonna} TEXT")


def impacca(dati: object) -> bytes:
    return zlib.compress(json.dumps(dati, separators=(",", ":")).encode())


def spacchetta(blob: bytes) -> dict:
    return json.loads(zlib.decompress(blob))


def leggi_profilo(chiave: str) -> object | None:
    with database() as db:
        riga = db.execute("SELECT dati FROM profilo WHERE chiave = ?", (chiave,)).fetchone()
    return json.loads(riga["dati"]) if riga else None


def salva_profilo(chiave: str, dati: object) -> None:
    with database() as db:
        db.execute(
            "INSERT INTO profilo VALUES (?, ?) ON CONFLICT(chiave) DO UPDATE SET dati = excluded.dati",
            (chiave, json.dumps(dati, ensure_ascii=False)),
        )


def leggi_segreto(cercato: str) -> str | None:
    """Un valore del file .env."""
    if not FILE_ENV.exists():
        return None
    for riga in FILE_ENV.read_text(encoding="utf-8").splitlines():
        nome, separatore, valore = riga.partition("=")
        if separatore and nome.strip() == cercato:
            return valore.strip().strip("\"'") or None
    return None


def salva_segreto(cercato: str, valore: str | None) -> None:
    """Scrive (o con None toglie) un valore nel file .env, leggibile solo dall'utente del computer. Le altre righe restano."""
    righe = FILE_ENV.read_text(encoding="utf-8").splitlines() if FILE_ENV.exists() else []
    righe = [r for r in righe if r.partition("=")[0].strip() != cercato] + ([f"{cercato}={valore}"] if valore else [])
    # Si scrive accanto e si scambia: se qualcosa va storto a metà, la chiave Garmin non va persa.
    nuovo = FILE_ENV.with_name(FILE_ENV.name + ".nuovo")
    nuovo.unlink(missing_ok=True)
    descrittore = os.open(nuovo, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descrittore, "w", encoding="utf-8") as file:
        file.write("".join(f"{r}\n" for r in righe))
    nuovo.replace(FILE_ENV)


def leggi_chiave() -> str | None:
    return leggi_segreto(NOME_CHIAVE)


def salva_chiave(chiave: str) -> None:
    chiave = chiave.strip()
    if not chiave or any(c.isspace() for c in chiave):
        raise ErroreApp("La chiave è vuota o contiene spazi. Copiala di nuovo da Garmin.")
    salva_segreto(NOME_CHIAVE, chiave)
