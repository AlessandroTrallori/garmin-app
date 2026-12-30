"""Il coach settimanale: regole dichiarate e deterministiche, senza database e senza rete.

Due passi. `ideale` scrive la settimana guardando solo ciò che è successo prima del lunedì: non cambia
di giorno in giorno. `settimana` la adatta a ciò che è successo dopo: uscite fatte, sedute già in calendario,
segnali di oggi. Così ciò che è stato saltato si perde, invece di accumularsi.
"""

from __future__ import annotations

import re
from bisect import bisect_right
from datetime import date, timedelta
from itertools import combinations, permutations
from math import ceil
from statistics import mean, median, stdev

import analisi
import programma
import sedute as libreria
import verdetto
from lingua import minuscola, tr, virgola

RESISTENZA = ("corsa", "bici", "nuoto", "cammino")
SPORT_COACH = (*RESISTENZA, "forza")
DURE = frozenset({"soglia", "ripetute", "ritmo_gara"})
TIPI = ("facile", "lungo", "soglia", "ripetute", "ritmo_gara", "recupero", "forza")
GIORNI = ("lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica")

MIN = 60
CRESCITA = 1.10  # tetto: mai oltre questo multiplo del volume di riferimento
CRESCITA_PRUDENTE = 1.05
SCARICO = 0.65
PAUSA_GIORNI = 14
QUOTA_DURA = 0.20
QUOTA_DURA_POCHE = 0.30
LUNGO_RISPETTO_ALLE_ALTRE = 1.5
SEDUTA_MINIMA = 20 * MIN
SEDUTA_INIZIO = 30 * MIN
LUNGO_MINIMO = 45 * MIN  # sotto, è un'uscita facile come le altre
SENZA_DURATA = 45 * MIN  # un piano scritto a mano senza durata conta così
SETTIMANE_AVANTI = 12

PAROLE_DURE = re.compile(
    r"ripetut|soglia|interval|gara|fartlek|variazion|progressiv|medio|veloc|tempo run|threshold|hiit|vo2|test|salite|sprint|race|hard|hill|repeat|steady|\d+\s*[x×]\s*\d+", re.I)

g = timedelta  # g(3) = tre giorni


# --- Piccoli aiuti ---------------------------------------------------------------

def lunedi_di(x: date) -> date:
    return x - g(x.weekday())


