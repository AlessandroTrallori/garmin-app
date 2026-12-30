"""Assistente per la salute: calcoli puri, senza database.

Riceve giorni già letti e restituisce abitudini, scoperte, opportunità, piano e risultati.
Tre regole valgono ovunque: un dato assente è `None` e non pesa; una differenza conta solo se supera sia il rumore
personale sia una soglia pratica; due cose che vanno insieme sono un'associazione, mai una causa.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from datetime import date, timedelta
from statistics import mean, median, stdev

import coach
import lingua
from fonti_salute import FONTI, SOLIDITA  # noqa: F401  (li leggono le prove)
from lingua import tr, virgola

G = timedelta
GIORNI = coach.GIORNI
MINIMO = 14  # giorni validi su 28 per dare un consiglio
AZIONI_INSIEME = 2
PRIMI_SEGNALI, GIUDIZIO = 14, 28  # giorni validi dopo l'inizio di un'azione

# nome, come si legge, differenza che ha senso notare, verso buono (0 = dipende), solo a giornata finita
METRICHE = {
    "passi": ("Passi", "passi", 800, 1, True),
    "minuti_eq": ("Minuti attivi", "min", 8, 1, True),
    "sonno_s": ("Durata del sonno", "durata", 900, 1, False),
    "inizio_min": ("Ora di addormentarsi", "ora", 20, 0, False),
    "fine_min": ("Ora del risveglio", "ora", 20, 0, False),
    "sveglio_s": ("Veglia durante la notte", "durata", 600, -1, False),
    "fc_riposo": ("Battito a riposo", "bpm", 2, -1, False),
    "hrv_ms": ("Variabilità del battito (HRV)", "ms", 4, 0, False),
    "stress": ("Indice di stress Garmin", "su 100", 4, -1, True),
    "scarto_sveglia": ("Distanza dal tuo orario di risveglio", "min", 10, -1, False),
}
GRUPPI = {  # ciò che si può escludere dall'analisi
    "movimento": ("Passi e minuti attivi", ("passi", "piani", "min_moderati", "min_vigorosi", "minuti_eq", "kcal_attive")),
    "cuore": ("Battito a riposo e HRV", ("fc_riposo", "hrv_ms", "hrv_base_min", "hrv_base_max")),
    "sonno": ("Sonno", ("sonno_s", "profondo_s", "rem_s", "leggero_s", "sveglio_s", "risvegli", "inizio_min", "fine_min", "pisolini_s")),
    "stress": ("Stress e Body Battery", ("stress", "stress_medio_s", "stress_alto_s", "stress_totale_s", "bb_max", "bb_min")),
    "respiro": ("Respiro e ossigenazione", ("spo2", "respiro")),
    "peso": ("Peso e composizione", ("peso_kg", "grasso_pct")),
    "attivita": ("Allenamenti", ()),
}


# --- Parole -------------------------------------------------------------------------------------

def ora(minuti: float) -> str:
    m = round(minuti) % 1440
    return f"{m // 60}:{m % 60:02d}"


def valore(x: float, metrica: str, differenza: bool = False) -> str:
    unita = METRICHE[metrica][1]
    if unita == "durata":
        return coach.tempo(x)
    if unita == "ora" and not differenza:
        return ora(x)
    if unita == "ora":
        return tr("{} minuti", round(x))
    n = f"{round(x):,}"
    if lingua.attuale() == "it":
        n = n.replace(",", ".")
    return f"{n} {tr('minuti' if unita == 'min' else 'punti' if unita == 'su 100' and differenza else unita)}"


def _al(x: float, passo: int) -> int:
    return int(math.floor(x / passo + 0.5) * passo)


# --- Statistica, poca e prudente ----------------------------------------------------------------

def _autocorrelazione(v: list[float]) -> float:
    if len(v) < 8:
        return 0.0
    m = mean(v)
    sotto = sum((x - m) ** 2 for x in v)
    return max(0.0, min(0.9, sum((a - m) * (b - m) for a, b in zip(v, v[1:])) / sotto)) if sotto else 0.0


def _errore2(v: list[float]) -> float:
    """Varianza della media: giorni vicini si somigliano, quindi valgono meno di giorni indipendenti."""
    r = _autocorrelazione(v)
    return stdev(v) ** 2 / max(2.0, len(v) * (1 - r) / (1 + r))


def confronta(prima: list[float], dopo: list[float], metrica: str, minimo: int = MINIMO) -> dict | None:
    """Differenza tra due periodi con il suo margine. `chiaro` solo se supera sia il rumore sia la soglia pratica."""
    if len(prima) < minimo or len(dopo) < minimo:
        return None
    d = mean(dopo) - mean(prima)
    margine = 2.1 * math.sqrt(_errore2(prima) + _errore2(dopo))
    soglia, verso = METRICHE[metrica][2:4]
    chiaro = abs(d) > margine and abs(d) >= soglia
    return {"prima": mean(prima), "dopo": mean(dopo), "differenza": d, "margine": margine, "n_prima": len(prima), "n_dopo": len(dopo), "chiaro": chiaro,
            "bene": None if not chiaro or not verso else d * verso > 0}


def _ranghi(v: list[float]) -> list[float]:
    ordine, r, i = sorted(range(len(v)), key=v.__getitem__), [0.0] * len(v), 0
    while i < len(v):
        j = i
        while j + 1 < len(v) and v[ordine[j + 1]] == v[ordine[i]]:
            j += 1
        for k in range(i, j + 1):
            r[ordine[k]] = (i + j) / 2
        i = j + 1
    return r


def correlazione(x: list[float], y: list[float]) -> tuple[float, float]:
    """Spearman e probabilità che esca per caso, corretta per i giorni che si somigliano."""
    a, b = _ranghi(x), _ranghi(y)
    if len(set(a)) < 3 or len(set(b)) < 3:
        return 0.0, 1.0
    ma, mb = mean(a), mean(b)
    r = sum((p - ma) * (q - mb) for p, q in zip(a, b)) / math.sqrt(sum((p - ma) ** 2 for p in a) * sum((q - mb) ** 2 for q in b))
    prodotto = _autocorrelazione(x) * _autocorrelazione(y)
    n = len(x) * (1 - prodotto) / (1 + prodotto)
    z = math.atanh(max(-0.999, min(0.999, r))) * math.sqrt(max(1.0, n - 3))
    return r, math.erfc(abs(z) / math.sqrt(2))


# --- Il periodo ---------------------------------------------------------------------------------

class Periodo:
    """I giorni fino a oggi, già ripuliti da ciò che si è scelto di escludere e dai giorni senza orologio."""

    def __init__(self, giorni: dict[date, dict], attivita: list[dict], oggi: date, esclusi: tuple | list = ()):
        self.oggi = oggi
        via = {c for g in esclusi for c in GRUPPI[g][1]}
        self.giorni = {g: {k: v for k, v in x.items() if k not in via} for g, x in giorni.items() if g <= oggi}
        self.attivita = [] if "attivita" in esclusi else [r for r in attivita if r["giorno"] <= oggi]
        self.esclusi = tuple(esclusi)
        for x in self.giorni.values():
            m, v = x.get("min_moderati"), x.get("min_vigorosi")
            x["minuti_eq"] = None if m is None and v is None else (m or 0) + 2 * (v or 0)
            # Meno di 6 ore di misure: l'orologio era sul comodino, i passi di quel giorno ingannano.
            if x.get("stress_totale_s") is not None and x["stress_totale_s"] < 6 * 3600 and (x.get("passi") or 0) < 3000:
                x["passi"] = x["minuti_eq"] = x["stress"] = None

    def leggi(self, metrica: str, g: date) -> float | None:
        if g == self.oggi and metrica in METRICHE and METRICHE[metrica][4]:
            return None  # la giornata non è finita
        return (self.giorni.get(g) or {}).get(metrica)

    def valori(self, metrica: str, da: date, a: date) -> list[float]:
        if metrica == "scarto_sveglia":
            v = self.valori("fine_min", da, a)
            m = median(v) if v else 0
            return [abs(x - m) for x in v]
        return [v for i in range((a - da).days + 1) if (v := self.leggi(metrica, da + G(i))) is not None]

    def ultimi(self, metrica: str, n: int, salta: int = 0) -> list[float]:
        fine = self.oggi - G(salta + (1 if metrica in METRICHE and METRICHE[metrica][4] else 0))
        return self.valori(metrica, fine - G(n - 1), fine)


def _media(v: list[float], minimo: int = 1) -> float | None:
    return mean(v) if len(v) >= minimo else None


def regolarita(p: Periodo, n: int = 28) -> dict | None:
    """Quanto sono stabili gli orari. L'indice 0–100 segue l'idea del Sleep Regularity Index, ma usa solo inizio e fine della notte."""
    notti = [(g, x["inizio_min"], x["fine_min"]) for i in range(n - 1, -1, -1) if (x := p.giorni.get(g := p.oggi - G(i))) and x.get("inizio_min") is not None and x.get("fine_min") is not None]
    if len(notti) < MINIMO:
        return None
    inizio, fine = [x[1] for x in notti], [x[2] for x in notti]
    diversi = [abs(b[1] - a[1]) + abs(b[2] - a[2]) for a, b in zip(notti, notti[1:]) if (b[0] - a[0]).days == 1]
    feriali = [(a + b) / 2 for g, a, b in notti if g.weekday() < 5]
    liberi = [(a + b) / 2 for g, a, b in notti if g.weekday() >= 5]
    sveglie = [b for g, _, b in notti if g.weekday() < 5]
    return {"n": len(notti), "date": [g.isoformat() for g, _, _ in notti], "sveglia": median(sveglie) if len(sveglie) >= 7 else median(fine), "inizio": median(inizio), "fine": median(fine), "var_inizio": stdev(inizio), "var_fine": stdev(fine),
            "indice": max(0, round(100 - 200 * mean(min(d, 1440) for d in diversi) / 1440)) if len(diversi) >= 7 else None,
            "weekend": mean(liberi) - mean(feriali) if len(liberi) >= 3 and len(feriali) >= 7 else None,
            "inizi": [round(x) for x in inizio], "fini": [round(x) for x in fine]}


# --- Abitudini -----------------------------------------------------------------------------------

def abitudine(p: Periodo, m: str) -> dict:
    nome, unita, soglia, _, a_fine = METRICHE[m]
    ultimo = p.oggi - G(1 if a_fine else 0)
    oggi_, sette, mese, prima, tre = p.leggi(m, ultimo), p.ultimi(m, 7), p.ultimi(m, 28), p.ultimi(m, 28, 28), p.ultimi(m, 90)
    base = p.ultimi(m, 28, 7)
    esito = {"chiave": m, "nome": nome, "unita": unita, "giorno": oggi_, "settimana": _media(sette, 4), "mese": _media(mese, MINIMO), "trimestre": _media(tre, 45),
             "n": {"settimana": len(sette), "mese": len(mese), "trimestre": len(tre)}, "fascia": None, "insolito": None, "tendenza": None, "frase": ""}
    if len(base) >= MINIMO:
        m0, s = mean(base), max(stdev(base), soglia / 2)
        esito["fascia"] = [m0 - s if unita == "ora" else max(0, m0 - s), m0 + s]
        if oggi_ is not None and abs(oggi_ - m0) > 2 * s:
            esito["insolito"] = "sopra" if oggi_ > m0 else "sotto"
    c = confronta(prima, mese, m)
    esito["tendenza"] = c
    if len(mese) < MINIMO:
        esito["frase"] = tr("Servono almeno {} giorni di misure sugli ultimi 28: ce ne sono {}.", MINIMO, len(mese)) if mese else tr("Garmin non ha fornito questo dato negli ultimi 28 giorni.")
    elif c is None:
        esito["frase"] = tr("Di solito {}. Manca ancora un mese precedente con cui confrontarlo.", valore(mean(mese), m))
    elif c["chiaro"]:
        if unita == "ora":
            verso = tr("più tardi") if c["differenza"] > 0 else tr("più presto")
            esito["frase"] = tr("Cambiamento che dura: {} {} rispetto alle 4 settimane prima.", valore(abs(c['differenza']), m, True), verso)
        else:
            esito["frase"] = tr("Cambiamento che dura: {} in {} rispetto alle 4 settimane prima.", valore(abs(c['differenza']), m, True), tr('più') if c['differenza'] > 0 else tr('meno'))
    else:
        esito["frase"] = tr("Stabile rispetto alle 4 settimane prima.")
    # Una media a settimana, dalla più vecchia: mostra la tendenza senza il rumore dei singoli giorni.
    esito["settimane"] = [{"fine": (f := ultimo - G(7 * i)).isoformat(), "valore": _media(p.valori(m, f - G(6), f), 3)} for i in range(25, -1, -1)]
    while esito["settimane"] and esito["settimane"][0]["valore"] is None:
        esito["settimane"].pop(0)
    return esito


def settimana_tipo(p: Periodo) -> list[dict]:
    righe = []
    for m in ("passi", "sonno_s", "stress"):
        per_giorno = [[] for _ in range(7)]
        for i in range(1 if METRICHE[m][4] else 0, 57):
            if (v := p.leggi(m, g := p.oggi - G(i))) is not None:
                per_giorno[g.weekday()].append(v)
        if sum(map(len, per_giorno)) >= 21:
            righe.append({"chiave": m, "nome": METRICHE[m][0], "unita": METRICHE[m][1], "valori": [_media(v, 3) for v in per_giorno], "n": [len(v) for v in per_giorno]})
    return righe


def minuti_settimana(p: Periodo) -> dict | None:
    """Minuti moderati e vigorosi in una settimana tipica degli ultimi 28 giorni."""
    righe = [x for i in range(1, 29) if (x := p.giorni.get(p.oggi - G(i))) and x.get("minuti_eq") is not None]
    if len(righe) < MINIMO:
        return None
    mod, vig = (7 * mean(x.get(k) or 0 for x in righe) for k in ("min_moderati", "min_vigorosi"))
    return {"moderati": round(mod), "vigorosi": round(vig), "equivalenti": round(mod + 2 * vig), "n": len(righe)}


def _allenamenti(p: Periodo, n: int = 28) -> list[dict]:
    return [r for r in p.attivita if (p.oggi - r["giorno"]).days < n]


def _fine_seduta(r: dict) -> float | None:
    """Minuti dalla mezzanotte del giorno della seduta."""
    if not r.get("inizio") or not r.get("durata_s"):
        return None
    h, m = int(r["inizio"][11:13]), int(r["inizio"][14:16])
    return h * 60 + m + r["durata_s"] / 60


def tarde(p: Periodo, n: int = 28) -> list[date]:
    """Sere con una seduta impegnativa finita a meno di un'ora dal sonno."""
    esito = []
    for r in _allenamenti(p, n):
        fine, notte = _fine_seduta(r), p.leggi("inizio_min", r["giorno"] + G(1))
        if fine is not None and notte is not None and coach.dura(r) and 0 <= notte + 1440 - fine <= 60:
            esito.append(r["giorno"])
    return esito


