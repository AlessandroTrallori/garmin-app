"""Il verdetto dopo un allenamento: ciò che era previsto accanto a ciò che è stato fatto. Funzioni pure.

I tratti si riconoscono dai giri dell'orologio: una seduta seguita dal polso ne fa uno per passo. Se i giri non
combaciano con la seduta lo si dice, e si giudica solo ciò che si può misurare.
"""

from __future__ import annotations

import analisi
import orologio
import sedute
from lingua import tr

MIN = 60
TOLLERANZA = 3  # battiti: sotto, la differenza è dentro l'errore del sensore
FATTA = 0.8  # quota della durata prevista sotto la quale la seduta è incompleta
SOPRA = 0.2  # quota del tempo oltre il limite che toglie a un'uscita il nome di facile
CALO = 0.92  # velocità dell'ultima ripetuta rispetto alla prima
CORTO = 5 * MIN  # sotto, il battito sale per buona parte del tratto
PROVA_S = 30 * MIN
SENZA_VELOCITA = ("salite", "salite_lunghe")

TITOLI = {"riuscita": "Come previsto", "troppo_forte": "Più forte del previsto", "troppo_piano": "Più piano del previsto", "incompleta": "Accorciata", "ignoto": "Fatta"}


def _tolleranza(s: float) -> float:
    return max(5, 0.05 * s)


def allinea(struttura: list[dict], giri: list[dict]) -> list[list[dict]] | None:
    """I giri di ogni blocco, in ordine; una lista vuota dove la seduta si è fermata prima. None se non combaciano.

    Un blocco può raccogliere più giri (il giro automatico ogni chilometro); ciò che avanza dopo la fine non conta."""
    esito, i = [], 0
    for n, b in enumerate(struttura):
        previsto, presi, somma = b["durata_s"], [], 0.0
        while i < len(giri) and somma < previsto - _tolleranza(previsto):
            presi.append(giri[i])
            somma += giri[i]["tempo_s"]
            i += 1
        if abs(somma - previsto) > _tolleranza(previsto):
            ultimo = i == len(giri)
            # Riscaldamento e defaticamento si possono allungare; un tratto interrotto è riconoscibile solo se dopo non c'è altro.
            if not (n == len(struttura) - 1 and presi) and not (ultimo and n and somma < previsto):
                return None
        esito.append(presi)
    duri = [e for e, b in zip(esito, struttura) if (b["zona"] or 0) >= 3]
    return esito if any(duri) else None


def media(flussi: dict, nome: str, da: float, a: float) -> tuple[float | None, float]:
    """Media nel tempo tra due istanti e quota di quel tempo davvero coperta da letture."""
    t, v = flussi.get("t") or [], analisi.flusso(flussi, nome)
    if not v or a <= da:
        return None, 0.0
    somma = coperto = 0.0
    for i in range(1, len(t)):
        if t[i] <= da or t[i - 1] >= a or v[i] is None or t[i] - t[i - 1] > 15:
            continue
        passo = min(t[i], a) - max(t[i - 1], da)
        somma, coperto = somma + v[i] * passo, coperto + passo
    return (somma / coperto if coperto else None), min(1.0, coperto / (a - da))


def _parte(b: dict, giri: list[dict], s: dict, zone: list, flussi: dict) -> dict:
    da = giri[0]["inizio_s"] if giri else None
    a = giri[-1]["inizio_s"] + giri[-1]["tempo_s"] if giri else None
    fatto = sum(g["tempo_s"] for g in giri)
    limiti = orologio._limiti(b, s, zone)
    fc = velocita = None
    if giri:
        # All'inizio di ogni tratto il battito insegue lo sforzo: quei secondi non lo descrivono.
        fc, coperto = media(flussi, "fc", da + min(90, fatto / 3) if limiti else da, a)
        fc = round(fc) if fc and coperto >= 0.7 else None
        metri = [g.get("distanza_m") for g in giri]
        velocita = round(sum(metri) / fatto, 3) if fatto and all(metri) else None
    giudizio = None
    if fc and limiti:
        giudizio = "sopra" if fc > limiti[1] + TOLLERANZA else "sotto" if fc < limiti[0] - TOLLERANZA else "giusto"
        if giudizio == "sotto" and fatto < CORTO:
            giudizio = None
    return {"testo": b["testo"], "duro": (b["zona"] or 0) >= 3, "previsto_s": b["durata_s"], "fatto_s": round(fatto) if giri else 0,
            "fc_da": limiti[0] if limiti else None, "fc_a": limiti[1] if limiti else None, "fc": fc, "velocita_ms": velocita, "giudizio": giudizio}


