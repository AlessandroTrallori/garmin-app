"""Lingua dell'app: italiano o inglese.

I testi nel codice sono in italiano e fanno da chiave; lingue/en.json contiene le traduzioni. Un testo senza
traduzione resta in italiano. La scelta è una sola per tutta l'app e si conserva nel profilo.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

import archivio

LINGUE = ("it", "en")
_attuale = "it"


@lru_cache(maxsize=1)
def testi() -> dict[str, str]:
    return json.loads((Path(__file__).parent / "lingue" / "en.json").read_text(encoding="utf-8"))


def attuale() -> str:
    return _attuale


def imposta(lingua: str) -> None:
    """Cambia lingua senza salvarla."""
    global _attuale
    if lingua not in LINGUE:
        raise archivio.ErroreApp("Lingua non disponibile.")
    _attuale = lingua


def scegli(lingua: str) -> None:
    imposta(lingua)
    archivio.salva_profilo("lingua", lingua)


def prepara(preferita: str | None = None) -> str:
    """La lingua salvata. Se manca: italiano dove l'app era già in uso, altrimenti quella del browser."""
    salvata = archivio.leggi_profilo("lingua")
    if salvata in LINGUE:
        imposta(salvata)
    else:
        with archivio.database() as db:
            in_uso = db.execute("SELECT EXISTS (SELECT 1 FROM attivita)").fetchone()[0]
        if in_uso:
            scegli("it")
        elif preferita in LINGUE:
            scegli(preferita)
    return _attuale


def tr(testo, *valori):
    """Il testo nella lingua scelta. Ogni «{}» riceve un valore; nella traduzione {0}, {1}… li rimettono in ordine."""
    if _attuale == "it":
        return _riempi(testo, valori) if valori else testo
    if not isinstance(testo, str):
        return traduci(testo, True)
    tradotto = testi().get(testo, testo)
    if not valori:
        return tradotto
    valori = [testi().get(v, v) if isinstance(v, str) else v for v in valori]
    return _riempi(testo, valori) if tradotto is testo else tradotto.format(*valori)


def _riempi(testo: str, valori) -> str:
    pezzi = testo.split("{}")
    return pezzi[0] + "".join(f"{v}{p}" for v, p in zip(valori, pezzi[1:], strict=True))


def virgola(testo: str, volte: int = -1) -> str:
    """Il segno dei decimali: virgola in italiano, punto in inglese."""
    return testo.replace(".", ",", volte) if _attuale == "it" else testo


def minuscola(testo: str) -> str:
    """L'iniziale minuscola, per mettere un titolo dentro una frase. In inglese «I» e «Achilles» restano maiuscoli."""
    return testo if re.match(r"I\b(?!-)|Achilles", testo) and _attuale == "en" else testo[:1].lower() + testo[1:]


def _parole(testo: str) -> bool:
    # Una parola sola minuscola può essere un codice («corsa», «facile»): quelle da leggere passano da tr.
    return " " in testo or not testo.isascii() or testo[:1].isupper()


def traduci(dato, tutto: bool = False):
    """Traduce i testi fissi rimasti in una risposta. I nomi dati alle attività e agli altri dati propri non si toccano."""
    if isinstance(dato, str):
        return testi().get(dato, dato) if tutto or _parole(dato) else dato
    if isinstance(dato, dict):
        proprio = "nome" in dato and ("inizio" in dato or "id" in dato)
        return {k: v if proprio and k == "nome" else traduci(v, tutto) for k, v in dato.items()}
    if isinstance(dato, (list, tuple)):
        if dato and isinstance(dato[0], (int, float)) and isinstance(dato[-1], (int, float)):
            return dato
        return type(dato)(traduci(v, tutto) for v in dato) if type(dato) in (list, tuple) else [traduci(v, tutto) for v in dato]
    return dato


VALORE = r"((?:(?![.!?] [A-Z0-9]).)+?)"  # un valore non scavalca la fine di una frase