# --- Scoperte: relazioni tra misure --------------------------------------------------------------

# chiave, x, y, giorni tra x e y, inizio frase, avvertenza
COPPIE = [
    ("passi_sonno", "passi", "sonno_s", 1, "Dopo le giornate con più passi", "Le giornate piene di passi possono essere diverse anche per altro: tempo libero, luce, impegni."),
    ("carico_sonno", "carico", "sonno_s", 1, "Dopo i giorni di allenamento più intenso", "Contano anche l'ora della seduta e gli impegni del giorno."),
    ("carico_hrv", "carico", "hrv_ms", 1, "Dopo i giorni di allenamento più intenso", "Un calo della HRV nella notte dopo uno sforzo è una reazione normale, non un allarme."),
    ("carico_battito", "carico", "fc_riposo", 1, "Dopo i giorni di allenamento più intenso", "Qualche battito in più dopo uno sforzo è una reazione normale."),
    ("sonno_stress", "sonno_s", "stress", 0, "Dopo le notti più lunghe", "L'indice di stress nasce dal battito: descrive l'attivazione del corpo, non le emozioni."),
    ("stress_sonno", "stress", "sonno_s", 1, "Dopo le giornate con l'indice di stress più alto", "Può essere vero anche il contrario, o dipendere da un terzo motivo."),
    ("orario_sonno", "inizio_min", "sonno_s", 0, "Nelle notti iniziate più tardi", "In parte è inevitabile: se la sveglia non si sposta, la notte si accorcia."),
    ("stress_battito", "stress", "fc_riposo", 1, "Dopo le giornate con l'indice di stress più alto", "Le due misure vengono dallo stesso sensore: un po' si somigliano per costruzione."),
]


def _senza_andamento(p: Periodo, leggi: Callable, g: date) -> float | None:
    """Scarto dalla media dei 14 giorni intorno: due misure che cambiano piano insieme non devono sembrare legate."""
    v = leggi(g)
    if v is None:
        return None
    intorno = [x for i in range(-14, 15) if i and g + G(i) <= p.oggi and (x := leggi(g + G(i))) is not None]
    return v - mean(intorno) if len(intorno) >= 8 else None


