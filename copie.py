"""Copia di sicurezza dei dati: una al giorno, compressa, con le ultime da cui tornare indietro.

Nella copia ci sono allenamenti, salute, piano, preferenze e percorsi salvati. Mai le chiavi: il file .env resta fuori.
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import sqlite3
import tempfile
import threading
import time
import zipfile
from datetime import date
from pathlib import Path

import archivio
from archivio import ErroreApp
from lingua import tr

NOME = re.compile(r"oltrepasso-(\d{4}-\d{2}-\d{2})(-prima)?\.zip")
FILE = ("garmin.db", "esplora.db")
GIORNI, MESI = 7, 12
_lucchetto = threading.RLock()


def _scelte() -> dict:
    # Fuori dal database: tornare a una copia vecchia non deve cambiare dove si salvano le nuove.
    try:
        x = json.loads((archivio.DATI / "copie.json").read_text(encoding="utf-8"))
        return x if isinstance(x, dict) else {}
    except (OSError, ValueError):
        return {}


def _segna(**cambi) -> None:
    archivio.DATI.mkdir(parents=True, exist_ok=True)
    nuovo = archivio.DATI / "copie.json.nuovo"
    nuovo.write_text(json.dumps({**_scelte(), **cambi}), encoding="utf-8")
    nuovo.replace(archivio.DATI / "copie.json")


def luoghi() -> dict[str, Path]:
    """Dove si può salvare. iCloud compare solo dove c'è."""
    casa = Path.home()
    icloud = casa / "Library" / "Mobile Documents" / "com~apple~CloudDocs"
    return {"app": archivio.DATI / "copie", "documenti": casa / "Documents" / "Oltrepasso", **({"icloud": icloud / "Oltrepasso"} if icloud.is_dir() else {})}


def luogo() -> str:
    x = _scelte().get("luogo")
    return x if x in ("app", "documenti", "icloud") else "app"


def _cartella() -> Path:
    if (dove := luoghi().get(luogo())) is None:
        raise ErroreApp(tr("La cartella scelta per le copie non c'è più: scegline un'altra."))
    return dove


def elenco() -> list[dict]:
    try:
        trovati = [(m, f) for f in _cartella().iterdir() if (m := NOME.fullmatch(f.name)) and f.is_file()]
        voci = [{"nome": f.name, "data": m[1], "byte": f.stat().st_size, "prima": bool(m[2])} for m, f in trovati]
    except (OSError, ErroreApp):
        return []
    return sorted(voci, key=lambda x: (x["data"], x["prima"]), reverse=True)


def _copia_db(da: Path, a: Path) -> None:
    """La copia di SQLite è coerente anche mentre l'app scrive."""
    origine, fine = sqlite3.connect(da, timeout=30), sqlite3.connect(a)
    try:
        origine.backup(fine)
    finally:
        fine.close()
        origine.close()


def crea(suffisso: str = "") -> str:
    """Scrive la copia di oggi, al posto di quella di oggi già fatta. Prima si completa, poi si scambia."""
    with _lucchetto:
        cartella, nome = _cartella(), f"oltrepasso-{date.today().isoformat()}{suffisso}.zip"
        nuovo = cartella / f".{nome}.nuovo"
        try:
            cartella.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory() as temporanea:
                with zipfile.ZipFile(nuovo, "w", zipfile.ZIP_DEFLATED) as z:
                    for file in FILE:
                        if (archivio.DATI / file).exists():
                            _copia_db(archivio.DATI / file, Path(temporanea) / file)
                            z.write(Path(temporanea) / file, file)
            os.chmod(nuovo, 0o600)
            nuovo.replace(cartella / nome)
        except (OSError, sqlite3.Error) as errore:
            if cartella.is_dir():
                nuovo.unlink(missing_ok=True)
            logging.warning("Copia di sicurezza non riuscita: %s", type(errore).__name__)
            _segna(errore=True)
            raise ErroreApp(tr("Non riesco a scrivere la copia di sicurezza in quella cartella.")) from None
        _segna(errore=False)
        _sfoltisci(cartella)
        return nome


