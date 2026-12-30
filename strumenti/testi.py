"""Elenca i testi che l'app può mostrare e controlla che ognuno abbia la sua traduzione.

python strumenti/testi.py            → testi senza traduzione e traduzioni non più usate
"""

from __future__ import annotations

import ast
import dataclasses
import importlib
import json
import re
import sys
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RADICE))

TR_JS = re.compile(r'\btr\("((?:[^"\\]|\\.)*)"')
LINGUISTICI = re.compile(r"[a-zàèéìòù]{2}")
PAROLE = {"MESI", "GIORNI", "VENTI", "ANDATURA"}  # tabelle con parole singole da leggere, anche minuscole
# Costanti con codici, indirizzi e titoli di studi: non sono testi da tradurre.
NON_TESTI = re.compile(r"^(https?:|SELECT|CREATE|\s*$)|^[\w.:/%-]+$|SELECT |CREATE TABLE|doi\.org|x-www|json_")


def _modelli(sorgente: str) -> list[str]:
    """Le chiavi di tr`…${valore}…`, anche con modelli annidati."""
    esito = []
    for m in re.finditer(r"\btr`", sorgente):
        i, chiave = m.end(), ""
        while sorgente[i] != "`":
            if sorgente[i] == "\\":
                chiave += sorgente[i : i + 2].encode().decode("unicode_escape") if sorgente[i + 1] in "nt" else sorgente[i + 1]
                i += 2
            elif sorgente.startswith("${", i):
                chiave, i = chiave + "{}", _dopo_valore(sorgente, i + 2)
            else:
                chiave, i = chiave + sorgente[i], i + 1
        esito.append(chiave)
    return esito


def _dopo_valore(s: str, i: int) -> int:
    fondo = 1
    while fondo:
        c = s[i]
        if c in "\"'":
            i += 1
            while s[i] != c:
                i += 2 if s[i] == "\\" else 1
        elif c == "`":
            i += 1
            while s[i] != "`":
                i = _dopo_valore(s, i + 2) if s.startswith("${", i) else i + (2 if s[i] == "\\" else 1)
        elif c == "{":
            fondo += 1
        elif c == "}":
            fondo -= 1
        i += 1
    return i


def pagine() -> dict[str, str]:
    """testo -> primo file che lo usa."""
    trovati: dict[str, str] = {}
    for f in sorted((RADICE / "static").rglob("*.js")):
        if "vendor" in f.parts or "lingue" in f.parts or f.name == "lingua.js":
            continue
        s = f.read_text(encoding="utf-8")
        for chiave in [json.loads(f'"{x}"') for x in TR_JS.findall(s)] + _modelli(s):
            trovati.setdefault(chiave, f.name)
    return trovati


def _foglie(dato, visti: set[int]):
    if dataclasses.is_dataclass(dato) and not isinstance(dato, type):
        dato = vars(dato)
    if isinstance(dato, str):
        yield dato
    elif isinstance(dato, (dict, list, tuple, set, frozenset)) and id(dato) not in visti:
        visti.add(id(dato))
        studio = isinstance(dato, dict) and "autori" in dato  # titolo, rivista e autori di uno studio restano come sono
        for v in [v for k, v in dato.items() if not (studio and (k in ("titolo", "dove") or k == "autori" and not re.search(" e altri|gruppo", v)))] if isinstance(dato, dict) else dato:
            yield from _foglie(v, visti)


def programma() -> dict[str, str]:
    trovati: dict[str, str] = {}
    for f in sorted(RADICE.glob("*.py")):
        if f.name == "lingua.py":
            continue
        for x in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(x, ast.Call) and getattr(x.func, "id", "") == "tr" and x.args and isinstance(x.args[0], ast.Constant) and isinstance(x.args[0].value, str):
                trovati.setdefault(x.args[0].value, f.name)
            # ErroreMtp va solo nel registro: chi usa l'app legge le frasi di orologio.py.
            if isinstance(x, ast.Raise) and isinstance(x.exc, ast.Call) and getattr(x.exc.func, "id", getattr(x.exc.func, "attr", "")) != "ErroreMtp" and x.exc.args and isinstance(x.exc.args[0], ast.Constant) and isinstance(x.exc.args[0].value, str):
                trovati.setdefault(x.exc.args[0].value, f.name)
        if f.name == "server.py":  # si accende importandolo: basta leggerne i testi
            for x in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
                if isinstance(x, ast.Assign) and getattr(x.targets[0], "id", "") == "TESTI_PAGINA":
                    for testo in ast.literal_eval(x.value):
                        trovati.setdefault(testo, f.name)
        else:
            modulo = importlib.import_module(f.stem)
            for nome, valore in vars(modulo).items():
                if nome.isupper() or nome.lstrip("_").isupper():
                    for testo in _foglie(valore, set()):
                        if LINGUISTICI.search(testo) and (nome in PAROLE or re.fullmatch(r"[A-Z][a-zàèéìòù-]+", testo) or not NON_TESTI.search(testo)):
                            trovati.setdefault(testo, f.name)
    return trovati


def traduzioni_pagine() -> dict[str, str]:
    s = (RADICE / "static" / "lingue" / "en.js").read_text(encoding="utf-8")
    return json.loads(s[s.index("{") : s.rindex("}") + 1])


def main() -> int:
    import lingua

    mancano = 0
    for nome, usati, tradotti in (("pagine", pagine(), traduzioni_pagine()), ("programma", programma(), lingua.testi())):
        senza = [t for t in usati if t not in tradotti]
        mancano += len(senza)
        print(f"{nome}: {len(usati)} testi, {len(senza)} senza traduzione, {len([t for t in tradotti if t not in usati])} traduzioni in più")
        for t in senza:
            print("  ", usati[t], json.dumps(t, ensure_ascii=False))
    return 1 if mancano else 0


if __name__ == "__main__":
    sys.exit(main())