def relazioni(p: Periodo) -> tuple[list[dict], int]:
    carico: dict[date, float] = {}
    for r in p.attivita:
        if r.get("carico") is not None:
            carico[r["giorno"]] = carico.get(r["giorno"], 0) + r["carico"]
    primo = min((r["giorno"] for r in p.attivita), default=None)

    def lettore(m: str) -> Callable:
        if m == "carico":
            return lambda g: carico.get(g, 0.0) if primo and primo <= g < p.oggi else None
        return lambda g: p.leggi(m, g)

    provate = []
    for chiave, x, y, passo, testa, nota in COPPIE:
        lx, ly = lettore(x), lettore(y)
        punti = []
        for i in range(179, -1, -1):
            g = p.oggi - G(i)
            a, b = _senza_andamento(p, lx, g - G(passo)), _senza_andamento(p, ly, g)
            if a is not None and b is not None:
                punti.append((a, b, lx(g - G(passo)), ly(g), g))
        if len(punti) < 35 or (x == "carico" and sum(1 for q in punti if q[2] > 0) < 10):
            continue
        r, caso = correlazione([q[0] for q in punti], [q[1] for q in punti])
        provate.append({"chiave": chiave, "x": x, "y": y, "r": r, "caso": caso, "punti": punti, "testa": testa, "nota": nota})
    # Più relazioni si cercano, più è facile trovarne una per caso: la soglia si stringe (Benjamini-Hochberg, 10%).
    provate.sort(key=lambda q: q["caso"])
    buone = 0
    for i, q in enumerate(provate, 1):
        if q["caso"] <= 0.10 * i / len(provate):
            buone = i
    esito = []
    for q in provate[:buone]:
        if abs(q["r"]) < 0.25:
            continue
        ordinati, terzo = sorted(q["punti"], key=lambda k: k[0]), len(q["punti"]) // 3
        d = mean(k[1] for k in ordinati[-terzo:]) - mean(k[1] for k in ordinati[:terzo])
        if abs(d) < METRICHE[q["y"]][2] / 2 or d * q["r"] <= 0:
            continue
        cosa = {"sonno_s": tr("il sonno è {} di {}", tr('più lungo') if d > 0 else tr('più corto'), coach.tempo(abs(d))), "hrv_ms": tr("la HRV è {} di {} ms", tr('più alta') if d > 0 else tr('più bassa'), round(abs(d))),
                "fc_riposo": virgola(tr("il battito a riposo è {} di {}", tr('più alto') if d > 0 else tr('più basso'), f"{abs(d):.1f}")) + tr(" battiti"),
                "stress": tr("l'indice di stress è {} di {} punti", tr('più alto') if d > 0 else tr('più basso'), round(abs(d)))}[q["y"]]
        esito.append({"chiave": q["chiave"], "tipo": "relazione", "titolo": f"{q['testa']} {cosa}",
                      "misurato": tr("{} giorni confrontati con il loro solito: il terzo più alto contro il terzo più basso.", len(q['punti'])),
                      "interpretazione": tr("È un'associazione {}, non una causa. {}", tr('netta') if abs(q['r']) >= 0.5 else tr('moderata') if abs(q['r']) >= 0.35 else tr('debole'), q['nota']),
                      "forza": round(abs(q["r"]), 2),
                      "grafico": {"x": METRICHE.get(q["x"], (tr("Carico di allenamento"), "carico"))[:2], "y": METRICHE[q["y"]][:2], "punti": [[round(k[2], 1), round(k[3], 1), k[4].isoformat()] for k in q["punti"]]}})
    return esito, len(provate)


def scoperte(p: Periodo) -> tuple[list[dict], int]:
    esito, provate = relazioni(p)

    def aggiungi(chiave, titolo, misurato, interpretazione, **altro):
        esito.append({"chiave": chiave, "tipo": "abitudine", "titolo": titolo, "misurato": misurato, "interpretazione": interpretazione, **altro})

    reg = regolarita(p, 56)
    if reg and reg["weekend"] is not None and abs(reg["weekend"]) >= 45:
        aggiungi("weekend", tr("Nel fine settimana il sonno si sposta di {} minuti {}", round(abs(reg['weekend'])), tr('in avanti') if reg['weekend'] > 0 else tr('indietro')),
                 tr("Metà della notte, {} notti: giorni feriali contro sabato e domenica.", reg['n']),
                 tr("È come cambiare fuso orario ogni settimana. Recuperare un po' di sonno va bene; aiuta spostare soprattutto l'ora in cui si va a letto, meno quella del risveglio."), fonti=["nsf2023"])
    for r in settimana_tipo(p):
        v = [(x, i) for i, x in enumerate(r["valori"]) if x is not None]
        if len(v) == 7 and r["chiave"] != "sonno_s":
            alto, basso = max(v), min(v)
            tutti = [p.leggi(r["chiave"], p.oggi - G(i)) for i in range(1, 57)]
            tutti = [x for x in tutti if x is not None]
            estremo = basso if r["chiave"] == "passi" else alto
            if abs(estremo[0] - mean(tutti)) > max(METRICHE[r["chiave"]][2], 0.6 * stdev(tutti)):
                aggiungi(f"giorno_{r['chiave']}", tr("Di {} cammini meno", GIORNI[estremo[1]]) if r["chiave"] == "passi" else tr("Di {} l’indice di stress è più alto", GIORNI[estremo[1]]),
                         tr("In media {}, contro i {} della media generale. Ultime 8 settimane.", valore(estremo[0], r['chiave']), valore(mean(tutti), r['chiave'])),
                         tr("Potrebbe dipendere da impegni fissi di quel giorno: è il momento giusto in cui inserire una piccola abitudine.") if r["chiave"] == "passi" else
                         tr("L'indice sale anche per caffè, pasti, caldo o entusiasmo: solo tu sai cosa succede quel giorno."), **({"fonti": ["siepe2025"]} if r["chiave"] == "stress" else {}))
    minuti = {}
    for i in range(1, 29):
        g = p.oggi - G(i)
        if v := p.leggi("minuti_eq", g):
            minuti.setdefault(coach.lunedi_di(g), []).append(v)
    concentrate = [w for w in minuti.values() if sum(w) >= 60 and sum(sorted(w)[-2:]) / sum(w) >= 0.7]
    if len(concentrate) >= 3:
        aggiungi("concentrata", tr("Quasi tutta la tua attività sta in due giorni a settimana"), tr("In {} delle ultime settimane almeno il 70% dei minuti attivi è in due giorni.", len(concentrate)),
                 tr("Per il cuore sembra contare soprattutto il totale: non è un difetto da correggere per forza. Distribuirla può però essere più comodo da mantenere."), fonti=["khurshid2023"])
    for m in ("sonno_s", "fc_riposo", "hrv_ms", "passi", "stress"):
        a = abitudine(p, m)
        if a["insolito"]:
            quando = tr("Ieri") if METRICHE[m][4] else tr("Stanotte")
            aggiungi(f"oggi_{m}", tr("{}: {} {} il tuo solito", quando, coach.minuscola(tr(METRICHE[m][0])), a['insolito']), tr("{}, di solito tra {} e {}.", valore(a['giorno'], m), valore(a['fascia'][0], m), valore(a['fascia'][1], m)),
                     tr("Un solo giorno fuori dal solito è normale: conta se dura."), giornaliera=True, fonti=["buchheit2014"] if m == "hrv_ms" else [])
    return esito, provate


# --- Quando sentire un medico ---------------------------------------------------------------------

def attenzioni(p: Periodo) -> list[dict]:
    """Valori che restano insoliti per settimane. Nessuna diagnosi: solo l'invito a parlarne."""
    esito = []

    def ripetuto(m: str, prova: Callable, minimo: int) -> int | None:
        v = p.ultimi(m, 14)
        n = sum(1 for x in v if prova(x))
        return n if len(v) >= 10 and n >= minimo else None

    chiusa = tr(" Non è una diagnosi e l'orologio può sbagliare: se continua, o se non ti senti bene, parlane con il medico e portagli questi dati.")
    if n := ripetuto("fc_riposo", lambda x: x > 100, 8):
        esito.append({"chiave": "battito_alto", "testo": tr("Battito a riposo sopra 100 in {} degli ultimi 14 giorni.", n) + chiusa})
    else:
        solito = p.valori("fc_riposo", p.oggi - G(104), p.oggi - G(15))
        if len(solito) >= 30:
            m = median(solito)
            if n := ripetuto("fc_riposo", lambda x: x >= m + 10, 10):
                esito.append({"chiave": "battito_salito", "testo": tr("Battito a riposo almeno 10 battiti sopra il tuo solito ({}) in {} degli ultimi 14 giorni.", round(m), n) + chiusa})
    if n := ripetuto("spo2", lambda x: x < 90, 8):
        esito.append({"chiave": "spo2_bassa", "testo": tr("Ossigenazione media nel sonno sotto 90% in {} delle ultime 14 notti. Al polso basta un cinturino lento per abbassarla.", n) + chiusa})
    notti = p.ultimi("sonno_s", 28)
    if len(notti) >= 20 and mean(notti) < 5 * 3600:
        esito.append({"chiave": "sonno_molto_corto", "testo": tr("Sonno medio di {} nelle ultime 4 settimane.", coach.tempo(mean(notti))) + chiusa})
    pesi = [(g, x["peso_kg"]) for g, x in sorted(p.giorni.items()) if x.get("peso_kg") and (p.oggi - g).days <= 183]
    if len(pesi) >= 4 and (pesi[-1][0] - pesi[0][0]).days >= 28:
        prima, dopo = median(v for _, v in pesi[:2]), median(v for _, v in pesi[-2:])
        if dopo <= 0.95 * prima:
            esito.append({"chiave": "peso_sceso", "testo": virgola(tr("Peso sceso di oltre il 5% in meno di sei mesi ({} → {} kg).", f"{prima:.1f}", f"{dopo:.1f}"), 1) + tr(" Se non era voluto, parlane con il medico.")})
    return esito


# --- Opportunità -------------------------------------------------------------------------------------