def da_tenere(giorni: list[date]) -> set[date]:
    """Le ultime sette, poi la prima di ogni mese per un anno."""
    ordine = sorted(set(giorni), reverse=True)
    mesi: dict[tuple, date] = {}
    for x in reversed(ordine):
        mesi.setdefault((x.year, x.month), x)
    return set(ordine[:GIORNI]) | {mesi[k] for k in sorted(mesi, reverse=True)[:MESI]}


def _sfoltisci(cartella: Path) -> None:
    for prima in (False, True):
        voci = [x for x in elenco() if x["prima"] == prima]
        tenute = da_tenere([date.fromisoformat(x["data"]) for x in voci]) if not prima else {date.fromisoformat(x["data"]) for x in voci[:3]}
        for x in voci:
            if date.fromisoformat(x["data"]) not in tenute:
                (cartella / x["nome"]).unlink(missing_ok=True)


def scegli(dove: str) -> None:
    """Cambia cartella e ci mette subito una copia; quelle vecchie restano dove sono."""
    if dove not in luoghi():
        raise ErroreApp(tr("Questa cartella non c'è."))
    with _lucchetto:
        prima = luogo()
        _segna(luogo=dove)
        try:
            crea()
        except ErroreApp:
            _segna(luogo=prima, errore=False)
            raise


def percorso(nome: str) -> Path:
    file = _cartella() / nome
    if not NOME.fullmatch(nome) or not file.is_file():
        raise ErroreApp(tr("Questa copia non c'è più."))
    return file


def ripristina(nome: str) -> None:
    """Torna ai dati di quella copia. Prima controlla che sia sana e mette da parte lo stato di adesso."""
    with _lucchetto:
        file = percorso(nome)
        with tempfile.TemporaryDirectory() as temporanea:
            try:
                with zipfile.ZipFile(file) as z:
                    presenti = [x for x in FILE if x in z.namelist()]
                    if "garmin.db" not in presenti:
                        raise ValueError
                    for x in presenti:
                        with z.open(x) as origine, open(Path(temporanea) / x, "wb") as fine:
                            shutil.copyfileobj(origine, fine)
                for x in presenti:
                    db = sqlite3.connect(Path(temporanea) / x)
                    try:
                        if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                            raise ValueError
                        if x == "garmin.db":
                            db.execute("SELECT COUNT(*) FROM attivita"), db.execute("SELECT COUNT(*) FROM profilo")
                    finally:
                        db.close()
            except (OSError, ValueError, zipfile.BadZipFile, sqlite3.Error):
                raise ErroreApp(tr("Questa copia è rovinata: scegline un'altra. I dati di adesso non sono stati toccati.")) from None
            crea("-prima")
            for x in presenti:
                _copia_db(Path(temporanea) / x, archivio.DATI / x)
        archivio.prepara()


def giornaliera() -> None:
    """Fa la copia se quella di oggi manca. Un errore resta scritto e si vede nella pagina, l'app continua."""
    if not archivio.FILE_DB.exists() or archivio.leggi_profilo("demo") is True:
        return
    try:
        if not any(x["data"] == date.today().isoformat() and not x["prima"] for x in elenco()):
            crea()
    except ErroreApp:
        pass


def avvia() -> None:
    def giro() -> None:
        time.sleep(90)  # prima lascia finire l'aggiornamento da Garmin
        while True:
            try:
                giornaliera()
            except Exception:
                logging.exception("Copia di sicurezza")
            time.sleep(3600)
    threading.Thread(target=giro, daemon=True, name="copie").start()


def stato() -> dict:
    voci = elenco()
    return {"luogo": luogo(), "luoghi": list(luoghi()), "copie": voci, "errore": bool(_scelte().get("errore"))}