def giudica(s: dict, r: dict, flussi: dict, giri: list[dict], isto: dict | None, zone: list) -> dict | None:
    """Esito, una frase e le parti. `s` seduta prevista, `r` attività, `zone` come `analisi.intervalli_zone`. None per la forza."""
    if s["tipo"] == "forza" or not s.get("durata_s") or not r.get("durata_s"):
        return None
    struttura = s.get("struttura") or []
    quota = r["durata_s"] / s["durata_s"]
    base = {"esito": "ignoto", "parti": [], "nota": None, "previsto_s": s["durata_s"], "fatto_s": round(r["durata_s"])}

    def fine(esito: str, frase: str, **altro) -> dict:
        return {**base, "esito": esito, "titolo": tr(TITOLI[esito]), "frase": frase, **altro}

    breve = tr("Hai fatto {} dei {} previsti.", sedute.minuti(round(r["durata_s"] / MIN) * MIN), sedute.minuti(s["durata_s"]))
    if not any((b["zona"] or 0) >= 3 for b in struttura):
        return _facile(s, quota, isto, zone, fine, breve)

    uniti = allinea(struttura, giri)
    if uniti is None:
        if quota < FATTA:
            return fine("incompleta", breve)
        return fine("ignoto", tr("La durata c'è, ma i giri dell'orologio non corrispondono ai tratti della seduta: non posso dire com'è andato ognuno."), nota=tr("Se mandi la seduta all'orologio e la segui da lì, i giri combaciano da soli."))
    parti = [_parte(b, g, s, zone, flussi) for b, g in zip(struttura, uniti)]
    duri = [p for p in parti if p["duro"]]
    previsto, fatto = sum(p["previsto_s"] for p in duri), sum(p["fatto_s"] for p in duri)
    interi = [p for p in duri if p["fatto_s"] >= p["previsto_s"] - _tolleranza(p["previsto_s"])]
    if fatto < FATTA * previsto:
        testo = tr("Dei tratti intensi ne hai completati {} su {}.", len(interi), len(duri)) if len(duri) > 1 else tr("Il tratto intenso è durato {} invece di {}.", sedute.minuti(fatto), sedute.minuti(previsto))
        return fine("incompleta", testo, parti=parti)

    letti = [p for p in duri if p["fc"] and p["fc_da"]]
    sopra, sotto = [p for p in letti if p["giudizio"] == "sopra"], [p for p in letti if p["giudizio"] == "sotto"]
    nota, vere = None, [p["velocita_ms"] for p in interi if p["velocita_ms"]]
    uguali = len({p["previsto_s"] for p in interi}) == 1 and len({p["testo"] for p in interi}) == 1
    if uguali and len(vere) == len(interi) >= 3 and s.get("formato") not in SENZA_VELOCITA and vere[-1] < CALO * vere[0]:
        nota = tr("L'ultimo tratto è stato più lento del primo del {}%: la prossima volta parti un po' più piano.", round(100 * (1 - vere[-1] / vere[0])))
    if s.get("formato") in ("prova", "test_soglia"):
        return fine("riuscita", tr("Hai completato il test della soglia.") if s["formato"] == "test_soglia" else tr("Hai completato la prova."), parti=parti)
    if letti and 2 * len(sopra) > len(letti):
        return fine("troppo_forte", tr("Battito sopra il limite in {} tratti intensi su {}.", len(sopra), len(letti)) if len(letti) > 1 else tr("Nel tratto intenso il battito medio è stato {}, il limite era {}.", letti[0]["fc"], letti[0]["fc_a"]), parti=parti, nota=nota)
    if letti and 2 * len(sotto) > len(letti):
        return fine("troppo_piano", tr("Battito sotto l'intervallo in {} tratti intensi su {}.", len(sotto), len(letti)) if len(letti) > 1 else tr("Nel tratto intenso il battito medio è stato {}, l'intervallo partiva da {}.", letti[0]["fc"], letti[0]["fc_da"]), parti=parti,
                    nota=tr("Può succedere con le gambe stanche o con un sensore che legge male: una volta sola non dice nulla."))
    if letti:
        return fine("riuscita", tr("Tratti intensi completati e battito dove doveva stare."), parti=parti, nota=nota)
    return fine("riuscita", tr("Tratti intensi completati."), parti=parti, nota=nota or tr("Qui il battito non basta per dire se lo sforzo era giusto: conta com'è sembrato a te."))