DOMANDE = [
    {"chiave": "sedere", "testo": "Nei giorni normali, quante ore passi a sedere?", "perche": "Garmin non lo dice alla tua app.", "scelte": [["poche", "Meno di 6"], ["medie", "6–8"], ["tante", "Più di 8"]]},
    {"chiave": "luce", "testo": "Quanto tempo passi all'aperto con la luce del giorno?", "perche": "L'orologio non misura la luce.", "scelte": [["poca", "Meno di mezz'ora"], ["media", "30–60 minuti"], ["tanta", "Più di un'ora"]]},
    {"chiave": "caffe", "testo": "A che ora bevi di solito l'ultimo caffè, tè o energy drink?", "perche": "La caffeina resta in circolo per molte ore.", "scelte": [["mai", "Non ne bevo"], ["12", "Entro mezzogiorno"], ["15", "Primo pomeriggio"], ["18", "Tardo pomeriggio"], ["21", "Sera"]]},
    {"chiave": "alcol", "testo": "Quante sere a settimana bevi alcol?", "perche": "Può cambiare il sonno anche in piccole dosi.", "scelte": [["0", "0–1"], ["2", "2–3"], ["4", "4 o più"]]},
    {"chiave": "forza", "testo": "Fai esercizi di forza che non registri sull'orologio?", "perche": "Così non ti consiglio ciò che fai già.", "scelte": [["no", "No"], ["1", "1 volta a settimana"], ["2", "2 o più volte"]]},
]

# beneficio, facilità, sostenibilità da 1 a 5: giudizi dell'app, dichiarati nella pagina.
CATALOGO = {
    "minuti": {"area": "movimento", "titolo": "Più minuti di attività che fa accelerare il respiro", "beneficio": 5, "facilita": 3, "sostenibilita": 4, "solidita": "consolidata", "fonti": ["oms2020", "khurshid2023"], "sforzo": "allenamento",
               "perche": "Sotto i 150 minuti a settimana si perde una parte dei benefici più documentati. I minuti vigorosi valgono doppio, e contano anche pochi minuti alla volta.",
               "atteso": "Salute di cuore e metabolismo, umore, capacità fisica.", "esiti": ["minuti_eq", "fc_riposo"]},
    "passi": {"area": "movimento", "titolo": "Più passi nelle giornate normali", "beneficio": 5, "facilita": 4, "sostenibilita": 5, "solidita": "moderata", "fonti": ["ding2025", "oms2020", "ferguson2022"], "sforzo": "leggero",
              "perche": "Il movimento fuori dagli allenamenti conta per conto suo. I 10.000 passi non sono un numero magico: gran parte del beneficio osservato arriva intorno ai 7.000.",
              "atteso": "Salute generale nel lungo periodo; nell'immediato, meno ore ferme.", "esiti": ["passi"]},
    "forza": {"area": "movimento", "titolo": "Esercizi di forza due volte a settimana", "beneficio": 4, "facilita": 3, "sostenibilita": 3, "solidita": "consolidata", "fonti": ["oms2020", "acsm2026", "momma2022"], "sforzo": "allenamento",
              "perche": "Corsa e bici allenano poco i muscoli della parte alta e la forza massima. Le linee guida chiedono due giorni di forza in aggiunta all'attività aerobica.",
              "atteso": "Forza, equilibrio e autonomia negli anni.", "esiti": []},
    "sonno_regolare": {"area": "sonno", "titolo": "Un orario di risveglio più stabile", "beneficio": 4, "facilita": 3, "sostenibilita": 4, "solidita": "consolidata", "fonti": ["nsf2023", "windred2024"], "sforzo": None,
                       "perche": "L'orologio interno si regola sugli orari ripetuti. Il risveglio è la parte più facile da controllare: l'ora del sonno tende a seguirlo.",
                       "atteso": "Addormentarsi più facilmente e più energia di giorno; nel lungo periodo il legame con la salute è osservato, non dimostrato.", "esiti": ["scarto_sveglia", "sonno_s"]},
    "sonno_durata": {"area": "sonno", "titolo": "Un po' di sonno in più", "beneficio": 5, "facilita": 2, "sostenibilita": 3, "solidita": "consolidata", "fonti": ["watson2015", "baron2021", "schyvens2024"], "sforzo": None,
                     "perche": "Per gli adulti sono consigliate almeno 7 ore. L'orologio tende a contarne di più del vero, quindi il sonno reale può essere anche più corto.",
                     "atteso": "Attenzione, umore, recupero; nel lungo periodo salute di cuore e metabolismo.", "esiti": ["sonno_s", "stress"]},
    "caffe": {"area": "sonno", "titolo": "L'ultimo caffè più lontano dal sonno", "beneficio": 3, "facilita": 4, "sostenibilita": 4, "solidita": "moderata", "fonti": ["caffeina2023"], "sforzo": None,
              "perche": "Anche se ci si addormenta senza fatica, la caffeina può accorciare e alleggerire la notte.", "atteso": "Notti più lunghe e con meno risvegli.", "esiti": ["sonno_s", "sveglio_s"]},
    "alcol": {"area": "sonno", "titolo": "Qualche sera in più senza alcol", "beneficio": 4, "facilita": 3, "sostenibilita": 3, "solidita": "moderata", "fonti": ["alcol2025"], "sforzo": None,
              "perche": "L'alcol può far addormentare prima, ma disturba il sonno REM della seconda parte della notte.", "atteso": "Sonno più regolare nella seconda metà della notte.", "esiti": ["sonno_s", "hrv_ms"]},
    "sera": {"area": "sonno", "titolo": "Finire prima gli allenamenti intensi della sera", "beneficio": 2, "facilita": 3, "sostenibilita": 3, "solidita": "preliminare", "fonti": ["stutz2019"], "sforzo": None,
             "perche": "Allenarsi di sera in genere va bene. Fa eccezione, forse, lo sforzo intenso che finisce quando manca meno di un'ora al sonno.", "atteso": "Addormentarsi più in fretta.", "esiti": ["sonno_s"]},
    "pause": {"area": "movimento", "titolo": "Spezzare le ore a sedere", "beneficio": 4, "facilita": 4, "sostenibilita": 4, "solidita": "moderata", "fonti": ["oms2020", "buffey2022"], "sforzo": "leggero",
              "perche": "Camminare piano pochi minuti attiva i muscoli e aiuta a gestire gli zuccheri dopo i pasti, più che alzarsi e basta.", "atteso": "Glicemia più stabile dopo i pasti, meno rigidità.", "esiti": ["passi"]},
    "luce": {"area": "ritmo", "titolo": "Più luce naturale nella prima parte della giornata", "beneficio": 3, "facilita": 4, "sostenibilita": 4, "solidita": "preliminare", "fonti": ["burns2021", "brown2022"], "sforzo": "leggero",
             "perche": "La luce del giorno è il segnale più forte per l'orologio interno. Anche con le nuvole, fuori c'è molta più luce che in casa.", "atteso": "Risveglio più facile, umore, orari più stabili.", "esiti": ["scarto_sveglia", "sonno_s"]},
    "stress": {"area": "stress", "titolo": "Una pausa di respiro al giorno", "beneficio": 3, "facilita": 5, "sostenibilita": 4, "solidita": "preliminare", "fonti": ["fincham2023", "siepe2025"], "sforzo": None,
               "perche": "L'indice Garmin segnala un corpo spesso attivato. Non dice perché, e può non coincidere con come ti senti: vale solo come spunto.", "atteso": "Meno tensione percepita.", "esiti": ["stress"]},
    "recupero": {"area": "recupero", "titolo": "Dare più spazio al recupero", "beneficio": 4, "facilita": 3, "sostenibilita": 4, "solidita": "consolidata", "fonti": ["meeusen2013", "buchheit2014"], "sforzo": None,
                 "perche": "Più segnali insieme restano peggiori del solito da settimane. Un valore da solo non direbbe nulla.", "atteso": "Tornare ai valori abituali e allenarsi meglio.", "esiti": []},
}
PESI = {"beneficio": 0.30, "prove": 0.25, "pertinenza": 0.25, "facilita": 0.10, "sostenibilita": 0.10}
PROVE = {"consolidata": 5, "moderata": 3.5, "preliminare": 2}


