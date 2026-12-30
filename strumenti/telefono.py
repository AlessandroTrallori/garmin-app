"""Prepara la versione per telefono: una cartella di soli file, senza dati e senza chiavi.

python strumenti/telefono.py CARTELLA_PYODIDE CARTELLA_PACCHETTI USCITA

CARTELLA_PYODIDE è il pacchetto npm «pyodide»; CARTELLA_PACCHETTI contiene flask, werkzeug, jinja2, click, blinker,
itsdangerous, markupsafe e garmin_fit_sdk già scompattati.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
import zipfile
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
PY = ("pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json")
PACCHETTI = ("flask", "werkzeug", "jinja2", "click", "blinker", "itsdangerous", "markupsafe", "garmin_fit_sdk")


def _testo(file: Path) -> bytes:
    """Sul telefono i testi dicono «questo telefono»: la chiave italiana e le traduzioni cambiano insieme."""
    dati = file.read_bytes()
    if file.suffix in (".py", ".js", ".json") and b"computer" in dati:
        dati = dati.replace(b"questo computer", b"questo telefono").replace(b"this computer", b"this phone")
    return dati


def _comprimi(pacchetti: Path, uscita: Path) -> None:
    voci = [(f, f.name) for f in sorted(APP.glob("*.py"))] + [(APP / "telefono" / "ponte.py", "ponte.py")]
    voci += [(f, str(f.relative_to(APP))) for f in sorted((APP / "lingue").rglob("*.json"))] + [(APP / "static" / "index.html", "static/index.html")]
    for nome in PACCHETTI:
        voci += [(f, str(f.relative_to(pacchetti))) for f in sorted((pacchetti / nome).rglob("*")) if f.is_file() and "__pycache__" not in f.parts and f.suffix not in (".so", ".pyd", ".c", ".pyi")]  # i pezzi compilati valgono solo sul computer
    for info in sorted(pacchetti.glob("*.dist-info/**/*")):
        if info.is_file() and info.name != "RECORD":  # versioni e licenze
            voci.append((info, str(info.relative_to(pacchetti))))
    with zipfile.ZipFile(uscita, "w", zipfile.ZIP_DEFLATED) as z:
        for file, nome in voci:
            z.writestr(zipfile.ZipInfo(nome), _testo(file), zipfile.ZIP_DEFLATED)  # senza data: stesso codice, stesso file


def main(pyodide: Path, pacchetti: Path, uscita: Path) -> None:
    if uscita.exists() and any(uscita.iterdir()) and not (uscita / "sw.js").exists():
        sys.exit(f"{uscita} contiene altro: scegli una cartella vuota.")
    shutil.rmtree(uscita, ignore_errors=True)
    shutil.copytree(APP / "static", uscita, ignore=shutil.ignore_patterns("index.html", "prova_*"))
    for file in uscita.rglob("*.js"):
        if "vendor" not in file.parts:
            file.write_bytes(_testo(file))
    (uscita / "py").mkdir()
    for nome in PY:
        shutil.copy(pyodide / nome, uscita / "py" / nome)
    for file in (APP / "telefono").iterdir():
        if file.is_file() and file.suffix not in (".py", ".yml"):
            shutil.copy(file, uscita / file.name)
    _comprimi(pacchetti, uscita / "app.zip")
    file = sorted(f for f in uscita.rglob("*") if f.is_file() and f.name != "sw.js")
    impronta = hashlib.sha256()
    for f in file:
        impronta.update(str(f.relative_to(uscita)).encode() + f.read_bytes())
    lavoratore = (uscita / "sw.js").read_text(encoding="utf-8")
    elenco = ["./", *(str(f.relative_to(uscita)) for f in file if f.name != "index.html")]
    (uscita / "sw.js").write_text(lavoratore.replace("__VERSIONE__", impronta.hexdigest()[:12]).replace("__FILE__", json.dumps(elenco)), encoding="utf-8")
    print(f"{len(file) + 1} file, {sum(f.stat().st_size for f in file) / 1e6:.1f} MB in {uscita}")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*(Path(x).resolve() for x in sys.argv[1:]))