@lru_cache(maxsize=2)
def _modelli(da: str) -> list[tuple[re.Pattern, list[int], str, list[int]]]:
    """I testi con valori, dal più preciso: come riconoscerli nella lingua `da` e come scriverli nell'altra."""
    esito = []
    for it, en in testi().items():
        if "{}" not in it:
            continue
        pezzi_it, ordine_it = it.split("{}"), list(range(it.count("{}")))
        pezzi_en, ordine_en = re.split(r"\{\d\}", en), [int(n) for n in re.findall(r"\{(\d)\}", en)]
        origine, ordine = (pezzi_it, ordine_it) if da == "it" else (pezzi_en, ordine_en)
        if sorted(ordine) != ordine_it:  # manca un valore: da questa frase non si torna indietro
            continue
        esito.append((sum(c.isalpha() for c in "".join(origine)), re.compile(VALORE.join(map(re.escape, origine))), ordine, en if da == "it" else it))
    return [x[1:] for x in sorted(esito, key=lambda x: -x[0]) if x[0] >= 4]


def rileggi(dato, da: str):
    """Un testo salvato nella lingua `da`, riscritto in quella di adesso. Ciò che non si riconosce resta com'era."""
    if da == _attuale:
        return dato
    if isinstance(dato, str):
        return _rileggi(dato, da) if _parole(dato) else dato
    if isinstance(dato, dict):  # i nomi dei blocchi di una seduta restano in italiano: li traduce la pagina
        return {k: v if k == "struttura" else rileggi(v, da) for k, v in dato.items() if k != "lingua"}
    return [rileggi(v, da) for v in dato] if isinstance(dato, list) else dato


def rileggi_piano(riga) -> dict:
    """Un allenamento del calendario: titolo e note scritti dal coach seguono la lingua, quelli scritti a mano no."""
    p = dict(riga)
    scritto = p.pop("lingua", None) or "it"
    if p.get("origine") == "coach":
        p.update({k: rileggi(p[k], scritto) for k in ("titolo", "note") if p[k]})
    return p


@lru_cache(maxsize=2000)
def _rileggi(testo: str, da: str) -> str:
    fissi = testi() if da == "it" else _al_contrario()
    if testo in fissi:
        return fissi[testo]
    for forma, ordine, altra in _modelli(da):
        if m := forma.fullmatch(testo):
            valori = [_valore(m[ordine.index(i) + 1], da) for i in range(len(ordine))]
            return altra.format(*valori) if da == "it" else _riempi(altra, valori)
    frasi = re.split(r"(?<=[.!?]) (?=[A-Z0-9])", testo)
    if len(frasi) > 1:
        return " ".join(_rileggi(f, da) for f in frasi)
    if testo.endswith("."):
        return _rileggi(testo[:-1], da) + "."
    if len(pezzi := testo.split(", ")) > 1:
        return ", ".join(_rileggi(p, da) for p in pezzi)
    # «10 min facile e regolare», «4 × 6 min a ritmo soglia (2 min di recupero piano)»
    m = re.fullmatch(r"(\d[\d ,.×]*(?: min| s| h)(?: \d+ min)?)( di| of)? (.+?)(?: \((.+)\))?", testo)
    if not m or m[3] not in fissi:
        return testo
    di = (" of" if da == "it" else " di") if m[2] else ""
    return f"{_valore(m[1], da)}{di} {fissi[m[3]]}" + (f" ({_rileggi(m[4], da)})" if m[4] else "")


@lru_cache(maxsize=1)
def _al_contrario() -> dict[str, str]:
    return {en: it for it, en in sorted(testi().items(), key=lambda x: -len(x[0])) if "{" not in en}  # a parità, il più breve


def _valore(v: str, da: str) -> str:
    """Un valore dentro una frase: decimali ed elenchi seguono la lingua, i nomi restano."""
    if " " in v and (nuovo := _rileggi(v, da)) != v:
        return nuovo
    fissi = testi() if da == "it" else _al_contrario()
    if v in fissi:
        return fissi[v]
    if (m := re.fullmatch(r"(?:a|to the) ([\w-]+)", v)) and m[1] in fissi:  # «a nord»
        return ("to the " if da == "it" else "a ") + fissi[m[1]]
    if v[:1].isdigit():
        numero, spazio, unita = v.partition(" ")
        return re.sub(r"(?<=\d)[.,](?=\d)", lambda m: "," if m[0] == "." else ".", numero) + spazio + fissi.get(unita, unita)
    e, altra = (" e ", " and ") if da == "it" else (" and ", " e ")
    primo, segno, ultimo = v.rpartition(e)
    return primo + altra + ultimo if segno and ultimo[:1].isupper() else v