def osserva(p: Periodo, risposte: dict) -> tuple[dict[str, dict], list[dict], list[dict]]:
    """Per ogni voce del catalogo: serve (con quanto), va già bene, oppure non si può dire."""
    serve, bene, ignoto = {}, [], []

    def si(k: str, quanto: float, testo: str, origine: str = "misurato", **altro):
        serve[k] = {"pertinenza": max(0.15, min(1.0, quanto)), "osservazione": testo, "origine": origine, **altro}

    def no(k: str, testo: str):
        bene.append({"chiave": k, "area": CATALOGO[k]["area"], "testo": testo})

    def boh(k: str, testo: str):
        ignoto.append({"chiave": k, "area": CATALOGO[k]["area"], "testo": testo})

    def manca(k: str, gruppo: str, cosa: str, n: int):
        boh(k, tr("{}: dato escluso per tua scelta.", cosa) if gruppo in p.esclusi else tr("{}: {} giorni validi negli ultimi 28, ne servono {}.", cosa, n, MINIMO) if n else tr("{}: Garmin non fornisce il dato.", cosa))

    v = p.ultimi("passi", 28)
    if len(v) < MINIMO:
        manca("passi", "movimento", tr("Passi"), len(v))
    elif mean(v) < 6700:  # sotto 7.000 oltre l'errore dell'orologio
        si("passi", (7000 - mean(v)) / 4000, tr("In media {} al giorno nelle ultime 4 settimane, allenamenti compresi.", valore(mean(v), 'passi')), base=mean(v))
    else:
        no("passi", tr("In media {} al giorno: già intorno o sopra i 7.000.", valore(mean(v), 'passi')))

    m = minuti_settimana(p)
    if m is None:
        manca("minuti", "movimento", tr("Minuti attivi"), len(p.ultimi("minuti_eq", 28)))
    elif m["equivalenti"] < 150:
        si("minuti", (150 - m["equivalenti"]) / 120, tr("In una settimana tipica {} minuti moderati e {} vigorosi: valgono {} dei 150 consigliati.", m['moderati'], m['vigorosi'], m['equivalenti']), base=m["equivalenti"])
    else:
        no("minuti", tr("In una settimana tipica l'equivalente di {} minuti moderati: dentro le linee guida (almeno 150).", m['equivalenti']))

    fatte, dichiarata = len({r["giorno"] for r in _allenamenti(p) if r["sport"] == "forza"}) / 4, risposte.get("forza")
    if "attivita" in p.esclusi:
        boh("forza", tr("Forza: allenamenti esclusi per tua scelta."))
    elif not p.attivita:
        boh("forza", tr("Forza: nessun allenamento scaricato."))
    else:
        tot = fatte + {"1": 1, "2": 2}.get(dichiarata, 0)
        if tot >= 1.75:
            no("forza", tr("Forza circa due volte a settimana: come consigliano le linee guida."))
        else:
            si("forza", (2 - tot) / 2, ((tr("{} sedute", round(4 * fatte)) if fatte > 0.25 else tr("Una seduta")) + tr(" di forza in tutto nelle ultime 4 settimane, contro le 8 consigliate.") if fatte else tr("Nessuna seduta di forza registrata nelle ultime 4 settimane."))
               + (tr(" Più quella che fai senza registrarla.") if dichiarata == "1" else "" if dichiarata else tr(" Se la fai senza registrarla, dimmelo in «Le tue abitudini in numeri».")), base=tot)

    notti, reg = p.ultimi("sonno_s", 28), regolarita(p)
    if len(notti) < MINIMO:
        manca("sonno_durata", "sonno", tr("Durata del sonno"), len(notti))
    elif mean(notti) < 6.9 * 3600:
        corte = sum(1 for x in notti if x < 6 * 3600)
        si("sonno_durata", (7 * 3600 - mean(notti)) / 5400 + 0.15, tr("In media {} a notte in {} notti", coach.tempo(mean(notti)), len(notti)) + (tr(", {} sotto le 6 ore.", corte) if corte else "."), base=reg["inizio"] if reg else None)
    else:
        no("sonno_durata", tr("In media {} a notte: almeno 7 ore, come consigliato. L'orologio può contarne un po' di più del vero.", coach.tempo(mean(notti))))
    if reg is None:
        manca("sonno_regolare", "sonno", tr("Orari del sonno"), len(p.ultimi("fine_min", 28)))
    elif reg["var_fine"] >= 45 or reg["var_inizio"] >= 60:
        si("sonno_regolare", max(reg["var_fine"] / 100, reg["var_inizio"] / 130), tr("Il risveglio oscilla di circa {} minuti intorno alle {}, l'ora di addormentarsi di circa {} intorno alle {}.", round(reg['var_fine']), ora(reg['fine']), round(reg['var_inizio']), ora(reg['inizio'])), base=reg["sveglia"])
    else:
        no("sonno_regolare", tr("Orari stabili: risveglio intorno alle {}, con oscillazioni di circa {} minuti.", ora(reg['fine']), round(reg['var_fine'])))

    letto = reg["inizio"] + 1440 if reg else None  # minuti dalla mezzanotte del giorno prima
    if (c := risposte.get("caffe")) is None:
        boh("caffe", tr("Caffeina: non so a che ora bevi l'ultimo caffè."))
    elif c in ("mai", "12") or letto is None or letto - int(c) * 60 >= 530:
        no("caffe", tr("Ultimo caffè abbastanza lontano dal sonno, per quanto mi hai detto.")) if letto is not None or c in ("mai", "12") else boh("caffe", tr("Caffeina: senza gli orari del sonno non posso calcolare la distanza."))
    else:
        ore = (letto - int(c) * 60) / 60
        si("caffe", min(1, (9 - ore) / 6) + (0.2 if "sonno_durata" in serve else 0), tr("Mi hai detto che l'ultimo caffè è intorno alle {}; di solito il sonno inizia alle {}, circa {} ore dopo.", c, ora(letto), round(ore)), "riferito", base=letto)
    if (c := risposte.get("alcol")) is None:
        boh("alcol", tr("Alcol: non mi hai detto nulla, quindi non ne tengo conto."))
    elif c == "0":
        no("alcol", tr("Alcol al massimo una sera a settimana, per quanto mi hai detto."))
    else:
        si("alcol", 0.8 if c == "4" else 0.45, tr("Mi hai detto che bevi alcol {} sere a settimana.", tr('4 o più') if c == '4' else '2–3'), "riferito", base=int(c))
    sere = tarde(p)
    if len(sere) >= 2:
        si("sera", 0.3 + 0.1 * len(sere), tr("In {} sere delle ultime 4 settimane una seduta impegnativa è finita a meno di un'ora dal sonno.", len(sere)))

    if (c := risposte.get("sedere")) is None:
        boh("pause", tr("Ore a sedere: Garmin non le fornisce. Puoi dirmelo tu in «Le tue abitudini in numeri»."))
    elif c == "poche":
        no("pause", tr("Meno di 6 ore a sedere al giorno, per quanto mi hai detto."))
    else:
        si("pause", (0.8 if c == "tante" else 0.4) + (0.1 if "passi" in serve else 0), tr("Mi hai detto che passi {} ore al giorno a sedere.", tr('più di 8') if c == 'tante' else tr('da 6 a 8')), "riferito")
    if (c := risposte.get("luce")) is None:
        boh("luce", tr("Luce naturale: l'orologio non la misura. Puoi dirmelo tu in «Le tue abitudini in numeri»."))
    elif c == "tanta":
        no("luce", tr("Più di un'ora al giorno alla luce naturale, per quanto mi hai detto."))
    else:
        si("luce", (0.7 if c == "poca" else 0.35) + (0.15 if "sonno_regolare" in serve else 0), tr("Mi hai detto che passi all'aperto {} con la luce del giorno.", tr('meno di mezz’ora') if c == 'poca' else tr('tra 30 e 60 minuti')), "riferito")

    quote = [((x.get("stress_medio_s") or 0) + (x.get("stress_alto_s") or 0)) / x["stress_totale_s"] for i in range(1, 29) if (x := p.giorni.get(p.oggi - G(i))) and x.get("stress_totale_s")]
    livelli = p.ultimi("stress", 28)
    cambio = confronta(p.ultimi("stress", 28, 28), livelli, "stress")
    if len(livelli) < MINIMO:
        manca("stress", "stress", tr("Indice di stress"), len(livelli))
    elif (len(quote) >= MINIMO and mean(quote) >= 0.25) or (cambio and cambio["chiaro"] and cambio["differenza"] > 0):
        testo = (tr("Il {}% del tempo misurato è a livello medio o alto nell'indice Garmin.", round(100 * mean(quote))) if len(quote) >= MINIMO and mean(quote) >= 0.25
                 else tr("L'indice di stress è salito di {} punti rispetto alle 4 settimane prima, e il cambiamento dura.", round(cambio['differenza'])))
        si("stress", 0.5 if not quote else min(1, mean(quote) * 2), testo)
    else:
        no("stress", tr("Indice di stress medio {} su 100, senza un aumento che duri.", round(mean(livelli))))

    # Recupero: servono almeno due segnali che restano peggiori del solito, non una notte storta.
    segnali, confronti = [], 0
    for k, frase, verso in (("hrv_ms", tr("HRV più bassa"), -1), ("fc_riposo", tr("battito a riposo più alto"), 1), ("sonno_s", tr("sonno più corto"), -1)):
        c = confronta(p.ultimi(k, 42, 14), p.ultimi(k, 14), k, 10)
        confronti += c is not None
        if c and c["chiaro"] and c["differenza"] * verso > 0:
            segnali.append(frase)
    if len(segnali) >= 2:
        si("recupero", 0.4 + 0.25 * len(segnali), tr("Da due settimane, rispetto alle sei precedenti: {}.", ', '.join(segnali)))
    elif confronti >= 2:
        no("recupero", tr("Nessun peggioramento che duri in HRV, battito a riposo e sonno."))
    else:
        boh("recupero", tr("Recupero: servono 10 giorni validi sugli ultimi 14, e altrettanti prima, di almeno due misure tra HRV, battito a riposo e sonno."))
    return serve, bene, ignoto