def _facile(s: dict, quota: float, isto: dict | None, zone: list, fine, breve: str) -> dict:
    """Un'uscita facile riesce se resta facile: conta quanto tempo il battito ha passato oltre il limite."""
    tetto = (s.get("zona") or {}).get("fc_a") or next((z["a"] for z in zone or [] if z["zona"] == 2), None)
    letti = sum(isto.values()) if isto else 0
    oltre = sum(sec for bpm, sec in isto.items() if int(bpm) > tetto + TOLLERANZA) / letti if letti >= 5 * MIN and tetto else None
    dati = {"tetto": tetto, "oltre": round(100 * oltre) if oltre is not None else None}
    if oltre is not None and oltre > SOPRA:
        return fine("troppo_forte", tr("Per il {}% del tempo il battito è stato sopra {}, il limite di un'uscita facile.", round(100 * oltre), tetto), nota=tr("Andare piano nelle uscite facili lascia energie per quelle intense."), **dati)
    if quota < FATTA:
        return fine("incompleta", breve, nota=tr("Una seduta facile più corta va bene lo stesso: non serve recuperarla."), **dati)
    lunga = tr("È durata più del previsto: tienine conto nei prossimi giorni.") if quota > 1.3 else None
    if oltre is None:
        return fine("ignoto", tr("Durata rispettata; senza battito non posso dire se è rimasta facile."), nota=lunga, **dati)
    return fine("riuscita", tr("È rimasta facile: battito entro {} per il {}% del tempo.", tetto, 100 - round(100 * oltre)), nota=lunga, **dati)


# --- Il test della soglia ------------------------------------------------------------------------------

def misura_soglia(flussi: dict, giri: list[dict], struttura: list[dict]) -> dict:
    """La FC media degli ultimi 20 dei 30 minuti forti. {"fc", "problemi": [...], "note": [...]}; `fc` None se il test non è valido."""
    uniti, da = allinea(struttura, giri) if struttura else None, None
    if uniti:
        g = next((g for g, b in zip(uniti, struttura) if (b["zona"] or 0) >= 3), None)
        if g and sum(x["tempo_s"] for x in g) >= 28 * MIN:
            da = g[0]["inizio_s"]
        elif g is not None:
            return {"fc": None, "problemi": [tr("Il tratto forte è durato meno di 30 minuti.")], "note": []}
    if da is None:
        da = _finestra(flussi, PROVA_S)
    if da is None:
        return {"fc": None, "problemi": [tr("Nella registrazione non trovo 30 minuti di fila con il battito.")], "note": []}
    a = da + PROVA_S
    fc, coperto = media(flussi, "fc", da + 10 * MIN, a)
    problemi, note = [], []
    if not fc or coperto < 0.9:
        problemi.append(tr("Il battito manca in una parte del tratto forte."))
    elif not 90 <= fc <= 220:
        problemi.append(tr("Il battito letto non è credibile."))
    prima, _ = media(flussi, "fc", da + 5 * MIN, da + 10 * MIN)
    ultima, _ = media(flussi, "fc", a - 5 * MIN, a)
    if prima and ultima and ultima < prima - 5:
        problemi.append(tr("Nel finale il battito è sceso: lo sforzo non è stato costante e il valore verrebbe troppo basso."))
    v1, _ = media(flussi, "velocita", da, da + 10 * MIN)
    v2, _ = media(flussi, "velocita", a - 10 * MIN, a)
    if v1 and v2 and v2 < 0.92 * v1:
        note.append(tr("Negli ultimi 10 minuti hai rallentato: partendo più piano il risultato sarebbe più preciso."))
    if uniti is None:
        note.append(tr("I giri non combaciano con il test: ho preso i 30 minuti con il battito più alto."))
    return {"fc": None if problemi else round(fc), "problemi": problemi, "note": note}


def _finestra(flussi: dict, lunga: int) -> float | None:
    """L'inizio dei `lunga` secondi di fila con la FC media più alta."""
    t = flussi.get("t") or []
    if not t or t[-1] - t[0] < lunga:
        return None
    provate = []
    x = t[0]
    while x + lunga <= t[-1]:
        fc, coperto = media(flussi, "fc", x, x + lunga)
        if fc and coperto >= 0.9:
            provate.append((fc, -x))
        x += 30
    return -max(provate)[1] if provate else None


# --- Che cosa cambia nel piano ------------------------------------------------------------------------------

def da_ripetere(verdetti: list[dict], lunedi, giorni: int = 28) -> dict[str, dict]:
    """{tipo: {"passi", "ultimo"}}: di quanti gradini resta indietro la prossima seduta intensa di quel tipo.

    Ogni seduta non retta nelle ultime quattro settimane vale un gradino, al massimo due: il programma riprende da lì
    invece di saltare in avanti. Non aggiunge mai niente."""
    esito = {}
    for v in sorted(verdetti, key=lambda v: v["giorno"]):
        if v["esito"] in ("incompleta", "troppo_forte") and 0 < (lunedi - v["giorno"]).days <= giorni:
            x = esito.setdefault(v["tipo"], {"passi": 0, "ultimo": None})
            x["passi"], x["ultimo"] = min(2, x["passi"] + 1), v
    return esito