def cinque(secondi: float) -> int:
    """Arrotonda per difetto a cinque minuti: così il tetto non viene mai superato."""
    return int(secondi // 300) * 300


def tempo(secondi: float) -> str:
    minuti = round(secondi / 60)
    if minuti < 60:
        return tr("{} min", minuti)
    return f"{minuti // 60} h" + (tr(" {} min", f"{minuti % 60:02d}") if minuti % 60 else "")


def _migliaia(metri: float) -> str:
    return virgola(f"{metri / 1000:.1f}".rstrip("0").rstrip("."))


def data_breve(x: date) -> str:
    return f"{x.day}/{x.month}"


def _elenco(voci: list[str]) -> str:
    voci = [tr(v) for v in voci]
    return voci[0] if len(voci) == 1 else tr("{} e {}", ', '.join(voci[:-1]), voci[-1])


def _quante(n: int, una: str, piu: str) -> str:
    return tr("una {}", una) if n == 1 else f"{n} {tr(piu)}"


# --- Attività svolte --------------------------------------------------------------

def dura(r: dict) -> bool | None:
    """Impegnativa per intensità o per carico. None se non si può sapere: nel dubbio vale come dura."""
    if "dura" in r:
        return r["dura"]
    secondi = r.get("durata_s") or 0
    if r.get("alto_s") is not None and r["alto_s"] >= 10 * MIN:
        return True
    if r.get("carico") is not None:
        orario = r["carico"] / secondi * 3600 if secondi >= SEDUTA_MINIMA else 0
        return orario >= 80 or r["carico"] >= 150
    if r.get("effetto_aerobico") is not None:
        return r["effetto_aerobico"] >= 4 or (r.get("effetto_anaerobico") or 0) >= 2
    return None if secondi >= SEDUTA_MINIMA else False


def _forse_dura(r: dict) -> bool:
    return dura(r) is not False


# --- Zone e strutture --------------------------------------------------------------

SENSAZIONE = {
    "recupero": "1–2 su 10: respiro libero, sembra troppo piano",
    "facile": "2–4 su 10: si parla a frasi intere",
    "lungo": "3–4 su 10: si parla a frasi intere, anche alla fine",
    "soglia": "6–7 su 10: poche parole per volta, ritmo che resta regolare",
    "ripetute": "8–9 su 10: parlare non viene, l'ultima ripetuta come la prima",
    "ritmo_gara": "6–8 su 10: lo sforzo che vuoi tenere il giorno della gara",
    "forza": "Carichi che lasciano due o tre ripetizioni di margine",
}


def _limiti(s: dict | None) -> list | None:
    limiti = (s or {}).get("limiti")
    return limiti if limiti and len(limiti) == 5 else None


def zona_di(tipo: str, s: dict | None, gara: dict | None = None) -> dict | None:
    """Battiti di riferimento dalle soglie dell'app; None se mancano: allora valgono solo le sensazioni."""
    limiti = _limiti(s)
    if not limiti or tipo == "forza":
        return None
    if tipo == "recupero":
        return {"da": 1, "a": 1, "fc_da": round(limiti[0]), "fc_a": round(limiti[1]) - 1}
    if tipo in ("facile", "lungo"):
        return {"da": 1, "a": 2, "fc_da": round(limiti[0]), "fc_a": round(limiti[2]) - 1}
    massima = s.get("massima")
    if tipo == "ripetute":
        return {"da": 5, "a": 5, "fc_da": round(limiti[4]), "fc_a": round(massima) if massima and massima > limiti[4] else None}
    fc = s.get("fc")
    if fc is None:
        return {"da": 4, "a": 4, "fc_da": round(limiti[3]), "fc_a": round(limiti[4]) - 1}
    distanza = (gara or {}).get("distanza_m") or 0
    basso, alto = (0.95, 1.0) if tipo == "soglia" else (0.80, 0.88) if distanza >= 30_000 else (0.88, 0.95) if distanza >= 15_000 else (0.95, 1.02)
    da, a = round(basso * fc), round(alto * fc)
    if massima:
        a = min(a, round(massima))
    k = [min(5, max(1, bisect_right(limiti, x))) for x in (da, a)]
    return {"da": k[0], "a": k[1], "fc_da": da, "fc_a": a}


def _zona_blocco(tipo: str, zona: dict | None, gara: dict | None) -> int:
    """La zona da disegnare per i tratti intensi: serve anche quando i battiti mancano."""
    if tipo == "ripetute":
        return 5
    if zona:
        return max(3, zona["a"] if tipo == "soglia" else zona["da"])
    return 3 if tipo == "ritmo_gara" and ((gara or {}).get("distanza_m") or 0) >= 15_000 else 4


# (ripetute, minuti di lavoro, minuti di recupero), dal più impegnativo
SCHEMI = {
    "soglia": [(3, 12, 3), (3, 10, 2), (4, 6, 2), (3, 8, 2), (3, 6, 2), (3, 5, 2), (2, 6, 2), (2, 5, 2)],
    "ripetute": [(5, 4, 3), (6, 3, 2), (5, 3, 2), (4, 3, 2), (5, 2, 2), (4, 2, 2)],
    "ritmo_gara": [(3, 12, 3), (3, 10, 2), (3, 8, 2), (2, 10, 2), (3, 5, 2), (2, 5, 2)],
}
ANDATURA = {"corsa": "corsa", "bici": "pedalata", "nuoto": "nuoto", "cammino": "cammino"}


def struttura_dura(tipo: str, durata: int, lavoro_max: float, zona: dict | None, gara: dict | None = None, gradino: int | None = None) -> tuple[list, tuple] | None:
    """Il primo schema che sta nel tempo e nella quota di lavoro intenso, con riscaldamento e defaticamento."""
    k = _zona_blocco(tipo, zona, gara)
    for n, minuti, recupero in libreria.da_gradino(SCHEMI[tipo], gradino):
        centro = (n * minuti + (n - 1) * recupero) * MIN
        resto = durata - centro
        if n * minuti * MIN > lavoro_max or resto < (20 if tipo == "ripetute" else 15) * MIN:
            continue
        fine = 10 * MIN if resto >= 25 * MIN else 5 * MIN
        inizio = resto - fine if resto - fine < 25 * MIN else 20 * MIN  # niente avanzi di pochi minuti
        nome = {"soglia": tr("a ritmo soglia"), "ripetute": "forti", "ritmo_gara": tr("a ritmo gara")}[tipo]
        blocchi = [{"testo": "riscaldamento", "durata_s": inizio, "zona": 2}]
        for i in range(n):
            blocchi.append({"testo": nome, "durata_s": minuti * MIN, "zona": k})
            if i < n - 1:
                blocchi.append({"testo": "recupero piano", "durata_s": recupero * MIN, "zona": 1})
        if avanzo := resto - fine - inizio:
            blocchi.append({"testo": "facile", "durata_s": avanzo, "zona": 2})
        blocchi.append({"testo": "defaticamento", "durata_s": fine, "zona": 1})
        return blocchi, (n, minuti)
    return None


def struttura_piana(tipo: str, durata: int) -> list:
    if tipo == "forza":
        return [{"testo": "riscaldamento", "durata_s": 5 * MIN, "zona": None},
                {"testo": "gambe e tronco", "durata_s": durata - 5 * MIN, "zona": None}]
    if tipo == "recupero":
        return [{"testo": "molto facile", "durata_s": durata, "zona": 1}]
    inizio = 5 * MIN if durata < 40 * MIN else 10 * MIN
    return [{"testo": "avvio molto facile", "durata_s": inizio, "zona": 1},
            {"testo": "facile e regolare", "durata_s": durata - inizio - 5 * MIN, "zona": 2},
            {"testo": "defaticamento", "durata_s": 5 * MIN, "zona": 1}]


def secondi_duri(struttura: list) -> int:
    return sum(b["durata_s"] for b in struttura or [] if (b["zona"] or 0) >= 3)


def riassunto(struttura: list, centro: str | None = None) -> str:
    """«15 min di riscaldamento, 4 × 6 min a ritmo soglia (2 min di recupero), 10 min di defaticamento»"""
    duri = [b for b in struttura if (b["zona"] or 0) >= 3]
    parti, fatto = [], False
    for b in struttura:
        if (b["zona"] or 0) >= 3:
            if not fatto:
                pausa = next((x["durata_s"] for x in struttura if x["testo"] == "recupero piano"), None)
                parti.append(centro or f"{len(duri)} × {tempo(b['durata_s'])} {tr(b['testo'])}" + (tr(" ({} di recupero piano)", tempo(pausa)) if pausa else ""))
                fatto = True
        elif b["testo"] != "recupero piano":
            parti.append(tr("{} di {}", tempo(b["durata_s"]), b["testo"]) if b["testo"] in ("riscaldamento", "defaticamento") else f"{tempo(b['durata_s'])} {tr(b['testo'])}")
    return ", ".join(parti)


def carico_stimato(struttura: list, zona: dict | None, s: dict | None) -> float | None:
    """Carico previsto: per ogni blocco la FC a metà della sua zona, con la stessa formula delle attività."""
    limiti = _limiti(s)
    if not limiti or s.get("fc") is None or not struttura or any(b["zona"] is None for b in struttura):
        return None
    alto = s["massima"] if s.get("massima") and s["massima"] > limiti[4] else limiti[4]
    bordi = [*limiti, alto]
    totale = 0.0
    for b in struttura:
        k = b["zona"]
        fc = (bordi[k - 1] + bordi[k]) / 2
        if k >= 3 and zona:
            fc = (zona["fc_da"] + (zona["fc_a"] or zona["fc_da"])) / 2
        totale += b["durata_s"] / 3600 * analisi.carico_orario(fc, s)
    return round(totale, 1)


TITOLI = {
    "facile": {"corsa": "Corsa facile", "bici": "Bici facile", "nuoto": "Nuoto facile", "cammino": "Camminata"},
    "lungo": {"corsa": "Corsa lunga", "bici": "Uscita lunga in bici", "nuoto": "Nuotata lunga", "cammino": "Camminata lunga"},
    "recupero": {"corsa": "Corsetta di recupero", "bici": "Pedalata di recupero", "nuoto": "Nuotata di recupero", "cammino": "Passeggiata"},
}


def crea(giorno: date, sport: str, tipo: str, durata: int, contesto: dict, lavoro_max: float = 0, perche: str = "") -> dict | None:
    """Una seduta completa, oppure None se una seduta intensa non ci sta."""
    s, gara = (contesto["soglie"] or {}).get(sport), contesto.get("gara")
    zona = zona_di(tipo, s, gara)
    centro = testa = formato = None
    if tipo in DURE:
        # Una seduta non retta si ripete: il gradino resta indietro, mai avanti.
        gradino = contesto.get("gradino")
        if gradino is not None and (indietro := contesto.get("ripeti", {}).get(tipo)):
            gradino = max(0, gradino - indietro["passi"])
        if sport in contesto.get("niente_dure", ()):
            return None
        chiave, scelte = f"{giorno.isoformat()}.{tipo}", libreria.formati(tipo, sport, contesto.get("luoghi") or [])
        if "variante" in contesto:  # solo dopo la prima conoscenza: le forme si alternano, e se ne può chiedere un'altra
            voluto, cambi = contesto.get("forme", {}).get(tipo), contesto.get("cambi", {}).get(chiave, 0)
            if voluto and voluto not in scelte and voluto != "prova":  # niente salite vicino a casa, o un altro sport
                voluto = "brevi" if voluto == "salite" and "brevi" in scelte else None
            formato = voluto if voluto and not cambi else scelte[((scelte.index(voluto) if voluto in scelte else contesto["variante"] if not contesto.get("forme") else 0) + cambi) % len(scelte)]
        altro = libreria.struttura(tipo, sport, formato, durata, lavoro_max, _zona_blocco(tipo, zona, gara), gradino) if formato not in (None, "intervalli") else None
        esito = None if altro else struttura_dura(tipo, durata, lavoro_max, zona, gara, gradino)
        if altro:
            struttura, titolo, centro, testa, formato = altro["blocchi"], altro["titolo"], altro["centro"], altro["testa"], altro["formato"]
        elif esito is None:
            return None
        else:
            struttura, (n, minuti) = esito
            titolo, formato = tr("{}, {} × {} min", {'soglia': tr('Soglia'), 'ripetute': tr('Ripetute'), 'ritmo_gara': tr('Ritmo gara')}[tipo], n, minuti), "intervalli"
    else:
        struttura = struttura_piana(tipo, durata)
        titolo = tr("Forza") if tipo == "forza" else TITOLI[tipo][sport]
        if tipo == "facile" and contesto.get("facile"):
            formato = contesto["facile"]
            struttura, titolo = libreria.con_tocco(struttura, formato), libreria.TOCCHI[formato][0]
        elif tipo == "lungo" and (viva := libreria.con_ritmo_gara(durata, lavoro_max, _zona_blocco("ritmo_gara", zona_di("ritmo_gara", s, gara), gara))):
            struttura, titolo, centro = viva
            formato = "con_ritmo"
    sensazione = SENSAZIONE[tipo]
    if tipo == "ritmo_gara" and gara and gara.get("tempo_obiettivo_s"):
        passo = round(gara["tempo_obiettivo_s"] / gara["distanza_m"] * 1000)
        sensazione += tr(". Il tuo obiettivo vale {}:{} al km", passo // 60, f"{passo % 60:02d}")
    return {
        "chiave": f"{giorno.isoformat()}.{tipo}", "data": giorno.isoformat(), "sport": sport, "tipo": tipo, "titolo": titolo,
        "durata_s": durata, "distanza_m": None, "zona": zona, "struttura": struttura, "perche": perche or PERCHE[tipo],
        "sensazione": sensazione, "dettaglio": riassunto(struttura, centro), "formato": formato, "testa": testa, "carico_previsto": carico_stimato(struttura, zona, s),
        "facoltativa": tipo == "forza", "stato": "proposta", "pianificato_id": None, "svolta_id": None,
    }


def test_soglia(giorno: date, sport: str, s: dict | None, massimo: int) -> dict:
    """Trenta minuti al ritmo più alto che si tiene costante: la soglia è il battito medio degli ultimi venti."""
    inizio, fine = (15 * MIN, 10 * MIN) if massimo >= 55 * MIN else (10 * MIN, 5 * MIN)
    struttura = [{"testo": "riscaldamento", "durata_s": inizio, "zona": 2}, {"testo": "test, forte e costante", "durata_s": 30 * MIN, "zona": 4}, {"testo": "defaticamento", "durata_s": fine, "zona": 1}]
    return {
        "chiave": f"{giorno.isoformat()}.soglia", "data": giorno.isoformat(), "sport": sport, "tipo": "soglia", "titolo": tr("Test della soglia"),
        "durata_s": inizio + 30 * MIN + fine, "distanza_m": None, "zona": None, "struttura": struttura, "perche": tr("Misura il battito che riesci a reggere a lungo: da lì il coach regola le sedute sostenute e il carico."),
        "sensazione": tr("8–9 su 10: forte ma regolare, il massimo solo nel finale"), "dettaglio": riassunto(struttura, tr("30 min forti e costanti")), "formato": "test_soglia", "testa": tr("Oggi si misura la soglia"),
        "carico_previsto": carico_stimato(struttura, None, s), "facoltativa": False, "stato": "proposta", "pianificato_id": None, "svolta_id": None,
    }


def pesante(p: dict, d: dict) -> bool:
    """Un allenamento in calendario che chiede recupero, scritto dal coach o a mano."""
    vista = d["istantanee"].get(p["id"])
    return vista["tipo"] in DURE or vista["tipo"] == "lungo" if vista else any(_tipo_a_mano(p))


PERCHE = {
    "facile": "Costruisce la base con poca fatica: è qui che va la maggior parte del tempo.",
    "lungo": "È la seduta che allena a durare. Si allunga poco alla volta rispetto alle uscite recenti.",
    "soglia": "Il tratto sostenuto della settimana, tra due giorni leggeri.",
    "ripetute": "Pochi minuti forti, con recuperi veri: stimolo alto e volume piccolo.",
    "ritmo_gara": "Serve a riconoscere il ritmo della gara senza spendere troppo.",
    "recupero": "Muoversi piano per sciogliere le gambe, niente di più.",
    "forza": "Facoltativa. Per chi corre, la forza con carichi impegnativi ha buone prove di efficacia.",
}


# --- Storico: riferimento, pause, affidabilità ----------------------------------------

def _settimane(attivita: list[dict], lunedi: date, da: date, sport: list[str]) -> list[dict]:
    """Le settimane da `da` a quella prima di `lunedi`, dalla più vecchia."""
    righe, inizio = [], lunedi_di(da)
    while inizio < lunedi:
        dentro = [r for r in attivita if inizio <= r["giorno"] < inizio + g(7) and r["sport"] in sport]
        righe.append({
            "inizio": inizio, "durata_s": sum(r["durata_s"] or 0 for r in dentro),
            "per_sport": {s: (sum(r["durata_s"] or 0 for r in dentro if r["sport"] == s), sum(r["sport"] == s for r in dentro)) for s in sport},
        })
        inizio += g(7)
    return righe


def _alleggerite(righe: list[dict]) -> list[bool]:
    """Vero dove la settimana è almeno un quarto sotto la media delle ultime tre piene."""
    piene, esito = [], []
    for r in righe:
        leggera = bool(piene) and r["durata_s"] < 0.75 * mean(piene[-3:])
        esito.append(leggera)
        if not leggera:
            piene.append(r["durata_s"])
    return esito


def riferimento(attivita: list[dict], lunedi: date, sport: list[str]) -> dict:
    """Il volume da cui partire: solo ciò che è stato fatto davvero prima di quel lunedì."""
    mie = sorted((r for r in attivita if r["sport"] in sport and r["durata_s"] and lunedi - g(182) <= r["giorno"] < lunedi), key=lambda r: r["giorno"])
    vuoto = {"ref": 0, "per_sport": {s: (0, 0) for s in sport}, "settimane": 0, "di_fila": 0, "pausa": None, "prima": None, "ripresa_da": None, "tetto": 0}
    if not mie:
        return vuoto
    giorni = sorted({r["giorno"] for r in mie})
    fermo = (lunedi - giorni[-1]).days
    ripartenza, pausa = giorni[0], None
    for a, b in zip(giorni, giorni[1:]):
        if (b - a).days >= PAUSA_GIORNI:
            ripartenza, pausa = b, (b - a).days

    def media(righe: list[dict]) -> tuple[float, dict]:
        n = len(righe)
        return (sum(r["durata_s"] for r in righe) / n,
                {s: (sum(r["per_sport"][s][0] for r in righe) / n, sum(r["per_sport"][s][1] for r in righe) / n) for s in sport})

    tutte = _settimane(mie, lunedi, ripartenza, sport)
    prima = None
    if fermo >= PAUSA_GIORNI:
        attive = [r for r in tutte if r["durata_s"]][-4:]
        ref, per_sport = media(attive)
        return {**vuoto, "ref": ref, "per_sport": per_sport, "pausa": fermo, "prima": ref, "tetto": ref * CRESCITA}
    if pausa:
        vecchie = [r for r in _settimane(mie, lunedi_di(ripartenza), giorni[0], sport) if r["durata_s"]][-4:]
        prima = media(vecchie)[0] if vecchie else None
    leggere = _alleggerite(tutte)
    di_fila = next((i for i, x in enumerate(reversed(leggere)) if x), len(leggere))
    # Una settimana di scarico dopo tre piene era voluta: non abbassa il riferimento.
    scarichi = {i for i, x in enumerate(leggere) if x and i >= 3 and not any(leggere[i - 3:i]) and tutte[i]["durata_s"] >= 0.4 * mean(r["durata_s"] for r in tutte[i - 3:i])}
    usate = [r for i, r in list(enumerate(tutte))[-4:] if i not in scarichi]
    ref, per_sport = media(usate)
    if len(tutte) >= 2 and (minimo := 0.85 * min(r["durata_s"] for r in tutte[-2:])) > ref > 0:
        # Un volume già tenuto due settimane di fila conta anche se prima ce n'erano di quasi vuote.
        per_sport = {s: (v * minimo / ref, n * minimo / ref) for s, (v, n) in per_sport.items()}
        ref = minimo
    return {"ref": ref, "per_sport": per_sport, "settimane": len(tutte), "di_fila": di_fila, "pausa": None, "prima": prima,
            "ripresa_da": ripartenza if pausa else None, "tetto": ref * CRESCITA}


def _ci_sono(n: int) -> str:
    return tr("ci sono {} uscite", n) if n > 1 else tr("c'è una sola uscita") if n else tr("non c'è nessuna uscita")


def affidabilita(d: dict, al: date, sport: list[str]) -> dict:
    """Quanto fidarsi, e perché. Guarda solo dati veri, mai le settimane previste."""
    vere = [r for r in d["attivita"] if not r.get("virtuale") and r["giorno"] < al]
    recenti = [r for r in vere if r["giorno"] >= al - g(42) and r["sport"] in sport and r["durata_s"]]
    attive = len({lunedi_di(r["giorno"]) for r in recenti})
    storia = (al - min(r["giorno"] for r in vere)).days if vere else 0
    soglia = (d["soglie"] or {}).get(next((s for s in sport if s in RESISTENZA), "corsa")) or {}
    con_carico = sum(r.get("carico") is not None for r in recenti)
    notti = sum(1 for i in range(28) if (d["salute"].get((al - g(i)).isoformat()) or {}).get("hrv_ms") is not None)
    motivi, n = [], len(recenti)
    if n < 12:
        motivi.append(tr("Nelle ultime 6 settimane {}: per proposte più precise ne servono almeno 12.", _ci_sono(n)))
    else:
        motivi.append(tr("Si basa su {} uscite nelle ultime 6 settimane.", n))
    if vere and storia < 120:
        motivi.append(tr("Lo storico copre {} giorni: è breve per conoscere le tue abitudini.", storia))
    if not _limiti(soglia):
        motivi.append(tr("Le zone cardiache mancano: le intensità sono indicate solo a sensazione."))
    elif soglia.get("fc") is None or analisi.stimata(soglia):
        motivi.append(tr("La soglia è stimata, non misurata: i battiti possono sbagliare di qualche unità."))
    if recenti and con_carico < 0.8 * n:
        motivi.append(tr("Solo {} uscite su {} hanno la frequenza cardiaca.", con_carico, n))
    if notti < 14:
        motivi.append(tr("L'HRV manca in quasi tutte le ultime 4 settimane.") if notti < 4 else tr("L'HRV c'è in {} delle ultime 28 notti.", notti))
    if n < 12 or storia < 42 or not _limiti(soglia):
        livello = "bassa"
    elif n >= 16 and storia >= 120 and not analisi.stimata(soglia) and notti >= 20 and con_carico >= 0.8 * n:
        livello = "buona"
    else:
        livello = "media"
    return {"livello": livello, "motivi": motivi, "inizio": n < 4 or attive < 2, "uscite": n}


# --- Gare ---------------------------------------------------------------------------

def _dopo_gara(distanza: float) -> tuple[int, int]:
    """(giorni senza proposte, giorni senza intensità) dopo una gara."""
    return (4, 21) if distanza >= 30_000 else (2, 9) if distanza >= 15_000 else (1, 4)


def gare_corse(d: dict) -> list[dict]:
    """Le gare passate contano solo se quel giorno c'è un'uscita lunga almeno metà della gara."""
    fatte = []
    for x in d["gare"]:
        if x["data"] < d["oggi"] and any(r["giorno"] == x["data"] and (r.get("distanza_m") or 0) >= 0.5 * x["distanza_m"] for r in d["attivita"]):
            fatte.append(x)
    return fatte


def fattore_gara(giorno: date, future: list[dict], corse: list[dict]) -> float:
    """Quanta parte del volume solito tenere in quel giorno, per avvicinarsi a una gara o smaltirla."""
    q = 1.0
    for x in future:
        manca, lunga = (x["data"] - giorno).days, x["distanza_m"] >= 15_000
        if manca == 0:
            q = min(q, 0.5)
        elif 0 < manca <= 7:
            q = min(q, 0.5)
        elif 7 < manca <= 14 and lunga:
            q = min(q, 0.75)
    for x in (*corse, *future):
        dopo, lunga = (giorno - x["data"]).days, x["distanza_m"] >= 15_000
        if 0 < dopo <= 7:
            q = min(q, 0.5 if lunga else 0.8)
        elif 7 < dopo <= 14 and x["distanza_m"] >= 30_000:
            q = min(q, 0.6)
    return q


# --- La settimana ideale ----------------------------------------------------------------

def _tipo_a_mano(p: dict) -> tuple[bool, bool]:
    """(dura, lunga) di un piano scritto a mano: contano le parole e la durata."""
    testo = f"{p['titolo']} {p.get('note') or ''}"
    return p["sport"] != "forza" and bool(PAROLE_DURE.search(testo)), bool(re.search(r"\b(lung[oa]|long)\b", testo, re.I))


def _durata_piano(p: dict, d: dict) -> float:
    if p.get("durata_s"):
        return p["durata_s"]
    v = d["velocita"].get(p["sport"])
    return p["distanza_m"] / v if p.get("distanza_m") and v else SENZA_DURATA


def _massimo_seduta(d: dict, sport: str, lunedi: date, preferenze: dict) -> int:
    """Quanto può durare al massimo un'uscita, guardando la più lunga recente in quello sport.

    Corsa: al massimo il 10% (o 5 minuti) oltre la più lunga degli ultimi 30 giorni, perché è lì che gli studi vedono più infortuni.
    Negli altri sport l'impatto è basso: il 15% (o 10 minuti) oltre la più lunga degli ultimi 60 giorni."""
    mie = [(r["giorno"], r["durata_s"]) for r in d["attivita"] if r["sport"] == sport and r["durata_s"] and lunedi - g(120) <= r["giorno"] < lunedi]
    corsa = sport == "corsa"
    recenti = [x for giorno, x in mie if giorno >= lunedi - g(30 if corsa else 60)]
    lontane = max((x for _, x in mie), default=0) * (0.75 if corsa else 0.9)
    tetto = max(max(recenti) * (CRESCITA if corsa else 1.15), cinque(max(recenti)) + (5 if corsa else 10) * MIN) if recenti else lontane
    return max(min(cinque(max(tetto, SEDUTA_INIZIO) + (150 if d.get("atleta") else 0)), cinque(preferenze["durata_max_s"])), SEDUTA_MINIMA)


def _spartisci(volume: float, pesi: list[float], massimo: int) -> list[int]:
    """Divide il volume secondo i pesi senza superare il massimo per seduta."""
    durate, libere, resto = [0.0] * len(pesi), list(range(len(pesi))), volume
    while libere:
        somma = sum(pesi[i] for i in libere)
        piene = [i for i in libere if resto * pesi[i] / somma > massimo]
        if not piene:
            for i in libere:
                durate[i] = resto * pesi[i] / somma
            break
        for i in piene:
            durate[i] = massimo
            resto -= massimo
            libere.remove(i)
    return [cinque(x) for x in durate]


def _quote(n: int, volume: float, b: dict, massimi: dict, sport: list[str], turno: int, gia: dict[str, float], per_gara: bool = False) -> dict[str, list]:
    """Quante sedute e quanto volume a ogni sport, secondo il peso che hanno avuto di recente.

    `gia` = tempo già scritto a mano; `per_gara` = con una gara vicina la corsa non resta fuori quando i giorni sono pochi."""
    noti = sorted((s for s in sport if b["per_sport"][s][0] > 0), key=lambda s: (-b["per_sport"][s][0], sport.index(s)))
    nuovi = [s for s in sport if s not in noti]
    quote: dict[str, list] = {}
    if nuovi and n > min(len(noti), 2):
        nuovo = "corsa" if per_gara and "corsa" in nuovi else nuovi[turno % len(nuovi)]
        quote[nuovo] = [1, min(SEDUTA_INIZIO, massimi[nuovo], volume)]
        if not noti:  # tutto da iniziare: lo stesso sport per tutte le sedute, o a giro se sono più d'uno
            for i in range(1, n):
                s = nuovi[(turno + i) % len(nuovi)]
                quote.setdefault(s, [0, 0.0])
                quote[s][0] += 1
                quote[s][1] += min(SEDUTA_INIZIO, massimi[s])
            return quote
        n, volume = n - 1, volume - quote[nuovo][1]
    totale = sum(b["per_sport"][s][0] for s in noti)
    if not totale:
        return quote
    tutto = volume + sum(gia.values())
    volumi = {s: max(0.0, tutto * b["per_sport"][s][0] / totale - gia.get(s, 0)) for s in noti}
    noti = sorted((s for s in noti if volumi[s]), key=lambda s: -volumi[s])
    scelti = noti[:n]
    if per_gara and scelti and "corsa" in noti and "corsa" not in scelti:
        scelti[-1] = "corsa"
    if not scelti:
        return quote
    # Il tempo degli sport senza posto passa agli altri, ma nessuno cresce oltre il tetto.
    somma = sum(volumi[s] for s in scelti)
    for s in scelti:
        volumi[s] = min(volumi[s] / somma * volume, max(CRESCITA * b["per_sport"][s][0] - gia.get(s, 0), SEDUTA_INIZIO))
    posti = {s: 1 for s in scelti}
    for _ in range(n - len(scelti)):
        s = max(scelti, key=lambda s: volumi[s] / massimi[s] / posti[s])
        posti[s] += 1
    for s in scelti:
        while posti[s] > 1 and volumi[s] / posti[s] < SEDUTA_MINIMA + 5 * MIN:
            posti[s] -= 1
        if volumi[s] >= SEDUTA_MINIMA:
            quote[s] = [posti[s], volumi[s]]
    return quote


def _disponi(liberi: list[date], n: int, q: int, lungo: bool, occupati: set[date], no_dure: set[date], no_lungo: set[date],
             preferito: int | None, vicino_a_lunghe: set[date]) -> dict[date, str] | None:
    """Prova tutte le disposizioni possibili e sceglie la più distesa. Le regole sulle sedute intense non si trattano."""
    migliore, scelta = None, None
    for giorni in combinations(liberi, n):
        presi = sorted(occupati | set(giorni))
        if len(presi) > 6:
            continue
        vicini = sum((b - a).days == 1 for a, b in zip(presi, presi[1:]))
        terne = sum((c - a).days == 2 for a, c in zip(presi, presi[2:]))
        distanze = [(b - a).days for a, b in zip(presi, presi[1:])]
        base = 3 * vicini + 4 * terne + 0.4 * sum(x * x for x in distanze)
        for l in ([x for x in giorni if x not in no_lungo] if lungo else [None]):
            voto_l = 0 if l is None else (0 if l.weekday() == preferito else 60) if preferito is not None else {6: 0, 5: 1}.get(l.weekday(), 6)
            candidate = [x for x in giorni if x != l and x not in no_dure and x not in vicino_a_lunghe and (l is None or abs((x - l).days) > 1)]
            for dure in combinations(candidate, q):
                if any((b - a).days < 2 for a, b in zip(dure, dure[1:])):
                    continue
                lontane = sum(min(3, abs((x - l).days)) for x in dure) if l else 0
                distese = min(((b - a).days for a, b in zip(dure, dure[1:])), default=0)
                voto = (round(base + voto_l - 1.5 * lontane - distese, 3), giorni, l or date.min, dure)
                if migliore is None or voto < migliore:
                    migliore, scelta = voto, {x: "lungo" if x == l else "dura" if x in dure else "facile" for x in giorni}
    return scelta


def _sport_ai_giorni(posti: dict[date, str], quote: dict[str, list], sport_lungo: str | None, sport_duro: list[str], occupati: dict[date, str]) -> dict[date, str]:
    """Alterna gli sport: due giorni di fila di corsa solo se non si può evitare."""
    restano = {s: n for s, (n, _) in quote.items()}
    esito, liberi = {}, []
    duri = list(sport_duro)
    for x in sorted(posti):
        s = sport_lungo if posti[x] == "lungo" else duri.pop(0) if posti[x] == "dura" else None
        if s and restano.get(s):
            esito[x] = s
            restano[s] -= 1
        else:
            liberi.append(x)
    borsa = [s for s, n in restano.items() for _ in range(n)][:len(liberi)]

    def attrito(ordine: tuple) -> tuple:
        tutto = {**occupati, **esito, **dict(zip(liberi, ordine))}
        return (sum((2 if s == "corsa" else 1) for x, s in tutto.items() if tutto.get(x + g(1)) == s), ordine)

    if borsa:
        esito.update(zip(liberi, min(set(permutations(borsa)), key=attrito)))
    return esito


def _fissi(d: dict, lunedi: date) -> list[dict]:
    """I piani scritti a mano di quella settimana, con ciò che serve per girarci intorno."""
    fissi = []
    for p in d["piani"]:
        giorno = date.fromisoformat(p["data"])
        if p.get("origine") != "coach" and lunedi <= giorno < lunedi + g(7):
            e_dura, lunga = _tipo_a_mano(p)
            fissi.append({**p, "giorno": giorno, "secondi": _durata_piano(p, d), "dura": e_dura, "lunga": lunga})
    return fissi


def _dure_vicine(d: dict, lunedi: date) -> set[date]:
    """Giorni impegnativi appena prima e appena dopo la settimana."""
    vicini = {r["giorno"] for r in d["attivita"] if r["giorno"] == lunedi - g(1) and _forse_dura(r)}
    for p in d["piani"]:
        giorno = date.fromisoformat(p["data"])
        if giorno in (lunedi - g(1), lunedi + g(7)) and giorno >= d["oggi"]:
            tipo = (d["istantanee"].get(p["id"]) or {}).get("tipo")
            if tipo in DURE or (tipo is None and _tipo_a_mano(p)[0]):
                vicini.add(giorno)
    return vicini | {x["data"] for x in d["gare"] if x["data"] >= d["oggi"] or x in gare_corse(d)}


def _contesto(d: dict, lunedi: date, gara: dict | None) -> dict:
    """Ciò che `crea` deve sapere oltre a giorno, sport, tipo e durata."""
    c = {"soglie": d["soglie"], "gara": gara if gara and (gara["data"] - lunedi).days <= 70 else None}
    if regole := d.get("regole"):
        c |= {"variante": (lunedi - date(2024, 1, 1)).days // 14, "cambi": d.get("cambi") or {}, "luoghi": (d.get("atleta") or {}).get("luoghi") or [], "niente_dure": regole["niente_dure"]}
        if min(regole["volte"] or 7, len(d["preferenze"]["giorni"])) <= 2 and (d.get("atleta") or {}).get("obiettivo"):
            c["quota"] = QUOTA_DURA_POCHE  # con una o due sedute a settimana il recupero è già lungo
    if prog := _programma(d, lunedi):
        c |= {"gradino": prog["gradino"], "forme": {t: f for t, f in reversed(prog["focus"])}, "ripeti": verdetto.da_ripetere(d.get("verdetti") or [], lunedi)}
    return c


def con_settimana(d: dict, lunedi: date) -> dict:
    """Le richieste fatte per una sola settimana (poco tempo, stanchezza, giorni diversi) valgono solo lì."""
    x = (d.get("speciali") or {}).get(lunedi.isoformat())
    if not x:
        return d
    preferenze, regole = d["preferenze"], {**(d.get("regole") or REGOLE_VUOTE)}
    if x.get("giorni"):
        preferenze = {**preferenze, "giorni": x["giorni"], "lungo": preferenze["lungo"] if preferenze["lungo"] in x["giorni"] else None}
    if x.get("ore_max_s"):
        regole["ore_max_s"] = min(x["ore_max_s"], regole["ore_max_s"] or x["ore_max_s"])
        regole["avvisi"] = [*regole["avvisi"], tr("Questa settimana hai al massimo {}: le sedute si adattano, senza recuperare dopo.", tempo(x['ore_max_s']))]
    if x.get("leggera"):
        regole["scarico"] = tr("Hai chiesto una settimana leggera: meno volume e niente intensità.")
        regole["dure_max"] = 0
    return {**d, "preferenze": preferenze, "regole": regole}


REGOLE_VUOTE = {"crescita": None, "perche_crescita": None, "scarico": None, "lavoro": 1.0, "fermo": None, "sospesi": [], "niente_dure": [], "avvisi": [], "dure_max": 2, "volte": None, "modo": None,
                "obiettivo": None, "ore_max_s": None, "base": None}


def ideale(d: dict, lunedi: date) -> dict:
    d = con_settimana(d, lunedi)
    if prog := _programma(d, lunedi):
        return _su_misura(d, lunedi, prog)
    preferenze, regole = d["preferenze"], d.get("regole") or REGOLE_VUOTE
    sport = [s for s in RESISTENZA if s in preferenze["sport"]]
    attivi = [s for s in sport if s not in regole["sospesi"]]
    fermo = regole["fermo"] or (None if attivi else tr("Tutti gli sport che hai scelto sono in pausa per il dolore segnalato: niente sedute finché non scende."))
    sport = attivi or sport
    al = min(lunedi, d["oggi"])
    affid, b = affidabilita(d, al, sport), riferimento(d["attivita"], lunedi, sport)
    settimana = [lunedi + g(i) for i in range(7)]
    future = sorted((x for x in d["gare"] if x["data"] >= al and x["data"] not in {r["giorno"] for r in d["attivita"] if not r.get("virtuale") and r["giorno"] < al}), key=lambda x: x["data"])
    corse = [x for x in gare_corse(d) if x not in future]
    gara = next((x for x in future if x["data"] >= lunedi), None)
    qui = [x for x in future if settimana[0] <= x["data"] <= settimana[6]]
    quota_gara = mean(fattore_gara(x, future, corse) for x in settimana)
    # Con sole settimane previste davanti, l'inizio dolce finisce quando la previsione ha due settimane attive.
    previste = [r for r in d["attivita"] if r.get("virtuale") and r["giorno"] < lunedi and r["sport"] in sport]
    inizio = affid["inizio"] and not (len(previste) + affid["uscite"] >= 4 and b["settimane"] >= 2)
    prudente = affid["livello"] == "bassa"
    n_giorni = len(preferenze["giorni"])
    perche: list[str] = [fermo] if fermo else list(regole["avvisi"])
    base = regole["base"] if inizio and not b["pausa"] else None

    if inizio:
        tipo, n = "ripresa", max(1, min(3, n_giorni, regole["volte"] or 3))
        volume = max(n * min(SEDUTA_INIZIO, preferenze["durata_max_s"]), min(b["ref"] * 0.9, n * SENZA_DURATA) if not b["pausa"] else 0)
        if base:  # Garmin sa poco, ma la persona ha detto quanto fa: si parte da lì, con un quinto in meno
            n = max(1, min(base["volte"], n_giorni, 4))
            volume = max(volume if n >= 3 else 0, min(base["volume_s"], n * min(base["minuti"], 60) * MIN, n * preferenze["durata_max_s"]))
        tetto = max(volume, b["ref"] * CRESCITA)
        perche.append(tr("Garmin ha pochi dati recenti: parto da ciò che mi hai detto ({} da {} min), con un po' meno per prudenza.", _quante(base['volte'], 'seduta', 'sedute'), base['minuti']) if base else tr("I dati recenti sono pochi ({} in 6 settimane): questo è un inizio dolce e prudente, non un programma su misura.", _quante(affid['uscite'], 'uscita', 'uscite') if affid['uscite'] else tr('nessuna uscita')))
    elif b["pausa"] or (b["ripresa_da"] and b["settimane"] <= 2):
        tipo = "ripresa"
        prima = b["prima"] or b["ref"]
        partenza = prima * (0.6 if (b["pausa"] or 0) < 28 else 0.5)
        volume = partenza if b["pausa"] else min(max(b["ref"] * CRESCITA, prima * 0.5), max(prima * 0.85, b["ref"]))
        tetto = max(volume, b["tetto"])
        perche.append(tr("Dopo una pausa di {} giorni si riparte dal {}% del volume di prima.", b['pausa'], 60 if b['pausa'] < 28 else 50) if b["pausa"]
                      else tr("Le uscite sono riprese da poco ({} {}): per due settimane solo sedute facili.", b['ripresa_da'].day, analisi.MESI[b['ripresa_da'].month - 1]))
        n = None
    else:
        n, tetto, volume = None, b["tetto"], b["ref"]
        lunghe = [x for x in corse if x["distanza_m"] >= 15_000 and fattore_gara(lunedi, [], [x]) < 0.7]
        manca = (gara["data"] - lunedi).days if gara else None
        if qui:
            tipo, volume = "gara", b["ref"] * quota_gara
            perche.append(tr("È la settimana di {}: volume circa a metà e riposo il giorno prima.", qui[0]['nome']))
        elif gara and manca <= 14 and quota_gara < 0.97:
            tipo, volume = "avvicinamento", b["ref"] * quota_gara
            perche.append(tr("{} è vicina: il volume scende al {}% del solito, per arrivarci con meno fatica.", gara['nome'], round(quota_gara * 100)))
        elif lunghe:
            tipo, volume = "ripresa", b["ref"] * quota_gara
            perche.append(tr("Settimana di recupero dopo {}: poco volume e niente intensità.", lunghe[-1]['nome']))
        elif regole["scarico"]:
            tipo, volume = "scarico", b["ref"] * SCARICO
            perche.append(regole["scarico"])
        elif b["di_fila"] >= 3 and b["ref"] >= 120 * MIN and not (manca is not None and manca <= 21):
            tipo, volume = "scarico", b["ref"] * SCARICO
            perche.append(tr("Dopo {} settimane piene di fila, una leggera: circa un terzo di volume in meno e niente intensità.", b['di_fila']))
        else:
            tipo = "costruzione"
            tsb = d["tsb"].get(lunedi.isoformat())
            crescita = CRESCITA_PRUDENTE if prudente else CRESCITA
            if regole["crescita"] is not None:
                crescita = min(crescita, 1 + regole["crescita"])
            if tsb is not None and tsb < -20:
                crescita = 1.0
                perche.append(tr("All'inizio della settimana la fatica era alta (equilibrio {}): il volume non sale.", round(tsb)))
            elif regole["perche_crescita"]:
                perche.append(tr("Si parte da {} a settimana, il tuo volume recente. {}", tempo(b['ref']), regole['perche_crescita']))
            else:
                perche.append(tr("Si parte da {} a settimana, il tuo volume recente, e si cresce al massimo del {}%.", tempo(b['ref']), round((crescita - 1) * 100)))
            volume = b["ref"] * crescita
    if regole["ore_max_s"] and volume > regole["ore_max_s"]:
        volume = float(regole["ore_max_s"])
        tetto = max(volume, min(tetto, volume))

    fissi = _fissi(d, lunedi)
    dure_fisse = {p["giorno"] for p in fissi if p["dura"]} | _dure_vicine(d, lunedi)
    lunghe_fisse = {p["giorno"] for p in fissi if p["lunga"]}
    no_proposte = {x["data"] for x in qui} | {x["data"] - g(1) for x in future}
    no_dure = {x + g(i) for x in dure_fisse for i in (-1, 0, 1)}
    for x in future:
        no_dure |= {x["data"] - g(i) for i in range(3)}
    for x in (*corse, *(x for x in future if x["data"] <= settimana[6])):
        riposo, leggeri = _dopo_gara(x["distanza_m"])
        no_proposte |= {x["data"] + g(i) for i in range(1, riposo + 1)}
        no_dure |= {x["data"] + g(i) for i in range(1, leggeri + 1)}
    di_resistenza = [p for p in fissi if p["sport"] in (*sport, "tutti")]
    occupati = {p["giorno"] for p in fissi} | {x["data"] for x in qui}
    liberi = [x for x in settimana if x.weekday() in preferenze["giorni"] and x not in occupati and x not in no_proposte]

    # Quante sedute: come di solito, almeno tre se il tempo basta, mai meno di 25 minuti l'una.
    if n is None:
        n = max(2, round(sum(b["per_sport"][s][1] for s in sport)))
        if volume >= 90 * MIN:
            n = max(3, n)
        if regole["volte"]:  # con un piano nuovo si sale di una seduta alla volta; con la routine attuale non si va oltre il voluto
            n = min(regole["volte"], n + 1) if regole["modo"] == "nuovo" and tipo == "costruzione" else min(n, regole["volte"])
        if tipo in ("ripresa", "gara"):
            n = min(n, 4)
        n = max(1, min(n, 6, int(volume // (25 * MIN)) or 1))
    totale_fisso = sum(p["secondi"] for p in di_resistenza)
    n_libere = max(0, min(n - len(di_resistenza), len(liberi), 6 - len(occupati)))
    if fermo:
        n_libere = 0
    volume_libero = max(0.0, volume - totale_fisso)
    massimi = {s: _massimo_seduta(d, s, lunedi, preferenze) for s in sport}
    if base:
        massimi |= {s: max(massimi[s], min(cinque(base["minuti"] * MIN), 60 * MIN, cinque(preferenze["durata_max_s"]))) for s in base["sport"] if s in massimi}
    turno = (lunedi - date(2024, 1, 1)).days // 7
    if inizio:
        volume_libero = min(volume_libero, n_libere * (min(base["minuti"], 60) * MIN if base else SENZA_DURATA))
    sedute, q0 = [], 0
    if n_libere and volume_libero >= SEDUTA_MINIMA:
        b_quote = {**b, "per_sport": {s: v if not inizio or v[0] else (0, 0) for s, v in b["per_sport"].items()}}
        if base and (dichiarati := [s for s in base["sport"] if s in sport]):  # senza storico il tempo si divide in parti uguali
            b_quote["per_sport"] = {s: (volume / len(dichiarati), n / len(dichiarati)) if s in dichiarati else (0, 0) for s in sport}
        gia = {s: sum(p["secondi"] for p in di_resistenza if p["sport"] == s) for s in sport}
        quote = _quote(n_libere, volume_libero, b_quote, massimi, sport, turno, gia, bool(gara) and (gara["data"] - lunedi).days <= 70)
        n_libere = sum(v[0] for v in quote.values())
        # Intensità: nessuna se si ricomincia o si scarica; una di norma; due solo con volume e dati sufficienti.
        n_tutte = n_libere + len(di_resistenza)
        q0 = 0
        if tipo in ("costruzione", "avvicinamento", "gara") and not inizio and n_tutte >= 3:
            q0 = 2 if tipo == "costruzione" and n_tutte >= 5 and volume >= 240 * MIN and not prudente else 1
        q0 = min(q0, regole["dure_max"])
        q = max(0, q0 - sum(p["dura"] for p in fissi))
        principale = "corsa" if gara and "corsa" in quote else max(quote, key=lambda s: (quote[s][1] / quote[s][0], -sport.index(s)), default=None)
        vuole_lungo = not lunghe_fisse and tipo != "gara" and not inizio and n_tutte >= 3 and n_libere >= 2
        sport_lungo = principale if vuole_lungo else None
        adatti = []
        for s in sorted((s for s in quote if s != "cammino" and s not in regole["niente_dure"]), key=lambda s: (s != "corsa" if gara else False, -quote[s][0], sport.index(s))):
            posti_liberi = quote[s][0] - (s == sport_lungo)
            media_s = min(quote[s][1] / quote[s][0], massimi[s])
            if posti_liberi and media_s * (0.85 if s == sport_lungo else 1) >= 35 * MIN:
                adatti.append(s)
        duri = [adatti[i % len(adatti)] for i in range(q)] if adatti else []
        while duri and any(duri.count(s) > quote[s][0] - (s == sport_lungo) for s in set(duri)):
            duri.pop()
        posti = None
        for k in range(len(duri), -1, -1):
            posti = _disponi(liberi, n_libere, k, bool(sport_lungo), occupati, no_dure, set(), preferenze["lungo"], {x + g(i) for x in lunghe_fisse for i in (-1, 0, 1)})
            if posti:
                duri = duri[:k]
                break
        if posti:
            per_giorno = _sport_ai_giorni(posti, quote, sport_lungo, duri, {p["giorno"]: p["sport"] for p in di_resistenza})
            durate = {}
            for s, (_, volume_s) in quote.items():
                giorni = [x for x in sorted(posti) if per_giorno.get(x) == s]
                pesi = [LUNGO_RISPETTO_ALLE_ALTRE if posti[x] == "lungo" else 1.0 for x in giorni]
                durate.update(zip(giorni, _spartisci(volume_s, pesi, massimi[s])))
            totale = sum(durate.values()) + totale_fisso
            contesto = _contesto(d, lunedi, gara)
            tipi = _tipi_duri(tipo, turno, contesto["gara"], prudente, regole["obiettivo"])
            lavoro_libero = QUOTA_DURA * totale - sum(p["secondi"] / 3 for p in fissi if p["dura"])
            for x in sorted(posti):
                s, durata = per_giorno.get(x), durate.get(x, 0)
                if not s or durata < SEDUTA_MINIMA:
                    continue
                nuova = None
                if posti[x] == "dura":
                    voluto = tipi.pop(0)
                    if voluto == "ritmo_gara" and s != "corsa":
                        voluto = "soglia"
                    tetto_lavoro = min(lavoro_libero, (10 * MIN if tipo == "gara" else 15 * MIN if prudente else 30 * MIN) * regole["lavoro"])
                    nuova = crea(x, s, voluto, durata, contesto, tetto_lavoro)
                    if nuova:
                        lavoro_libero -= secondi_duri(nuova["struttura"])
                nuova = nuova or crea(x, s, "lungo" if posti[x] == "lungo" and durata >= LUNGO_MINIMO else "facile", durata, contesto)
                if inizio and s == "corsa" and not base:
                    nuova["perche"] = tr("Facile e breve. Alternare corsa e cammino va benissimo: conta uscire, non il passo.")
                sedute.append(nuova)
    q0 = sum(s["tipo"] in DURE for s in sedute) + sum(p["dura"] for p in fissi)
    if tipo in ("gara", "avvicinamento") and any(s["tipo"] in DURE for s in sedute):
        perche.append(tr("Un breve tratto intenso resta: ridurre il volume funziona se l'intensità non sparisce."))

    previsto = sum(s["durata_s"] for s in sedute)
    obiettivo = min(volume, previsto + totale_fisso) if sedute or totale_fisso else 0
    if totale_fisso > volume * 1.02 and di_resistenza:
        perche.append(tr("Ciò che hai scritto a mano vale {}, più del previsto: il coach non aggiunge altro.", tempo(totale_fisso)))
    elif volume - (previsto + totale_fisso) > max(20 * MIN, 0.15 * volume) and not inizio:
        perche.append(tr("Con i giorni e la durata massima che hai scelto si arriva a {}: va bene così, il resto non si aggiunge altrove.", tempo(previsto + totale_fisso)))
    if not fermo and "forza" not in regole["sospesi"]:
        _aggiungi_forza(d, lunedi, preferenze, tipo, inizio, sedute, fissi, occupati, no_proposte, dure_fisse, turno)
    sedute.sort(key=lambda s: s["data"])
    return {"tipo": tipo, "inizio": inizio, "sedute": sedute, "obiettivo_s": obiettivo, "tetto_s": tetto, "riferimento_s": b["ref"], "affidabilita": affid,
            "perche": perche, "dure": q0, "gara": gara, "massimi": massimi, "sport": sport, "fissi": fissi, "no_dure": no_dure, "no_proposte": no_proposte, "fermo": fermo}


def _programma(d: dict, lunedi: date) -> dict | None:
    """La settimana del programma, se la conoscenza è finita."""
    a = d.get("atleta")
    if not a or not a.get("obiettivo"):
        return None
    gara = min((x for x in d["gare"] if x["data"] >= d["oggi"]), key=lambda x: x["data"], default=None) if a["obiettivo"] == "gara" else None
    return programma.settimana(a, gara, max(lunedi, lunedi_di(d["oggi"] + g(1))) if lunedi >= lunedi_di(d["oggi"]) else lunedi, d["oggi"])


def abituale(d: dict, sport: str, lunedi: date) -> dict | None:
    """Quanto dura di solito un'uscita in quello sport: la mediana degli ultimi quattro mesi. Un periodo fermo non la accorcia."""
    fine = min(lunedi, lunedi_di(d["oggi"]))  # nelle settimane previste resta ciò che si sa oggi
    durate = [r["durata_s"] for r in d["attivita"] if r["sport"] == sport and not r.get("virtuale") and (r["durata_s"] or 0) >= 15 * MIN and fine - g(120) <= r["giorno"] < fine]
    if len(durate) < 2:
        return None
    return {"n": len(durate), "tipica_s": median(durate), "lunga_s": max(durate)}


def _ritmo(d: dict, lunedi: date, sport: list[str]) -> dict:
    """Quante sedute e quanto tempo nelle settimane in cui ci si allena davvero. Le settimane vuote dicono quanto si è regolari, non quanto si regge."""
    righe = _settimane([r for r in d["attivita"] if r["sport"] in sport and r["durata_s"]], lunedi, lunedi - g(112), sport)
    volte = [sum(r["per_sport"][s][1] for s in sport) for r in righe]
    piene = [(r["durata_s"], n) for r, n, leggera in zip(righe, volte, _alleggerite(righe)) if n and not leggera]
    ultime = piene[-2:] or [(r["durata_s"], n) for r, n in zip(righe, volte) if n][-2:]
    return {"volume": mean(v for v, _ in ultime) if ultime else 0, "volte": mean(n for _, n in ultime) if ultime else 0, "vuote": sum(not n for n in volte[-8:]), "regolari": sum(n > 0 for n in volte[-4:]), "picco": max(volte[-4:], default=0)}


def _dividi_sport(d: dict, lunedi: date, sport: list[str], n: int, atleta: dict, gara: dict | None, turno: int) -> list[str]:
    """A quale sport va ogni seduta: si guarda chi è rimasto indietro nelle ultime settimane, così con poche sedute gli sport si alternano."""
    recenti = [r for r in d["attivita"] if r["sport"] in sport and r["durata_s"] and lunedi - g(56) <= r["giorno"] < lunedi]
    conta = {s: sum(r["sport"] == s for r in recenti) for s in sport}
    totale = sum(conta.values())
    storia = 0.0 if not totale or atleta["obiettivo"] == "triathlon" else 0.6
    peso = {s: storia * (conta[s] / totale if totale else 0) + (1 - storia) / len(sport) for s in sport}
    if gara and "corsa" in peso:
        peso["corsa"] *= 2
    somma = sum(peso.values())
    mese = [r["sport"] for r in recenti if r["giorno"] >= lunedi - g(21)]
    scelti: list[str] = []
    if atleta["obiettivo"] == "triathlon" and n >= len(sport):  # in parti uguali; il posto che avanza gira
        return [sport[(i if i < n // len(sport) * len(sport) else i + turno) % len(sport)] for i in range(n)]
    if gara and "corsa" in sport:
        scelti.append("corsa")
    while len(scelti) < n:
        k = len(mese) + len(scelti) + 1
        mancanti = [s for s in sport if s not in scelti] if n >= len(sport) and len(scelti) < len(sport) else sport
        mancanti = [s for s in mancanti if scelti.count(s) < ceil(peso[s] / somma * n - 1e-6)] or mancanti  # nessuno sport si prende la settimana
        scelti.append(max(mancanti, key=lambda s: (round(peso[s] / somma * k - mese.count(s) - scelti.count(s), 6), -sport.index(s))))
    return scelti


def _su_misura(d: dict, lunedi: date, prog: dict) -> dict:
    """La settimana dentro il programma. Le durate vengono dalle uscite vere di ogni sport; il programma dice che cosa deve crescere.

    Un periodo con poche uscite riduce quante sedute ci sono e quanto sono intense, non quanto durano: chi pedala un'ora non riparte da venti minuti."""
    preferenze, regole, atleta, oggi = d["preferenze"], d.get("regole") or REGOLE_VUOTE, d["atleta"], d["oggi"]
    sport = [s for s in RESISTENZA if s in preferenze["sport"]]
    attivi = [s for s in sport if s not in regole["sospesi"]]
    fermo = regole["fermo"] or (None if attivi else tr("Tutti gli sport che hai scelto sono in pausa per il dolore segnalato: niente sedute finché non scende."))
    sport = attivi or sport
    affid, b = affidabilita(d, min(lunedi, oggi), sport), riferimento(d["attivita"], lunedi, sport)
    settimana = [lunedi + g(i) for i in range(7)]
    al = min(lunedi, oggi)
    future = sorted((x for x in d["gare"] if x["data"] >= al and x["data"] not in {r["giorno"] for r in d["attivita"] if not r.get("virtuale") and r["giorno"] < al}), key=lambda x: x["data"])
    corse = [x for x in gare_corse(d) if x not in future]
    gara = next((x for x in future if x["data"] >= lunedi), None)
    qui = [x for x in future if settimana[0] <= x["data"] <= settimana[6]]
    quota_gara = mean(fattore_gara(x, future, corse) for x in settimana)
    perche: list[str] = [fermo] if fermo else list(regole["avvisi"])
    prudente = affid["livello"] == "bassa"
    ritmo, note = _ritmo(d, lunedi, sport), {s: abituale(d, s, lunedi) for s in sport}
    note = {s: v for s, v in note.items() if v}
    nuovo = not note and sum(bool(r.get("virtuale")) and r["sport"] in sport and r["giorno"] < lunedi for r in d["attivita"]) < 6  # nessuno sport con almeno due uscite: si parte da ciò che è stato detto

    # Quanto dura una seduta normale, sport per sport.
    limite = preferenze["durata_max_s"]
    dichiarata = (atleta.get("minuti") or 30) * MIN
    normale = {}
    for s in sport:
        if s in note:
            normale[s] = note[s]["tipica_s"]
            if atleta["obiettivo"] != "mantenere" and regole["crescita"] != 0 and s != "nuoto":  # verso il tempo che si è detto di avere, più piano di corsa
                passi = max(0, prog["n"] - 1 - prog["n"] // programma.CICLO)
                normale[s] += max(0, dichiarata - normale[s]) * min(1, passi * (0.03 if s == "corsa" else 0.08))
        elif regole["base"] and s in regole["base"]["sport"]:
            normale[s] = (0.85 if nuovo else 1.0) * dichiarata  # finché non c'è un dato si parte poco sotto ciò che è stato detto
        else:  # sport nuovo: breve, qualunque sia la forma negli altri
            normale[s] = min(dichiarata, SEDUTA_INIZIO)
        normale[s] = min(max(normale[s], SEDUTA_MINIMA + 5 * MIN), limite)
    massimi = {s: min(limite, max(_massimo_seduta(d, s, lunedi, preferenze), cinque(normale[s]) if s not in note or s != "corsa" else 0)) for s in sport}

    # Che settimana è.
    manca = (gara["data"] - lunedi).days if gara else None
    appena = next((x for x in (*corse, *future) if 0 < (lunedi - x["data"]).days <= 7), None)
    lunghe_corse = [x for x in corse if x["distanza_m"] >= 15_000 and fattore_gara(lunedi, [], [x]) < 0.7]
    pausa = b["pausa"] or 0
    crescita = regole["crescita"] if regole["crescita"] is not None else 0.08
    if prog["nome"] == "Dopo la gara":  # senza un obiettivo nuovo non c'è motivo di aumentare
        crescita = 0
    tsb = d["tsb"].get(lunedi.isoformat())
    if qui:
        tipo, misura = "gara", quota_gara
        perche.append(tr("È la settimana di {}: volume circa a metà e riposo il giorno prima.", qui[0]['nome']))
    elif gara and manca <= 14 and quota_gara < 0.97:
        tipo, misura = "avvicinamento", quota_gara
        perche.append(tr("{} è vicina: il volume scende al {}% del solito, per arrivarci con meno fatica.", gara['nome'], round(quota_gara * 100)))
    elif lunghe_corse:
        tipo, misura = "ripresa", quota_gara
        perche.append(tr("Settimana di recupero dopo {}: poco volume e niente intensità.", lunghe_corse[-1]['nome']))
    elif appena:
        tipo, misura = "ripresa", 0.75
        perche.append(tr("Settimana dopo {}: sedute facili e un po' più corte, per recuperare davvero.", appena['nome']))
    elif regole["scarico"]:
        tipo, misura = "scarico", SCARICO
        perche.append(regole["scarico"])
    elif pausa and not nuovo:
        tipo, misura = "ripresa", 0.85 if pausa < 28 else 0.75
        perche.append(tr("Sono {} giorni senza uscite: le sedute ripartono un po' più corte del tuo solito e solo facili. In due settimane si torna a regime.", pausa))
    elif b["ripresa_da"] and b["settimane"] <= 1 and not nuovo:
        tipo, misura = "ripresa", 0.95
        perche.append(tr("Seconda settimana dopo la pausa: durate quasi normali, ancora niente intensità."))
    elif prog["assorbe"] and b["di_fila"] >= 2 and ritmo["volte"] >= 2.5 and ritmo["volume"] >= 120 * MIN:
        tipo, misura = "scarico", 0.85
        perche.append(tr("Quarta settimana del ciclo: un po' meno tempo e niente intensità. È qui che il corpo mette a frutto le tre precedenti."))
    else:
        tipo, misura = "costruzione", 1.0

    # Quante sedute: quante ne fai davvero, una in più per volta fino a quelle che vuoi.
    volute = max(1, min(regole["volte"] or 3, len(preferenze["giorni"]), 6))
    n = max(1, int(ritmo["volte"] + 0.5)) if ritmo["volte"] else min(volute, regole["base"]["volte"] if regole["base"] else 2 if nuovo and atleta.get("livello") == "inizio" else 3)
    if tipo == "costruzione" and crescita > 0 and ritmo["volte"] and n <= ritmo["volte"]:
        n += 1
    n = min(n, volute)
    if tipo == "costruzione" and ritmo["volte"] and n > ritmo["picco"] and n > 1:  # una cosa per volta: o una seduta in più, o sedute più lunghe
        normale.update({s: min(max(v["tipica_s"], SEDUTA_MINIMA + 5 * MIN), limite) for s, v in note.items()})
        perche.append(tr("Rispetto alle ultime settimane c'è una seduta in più: per questo le altre restano alla durata solita."))
    if tipo in ("gara", "avvicinamento", "scarico") and n >= 4:
        n -= 1

    fissi = _fissi(d, lunedi)
    dure_fisse = {p["giorno"] for p in fissi if p["dura"]} | _dure_vicine(d, lunedi)
    lunghe_fisse = {p["giorno"] for p in fissi if p["lunga"]}
    no_proposte = {x["data"] for x in qui} | {x["data"] - g(1) for x in future}
    no_dure = {x + g(i) for x in dure_fisse for i in (-1, 0, 1)}
    for x in future:
        no_dure |= {x["data"] - g(i) for i in range(3)}
    for x in (*corse, *(x for x in future if x["data"] <= settimana[6])):
        riposo, leggeri = _dopo_gara(x["distanza_m"])
        no_proposte |= {x["data"] + g(i) for i in range(1, riposo + 1)}
        no_dure |= {x["data"] + g(i) for i in range(1, leggeri + 1)}
    di_resistenza = [p for p in fissi if p["sport"] in (*sport, "tutti")]
    occupati = {p["giorno"] for p in fissi} | {x["data"] for x in qui}
    liberi = [x for x in settimana if x.weekday() in preferenze["giorni"] and x not in occupati and x not in no_proposte]
    totale_fisso = sum(p["secondi"] for p in di_resistenza)
    n_libere = 0 if fermo else max(0, min(n - len(di_resistenza), len(liberi), 6 - len(occupati)))
    turno = (lunedi - date(2024, 1, 1)).days // 7
    scelti = _dividi_sport(d, lunedi, sport, n_libere, atleta, gara if atleta["obiettivo"] == "gara" else None, turno) if n_libere else []
    n_tutte = len(scelti) + len(di_resistenza)

    # Il volume: cresce rispetto alle ultime settimane piene, ma non chiede mai meno di sedute normali.
    medio = mean(normale[s] for s in scelti) if scelti else mean(normale.values())
    abitudine = max(ritmo["volume"], ritmo["volte"] * medio)
    pieno, cresce = programma.pieno(atleta, gara, medio), 0.0
    if tipo == "costruzione":
        ferma = tsb is not None and tsb < -20
        if ferma:
            perche.append(tr("All'inizio della settimana la fatica era alta (equilibrio {}): il volume non sale.", round(tsb)))
        cresce = 0.0 if ferma else min(crescita, 0.06 if prudente else 0.10)
        volume = min(max(abitudine * (1 + cresce), abitudine + (10 * MIN if cresce else 0)), max(pieno, abitudine))
        volume = max(volume, n * medio) if not ferma else volume  # una seduta in più, di durata normale
    else:
        volume = min(abitudine, max(pieno, ritmo["volume"])) * misura
    volume = max(volume, SEDUTA_MINIMA)
    if regole["ore_max_s"]:
        volume = min(volume, float(regole["ore_max_s"]))
    tetto = max(volume, b["tetto"])

    sedute: list[dict] = []
    if scelti and volume - totale_fisso >= SEDUTA_MINIMA:
        libero = volume - totale_fisso
        while len(scelti) > 1 and libero / len(scelti) < SEDUTA_MINIMA + 5 * MIN:
            scelti.pop()
        quanti = {s: scelti.count(s) for s in sport if s in scelti}
        contesto = _contesto(d, lunedi, gara)
        dolce = nuovo or tipo in ("ripresa", "scarico")
        # Quante sedute intense, e in quale sport.
        q0, lunga_viva = 0, False
        focus = [t for t, _ in prog["focus"]]
        rientro = prog["n"] == 1 and ritmo["vuote"] >= 2
        if rientro and focus and tipo == "costruzione":
            perche.append(tr("Vieni da settimane quasi vuote: la prima resta tutta facile, dalla seconda arriva la seduta intensa."))
        if not dolce and focus and not rientro:
            q0 = 1 if n_tutte >= 3 or tipo != "costruzione" or (prog["n"] > 1 if n_tutte == 2 else prog["nel_giro"] % 2 == 0) else 0
            lunga_viva = bool(gara) and prog["nome"] == "Preparare la gara" and gara["distanza_m"] >= 15_000 and prog["in_fase"] % 2 == 0 and tipo == "costruzione"
            if len(focus) > 1 and not lunga_viva and tipo == "costruzione" and not prudente and atleta.get("livello") in ("costante", "esperto") and volume >= 200 * MIN and n_tutte >= (4 if atleta["livello"] == "esperto" else 5):
                q0 = 2
        q0 = min(q0, regole["dure_max"])
        q = max(0, q0 - sum(p["dura"] for p in fissi))
        # L'uscita lunga: nella gara è di corsa, nel triathlon si alterna, altrimenti dello sport in cui si dura di più.
        principale = "corsa" if gara and atleta["obiettivo"] == "gara" and "corsa" in quanti else None
        if not principale and atleta["obiettivo"] == "triathlon" and {"corsa", "bici"} <= set(quanti):
            principale = "corsa" if prog["nel_giro"] % 3 == 0 else "bici"
        principale = principale or max(quanti, key=lambda s: (s != "nuoto", massimi[s] * (1 + 0.2 * (quanti[s] - 1)), -sport.index(s)))
        sport_lungo = principale if not lunghe_fisse and tipo != "gara" and n_tutte >= 2 else None
        adatti = [s for s in sorted((s for s in quanti if s != "cammino" and s not in regole["niente_dure"]), key=lambda s: (s != "corsa" if gara else False, -(quanti[s] - (s == sport_lungo)), sport.index(s)))
                  if quanti[s] - (s == sport_lungo) > 0 and massimi[s] >= 35 * MIN]
        if prog["prova"]:  # la prova si confronta con la precedente: sempre lo stesso sport
            adatti = sorted((s for s in adatti if s != "nuoto"), key=lambda s: (s != "corsa", sport.index(s)))
        elif len(adatti) > 1 and atleta["obiettivo"] != "gara":  # a turno, non sempre lo stesso
            adatti = adatti[turno % len(adatti):] + adatti[:turno % len(adatti)]
        duri = [adatti[i % len(adatti)] for i in range(q)] if adatti else []
        while duri and any(duri.count(s) > quanti[s] - (s == sport_lungo) for s in set(duri)):
            duri.pop()
        posti = None
        for k in range(len(duri), -1, -1):
            posti = _disponi(liberi, len(scelti), k, bool(sport_lungo), occupati, no_dure, set(), preferenze["lungo"], {x + g(i) for x in lunghe_fisse for i in (-1, 0, 1)})
            if posti:
                duri = duri[:k]
                break
        if posti:
            per_giorno = _sport_ai_giorni(posti, {s: [k, 0] for s, k in quanti.items()}, sport_lungo, duri, {p["giorno"]: p["sport"] for p in di_resistenza})
            punte = massimi if tipo != "costruzione" or cresce else {s: min(massimi[s], cinque(max(note[s]["lunga_s"], normale[s]) + 150)) if s in note else massimi[s] for s in massimi}  # se non si cresce, neanche la lunga
            durate = _durate(posti, per_giorno, normale, punte, libero, atleta, gara, tipo, misura, bool(regole["ore_max_s"]))
            totale = sum(durate.values()) + totale_fisso
            tetto = max(tetto, totale)
            tipi = ["ritmo_gara", "soglia"] if tipo in ("gara", "avvicinamento") and gara else ["soglia"] * 2 if tipo in ("gara", "avvicinamento") else ["soglia", *focus] if prog["prova"] else [*focus, *focus]
            lavoro_libero = contesto.get("quota", QUOTA_DURA) * totale - sum(p["secondi"] / 3 for p in fissi if p["dura"])
            vivace = False
            for x in sorted(posti, key=lambda x: (posti[x] != "dura", x)):
                s, durata = per_giorno.get(x), durate.get(x, 0)
                if not s:
                    continue
                nuova = None
                if posti[x] == "dura":
                    voluto = tipi.pop(0)
                    if voluto == "ritmo_gara" and s != "corsa":
                        voluto = "soglia"
                    tetto_lavoro = min(lavoro_libero, (10 * MIN if tipo == "gara" else 20 * MIN if prudente else 40 * MIN) * regole["lavoro"])
                    di_prova = prog["prova"] and tipo == "costruzione" and not any(y["formato"] == "prova" for y in sedute)
                    nuova = crea(x, s, voluto, durata, {**contesto, "forme": {**contesto["forme"], "soglia": "prova"}} if di_prova else contesto, tetto_lavoro, tr("È la seduta che conta di più in questa fase: allena {}.", prog['allena']) if tipo == "costruzione" and not di_prova
                                 else tr("Serve un punto fermo: la rifarai fra qualche settimana e il confronto dirà se il programma funziona.") if di_prova else "")
                    if nuova:
                        lavoro_libero -= secondi_duri(nuova["struttura"])
                if not nuova:
                    e_lungo = posti[x] == "lungo" and durata >= LUNGO_MINIMO and (durata >= 75 * MIN or durata > min((durate[y] for y in posti if per_giorno.get(y) == s and y != x), default=0))
                    forma = None
                    if not e_lungo and not vivace and s in ("corsa", "bici") and not dolce and s not in regole["niente_dure"] and atleta.get("livello") != "inizio" and n_tutte >= 2 and durata >= 35 * MIN:
                        forma, vivace = {"corsa": "allunghi", "bici": "agilita"}[s], True
                    ritmo_dentro = min(0.3 * durata, lavoro_libero) if e_lungo and lunga_viva and s == "corsa" and s not in regole["niente_dure"] else 0
                    nuova = crea(x, s, "lungo" if e_lungo else "facile", durata, {**contesto, "facile": forma}, ritmo_dentro)
                sedute.append(nuova)
    dure = sum(s["tipo"] in DURE for s in sedute) + sum(p["dura"] for p in fissi)
    if tipo in ("gara", "avvicinamento") and any(s["tipo"] in DURE for s in sedute):
        perche.append(tr("Un breve tratto intenso resta: ridurre il volume funziona se l'intensità non sparisce."))
    partenza = [] if fermo else _partenza(note, normale, sport, ritmo, nuovo, regole, (atleta.get("minuti") or 0) * MIN)
    if not fermo:
        perche += partenza
        if tipo == "costruzione" and regole["perche_crescita"]:
            perche.append(regole["perche_crescita"])

    previsto = sum(s["durata_s"] for s in sedute)
    if totale_fisso > volume * 1.02 and di_resistenza:
        perche.append(tr("Ciò che hai scritto a mano vale {}, più del previsto: il coach non aggiunge altro.", tempo(totale_fisso)))
    if not fermo and "forza" not in regole["sospesi"]:
        _aggiungi_forza(d, lunedi, preferenze, tipo, nuovo, sedute, fissi, occupati, no_proposte, dure_fisse, turno)
    sedute.sort(key=lambda s: s["data"])
    return {"tipo": tipo, "inizio": nuovo, "sedute": sedute, "obiettivo_s": previsto + totale_fisso, "tetto_s": max(tetto, previsto + totale_fisso), "riferimento_s": ritmo["volume"] or b["ref"], "affidabilita": affid, "perche": perche, "dure": dure, "gara": gara,
            "massimi": massimi, "sport": sport, "fissi": fissi, "no_dure": no_dure, "no_proposte": no_proposte, "fermo": fermo, "programma": prog, "partenza": partenza}


def _partenza(note: dict, normale: dict, sport: list[str], ritmo: dict, nuovo: bool, regole: dict, dichiarata: float) -> list[str]:
    """Da dove vengono le durate: ciò che il coach ha capito guardando le uscite."""
    if nuovo:
        return [tr("Garmin non ha ancora abbastanza uscite: parto da ciò che mi hai detto ({} da {} min), con un po' meno per prudenza.", _quante(regole['base']['volte'], 'seduta', 'sedute'), regole['base']['minuti']) if regole["base"]
                else tr("Garmin non ha ancora abbastanza uscite per conoscere le tue durate: si parte breve e facile, e dopo due uscite per sport il piano si regola su quelle.")]
    nomi = {"corsa": tr("di corsa"), "bici": tr("in bici"), "nuoto": tr("a nuoto"), "cammino": tr("a piedi")}
    if not note:
        return []
    voci = [tr("{} {} (la più lunga {})", nomi[s], tempo(v['tipica_s']), tempo(v['lunga_s'])) for s, v in note.items()]
    esito = [tr("Le tue uscite di solito durano {}: le sedute partono da lì.", _elenco(voci))]
    if nuovi := [s for s in sport if s not in note]:
        esito.append(tr("{} non vedo ancora abbastanza uscite: lì si comincia da {}.", _elenco([nomi[s].capitalize() for s in nuovi]), tempo(cinque(normale[nuovi[0]]))))
    if corte := [s for s in note if s != "nuoto" and dichiarata >= 1.3 * note[s]["tipica_s"]]:
        solo_corsa = corte == ["corsa"]
        esito.append(tr("Mi hai detto {} a seduta: {} ci si avvicina poco per volta", tempo(dichiarata), _elenco([nomi[s] for s in corte])) + (tr(", perché lì il corpo si abitua più lentamente.") if solo_corsa else tr(", più in fretta in bici che di corsa, dove l'impatto è maggiore.") if {"corsa", "bici"} <= {*corte} else "."))
    if ritmo["vuote"] >= 2:
        esito.append(tr("Nelle ultime 8 settimane {} sono vuote: per questo le sedute aumentano una alla volta, ma non partono più corte del tuo solito.", ritmo['vuote']))
    return esito


def _durate(posti: dict, per_giorno: dict, normale: dict, massimi: dict, libero: float, atleta: dict, gara: dict | None, tipo: str, misura: float, stretto: bool) -> dict:
    """Quanto dura ogni seduta: la lunga cresce, le altre restano vicine al solito, e ciò che avanza si distribuisce."""
    giorni = [x for x in sorted(posti) if per_giorno.get(x)]
    n, durate = len(giorni), {}
    piena = tipo == "costruzione"
    for x in giorni:
        s = per_giorno[x]
        if posti[x] == "lungo":
            meta = programma.lungo_massimo(atleta, gara if atleta["obiettivo"] == "gara" else None, s)
            punta = min(massimi[s], max(meta, normale[s]), max(1.15 * normale[s], programma.QUOTA_LUNGO.get(n, 0.36) * libero))
            durate[x] = punta if piena else (1.0 if tipo == "scarico" else max(0.75, misura)) * min(massimi[s], max(normale[s], 0.8 * punta))
        else:
            solita = min(massimi[s], normale[s])
            if any(posti[y] == "lungo" and per_giorno[y] == s for y in giorni):  # chi fa solo uscite lunghe non ne fa due: l'altra è più corta
                solita = min(solita, max(75 * MIN, 0.75 * massimi[s]))
            durate[x] = solita * (1.0 if piena else max(0.7, misura))
        durate[x] = max(durate[x], SEDUTA_MINIMA)
    facili = [x for x in giorni if posti[x] != "lungo"] or giorni
    if piena and not stretto:  # un'uscita del piano non è mai più corta di quelle che si fanno di solito
        libero = max(libero, sum(cinque(v + 150) for v in durate.values()))
    avanzo = libero - sum(durate.values())
    if avanzo > 0 and piena:  # si allungano le più corte rispetto al solito, mai oltre un terzo in più
        di_corsa = atleta["obiettivo"] in ("gara", "velocita")
        peso = {x: 1 if per_giorno[x] == "corsa" and not di_corsa else 2 for x in facili}  # il tempo in più va prima dove l'impatto è basso
        for x in sorted(facili, key=lambda x: -peso[x]):
            s = per_giorno[x]
            lunga = max((durate[y] for y in giorni if posti[y] == "lungo" and per_giorno[y] == s), default=massimi[s])
            altri = sum(peso[y] for y in peso)
            in_piu = max(0.0, min(avanzo * peso.pop(x) / altri, min(1.35 * normale[s], massimi[s], lunga if n > 1 else massimi[s]) - durate[x]))
            durate[x] += in_piu
            avanzo -= in_piu
    elif avanzo < 0:  # si toglie prima dalle facili, poi da tutte, senza scendere sotto due terzi del solito finché si può
        for gruppo, minimo in ((facili, 0.85), (giorni, 0.0)):
            avanzo = libero - sum(durate.values())
            if avanzo < 0:
                q = 1 + avanzo / sum(durate[x] for x in gruppo)
                for x in gruppo:
                    durate[x] = max(SEDUTA_MINIMA, durate[x] * max(minimo, q))
    esito = {x: max(SEDUTA_MINIMA, cinque(v + 150)) for x, v in durate.items()}
    esito = {x: min(v, max(SEDUTA_MINIMA, cinque(massimi[per_giorno[x]]))) for x, v in esito.items()}
    while sum(esito.values()) > max(libero, 0) + 1 and any(v > SEDUTA_MINIMA for v in esito.values()):  # l'arrotondamento non supera il volume
        x = max(esito, key=lambda x: (posti[x] != "lungo", esito[x], x))
        x = x if esito[x] > SEDUTA_MINIMA else max(esito, key=lambda x: esito[x])
        esito[x] -= 5 * MIN
    return esito


def _tipi_duri(tipo: str, turno: int, gara: dict | None, prudente: bool, obiettivo: str | None = None) -> list[str]:
    if tipo in ("gara", "avvicinamento"):
        return ["ritmo_gara", "soglia"]
    if prudente:
        return ["soglia", "soglia"]
    coppia = ["soglia", "ripetute"] if turno % 2 else ["ripetute", "soglia"]
    if obiettivo in ("resistenza", "triathlon") and turno % 3:  # due settimane su tre il lavoro che serve di più all'obiettivo
        coppia = ["soglia", "ripetute"]
    elif obiettivo == "velocita" and turno % 3:
        coppia = ["ripetute", "soglia"]
    return ["ritmo_gara", coppia[0]] if gara and turno % 3 == 0 else coppia


def _aggiungi_forza(d, lunedi, preferenze, tipo, inizio, sedute, fissi, occupati, no_proposte, dure_fisse, turno) -> None:
    """Una seduta facoltativa, in un giorno disponibile e mai alla vigilia di intensità o lungo."""
    if "forza" not in preferenze["sport"] or tipo in ("gara", "avvicinamento") or any(p["sport"] == "forza" for p in fissi):
        return
    passate = [r["durata_s"] for r in d["attivita"] if r["sport"] == "forza" and r["durata_s"] and lunedi - g(90) <= r["giorno"] < lunedi]
    durata = max(SEDUTA_MINIMA, cinque(min(preferenze["durata_max_s"], median(passate) if passate and not inizio else SEDUTA_INIZIO, (30 if tipo in ("scarico", "ripresa") else 60) * MIN)))
    per_giorno = {date.fromisoformat(s["data"]): s for s in sedute}
    impegnativi = {x for x, s in per_giorno.items() if s["tipo"] in DURE or s["tipo"] == "lungo"} | dure_fisse | {p["giorno"] for p in fissi if p["lunga"]}
    voti = []
    for i in range(7):
        x = lunedi + g(i)
        if x.weekday() not in preferenze["giorni"] or x in occupati or x in no_proposte or x in impegnativi or x + g(1) in impegnativi:
            continue
        insieme = per_giorno.get(x)
        if insieme and insieme["durata_s"] + (SEDUTA_MINIMA if d.get("atleta") else durata) > preferenze["durata_max_s"]:
            continue
        if not insieme and len(per_giorno.keys() | occupati) >= 6:
            continue
        voti.append((bool(insieme), abs(i - 2), x))
    if voti:
        primo = min(voti)[2]
        quanto = lambda x: max(SEDUTA_MINIMA, cinque(min(durata, preferenze["durata_max_s"] - (per_giorno[x]["durata_s"] if x in per_giorno else 0))))  # noqa: E731
        sedute.append(crea(primo, "forza", "forza", quanto(primo), {"soglie": d["soglie"]}))
        atleta = d.get("atleta") or {}
        if tipo == "costruzione" and not inizio and (atleta.get("obiettivo") in ("forma", "salute") or (atleta.get("eta") or 0) >= 55):
            lontani = [v for v in voti if abs((v[2] - primo).days) >= 2 and (v[0] or len(per_giorno.keys() | occupati | {primo}) < 6)]
            if lontani:
                sedute.append(crea(min(lontani)[2], "forza", "forza", quanto(min(lontani)[2]), {"soglie": d["soglie"]}))


# --- Segnali di oggi -------------------------------------------------------------------------

def segnali(d: dict) -> list[dict]:
    """Ogni voce ha stato e peso. Un dato che manca è «assente»: non vale né bene né male."""
    a = d["oggi"]
    leggi = lambda campo, i: (d["salute"].get((a - g(i)).isoformat()) or {}).get(campo)  # noqa: E731
    solito = lambda campo: [v for i in range(1, 29) if (v := leggi(campo, i)) is not None]  # noqa: E731
    voci = []

    def voce(chiave: str, stato: str, testo: str, peso: int = 0) -> None:
        voci.append({"chiave": chiave, "stato": stato, "testo": testo, "peso": peso if stato == "attenzione" else 0})

    sento = d.get("sento")
    if sento and (sento.get("energia") or sento.get("dolore") is not None or sento.get("sintomi")):
        energia, dolore = sento.get("energia"), sento.get("dolore") or 0
        if sento.get("sintomi"):
            voce("sensazioni", "attenzione", tr("Hai segnalato un sintomo da far vedere"), 3)
        elif dolore >= 4:
            voce("sensazioni", "attenzione", tr("Hai segnalato dolore {} su 10", dolore), 3)
        elif energia is not None and energia <= 2:
            voce("sensazioni", "attenzione", tr("Dici di avere {} energie", tr('pochissime') if energia == 1 else tr('poche')), 2 if energia == 1 else 1)
        elif energia is not None:
            voce("sensazioni", "bene" if energia >= 4 else "neutro", {3: tr("Dici di stare così così"), 4: tr("Dici di stare bene"), 5: tr("Dici di avere molte energie")}[energia])

    hrv, basso, alto = leggi("hrv_ms", 0), leggi("hrv_base_min", 0), leggi("hrv_base_max", 0)
    prima, ultime = solito("hrv_ms"), [v for i in range(7) if (v := leggi("hrv_ms", i)) is not None]
    scesa = len(prima) >= 14 and len(ultime) >= 4 and mean(ultime) < mean(prima) - stdev(prima)
    if hrv is None:
        voce("hrv", "assente", tr("HRV di stanotte: dato assente"))
    elif basso and alto:
        fascia = tr("fascia di Garmin {}–{}", round(basso), round(alto))
        if hrv < basso:
            voce("hrv", "attenzione", tr("HRV {} ms, sotto la {}", round(hrv), fascia), 1)
        elif scesa:
            voce("hrv", "attenzione", tr("HRV {} ms, ma la media di 7 giorni è scesa sotto il tuo solito", round(hrv)), 1)
        elif hrv > alto:
            voce("hrv", "neutro", tr("HRV {} ms, sopra la {}: insolita, non per forza un vantaggio", round(hrv), fascia))
        else:
            voce("hrv", "bene", tr("HRV {} ms, dentro la {}", round(hrv), fascia))
    elif len(prima) >= 14:
        sotto = scesa or hrv < mean(prima) - stdev(prima)
        voce("hrv", "attenzione" if sotto else "bene", tr("HRV {} ms, {} tuo solito ({})", round(hrv), tr('sotto il') if sotto else tr('in linea con il'), round(mean(prima))), 1)
    else:
        voce("hrv", "neutro", tr("HRV {} ms: mancano ancora notti per un confronto", round(hrv)))

    riposo, prima = leggi("fc_riposo", 0), solito("fc_riposo")
    if riposo is None:
        voce("fc_riposo", "assente", tr("Battito a riposo di oggi: dato assente"))
    elif len(prima) < 7:
        voce("fc_riposo", "neutro", tr("Battito a riposo {}: mancano ancora giorni per un confronto", round(riposo)))
    else:
        m, diff = median(prima), riposo - median(prima)
        stato = "attenzione" if diff >= 5 else "neutro" if diff >= 3 else "bene"
        voce("fc_riposo", stato, tr("Battito a riposo {}, ", round(riposo)) + (tr("{} sopra il tuo solito", round(diff)) if diff >= 3 else tr("in linea con il tuo solito ({})", round(m))
             if diff > -3 else tr("sotto il tuo solito ({})", round(m))), 1)

    sonno, prima = leggi("sonno_s", 0), solito("sonno_s")
    if sonno is None:
        voce("sonno", "assente", tr("Sonno di stanotte: dato assente"))
    else:
        m = mean(prima) if len(prima) >= 7 else None
        poco = sonno < 6 * 3600 or (m is not None and sonno < 0.8 * m)
        stato = "attenzione" if poco else "bene" if sonno >= 7 * 3600 or (m and sonno >= 0.95 * m) else "neutro"
        coda = tr(", il tuo solito è {}", tempo(m)) if m else ""
        voce("sonno", stato, tr("Sonno {}{}", tempo(sonno), coda), 2 if sonno < 4.5 * 3600 else 1)

    tsb = d["tsb"].get(a.isoformat())
    if tsb is None or d["giorni_storico"] < 42:
        voce("tsb", "assente", tr("Freschezza: servono 6 settimane di storico con la frequenza cardiaca") if d["giorni_storico"] < 42 else tr("Freschezza: non calcolabile senza frequenza cardiaca"))
    else:
        numero = f"{'+' if round(tsb) > 0 else '−' if round(tsb) < 0 else ''}{abs(round(tsb))}"
        stato = "attenzione" if tsb < -20 else "neutro" if tsb < -10 else "bene"
        voce("tsb", stato, tr("Freschezza {}: ", numero) + (tr("fatica alta") if tsb < -20 else tr("fatica un po' sopra il solito") if tsb < -10 else tr("fatica sotto controllo")), 2 if tsb < -35 else 1)

    ieri = [r for r in d["attivita"] if r["giorno"] == a - g(1) and not r.get("virtuale")]
    allenati = {r["giorno"] for r in d["attivita"] if not r.get("virtuale") and (r["durata_s"] or 0) >= SEDUTA_MINIMA}
    fila = 0
    while a - g(fila + 1) in allenati:
        fila += 1
    if not allenati:
        voce("ieri", "assente", tr("Carico di ieri: nessuna attività scaricata"))
    elif not ieri:
        voce("ieri", "bene", tr("Ieri nessun allenamento registrato"))
    else:
        carichi = [r["carico"] for r in ieri if r.get("carico") is not None]
        peso = tr("carico {}", round(sum(carichi))) if carichi else tempo(sum(r["durata_s"] or 0 for r in ieri))
        if any(dura(r) for r in ieri):
            voce("ieri", "attenzione", tr("Ieri uscita impegnativa, {}", peso), 1)
        elif fila >= 4:
            voce("ieri", "attenzione", tr("{} giorni di allenamento di fila", fila), 1)
        elif any(dura(r) is None for r in ieri):
            voce("ieri", "neutro", tr("Ieri {}, senza frequenza cardiaca: l'intensità non si conosce", peso))
        else:
            voce("ieri", "neutro" if fila >= 2 else "bene", tr("Ieri uscita moderata, {}", peso))
    return voci


def allarmi(voci: list[dict], gia_dura: bool) -> int:
    """Quanti segnali negativi contano. Ieri da solo no: la settimana ne tiene già conto."""
    corpo = sum(v["peso"] for v in voci if v["chiave"] != "ieri")
    ieri = sum(v["peso"] for v in voci if v["chiave"] == "ieri")
    return corpo + (ieri if corpo or gia_dura else 0)


def attenua(s: dict, n: int, contesto: dict) -> dict | None:
    """Un segnale: la stessa seduta, più corta. Due: facile e breve. Tre o più: riposo (None)."""
    if not n:
        return s
    giorno, durata = date.fromisoformat(s["data"]), s["durata_s"]
    if n >= 3 or s["tipo"] == "forza":
        return None
    if n == 1:
        if s["tipo"] in DURE:
            ridotta = crea(giorno, s["sport"], s["tipo"], max(cinque(durata * 0.85), 30 * MIN), contesto, secondi_duri(s["struttura"]) * 0.7,
                           tr("Un segnale consiglia prudenza: stesso tipo di seduta, con meno ripetute."))
            if ridotta:
                return ridotta
            return crea(giorno, s["sport"], "facile", max(cinque(min(durata, 40 * MIN)), SEDUTA_MINIMA), contesto, perche=tr("Un segnale consiglia prudenza: oggi niente intensità."))
        corta = max(cinque(durata * 0.8), min(durata, SEDUTA_MINIMA))
        return crea(giorno, s["sport"], s["tipo"], corta, contesto, perche=tr("Un segnale consiglia prudenza: stessa uscita, un po' più corta."))
    if s["tipo"] in DURE or s["tipo"] == "lungo":
        return crea(giorno, s["sport"], "facile", max(cinque(min(durata, 40 * MIN)), min(durata, SEDUTA_MINIMA)), contesto, perche=tr("Più segnali insieme: oggi solo un'uscita facile e breve."))
    return crea(giorno, s["sport"], "recupero", max(cinque(min(durata * 0.7, 30 * MIN)), min(durata, SEDUTA_MINIMA)), contesto, perche=tr("Più segnali insieme: oggi basta muoversi piano, oppure riposare."))


# --- La settimana reale -------------------------------------------------------------------------

def abbina(piani: list[dict], attivita: list[dict]) -> dict[int, dict]:
    """Come il calendario: ogni attività completa un solo piano dello stesso giorno; prima gli sport precisi."""
    libere, esito = sorted((r for r in attivita if not r.get("virtuale")), key=lambda r: (r.get("inizio") or "", r["id"])), {}
    for p in sorted(piani, key=lambda p: (p["sport"] == "tutti", p["data"], p["id"])):
        r = next((r for r in libere if r["giorno"].isoformat() == p["data"] and p["sport"] in ("tutti", r["sport"])), None)
        if r:
            esito[p["id"]] = r
            libere.remove(r)
    return esito


def _dal_calendario(p: dict, d: dict) -> dict:
    """La seduta come era stata scritta; se l'istantanea manca, ciò che si capisce dalla riga."""
    if vista := d["istantanee"].get(p["id"]):
        return {"carico_previsto": None, "facoltativa": vista.get("tipo") == "forza", **vista, "titolo": p["titolo"], "durata_s": p["durata_s"] or vista["durata_s"], "pianificato_id": p["id"], "svolta_id": None}
    e_dura, lunga = _tipo_a_mano(p)
    tipo = "forza" if p["sport"] == "forza" else "soglia" if e_dura else "lungo" if lunga else "facile"
    return {"chiave": f"{p['data']}.{tipo}", "data": p["data"], "sport": p["sport"], "tipo": tipo, "titolo": p["titolo"], "durata_s": round(_durata_piano(p, d)),
            "distanza_m": p.get("distanza_m"), "zona": None, "struttura": [], "perche": p.get("note") or "", "sensazione": SENSAZIONE[tipo], "dettaglio": "",
            "carico_previsto": None, "facoltativa": tipo == "forza", "stato": "in_calendario", "pianificato_id": p["id"], "svolta_id": None}


def settimana(d: dict, lunedi: date) -> dict:
    """La settimana adattata a oggi, più ciò che serve per spiegarla."""
    d = con_settimana(d, lunedi)
    a, fine = d["oggi"], lunedi + g(6)
    p0 = ideale(d, lunedi)
    fatte = [r for r in d["attivita"] if lunedi <= r["giorno"] <= fine and not r.get("virtuale")]
    piani = [p for p in d["piani"] if lunedi.isoformat() <= p["data"] <= fine.isoformat()]
    svolte = abbina(piani, fatte)
    contesto = _contesto(d, lunedi, p0["gara"])
    perche = list(p0["perche"])

    fisse = []
    for p in piani:
        if p.get("origine") == "coach":
            s = _dal_calendario(p, d)
            r = svolte.get(p["id"])
            s.update(stato="svolta" if r else "saltata" if date.fromisoformat(p["data"]) < a else "in_calendario", svolta_id=r["id"] if r else None)
            fisse.append(s)

    fatte_resistenza = [r for r in fatte if r["sport"] in p0["sport"]]
    allenati = {r["giorno"] for r in fatte if (r["durata_s"] or 0) >= 10 * MIN}
    occupati = {date.fromisoformat(s["data"]) for s in fisse if s["tipo"] != "forza" and s["stato"] in ("in_calendario", "svolta")}
    occupati |= {p["giorno"] for p in p0["fissi"]}
    passate = [s for s in p0["sedute"] if date.fromisoformat(s["data"]) < a]
    proposte = [s for s in p0["sedute"] if date.fromisoformat(s["data"]) >= a and s["tipo"] != "forza" and date.fromisoformat(s["data"]) not in occupati | allenati]

    # Una proposta passata che coincide con un'uscita vera è una seduta riconosciuta.
    riconosciute, usate = [], {r["id"] for r in svolte.values()}
    for s in (s for s in p0["sedute"] if date.fromisoformat(s["data"]) <= a):
        if date.fromisoformat(s["data"]) in occupati or any(f["chiave"] == s["chiave"] for f in fisse):
            continue
        r = next((r for r in fatte if r["giorno"].isoformat() == s["data"] and r["sport"] == s["sport"] and r["id"] not in usate and (r["durata_s"] or 0) >= 0.5 * s["durata_s"]), None)
        if r:
            usate.add(r["id"])
            riconosciute.append({**s, "stato": "svolta", "svolta_id": r["id"]})

    # Le sedute già in calendario prendono il posto di altrettante proposte, anche se il giorno è diverso.
    future_fisse = [s for s in fisse if s["stato"] == "in_calendario"]
    previste = sum(1 for s in p0["sedute"] if date.fromisoformat(s["data"]) >= a and s["tipo"] != "forza" and date.fromisoformat(s["data"]) not in allenati)
    posti = max(0, previste - sum(s["tipo"] != "forza" for s in future_fisse))
    while len(proposte) > posti:
        proposte.remove(next((s for s in reversed(proposte) if s["tipo"] == "facile"), proposte[-1]))

    # Il volume che resta: chi ha fatto di più trova meno; chi ha fatto di meno non deve recuperare.
    svolto = sum(r["durata_s"] or 0 for r in fatte_resistenza)
    a_mano = sum(p["secondi"] for p in p0["fissi"] if p["giorno"] >= a and p["id"] not in svolte and p["sport"] in (*p0["sport"], "tutti"))
    in_calendario = sum(s["durata_s"] for s in future_fisse if s["tipo"] != "forza")
    resto = max(0.0, max(p0["obiettivo_s"], 0) - svolto - a_mano - in_calendario)
    prima_del_taglio = sum(s["durata_s"] for s in proposte)
    if prima_del_taglio > resto + 60:
        proposte = _taglia(proposte, resto, contesto)
        if svolto and proposte:
            perche.append(tr("Hai già fatto più del previsto: le prossime sedute sono più corte."))
        elif svolto and prima_del_taglio:
            perche.append(tr("Tra uscite fatte e sedute in calendario la settimana è già piena: il coach non aggiunge altro."))

    # Il lungo già fatto, o già in calendario, non si ripete.
    lungo = next((s for s in p0["sedute"] if s["tipo"] == "lungo"), None)
    altre = {s["data"]: s["durata_s"] for s in p0["sedute"] if s["tipo"] not in ("lungo", "forza")}
    lunghe_fatte = {r["giorno"] for r in fatte_resistenza if lungo and r["sport"] == lungo["sport"]
                    and (r["durata_s"] or 0) >= max(0.85 * lungo["durata_s"], 1.15 * altre.get(r["giorno"].isoformat(), 0))}
    lunghe = lunghe_fatte | {date.fromisoformat(s["data"]) for s in fisse if s["tipo"] == "lungo" and s["stato"] != "saltata"} | {p["giorno"] for p in p0["fissi"] if p["lunga"]}
    if lunghe:
        proposte = [_facile(s, contesto, tr("Il lungo di questa settimana c'è già: qui basta un'uscita facile.")) if s["tipo"] == "lungo" else s for s in proposte]

    dure = {r["giorno"] for r in d["attivita"] if lunedi - g(1) <= r["giorno"] <= a and _forse_dura(r)}
    # Una seduta intensa svolta come da programma vale come intensa anche se il battito non lo conferma.
    come_previsto = {date.fromisoformat(s["data"]) for s in (*fisse, *riconosciute) if s["stato"] == "svolta" and s["tipo"] in DURE}
    dure |= come_previsto
    fatte_dure = len({r["giorno"] for r in fatte if dura(r) is True} | come_previsto)
    dure_fisse = {date.fromisoformat(s["data"]) for s in future_fisse if s["tipo"] in DURE} | {p["giorno"] for p in p0["fissi"] if p["dura"] and p["giorno"] >= a and p["id"] not in svolte}
    vietati = p0["no_dure"] | {x + g(i) for x in dure | dure_fisse | {x["data"] for x in d["gare"] if x["data"] >= a} for i in (-1, 0, 1)}
    if lunedi <= a <= fine and allarmi(segnali(d), True) >= 2:  # la seduta intensa di oggi può spostarsi, ma non a domani
        vietati |= {a, a + g(1)}
    proposte = _intensita(proposte, max(0, p0["dure"] - fatte_dure - len(dure_fisse)), vietati, lunghe, p0, contesto, passate, svolto + a_mano + in_calendario)

    impegnati = allenati | occupati | {date.fromisoformat(s["data"]) for s in future_fisse}
    while len(impegnati | {date.fromisoformat(s["data"]) for s in proposte}) > 6 and proposte:
        proposte.remove(next((s for s in reversed(proposte) if s["tipo"] == "facile"), proposte[-1]))

    # La forza resta solo se non finisce alla vigilia o nel giorno di una seduta impegnativa.
    giorni_forza_fatta = {r["giorno"] for r in fatte if r["sport"] == "forza"}
    impegnative = {date.fromisoformat(s["data"]) for s in proposte if s["tipo"] in DURE or s["tipo"] == "lungo"} | dure_fisse | {x for x in lunghe if x >= a}
    for s in p0["sedute"]:
        x = date.fromisoformat(s["data"])
        fatte_forza = len(giorni_forza_fatta) + sum(1 for f in fisse if f["tipo"] == "forza" and f["stato"] == "in_calendario") + sum(1 for f in proposte if f["tipo"] == "forza")
        if s["tipo"] != "forza" or x < a or x in allenati or fatte_forza >= sum(f["tipo"] == "forza" for f in p0["sedute"]):
            continue
        insieme = sum(f["durata_s"] for f in (*proposte, *future_fisse) if f["data"] == s["data"])
        if x in impegnative or x + g(1) in impegnative or insieme + s["durata_s"] > max(d["preferenze"]["durata_max_s"], s["durata_s"]) or x in {p["giorno"] for p in p0["fissi"]}:
            continue
        if len(impegnati | {date.fromisoformat(f["data"]) for f in proposte} | {x}) <= 6:
            proposte.append(s)

    altro_s = svolto + a_mano + in_calendario
    proposte = _entro_quota(proposte, altro_s, sum(secondi_duri(s["struttura"]) for s in future_fisse), contesto)

    scontri = sorted(x for x in dure_fisse if x + g(1) in dure_fisse)
    if scontri:
        perche.append(tr("In calendario ci sono due sedute intense di fila, {} e {}: meglio lasciare un giorno in mezzo.", GIORNI[scontri[0].weekday()], GIORNI[(scontri[0].weekday() + 1) % 7]))
    saltate = sum(s["stato"] == "saltata" for s in fisse)
    if saltate:
        perche.append(tr("{}: il tempo perso non si somma ai giorni dopo.", tr('Una seduta saltata resta saltata') if saltate == 1 else tr('Le sedute saltate restano saltate')))

    for tipo, x in contesto.get("ripeti", {}).items():
        if any(s["tipo"] == tipo for s in proposte):
            perche.append(tr("«{}» del {} è andata più forte del previsto: la prossima seduta di quel tipo non aumenta, si consolida.", x["ultimo"]["titolo"], data_breve(x["ultimo"]["giorno"])) if x["ultimo"]["esito"] == "troppo_forte"
                          else tr("«{}» del {} non è stata completata: la prossima seduta di quel tipo non aumenta, si consolida.", x["ultimo"]["titolo"], data_breve(x["ultimo"]["giorno"])))

    sedute = sorted([*fisse, *riconosciute, *proposte], key=lambda s: (s["data"], s["tipo"] == "forza"))
    return {"p0": p0, "inizio": lunedi, "fine": fine, "sedute": sedute, "fatte": fatte, "svolte": svolte, "piani": piani, "perche": perche, "contesto": contesto, "sospesi": (d.get("regole") or REGOLE_VUOTE)["sospesi"],
            "altro_s": altro_s, "svolto_s": svolto, "forza_s": sum(r["durata_s"] or 0 for r in fatte if r["sport"] == "forza")}


def _facile(s: dict, contesto: dict, perche: str = "") -> dict:
    durata = max(SEDUTA_MINIMA, cinque(s["durata_s"] / LUNGO_RISPETTO_ALLE_ALTRE)) if s["tipo"] == "lungo" else s["durata_s"]
    return crea(date.fromisoformat(s["data"]), s["sport"], "facile", min(durata, s["durata_s"]), contesto, perche=perche)


def _entro_tempo(s: dict, massimo: int, contesto: dict) -> dict | None:
    """La stessa seduta nel tempo che c'è; None se resta troppo poco per un allenamento."""
    durata = cinque(massimo)
    if durata < SEDUTA_MINIMA:
        return None
    giorno, tipo = date.fromisoformat(s["data"]), "facile" if s["tipo"] == "lungo" and durata < LUNGO_MINIMO else s["tipo"]
    return (crea(giorno, s["sport"], tipo, durata, contesto, secondi_duri(s["struttura"]) * durata / s["durata_s"], s["perche"] if tipo == s["tipo"] else "")
            or crea(giorno, s["sport"], "facile", durata, contesto, perche=tr("Il tempo è poco per un lavoro intenso fatto bene: meglio un'uscita facile.")))


def _taglia(proposte: list[dict], resto: float, contesto: dict) -> list[dict]:
    """Accorcia le sedute fino al minimo utile; se non basta, toglie le ultime facili."""
    proposte = list(proposte)
    while proposte and len(proposte) * SEDUTA_MINIMA > resto:
        proposte.remove(next((s for s in reversed(proposte) if s["tipo"] == "facile"), proposte[-1]))
    if not proposte:
        return []
    oltre = sum(s["durata_s"] - SEDUTA_MINIMA for s in proposte)
    q = min(1.0, (resto - len(proposte) * SEDUTA_MINIMA) / oltre) if oltre else 1.0
    nuove = []
    for s in proposte:
        giorno, durata = date.fromisoformat(s["data"]), SEDUTA_MINIMA + cinque((s["durata_s"] - SEDUTA_MINIMA) * q)
        tipo = "facile" if s["tipo"] == "lungo" and durata < LUNGO_MINIMO else s["tipo"]
        nuove.append(crea(giorno, s["sport"], tipo, durata, contesto, secondi_duri(s["struttura"]) * durata / s["durata_s"], s["perche"] if tipo == s["tipo"] else "")
                     or crea(giorno, s["sport"], "facile", durata, contesto))
    return nuove


def _entro_quota(sedute: list[dict], altro_s: float, duri_fissi: float, contesto: dict) -> list[dict]:
    """Se la settimana si è accorciata, si accorcia anche la parte intensa: mai oltre il 20% del tempo."""
    esito = list(sedute)
    for i, s in enumerate(sedute):
        if s["tipo"] not in DURE or s["stato"] != "proposta":
            continue
        totale = altro_s + sum(x["durata_s"] for x in esito if x["tipo"] != "forza" and x["stato"] == "proposta")
        altri = duri_fissi + sum(secondi_duri(x["struttura"]) for x in esito if x is not s and x["stato"] == "proposta")
        quota = contesto.get("quota", QUOTA_DURA)
        if secondi_duri(s["struttura"]) > quota * totale - altri + 1:
            giorno = date.fromisoformat(s["data"])
            esito[i] = crea(giorno, s["sport"], s["tipo"], s["durata_s"], contesto, max(0, quota * totale - altri), s["perche"]) or _facile(s, contesto)
    return esito


def _intensita(proposte: list[dict], q: int, vietati: set[date], lunghe: set[date], p0: dict, contesto: dict, passate: list[dict], altro_s: float) -> list[dict]:
    """Rimette le sedute intense dove le regole lo permettono; quella che non trova posto diventa facile."""
    giorno = lambda s: date.fromisoformat(s["data"])  # noqa: E731
    lunghi = lunghe | {giorno(s) for s in proposte if s["tipo"] == "lungo"}
    prese: set[date] = set()

    def va_bene(x: date) -> bool:
        return x not in vietati and not any(abs((x - y).days) < 2 for y in lunghi | prese)

    esito = {s["chiave"]: s for s in proposte}
    voluti = [s["tipo"] for s in p0["sedute"] if s["tipo"] in DURE]
    for s in [s for s in proposte if s["tipo"] in DURE]:
        if len(prese) < q and va_bene(giorno(s)):
            prese.add(giorno(s))
            voluti.remove(s["tipo"])
        else:
            esito[s["chiave"]] = _facile(s, contesto, tr("Vicino c'è già un giorno impegnativo: qui serve un'uscita facile."))
    if len(prese) < q and voluti and p0["sedute"]:
        lavoro = max((secondi_duri(s["struttura"]) for s in p0["sedute"]), default=0)
        totale = sum(s["durata_s"] for s in proposte) + altro_s
        for s in proposte:
            if len(prese) >= q or not voluti:
                break
            if s["tipo"] != "facile" or s["sport"] == "cammino" or not va_bene(giorno(s)):
                continue
            tipo = "soglia" if voluti[0] == "ritmo_gara" and s["sport"] != "corsa" else voluti[0]
            spostata = crea(giorno(s), s["sport"], tipo, s["durata_s"], contesto, min(lavoro, contesto.get("quota", QUOTA_DURA) * totale), tr("Prende il posto della seduta intensa che questa settimana non c'è stata, senza aggiungere tempo."))
            if spostata:
                esito[s["chiave"]] = spostata
                prese.add(giorno(s))
                voluti.pop(0)
    return [esito[s["chiave"]] for s in proposte]


# --- La decisione di oggi ------------------------------------------------------------------------------

def _in_testa(s: dict) -> str:
    if s.get("testa"):
        return s["testa"]
    nome = {
        "facile": {"corsa": tr("di corsa facile"), "bici": tr("in bici, facile"), "nuoto": tr("di nuoto facile"), "cammino": tr("di cammino")},
        "lungo": {"corsa": tr("di corsa lunga"), "bici": tr("in bici, uscita lunga"), "nuoto": tr("di nuoto, seduta lunga"), "cammino": tr("di cammino lungo")},
        "recupero": {"corsa": tr("di corsa pianissimo"), "bici": tr("in bici, pianissimo"), "nuoto": tr("di nuoto sciolto"), "cammino": tr("di passeggiata")},
    }.get(s["tipo"], {}).get(s["sport"])
    if s["tipo"] == "forza":
        return tr("Riposo, oppure {} di forza", tempo(s['durata_s']))
    if nome:
        return f"{tempo(s['durata_s'])} {nome}"
    sport = {"corsa": tr(" di corsa"), "bici": tr(" in bici"), "nuoto": tr(" a nuoto")}.get(s["sport"], "")
    n = sum((b["zona"] or 0) >= 3 for b in s["struttura"])
    if not n:
        return s["titolo"]
    minuti = tempo(next(b["durata_s"] for b in s["struttura"] if (b["zona"] or 0) >= 3))
    return {"soglia": tr("Soglia{}, {} volte {}", sport, n, minuti), "ripetute": tr("Ripetute{}, {} volte {}", sport, n, minuti), "ritmo_gara": tr("Ritmo gara{}, {} volte {}", sport, n, minuti)}[s["tipo"]]


def decisione(d: dict, w: dict, voci: list[dict]) -> dict:
    """Che cosa fare oggi. `w` è la settimana che contiene oggi; le proposte di oggi vengono sostituite da quelle adattate."""
    a, iso = d["oggi"], d["oggi"].isoformat()
    esito = {"data": iso, "consiglio": "riposo", "titolo": tr("Oggi riposo"), "perche": [], "seduta": None, "fatto": False, "attivita_id": None, "a_mano": False}
    fatte = [r for r in w["fatte"] if r["giorno"] == a and (r["durata_s"] or 0) >= 10 * MIN]
    gara_oggi = next((x for x in d["gare"] if x["data"] == a), None)
    gara_domani = next((x for x in d["gare"] if x["data"] == a + g(1)), None)
    negativi = [v["testo"] for v in voci if v["stato"] == "attenzione"]
    assenti = [v for v in voci if v["stato"] == "assente"]

    if w["p0"]["fermo"]:  # viene prima di tutto, anche di una gara o di un'uscita già fatta
        restano = [p for p in w["p0"]["fissi"] if p["giorno"] >= a and p["id"] not in w["svolte"]] or [s for s in w["sedute"] if s["data"] >= iso and s["stato"] == "in_calendario"] or gara_oggi or gara_domani
        esito.update(titolo=tr("Per ora ci si ferma"), fatto=bool(fatte), attivita_id=max(fatte, key=lambda r: r["durata_s"])["id"] if fatte else None)
        esito["perche"] += [w["p0"]["fermo"], *([tr("Ciò che è già in calendario può aspettare: rimandalo.")] if restano else []), tr("Quando cambia qualcosa, dimmelo qui: riparto con calma da dove sei.")]
        return esito
    if fatte:
        r = max(fatte, key=lambda r: r["durata_s"])
        nomi = _elenco([x["nome"] for x in fatte])
        totale = f"{tempo(sum(x['durata_s'] for x in fatte))}"
        esito.update(titolo=tr("Per oggi basta così"), fatto=True, attivita_id=r["id"])
        esito["perche"].append(tr("Hai già fatto {}, {}.", nomi, totale) if not gara_oggi else tr("{} è fatta. Da adesso conta solo recuperare.", gara_oggi['nome']))
        if any(dura(x) for x in fatte):
            esito["perche"].append(tr("È stata un'uscita impegnativa: domani niente intensità."))
        else:
            esito["perche"].append(tr("Il recupero fa parte dell'allenamento: il resto della settimana ne tiene già conto."))
        return esito
    if gara_oggi:
        esito.update(consiglio="intenso", titolo=tr("Oggi c'è {}", gara_oggi['nome']))
        esito["perche"] += [tr("{} km. Riscaldamento breve, primi chilometri con calma.", _migliaia(gara_oggi['distanza_m']))]
        if negativi:
            esito["perche"].append(tr("{}. Parti con prudenza e decidi strada facendo.", negativi[0]))
        return esito

    oggi_ = [s for s in w["sedute"] if s["data"] == iso and s["stato"] in ("proposta", "in_calendario")]
    seduta = next((s for s in oggi_ if s["tipo"] != "forza"), None) or next(iter(oggi_), None)
    a_mano = next((p for p in w["p0"]["fissi"] if p["giorno"] == a and p["id"] not in w["svolte"]), None)
    if a_mano:
        esito["a_mano"] = True
        e_dura, lunga = a_mano["dura"], a_mano["lunga"]
        tipo = "forza" if a_mano["sport"] == "forza" else "soglia" if e_dura else "lungo" if lunga else "facile"
        seduta = {"chiave": f"{iso}.a_mano.{a_mano['id']}", "data": iso, "sport": a_mano["sport"], "tipo": tipo, "titolo": a_mano["titolo"], "durata_s": a_mano.get("durata_s"),
                  "distanza_m": a_mano.get("distanza_m"), "zona": zona_di("soglia" if e_dura else "facile", (d["soglie"] or {}).get(a_mano["sport"])) if a_mano["sport"] in RESISTENZA and not e_dura else None,
                  "struttura": [], "perche": a_mano.get("note") or "", "sensazione": SENSAZIONE[tipo], "dettaglio": "", "stato": "in_calendario", "pianificato_id": a_mano["id"], "svolta_id": None}
    if gara_domani:
        esito.update(titolo=tr("Oggi riposo, domani si gareggia"))
        esito["perche"].append(tr("Domani c'è {}: niente di ciò che fai oggi può migliorarla, la stanchezza sì che può rovinarla.", gara_domani['nome']))
        if seduta:
            esito["perche"].append(tr("In calendario c'è «{}»: meglio saltarla.", seduta['titolo']))
        return esito
    if seduta is None:
        x = w["p0"]
        if not d["ha_storico"]:
            esito["perche"].append(tr("Per proposte tue servono le prime attività: intanto la settimana mostra un inizio dolce."))
        elif a.weekday() not in d["preferenze"]["giorni"]:
            esito["perche"].append(tr("{} non è tra i tuoi giorni di allenamento.", tr(GIORNI[a.weekday()]).capitalize()))
        elif a in x["no_proposte"]:
            esito["perche"].append(tr("Dopo una gara i primi giorni servono a recuperare."))
        else:
            esito["perche"].append(tr("La settimana prevede almeno un giorno libero tra le sedute: è nel recupero che il corpo si adatta."))
        prossima = next((s for s in w["sedute"] if s["data"] > iso and s["stato"] in ("proposta", "in_calendario")), None)
        if prossima:
            esito["perche"].append(tr("Prossima seduta: {}, {}.", minuscola(tr(prossima['titolo'])), GIORNI[date.fromisoformat(prossima['data']).weekday()]))
        return esito

    if seduta["stato"] == "proposta" and seduta["tipo"] == "facile" and allarmi(voci, True) >= 2:
        prevista = next((s for s in w["p0"]["sedute"] if s["data"] == iso and s["tipo"] in DURE and s["durata_s"] == seduta["durata_s"]), None)
        if prevista:  # era intensa: la settimana l'ha già tolta per via dei segnali
            w["sedute"][w["sedute"].index(seduta)] = seduta = prevista
    minuti_oggi = (d.get("sento") or {}).get("tempo_max_s")
    ridotta = False
    if minuti_oggi and not a_mano and seduta["durata_s"] and seduta["durata_s"] > minuti_oggi:
        corta = _entro_tempo(seduta, minuti_oggi, w["contesto"])
        if seduta["stato"] == "proposta":
            i = w["sedute"].index(seduta)
            w["sedute"][i:i + 1] = [corta] if corta else []
            in_calendario = [s for s in w["sedute"] if s["stato"] == "in_calendario"]
            w["sedute"][:] = _entro_quota(w["sedute"], w["altro_s"], sum(secondi_duri(s["struttura"]) for s in in_calendario), w["contesto"])
            corta = next((s for s in w["sedute"] if s["data"] == iso and s["stato"] == "proposta" and s["sport"] == seduta["sport"]), corta) if corta else None
        elif corta:
            corta = {**corta, "stato": "in_calendario", "pianificato_id": seduta["pianificato_id"], "chiave": seduta["chiave"]}
        if corta is None:
            esito.update(consiglio="facile", titolo=tr("{} di mobilità", tempo(minuti_oggi)))
            esito["perche"] += [tr("Con {} non ci sta una seduta utile: bastano movimenti lenti, o una camminata.", tempo(minuti_oggi)), tr("«{}» si salta senza recuperarla.", seduta['titolo'])]
            return esito
        esito["perche"].append(tr("Hai {}: «{}» diventa più corta, senza recuperare domani.", tempo(minuti_oggi), seduta['titolo']))
        seduta, ridotta = corta, True
    e_dura = seduta["tipo"] in DURE
    n = max(allarmi(voci, e_dura), 3 if seduta["sport"] in w["sospesi"] else 0)
    if seduta["sport"] in w["sospesi"] and not negativi:
        negativi = [tr("{} {} è in pausa per il dolore segnalato", tr('La') if seduta['sport'] in ('corsa', 'bici', 'forza') else tr('Il'), seduta['sport'])]
    if a_mano:
        esito["seduta"] = seduta
        if n >= 3:
            esito.update(consiglio="riposo", titolo=tr("Oggi meglio riposare"))
            esito["perche"].append(tr("{}. «{}» può aspettare.", '; '.join(negativi), a_mano['titolo']))
        elif n:
            esito.update(consiglio="facile", titolo=tr("{}, ma con prudenza", a_mano['titolo']))
            esito["perche"].append(f"{'; '.join(negativi)}. " + (tr("Meglio un'uscita facile e breve.") if n == 2 or e_dura else tr("Accorciala di un quarto e resta sul facile.")))
        else:
            esito.update(consiglio="intenso" if e_dura else "normale" if seduta["tipo"] in ("lungo", "forza") else "facile", titolo=a_mano["titolo"])
            esito["perche"].append(tr("È l'allenamento che hai scritto in calendario."))
        _coda_assenti(esito, assenti)
        return esito
    nuova = attenua(seduta, n, w["contesto"])
    if seduta["stato"] == "proposta" and nuova is not seduta:
        i = w["sedute"].index(seduta)
        w["sedute"][i:i + 1] = [nuova] if nuova else []
        if nuova is None:  # riposo pieno: cade anche la forza facoltativa
            w["sedute"][:] = [s for s in w["sedute"] if not (s["data"] == iso and s["stato"] == "proposta")]
        in_calendario = [s for s in w["sedute"] if s["stato"] == "in_calendario"]
        w["sedute"][:] = _entro_quota(w["sedute"], w["altro_s"], sum(secondi_duri(s["struttura"]) for s in in_calendario), w["contesto"])
        nuova = next((s for s in w["sedute"] if s["data"] == iso and s["stato"] == "proposta" and s["tipo"] != "forza"), nuova) if nuova else None
    if nuova is None:
        esito.update(titolo=tr("Oggi meglio riposare"))
        esito["perche"].append(f"{'; '.join(negativi)}." if negativi else "")
        esito["perche"].append(tr("Era prevista «{}»: si salta senza recuperarla.", seduta['titolo']))
        esito["perche"] = [x for x in esito["perche"] if x]
        return esito
    if nuova is not seduta and seduta["stato"] == "in_calendario":
        nuova = {**nuova, "stato": "in_calendario", "pianificato_id": seduta["pianificato_id"], "chiave": seduta["chiave"]}
    esito.update(seduta=nuova, titolo=_in_testa(nuova),
                 consiglio="intenso" if nuova["tipo"] in DURE else "normale" if nuova["tipo"] == "lungo" else "facile")
    if n:
        esito["perche"].append(tr("{}: rispetto a «{}» di {}, oggi ", '; '.join(negativi), seduta['titolo'], tempo(seduta['durata_s'])) + (tr("un po' meno.") if n == 1 else tr("solo un'uscita leggera.")))
    else:
        if not ridotta:
            esito["perche"].append(nuova["perche"])
        presenti = [v for v in voci if v["stato"] in ("bene", "neutro") and v["chiave"] != "ieri"]
        if negativi:  # solo il carico di ieri
            esito["perche"].append(tr("{}: per questo oggi non c'è intensità.", negativi[0]))
        elif presenti:
            esito["perche"].append(tr("Nessun segnale contrario tra quelli disponibili.") if assenti else tr("Nessun segnale contrario questa mattina."))
    _coda_assenti(esito, assenti)
    return esito


def _coda_assenti(esito: dict, assenti: list[dict]) -> None:
    nomi = {"hrv": "HRV", "fc_riposo": tr("battito a riposo"), "sonno": "sonno", "tsb": "freschezza"}
    mancano = [nomi[v["chiave"]] for v in assenti if v["chiave"] in nomi]
    if len(mancano) >= 2:
        esito["perche"].append(tr("Mancano {}: decidi anche in base a come ti senti.", _elenco(mancano)))


# --- Tutto insieme ---------------------------------------------------------------------------------------

def _virtuali(d: dict, w: dict) -> list[dict]:
    """Ciò che resta della settimana come se venisse svolto: serve a prevedere le successive."""
    a, nuove = d["oggi"], []
    for s in w["sedute"]:
        if s["stato"] in ("proposta", "in_calendario"):
            nuove.append({"id": None, "giorno": date.fromisoformat(s["data"]), "sport": s["sport"], "durata_s": s["durata_s"], "dura": s["tipo"] in DURE})
    for p in w["p0"]["fissi"]:
        if p["giorno"] >= a and p["id"] not in w["svolte"]:
            nuove.append({"id": None, "giorno": p["giorno"], "sport": p["sport"], "durata_s": p["secondi"], "dura": p["dura"]})
    return [{"nome": "", "carico": None, "distanza_m": None, "virtuale": True, **r} for r in nuove]


def piano(d: dict, lunedi: date) -> dict:
    """La risposta completa per la settimana richiesta. `d` è descritto in `api_coach._dati`."""
    a, questa = d["oggi"], lunedi_di(d["oggi"])
    voci = segnali(d)
    corrente = settimana(d, questa)
    oggi_ = decisione(d, corrente, voci)
    w, previsione, viste = corrente, False, d["attivita"]
    if lunedi < questa:
        w = settimana(d, lunedi)
        # Il passato si racconta com'è stato: solo ciò che era in calendario e ciò che è stato fatto.
        w["sedute"] = [s for s in w["sedute"] if s["pianificato_id"]]
        w["perche"] = w["perche"][:1]
    elif lunedi > questa:
        avanti = {**d, "attivita": [*d["attivita"], *_virtuali(d, corrente)]}
        x = questa + g(7)
        while True:
            w = settimana(avanti, x)
            if x == lunedi:
                break
            avanti = {**avanti, "attivita": [*avanti["attivita"], *_virtuali(avanti, w)]}
            x += g(7)
        previsione, viste = True, avanti["attivita"]
    p0, sedute = w["p0"], w["sedute"]
    attese = [s for s in sedute if s["tipo"] != "forza" and s["stato"] in ("proposta", "in_calendario")]
    carichi = [r["carico"] for r in w["fatte"] if r["sport"] in p0["sport"] and r.get("carico") is not None]
    previsti = [s["carico_previsto"] for s in p0["sedute"] if s["tipo"] != "forza"]
    completo = previsti and None not in previsti and not p0["fissi"]
    prossima = min((x for x in d["gare"] if x["data"] >= a), key=lambda x: x["data"], default=None)
    affid = p0["affidabilita"]
    volumi = []
    for x in _settimane(viste, lunedi, lunedi - g(42), p0["sport"]):
        previsti_s = sum(r["durata_s"] or 0 for r in viste if r.get("virtuale") and x["inizio"] <= r["giorno"] < x["inizio"] + g(7) and r["sport"] in p0["sport"])
        volumi.append({"inizio": x["inizio"].isoformat(), "durata_s": round(x["durata_s"]), "previsti_s": round(previsti_s)})
    return {
        "oggi": oggi_,
        "settimana": {
            "inizio": w["inizio"].isoformat(), "fine": w["fine"].isoformat(), "tipo": p0["tipo"], "inizio_dolce": p0["inizio"], "previsione": previsione, "passata": lunedi < questa,
            "obiettivo": {"durata_s": round(p0["obiettivo_s"]), "carico": round(sum(previsti)) if completo else None},
            "svolto": {"durata_s": round(w["svolto_s"]), "carico": round(sum(carichi), 1) if carichi else None if w["svolto_s"] else 0},
            "atteso_s": round(sum(s["durata_s"] for s in attese) + sum(p["secondi"] for p in p0["fissi"] if p["giorno"] >= a and p["id"] not in w["svolte"] and p["sport"] in (*p0["sport"], "tutti"))),
            "forza_s": round(w["forza_s"]), "riferimento_s": round(p0["riferimento_s"]), "tetto_s": round(p0["tetto_s"]), "perche": w["perche"], "fermo": p0["fermo"],
        },
        "sedute": sedute,
        "svolte": [{"id": r["id"], "data": r["giorno"].isoformat(), "nome": r["nome"], "sport": r["sport"], "durata_s": r["durata_s"], "distanza_m": r.get("distanza_m"),
                    "carico": r.get("carico"), "impegnativa": dura(r), "zone": r.get("zone")} for r in sorted(w["fatte"], key=lambda r: r.get("inizio") or "")],
        "a_mano": [{"id": p["id"], "data": p["data"], "sport": p["sport"], "titolo": p["titolo"], "durata_s": p.get("durata_s"), "distanza_m": p.get("distanza_m"), "note": p.get("note"),
                    "impegnativo": p["dura"], "svolta_id": w["svolte"][p["id"]]["id"] if p["id"] in w["svolte"] else None} for p in p0["fissi"]],
        "volumi": volumi,
        "zone": {s: analisi.intervalli_zone(d["soglie"][s]) for s in p0["sport"] if _limiti(d["soglie"].get(s))},
        "segnali": [{k: v[k] for k in ("chiave", "stato", "testo")} for v in voci],
        "affidabilita": {"livello": affid["livello"], "motivi": affid["motivi"]},
        "preferenze": d["preferenze"],
        "gara": pubblica_gara(prossima, a) if prossima else None,
        "gare": [pubblica_gara(x, a) for x in d["gare"] if w["inizio"] <= x["data"] <= w["fine"]],
    }


def panorama(d: dict, settimane: int = SETTIMANE_AVANTI) -> list[dict]:
    """Il piano intero in breve: la settimana in corso e le successive, ognuna prevista come se le precedenti venissero svolte."""
    a, x, esito = d["oggi"], lunedi_di(d["oggi"]), []
    for i in range(settimane):
        w = settimana(d, x)
        p0 = w["p0"]
        voci = [{"data": s["data"], "sport": s["sport"], "titolo": s["titolo"], "durata_s": s["durata_s"], "dura": s["tipo"] in DURE, "stato": s["stato"]} for s in w["sedute"] if s["stato"] in ("proposta", "in_calendario")]
        voci += [{"data": r["giorno"].isoformat(), "sport": r["sport"], "titolo": r["nome"], "durata_s": r["durata_s"], "dura": dura(r) is True, "stato": "fatta"} for r in w["fatte"] if r["durata_s"]]
        voci += [{"data": p["data"], "sport": p["sport"], "titolo": p["titolo"], "durata_s": p["secondi"], "dura": p["dura"], "stato": "a_mano"} for p in p0["fissi"] if p["giorno"] >= a and p["id"] not in w["svolte"]]
        prog = p0.get("programma")
        esito.append({"inizio": x.isoformat(), "tipo": p0["tipo"], "fase": {"nome": prog["nome"], "scopo": prog["scopo"]} if prog else None, "partenza": p0.get("partenza") or [], "inizio_dolce": p0["inizio"], "fermo": p0["fermo"], "gara": next((q["nome"] for q in d["gare"] if x <= q["data"] < x + g(7)), None),
                      "durata_s": round(sum(v["durata_s"] for v in voci)), "sedute": sorted(voci, key=lambda v: v["data"])})
        if p0["fermo"]:
            break
        d = {**d, "attivita": [*d["attivita"], *_virtuali(d, w)]}
        x += g(7)
    return esito


def pubblica_gara(x: dict, a: date) -> dict:
    return {**x, "data": x["data"].isoformat(), "giorni_mancanti": (x["data"] - a).days}


def preferenze_dedotte(attivita: list[dict], lunedi: date) -> dict:
    """Finché non le scegli tu: i giorni, gli sport e le durate delle ultime otto settimane."""
    recenti = [r for r in attivita if lunedi - g(56) <= r["giorno"] < lunedi and r["durata_s"]]
    sport = [s for s in SPORT_COACH if sum(r["sport"] == s for r in recenti) >= (2 if s == "forza" else 1)]
    if not any(s in RESISTENZA for s in sport):
        sport = ["corsa", *sport]
    mie = [r for r in recenti if r["sport"] in RESISTENZA]
    conta = [len({r["giorno"] for r in mie if r["giorno"].weekday() == i}) for i in range(7)]
    settimane = len({lunedi_di(r["giorno"]) for r in mie}) or 1
    quanti = min(6, max(3, round(sum(conta) / settimane) + 1))
    # A parità di abitudine, giorni distanziati: martedì, giovedì, sabato, domenica.
    ordine = sorted(range(7), key=lambda i: (-conta[i], (1, 6, 3, 5, 2, 4, 0).index(i)))
    giorni = sorted(ordine[:quanti])
    piu_lunga = max((r["durata_s"] for r in mie), default=0)
    durata = min(4 * 3600, max(3600, -(-int(piu_lunga) // 900) * 900))
    medie = {i: mean(x) for i in giorni if (x := [r["durata_s"] for r in mie if r["giorno"].weekday() == i])}
    lungo = 6 if 6 in giorni else 5 if 5 in giorni else max(medie, key=lambda i: (medie[i], i)) if medie else giorni[-1]
    return {"giorni": giorni, "sport": sport, "durata_max_s": durata, "lungo": lungo, "dedotte": True}


# --- Spiegazioni ------------------------------------------------------------------------------------------

SPIEGAZIONI = {
    "coach": analisi._s(
        "Come decide il coach",
        "Regole fisse, scritte qui: con gli stessi dati la risposta è sempre la stessa.",
        "1. La settimana si scrive da ciò che hai fatto prima del lunedì, nei giorni e negli sport che hai scelto.\n"
        "2. Mai due sedute intense in giorni vicini, contando quelle già fatte e quelle scritte a mano. Nessuna accanto al lungo.\n"
        "3. Almeno un giorno a settimana resta libero.\n"
        "4. Ogni giorno si guarda ciò che è successo: il fatto si sottrae, il saltato non si recupera.\n"
        "5. I segnali di oggi possono solo alleggerire, mai aggiungere.",
        "Attività, soglie, sonno, HRV, battito a riposo, calendario e gare. Restano su questo computer.",
        "Prove solide: allenarsi con regolarità e recuperare funziona; ridurre il volume prima di una gara migliora la prestazione. "
        "Consuetudine: il giorno esatto di ogni seduta, un giorno libero fisso, le 48 ore tra due sedute intense. "
        "Il coach non conosce dolori, impegni e motivazione: quelli li conosci tu.",
    ),
    "coach_volume": analisi._s(
        "Quanto fare in una settimana",
        "Si parte dal tempo che hai fatto davvero, non da un modello.",
        "Durata di una seduta = la mediana delle tue uscite in quello sport negli ultimi 120 giorni (servono almeno due uscite). Le sedute facili restano lì vicino; cresce soprattutto l'uscita lunga.\n"
        "Numero di sedute = quante ne fai davvero, una in più per volta fino a quelle che vuoi. Un mese vuoto riduce quante sono, non quanto durano.\n"
        "Se hai detto di avere più tempo, le sedute si allungano verso quella durata: ogni settimana dell'8% della distanza che manca in bici e a piedi, del 3% di corsa. Mai insieme a una seduta in più.\n"
        "Costruzione: il tempo totale cresce di circa l'8%, fino al 10% se tutto va bene, al massimo il 6% con pochi dati, zero se la freschezza è sotto −20. Una seduta in più conta a parte.\n"
        "Quarta settimana: con almeno due ore a settimana, 15% di tempo in meno e niente intensità.\n"
        "Ripresa: dopo 14 giorni senza uscite durate all'85%, dopo 28 al 75%, solo facile per due settimane.\n"
        "Limite di ogni seduta: di corsa il 10% (o 5 minuti) oltre la più lunga degli ultimi 30 giorni; negli altri sport il 15% (o 10 minuti) oltre la più lunga degli ultimi 60.\n"
        "Finché non rispondi alle domande del coach si usa solo la media delle ultime 4 settimane.",
        "La durata delle attività negli sport scelti. La forza si conta a parte.",
        "Prove: in 5205 persone che corrono, le uscite oltre il 10% più lunghe della più lunga degli ultimi 30 giorni erano associate a più infortuni; "
        "l'aumento da una settimana all'altra no (British Journal of Sports Medicine, 2025; è un'osservazione, non prova la causa). "
        "In uno studio con sorteggio su 532 principianti la «regola del 10%» non ha ridotto gli infortuni (Buist, 2008). "
        "Lo studio riguarda la corsa: per bici, nuoto e cammino, dove l'impatto è minore, il limite più largo è una scelta dell'app. Consuetudine: le percentuali di crescita e di ripresa e lo scarico ogni quarta settimana. Sono scelte prudenti, non soglie dimostrate.",
    ),
    "coach_intensita": analisi._s(
        "Facile e intenso",
        "Quasi tutto il tempo previsto è facile; l'intensità sta in una seduta, al massimo due.",
        "Facile = zone 1 e 2. Soglia = dal 95 al 100% della tua frequenza alla soglia. Ripetute = zona 5. Ritmo gara = una fascia attorno alla soglia, più bassa per le gare lunghe.\n"
        "Minuti in zona 3 o più: al massimo il 20% della settimana, il 30% se le sedute chieste sono una o due: in mezzo c'è già molto riposo. Due sedute intense solo con almeno 5 uscite (4 per chi ha esperienza), più di 3 ore e dati sufficienti.\n"
        "Ogni fase del piano ha il suo tipo di seduta intensa, e di settimana in settimana i tratti forti si allungano. La seduta di prova si ripete dopo qualche settimana per vedere se il programma funziona.\n"
        "Un'uscita fatta conta come intensa se ha almeno 10 minuti sopra il 95% della soglia, più di 80 punti di carico all'ora, o 150 in tutto. "
        "Se la frequenza cardiaca manca, nel dubbio il giorno dopo resta facile.\n"
        "Se mancano le zone, valgono solo le sensazioni da 1 a 10.",
        "Le zone e la soglia dell'app, per ogni sport. Per i piani scritti a mano, le parole del titolo e delle note (ripetute, soglia, gara…).",
        "Prove: in 17 studi (437 persone) lasciare quasi tutto il tempo sul facile dà un piccolo vantaggio sul massimo consumo di ossigeno, "
        "ma nessuna differenza nelle prove a tempo rispetto ad altre divisioni (Sports Medicine, 2024). "
        "L'80% è un'abitudine di chi si allena molto, ragionevole ma non una soglia dimostrata; con poche ore a settimana le prove sono deboli. "
        "Nelle ripetute brevi il battito sale in ritardo: vale di più la sensazione.",
    ),
    "coach_segnali": analisi._s(
        "I segnali di oggi",
        "Un segnale negativo accorcia, due portano a un'uscita leggera, tre al riposo.",
        "HRV: attenzione sotto la fascia di Garmin, o se la media di 7 giorni scende di una deviazione standard sotto quella dei 28 precedenti.\n"
        "Battito a riposo: attenzione da 5 battiti sopra la mediana di 28 giorni.\n"
        "Sonno: attenzione sotto 6 ore o sotto l'80% del solito; sotto 4 ore e mezza vale doppio.\n"
        "Freschezza: attenzione sotto −20, doppia sotto −35.\n"
        "Ieri: conta solo insieme a un altro segnale, perché la settimana ne tiene già conto.",
        "Le misure di oggi di Garmin e il tuo solito degli ultimi 28 giorni. Un dato che manca è «assente»: non vale come buona notizia.",
        "Prove: una notte di sonno perso peggiora in media la prestazione del 7–8% (69 studi, 2022). "
        "Guidarsi con l'HRV ha dato risultati simili a un programma fisso: i vantaggi su forma e prestazione sono piccoli e non certi (8 studi, 2021). "
        "In 56 studi le sensazioni riferite dalle persone hanno seguito il carico meglio delle misure oggettive (Saw, 2016): se non ti senti bene, conta più dell'orologio. "
        "Consuetudine: i 5 battiti, i limiti della freschezza e la somma dei segnali.",
    ),
    "coach_gara": analisi._s(
        "Prima e dopo una gara",
        "Meno volume, stessa intensità: la fatica scende e la forma resta.",
        "Ultimi 7 giorni: circa metà del volume, un breve richiamo al ritmo, riposo il giorno prima. Da 15 km in su, riduzione anche nella settimana precedente (75%).\n"
        "Dopo: 1, 2 o 4 giorni senza proposte e 4, 9 o 21 senza intensità, per gare sotto i 15 km, sotto i 30 km e oltre.",
        "La gara che hai scritto: data e distanza. Viene trattata come una gara di corsa. Una gara passata conta solo se quel giorno c'è un'uscita lunga almeno la metà.",
        "Prove: in 14 studi ridurre il volume del 41–60% per non più di 21 giorni, senza togliere intensità, migliora le prove a tempo (PLOS One, 2023). "
        "Riguardano soprattutto persone molto allenate; con poche ore a settimana l'effetto è meno noto. "
        "Consuetudine: i giorni di recupero dopo la gara e il riposo alla vigilia.",
    ),
    "coach_diario": analisi._s(
        "Il diario",
        "Lo sforzo che senti tu, da 1 a 10, vale quanto il battito: insieme dicono come stai reagendo.",
        "Ogni seduta raccontata si confronta con lo sforzo previsto. Oltre un punto sopra il previsto = «più dura».\n"
        "Due sedute più dure in 14 giorni, o due volte poche energie in 10: volume fermo e tratti intensi più corti. Entrambe le cose: settimana leggera.\n"
        "Almeno 4 racconti in linea in 21 giorni e 4 sedute su 5 fatte: si può crescere, fino al 10%. Altrimenti al massimo l'8%.\n"
        "Dolore 1–3: solo facile. Da 4: pausa per gli sport che caricano quella zona. Da 7, o con sintomi: stop e medico.",
        "Ciò che scrivi nel diario e le sedute del coach messe in calendario. Restano su questo computer.",
        "Prove: 36 studi confermano che lo sforzo riferito, moltiplicato per la durata, descrive bene il carico in molti sport (Haddad, 2017). "
        "In uno studio su 38 persone con dolore al tendine d'Achille, continuare entro 5 su 10 non ha peggiorato il recupero; erano però seguite da professionisti, per questo qui il limite è più basso. "
        "Consuetudine: il numero di sedute e i giorni che fanno scattare ogni regola. Non è una valutazione medica.",
    ),
    "coach_percorso": analisi._s(
        "La strada",
        "Tre tappe, una alla volta: prima la regolarità, poi la base, poi ciò che serve al tuo obiettivo.",
        "Regolarità: tre settimane, tra le ultime cinque, con il numero di sedute indicato (al massimo una in più di prima).\n"
        "Base: secondo l'obiettivo, 150 minuti a settimana, una seduta più lunga del 30% rispetto a quando ci siamo conosciuti, o quattro sedute di forza in quattro settimane.\n"
        "Specifico: tratti veloci, ritmo gara, cambi o abitudine che dura.",
        "Le tue attività Garmin da quando hai finito la conoscenza e le otto settimane prima.",
        "Le tappe sono una guida pratica, non soglie dimostrate. I 150 minuti sono la quantità minima indicata dall'Organizzazione mondiale della sanità per la salute. Arrivare più tardi non è un errore.",
    ),
    "coach_affidabilita": analisi._s(
        "Quanto fidarsi",
        "Più uscite e misure recenti ci sono, più la proposta è tua.",
        "Inizio dolce: meno di 4 uscite o meno di 2 settimane attive nelle ultime 6. Solo sedute facili, uguali per tutti.\n"
        "Bassa: meno di 12 uscite in 6 settimane, meno di 42 giorni di storico o zone assenti. Al massimo una seduta sostenuta, crescita entro il 6%.\n"
        "Buona: almeno 16 uscite, 120 giorni di storico, soglia non stimata, HRV in 20 notti su 28 e frequenza cardiaca in 4 uscite su 5.\n"
        "Media: tutto il resto.",
        "Le attività negli sport scelti e le misure di salute.",
        "I numeri sono una scelta di prudenza dell'app. Un'affidabilità buona descrive i dati, non garantisce il risultato.",
    ),
}