def azione(chiave: str, base: float | None, livello: int, p: Periodo) -> dict | None:
    """L'azione concreta. `prova` dice come l'app la riconosce da sola; senza, la segni tu."""
    piu = livello
    if chiave == "passi":
        meta = min(10000, _al((base or 4000) + 1000 + 500 * piu, 500))
        return {"titolo": tr("Almeno {}", valore(meta, 'passi')), "come": tr("Circa {} minuti di cammino in più. Il modo più semplice: una passeggiata subito dopo pranzo, sempre allo stesso momento.", max(5, round((meta - (base or 4000)) / 100))), "volte": 5, "prova": {"metrica": "passi", "min": meta}}
    if chiave == "minuti":
        return {"titolo": tr("{} minuti di camminata a passo svelto", 10 + 5 * max(0, piu)), "come": tr("Passo che accorcia il respiro ma lascia parlare. Se vuoi vere sedute di allenamento, le prepara il Coach."), "volte": 3 if piu <= 0 else 4, "prova": {"metrica": "minuti_eq", "min": 10 + 5 * max(0, piu)}, "coach": True}
    if chiave == "forza":
        return {"titolo": tr("Una seduta di forza"), "come": tr("Attiva «Forza» tra gli sport del Coach: prepara lui esercizi, serie e giorni, senza intralciare le altre sedute."), "volte": 1 if (base or 0) < 0.75 and piu <= 0 else 2, "prova": {"sport": "forza"}, "coach": True}
    if chiave == "sonno_regolare":
        meta, largo = _al(base if base is not None else 420, 15), 30 - 10 * max(-1, min(1, piu))
        return {"titolo": tr("Risveglio tra le {} e le {}", ora(meta - largo), ora(meta + largo)), "come": tr("Anche nei giorni liberi. Dopo una notte corta, meglio andare a letto prima la sera che spostare la sveglia."), "volte": 6, "prova": {"metrica": "fine_min", "min": meta - largo, "max": meta + largo}}
    if chiave == "sonno_durata":
        if base is None:
            return None
        meta = _al(base - (20 + 10 * piu if piu > -1 else 10), 5)
        return {"titolo": tr("Luci spente entro le {}", ora(meta)), "come": tr("Mezz'ora prima, alle {}: luci basse e telefono lontano dal letto. Se il sonno non arriva, alzati e riprova più tardi invece di restare a rigirarti.", ora(meta - 30)), "volte": 5, "prova": {"metrica": "inizio_min", "max": meta + 20}}
    if chiave == "caffe":
        limite = (base if base is not None else 1380) - 540 + (60 if piu < 0 else 0)
        return {"titolo": tr("Ultimo caffè entro le {}", ora(_al(limite, 30))), "come": tr("Poi decaffeinato o una tisana. Vale anche per tè, cola ed energy drink."), "volte": 6, "prova": None}
    if chiave == "alcol":
        volte = min(7, 7 - (4 if (base or 2) >= 4 else 3) + 1 + max(0, piu))
        return {"titolo": tr("Una sera senza alcol"), "come": tr("Decidi prima quali sere: è più facile che scegliere al momento. Se smettere di colpo ti fa stare male, parlane con un medico."), "volte": max(volte, 4), "prova": None}
    if chiave == "sera":
        return {"titolo": tr("Seduta intensa finita almeno un'ora e mezza prima di dormire"), "come": tr("Se l'unico orario è quello, tieni la seduta facile o spostala a un altro giorno dal Coach."), "volte": 2, "prova": None, "coach": True}
    if chiave == "pause":
        n = 3 + max(-1, piu)
        return {"titolo": tr("{} pause di cammino da 3 minuti", n), "come": tr("Aggancia ogni pausa a qualcosa che succede già: una telefonata, la fine di una riunione, il dopo pranzo."), "volte": 5, "prova": None}
    if chiave == "luce":
        return {"titolo": tr("{} minuti all'aperto entro mezzogiorno", 20 + 10 * max(-1, piu)), "come": tr("A piedi, senza occhiali da sole se la luce non dà fastidio. Mai guardare il sole. Con sole forte, proteggi la pelle."), "volte": 5, "prova": None}
    if chiave == "stress":
        return {"titolo": tr("{} minuti di respiro lento", 5 + 2 * max(-1, piu)), "come": tr("A sedere, inspira dal naso per 4 secondi ed espira per 6. Se gira la testa, torna al respiro normale. Sempre alla stessa ora, per esempio prima di cena."), "volte": 5, "prova": None}
    return None


def gradino(a: dict, verso: int, p: Periodo) -> dict | None:
    """L'azione un gradino sotto o sopra, solo se cambia davvero qualcosa."""
    livello = a["livello"] + verso
    nuova = azione(a["chiave"], a["base"], livello, p) if -1 <= livello <= 2 else None
    adesso = azione(a["chiave"], a["base"], a["livello"], p)
    return nuova if nuova and adesso and (nuova["titolo"], nuova["volte"]) != (adesso["titolo"], adesso["volte"]) else None


def _giorni_adatti(chiave: str, volte: int, p: Periodo) -> list[int]:
    """I giorni in cui l'azione serve di più, se i dati lo dicono; altrimenti distribuiti."""
    if volte >= 7:
        return list(range(7))
    if chiave in ("passi", "pause", "minuti"):
        tipo = next((r["valori"] for r in settimana_tipo(p) if r["chiave"] == "passi"), None)
        if tipo and all(x is not None for x in tipo):
            return sorted(sorted(range(7), key=lambda i: tipo[i])[:volte])
    return {1: [2], 2: [1, 4], 3: [0, 2, 4], 4: [0, 1, 3, 4], 5: [0, 1, 2, 3, 4], 6: [0, 1, 2, 3, 4, 5]}[volte]


def opportunita(p: Periodo, risposte: dict, imparato: dict[str, dict], attive: set[str], guida: dict) -> dict:
    serve, bene, ignoto = osserva(p, risposte)
    righe = []
    for k, o in serve.items():
        c = CATALOGO[k]
        voti = {"beneficio": c["beneficio"], "prove": PROVE[c["solidita"]], "pertinenza": 5 * o["pertinenza"], "facilita": c["facilita"], "sostenibilita": c["sostenibilita"]}
        punti = sum(PESI[x] * voti[x] for x in PESI) / 5 * (imparato.get(k, {}).get("fattore", 1))
        a = azione(k, o.get("base"), 0, p)
        if a:
            a = {**a, "giorni": _giorni_adatti(k, a["volte"], p)}
        righe.append({"chiave": k, "area": c["area"], "titolo": c["titolo"], "osservazione": o["osservazione"], "origine": o["origine"], "interpretazione": c["perche"], "azione": a, "atteso": c["atteso"],
                      "fonti": c["fonti"], "solidita": c["solidita"], "punti": round(100 * punti), "voti": {x: round(y, 1) for x, y in voti.items()}, "imparato": imparato.get(k, {}).get("testo"),
                      "priorita": "alta" if punti >= 0.75 else "media" if punti >= 0.6 else "bassa", "verifica": [METRICHE[m][0] for m in c["esiti"]] or ([tr("Sedute registrate a settimana")] if k == "forza" else [tr("HRV, battito a riposo e sonno di due settimane")]),
                      "stato": "in_corso" if k in attive else "proposta", "sospesa": sospesa(k, guida)})
    # Il recupero viene prima di ciò che aggiunge allenamento.
    if "recupero" in serve:
        for r in righe:
            if CATALOGO[r["chiave"]]["sforzo"] == "allenamento":
                r["sospesa"] = r["sospesa"] or tr("Prima il recupero: riprendo questa proposta quando i segnali tornano al solito.")
    righe.sort(key=lambda r: (r["sospesa"] is not None, r["chiave"] != "recupero", -r["punti"]))
    # Ciò che è già nel piano non si ripropone: resta a parte.
    in_corso, scelte, altre, per_area = [r for r in righe if r["stato"] == "in_corso"], [], [], {}
    for r in righe:
        if r["stato"] == "in_corso":
            continue
        n = per_area.get(r["area"], 0)
        (scelte if len(scelte) < 5 and n < 2 and (len(scelte) < 3 or r["punti"] >= 60) else altre).append(r)
        per_area[r["area"]] = n + 1
    return {"principali": scelte, "altre": altre, "in_corso": in_corso, "bene": bene, "ignoto": ignoto}


def sospesa(chiave: str, guida: dict) -> str | None:
    """Il Coach decide sull'allenamento: se ferma, l'assistente non spinge."""
    sforzo = CATALOGO[chiave]["sforzo"]
    if sforzo and guida.get("fermo"):
        return guida["fermo"]
    if sforzo and guida.get("serve_medico"):
        return tr("Hai segnalato qualcosa da far vedere a un medico: finché non c'è il suo parere non propongo più movimento.")
    if sforzo and guida.get("riposa"):
        return tr("Oggi più segnali insieme consigliano riposo: se ne riparla quando tornano al solito.")
    return None


# --- Azioni in corso: piano, aderenza, risultati ------------------------------------------------------------

def fatto(a: dict, g: date, p: Periodo, segni: dict[date, bool]) -> bool | None:
    """Sì, no, oppure non si sa. Ciò che segni tu vale più di ciò che vede l'orologio."""
    if g in segni:
        return segni[g]
    prova = a["azione"].get("prova")
    if not prova:
        return None
    if "sport" in prova:
        return True if any(r["giorno"] == g and r["sport"] == prova["sport"] for r in p.attivita) else None
    # L'ora di addormentarsi della sera di g è nella notte che finisce il giorno dopo.
    quando = g + G(1) if prova["metrica"] == "inizio_min" else g
    v = (p.giorni.get(quando) or {}).get(prova["metrica"])
    if v is None:
        return None
    esito = prova.get("min", -math.inf) <= v <= prova.get("max", math.inf)
    return None if not esito and g == p.oggi and METRICHE[prova["metrica"]][4] else esito


def aderenza(a: dict, p: Periodo, segni: dict[date, bool], pause: set[date]) -> dict:
    """Quota delle volte previste, contate a settimane dall'inizio. I giorni di stop medico non contano."""
    inizio, fine = a["iniziata"], min(p.oggi, a["finita"] or p.oggi)
    volte, fatte, previste, settimane = a["azione"]["volte"], 0, 0.0, []
    lunedi = coach.lunedi_di(inizio)
    while lunedi <= fine:
        # Il giorno in corso conta solo se è già fatto: la giornata non è finita.
        giorni = [g for i in range(7) if inizio <= (g := lunedi + G(i)) <= fine and g not in pause]
        si = [g for g in giorni if fatto(a, g, p, segni)]
        chiusi = [g for g in giorni if g < p.oggi or g in si]
        attese = min(volte, volte * len(chiusi) / 7)
        n = min(len(si), volte)
        if chiusi:
            settimane.append({"inizio": lunedi.isoformat(), "fatte": len(si), "volte": volte, "intera": len(giorni) == 7 and lunedi + G(6) < p.oggi})
            fatte, previste = fatte + min(n, attese), previste + attese
        lunedi += G(7)
    return {"quota": fatte / previste if previste >= 1 else None, "settimane": settimane}


def risultato(a: dict, p: Periodo, quota: float | None, altre: list[dict]) -> dict:
    """Prima e dopo, senza trarre conclusioni da pochi giorni."""
    inizio, fine = a["iniziata"], min(p.oggi, a["finita"] or p.oggi)
    esiti = []
    for m in CATALOGO[a["chiave"]]["esiti"]:
        prima, dopo = p.valori(m, inizio - G(28), inizio - G(1)), p.valori(m, inizio, fine)
        c = confronta(prima, dopo, m)
        esiti.append({"chiave": m, "nome": METRICHE[m][0], "unita": METRICHE[m][1], "n_prima": len(prima), "n_dopo": len(dopo), "confronto": c})
    insieme = []
    if any(abs((x["iniziata"] - inizio).days) <= 28 and x["id"] != a["id"] for x in altre):
        insieme.append(tr("nello stesso periodo hai cambiato anche un'altra abitudine"))
    giorni_dopo = (fine - inizio).days + 1
    if giorni_dopo >= 14:
        prima_s = sum(r["durata_s"] or 0 for r in p.attivita if inizio - G(28) <= r["giorno"] < inizio) / 28
        dopo_s = sum(r["durata_s"] or 0 for r in p.attivita if inizio <= r["giorno"] <= fine) / giorni_dopo
        if max(prima_s, dopo_s) > 600 and abs(dopo_s - prima_s) > 0.35 * max(prima_s, dopo_s):
            insieme.append(tr("il tempo di allenamento è {} molto", tr('aumentato') if dopo_s > prima_s else tr('diminuito')))
    primo = esiti[0] if esiti else None
    n = primo["n_dopo"] if primo else giorni_dopo
    giudizio, testo = "presto", ""
    if primo is None:
        giudizio = "abitudine" if giorni_dopo >= GIUDIZIO else "presto"
        testo = tr("Qui conta l'abitudine: l'orologio non misura un effetto diretto.") if giudizio == "abitudine" else tr("Giorno {}: per ora conta solo ripeterla.", giorni_dopo)
    elif primo["n_prima"] < MINIMO:
        giudizio, testo = "senza_confronto", tr("Prima dell'inizio ci sono solo {} giorni di misure: manca un «prima» affidabile, quindi non do un giudizio.", primo['n_prima'])
    elif n < PRIMI_SEGNALI:
        testo = tr("{} giorni di misure: ne servono almeno {} per i primi segnali e {} per un giudizio.", n, PRIMI_SEGNALI, GIUDIZIO)
    elif quota is not None and quota < 0.5:
        giudizio, testo = "poca_aderenza", tr("Fatta meno di metà delle volte previste: non si può dire se funziona. Forse va resa più facile.")
    else:
        c = primo["confronto"]
        if c["chiaro"]:
            giudizio = "funziona" if c["bene"] else "peggiora"
            testo = tr("{}: {} prima, {} dopo. È oltre le tue normali oscillazioni.", primo['nome'], valore(c['prima'], primo['chiave'], True), valore(c['dopo'], primo['chiave'], True))
        else:
            giudizio, testo = "nessuna_differenza", tr("{}: {} prima, {} dopo. È dentro le tue normali oscillazioni.", primo['nome'], valore(c['prima'], primo['chiave'], True), valore(c['dopo'], primo['chiave'], True))
        if n < GIUDIZIO:
            giudizio, testo = "primi_segnali", tr("Primi segnali, non ancora un giudizio. {}", testo)
    if insieme and giudizio in ("funziona", "peggiora", "nessuna_differenza", "primi_segnali"):
        testo += tr(" Attenzione: {}, quindi non si può attribuire tutto a questa azione.", tr(' e ').join(insieme))
    serie = [[g.isoformat(), v] for i in range((fine - inizio).days + 29) if (v := p.leggi(primo["chiave"], g := inizio - G(28) + G(i))) is not None] if primo and primo["chiave"] != "scarto_sveglia" else []
    if primo and primo["chiave"] == "scarto_sveglia":
        serie = [[g.isoformat(), v] for i in range((fine - inizio).days + 29) if (v := p.leggi("fine_min", g := inizio - G(28) + G(i))) is not None]
    return {"giudizio": giudizio, "testo": testo, "serie": serie, "serie_di": [tr("Ora del risveglio"), "ora"] if primo and primo["chiave"] == "scarto_sveglia" else [primo["nome"], primo["unita"]] if primo else None, "esiti": esiti, "insieme": insieme, "giorni": giorni_dopo}


def prossimo_passo(a: dict, ad: dict, r: dict, p: Periodo) -> dict | None:
    """La revisione della settimana: più facile, più impegnativa o un'altra strada. Decide sempre la persona."""
    intere = [s for s in ad["settimane"] if s["intera"]]
    if len(intere) < 2:
        return None
    ultime = [min(1, s["fatte"] / s["volte"]) for s in intere[-2:]]
    if mean(ultime) < 0.5 and gradino(a, -1, p):
        return {"tipo": "facile", "testo": tr("Due settimane sotto la metà: non è mancanza di volontà, forse l'obiettivo è troppo alto adesso."), "tasto": tr("Rendila più facile")}
    if r["giudizio"] == "peggiora":
        return {"tipo": "ferma", "testo": tr("I dati vanno nella direzione opposta a quella sperata: meglio fermarla e provare altro."), "tasto": tr("Chiudi l'azione")}
    if r["giudizio"] == "nessuna_differenza":
        return ({"tipo": "piu", "testo": tr("Quattro settimane fatte bene senza una differenza visibile: puoi provare un gradino in più o chiuderla."), "tasto": tr("Sali di un gradino")} if gradino(a, 1, p)
                else {"tipo": "ferma", "testo": tr("Quattro settimane fatte bene e non c'è un gradino più alto da provare: per te questa leva sembra contare poco."), "tasto": tr("Chiudi l'azione")})
    if min(ultime) >= 0.8 and gradino(a, 1, p) and (a["azione"].get("prova") or {}).get("metrica") != "fine_min":
        return {"tipo": "piu", "testo": tr("Due settimane sopra l'80%: se ti viene facile, puoi salire di un gradino. Anche restare qui va bene."), "tasto": tr("Sali di un gradino")}
    return None


def piano(azioni: list[dict], segni: dict[int, dict[date, bool]], p: Periodo, guida: dict) -> list[dict]:
    lunedi, righe, pause = coach.lunedi_di(p.oggi), [], {p.oggi} if any(guida.get(k) for k in ("fermo", "serve_medico", "riposa")) else set()
    for a in azioni:
        s, ferma = segni.get(a["id"], {}), pause if CATALOGO[a["chiave"]]["sforzo"] else set()
        ad = aderenza(a, p, s, ferma)
        r = risultato(a, p, ad["quota"], azioni)
        riga = {"id": a["id"], "chiave": a["chiave"], "livello": a["livello"], "azione": a["azione"], "iniziata": a["iniziata"].isoformat(), "finita": a["finita"].isoformat() if a["finita"] else None,
                "stato": a["stato"], "titolo": CATALOGO[a["chiave"]]["titolo"], "area": CATALOGO[a["chiave"]]["area"], "fonti": CATALOGO[a["chiave"]]["fonti"], "aderenza": round(ad["quota"], 2) if ad["quota"] is not None else None, "settimane": ad["settimane"], "risultato": r}
        if a["stato"] == "attiva":
            riga["giorni"] = []
            for i in range(7):
                g = lunedi + G(i)
                riga["giorni"].append({"data": g.isoformat(), "previsto": i in a["azione"]["giorni"] and g >= a["iniziata"], "fatto": fatto(a, g, p, s) if a["iniziata"] <= g <= p.oggi else None, "a_mano": g in s, "prima": g < a["iniziata"], "futuro": g > p.oggi})
            riga["piu_facile"] = gradino(a, -1, p) is not None
            riga["prossimo"], riga["sospesa"] = prossimo_passo(a, ad, r, p), sospesa(a["chiave"], guida)
        righe.append(riga)
    return righe


def impara(righe: list[dict]) -> dict[str, dict]:
    """Dalle azioni passate: ciò che ha funzionato sale, ciò che non ha funzionato o non è entrato nella routine scende."""
    esito = {}
    for r in sorted(righe, key=lambda r: r["iniziata"]):
        g = r["risultato"]["giudizio"]
        if g == "funziona":
            esito[r["chiave"]] = {"fattore": 1.1, "testo": tr("L'hai già provata e i dati sono migliorati."), "segno": "bene"}
        elif g == "nessuna_differenza":
            esito[r["chiave"]] = {"fattore": 0.75, "testo": tr("L'hai già provata per almeno 4 settimane senza una differenza visibile."), "segno": "neutro"}
        elif g == "peggiora":
            esito[r["chiave"]] = {"fattore": 0.6, "testo": tr("L'hai già provata e i dati sono peggiorati."), "segno": "male"}
        elif r["stato"] == "chiusa" and g == "poca_aderenza":
            esito[r["chiave"]] = {"fattore": 0.85, "testo": tr("L'hai già provata, ma non è entrata nella routine."), "segno": "neutro"}
    return esito


# --- Quadro d'insieme ------------------------------------------------------------------------------------------

AREE = {"movimento": "Movimento", "sonno": "Sonno", "recupero": "Recupero", "stress": "Stress"}


def quadro(p: Periodo, opp: dict) -> list[dict]:
    """Quattro aree, una frase ciascuna. Niente punteggio unico: sommare misure così diverse darebbe un numero senza significato."""
    esito, tutte = [], [*opp["principali"], *opp["altre"], *opp["in_corso"]]
    for area, nome in AREE.items():
        da_fare = sorted((r for r in tutte if r["area"] == area and r["origine"] == "misurato"), key=lambda r: -r["punti"])
        bene, ignoto = [b for b in opp["bene"] if b["area"] == area], [b for b in opp["ignoto"] if b["area"] == area and not b["chiave"] in ("caffe", "alcol", "pause", "luce")]
        if da_fare:
            stato, testo = "migliorabile", da_fare[0]["osservazione"]
        elif bene and not (area == "sonno" and ignoto and len(bene) < 2):
            stato, testo = "bene", bene[0]["testo"]
        elif ignoto:
            stato, testo = "ignoto", ignoto[0]["testo"]
        else:
            stato, testo = "ignoto", tr("Dati insufficienti.")
        esito.append({"area": area, "nome": nome, "stato": stato, "testo": testo, "punti_forti": [b["testo"] for b in bene]})
    return esito


def copertura(p: Periodo) -> list[dict]:
    """Quanti giorni degli ultimi 28 hanno ogni misura, e quanto ci si può fidare."""
    voci = [
        ("movimento", tr("Passi"), "passi", tr("Contati spesso per difetto; in bici quasi non si muovono.")),
        ("movimento", tr("Minuti moderati e vigorosi"), "minuti_eq", tr("Stimati dal battito e dal movimento.")),
        ("cuore", tr("Battito a riposo"), "fc_riposo", tr("Tra le misure più affidabili al polso.")),
        ("cuore", tr("HRV notturna"), "hrv_ms", tr("Buona a riposo, ma cambia molto da un giorno all'altro.")),
        ("sonno", tr("Durata del sonno"), "sonno_s", tr("Spesso sovrastimata: la veglia tranquilla sembra sonno.")),
        ("sonno", tr("Orari del sonno"), "inizio_min", tr("Buoni per vedere la regolarità.")),
        ("sonno", tr("Fasi del sonno"), "rem_s", tr("Poco affidabili: l'app non le usa per dare consigli.")),
        ("stress", tr("Indice di stress"), "stress", tr("Attivazione del corpo, non emozioni.")),
        ("stress", tr("Body Battery"), "bb_max", tr("Calcolata da Garmin mescolando altre misure: l'app non la usa per dare consigli.")),
        ("respiro", tr("Ossigenazione nel sonno"), "spo2", tr("Molto sensibile alla posizione dell'orologio.")),
        ("respiro", tr("Frequenza del respiro"), "respiro", tr("L'app non la usa per dare consigli.")),
        ("peso", tr("Peso"), "peso_kg", tr("Solo se lo registri tu.")),
        ("movimento", tr("Calorie attive"), "kcal_attive", tr("Poco affidabili: l'app non le usa.")),
    ]
    esito = [{"gruppo": g, "nome": n, "giorni": sum(1 for i in range(28) if (p.giorni.get(p.oggi - G(i)) or {}).get(m) is not None), "nota": nota, "escluso": g in p.esclusi} for g, n, m, nota in voci]
    return esito


NON_DISPONIBILI = [
    "Ore a sedere e passi ora per ora: l'API personale di Garmin dà solo il totale del giorno.",
    "Stress ora per ora: si conosce quanto tempo in ogni livello, non quando.",
    "Tempo di recupero consigliato dall'orologio.",
    "Ciclo mestruale: l'app non lo scarica. È un dato molto personale: se vuoi includerlo, si aggiunge solo su tua richiesta.",
]


def giornata(p: Periodo) -> dict:
    """Il quadrante delle 24 ore: sonno abituale e momenti di allenamento."""
    reg = regolarita(p)
    momenti = [{"inizio": int(r["inizio"][11:13]) * 60 + int(r["inizio"][14:16]), "durata": round((r["durata_s"] or 0) / 60), "sport": r["sport"], "data": r["giorno"].isoformat()} for r in _allenamenti(p) if r.get("inizio")]
    return {"sonno": {k: reg[k] for k in ("n", "inizio", "fine", "var_inizio", "var_fine", "indice", "weekend", "inizi", "fini", "date")} if reg else None, "allenamenti": momenti}


def _s(titolo: str, breve: str, formula: str, dati: str, limiti: str) -> dict:
    return {"titolo": titolo, "breve": breve, "formula": formula, "dati": dati, "limiti": limiti}


SPIEGAZIONI = {
    "salute_priorita": _s("Come scelgo le priorità", "Ogni possibile miglioramento riceve un punteggio da 0 a 100. Ne mostro al massimo cinque, e non più di due per area.",
                          "30% beneficio per la salute + 25% solidità delle prove + 25% quanto riguarda proprio te + 10% facilità + 10% sostenibilità.\nSe un'azione l'hai già provata, il punteggio sale (×1,1) o scende (×0,6–0,85) secondo il risultato.\nPriorità alta da 75, media da 60.",
                          "Ultimi 28 giorni, almeno 14 validi, più le risposte alle domande.", "Beneficio, facilità e sostenibilità sono giudizi generali scritti nell'app, non misure su di te. I pesi sono una scelta ragionata, non una formula scientifica."),
    "salute_tendenza": _s("Oscillazione o cambiamento?", "Ogni misura va su e giù da sola. Chiamo «cambiamento che dura» solo una differenza che supera questo rumore.",
                          "Media degli ultimi 28 giorni meno media dei 28 precedenti. Conta se supera sia circa 2 errori standard sia una soglia pratica (per esempio 15 minuti di sonno, 2 battiti, 800 passi).\nUn giorno è «insolito» se dista più di 2 deviazioni standard dal tuo solito.",
                          "Almeno 14 giorni validi in ciascun periodo. I giorni vicini si somigliano, quindi contano meno.", "Le soglie pratiche le ha scelte l'app. Stagione, lavoro e malattie possono spiegare un cambiamento."),
    "salute_regolarita": _s("Regolarità del sonno", "Quanto si somigliano i tuoi orari da un giorno all'altro: 100 vuol dire sempre uguali.",
                            "Per ogni coppia di notti di fila, minuti di sfasamento a inizio e fine. Indice = 100 − 200 × sfasamento medio ÷ 1440.",
                            "Inizio e fine del sonno degli ultimi 28 giorni, almeno 14 notti.", "Segue l'idea del Sleep Regularity Index degli studi, ma senza pisolini e risvegli: il numero non è confrontabile con quello delle ricerche."),
    "salute_relazioni": _s("Come cerco le relazioni", "Controllo se due misure tendono a muoversi insieme, giorno per giorno.",
                           "Correlazione di Spearman tra gli scarti dalla media dei 14 giorni intorno. Mostro solo legami con forza di almeno 0,25 che resistono alla correzione per il numero di tentativi (Benjamini-Hochberg, 10%).",
                           "Fino a 6 mesi, almeno 35 giorni con entrambe le misure.", "Associazione non è causa: può esserci un terzo motivo, o la direzione può essere opposta."),
    "salute_risultato": _s("Come giudico un'azione", "Confronto i 28 giorni prima dell'inizio con quelli dopo.",
                           "Primi segnali dopo 14 giorni validi, giudizio dopo 28. Se l'azione è stata fatta meno di metà delle volte, nessun giudizio.\nAderenza = volte fatte ÷ volte previste.",
                           "Le misure Garmin legate all'azione e i giorni segnati da te.", "Non è un esperimento: altri cambiamenti nello stesso periodo possono spiegare il risultato. Li segnalo quando li vedo."),
}
