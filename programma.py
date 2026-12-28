"""Il programma: dove si va, in quante settimane, e che cosa deve succedere in ognuna. Funzioni pure.

`coach.ideale` tiene i limiti (giorni, riposo, quota intensa, salita dell'uscita lunga) e costruisce la settimana; qui si decide
che cosa quella settimana deve ottenere: fase, volume a cui tendere, forma del lavoro intenso e a che gradino siamo arrivati.
Serve solo dopo la prima conoscenza: senza obiettivo non c'è programma.
"""

from __future__ import annotations

from datetime import date, timedelta

from lingua import tr

MIN = 60
CICLO = 4  # tre settimane che salgono, una che lascia assorbire
SENZA_FINE = 12  # senza scadenza il programma si ripete ogni 12 settimane, partendo da più in alto

# Quanto può arrivare a valere la settimana, rispetto al tempo dichiarato (sedute × durata abituale).
PIENO = {"mantenere": 1.0, "salute": 1.2, "vita_attiva": 1.2, "forma": 1.3, "velocita": 1.4, "resistenza": 1.6, "triathlon": 1.7, "gara": 1.6}
# L'uscita lunga che basta per l'obiettivo, in minuti: oltre costa più di quanto dia.
LUNGO = {"mantenere": 75, "salute": 60, "vita_attiva": 60, "forma": 80, "velocita": 80}
LUNGO_SPORT = {"corsa": 110, "bici": 240, "nuoto": 75, "cammino": 240}
PARTENZA = {"inizio": 0, "saltuario": 1, "costante": 1, "esperto": 2}

# obiettivo: [(nome, scopo, che cosa si allena, [(tipo, forma) della prima e della seconda seduta intensa])]
FASI = {
    "velocita": [
        ("Costruire le fondamenta", "Gambe più forti e più svelte, senza ancora cercare il ritmo.", "forza e agilità nella corsa", [("ripetute", "salite"), ("soglia", "progressivo")]),
        ("Alzare il motore", "Tratti forti più lunghi: è qui che sale il massimo che puoi dare.", "la potenza aerobica", [("ripetute", "intervalli"), ("soglia", "intervalli")]),
        ("Trasformarlo in velocità", "Meno salite, più ritmo tenuto a lungo.", "il ritmo", [("soglia", "continuo"), ("ripetute", "brevi")]),
    ],
    "resistenza": [
        ("Costruire la base", "Più tempo in movimento, quasi tutto facile. Una sola seduta cambia passo.", "la base aerobica", [("soglia", "progressivo"), ("ripetute", "brevi")]),
        ("Alzare il ritmo che reggi", "La lunga continua a crescere e arrivano i tratti a ritmo sostenuto.", "la soglia", [("soglia", "intervalli"), ("ripetute", "intervalli")]),
        ("Durare", "Il ritmo sostenuto diventa continuo e la lunga arriva al suo massimo.", "la tenuta", [("soglia", "continuo"), ("ripetute", "salite")]),
    ],
    "triathlon": [
        ("Mettere insieme i tre sport", "Ogni sport ogni settimana. Nel nuoto conta la tecnica, in bici e corsa il tempo.", "la base nei tre sport", [("soglia", "progressivo"), ("soglia", "serie")]),
        ("Alzare il ritmo che reggi", "Tratti sostenuti, a turno in uno sport diverso.", "la soglia", [("soglia", "intervalli"), ("ripetute", "intervalli")]),
        ("Tenere il ritmo nei tre sport", "Tratti sostenuti senza pause, a turno in bici, a nuoto e di corsa.", "la tenuta", [("soglia", "continuo"), ("soglia", "serie")]),
    ],
    "forma": [
        ("Prendere il ritmo", "La settimana diventa regolare e cresce poco per volta.", "la regolarità", [("soglia", "progressivo")]),
        ("Mettere stimoli nuovi", "Tratti brevi e vivaci: gambe più svelte e più fiato, senza stancare troppo.", "la spinta e l'agilità", [("ripetute", "salite")]),
        ("Consolidare", "Il corpo tiene un ritmo più alto senza fatica in più.", "la tenuta", [("soglia", "intervalli")]),
    ],
    "salute": [
        ("Creare l'abitudine", "Conta esserci, non andare forte. Tutto a un ritmo che lascia parlare.", "l'abitudine", []),
        ("Arrivare alla dose che fa bene", "Verso i 150 minuti a settimana, con qualche minuto più vivace.", "cuore e fiato", [("soglia", "progressivo")]),
        ("Farlo durare", "Stesso tempo, più varietà.", "cuore e fiato", [("ripetute", "brevi")]),
    ],
    "gara_corta": [
        ("Costruire le fondamenta", "Più tempo facile, e salite o tratti brevi per rinforzare le gambe.", "forza e base", [("ripetute", "salite"), ("soglia", "progressivo")]),
        ("Alzare il motore", "I tratti forti si allungano: danno margine sul ritmo della gara.", "la potenza aerobica", [("ripetute", "intervalli"), ("soglia", "intervalli")]),
        ("Preparare la gara", "Il ritmo della gara diventa familiare.", "il ritmo gara", [("ritmo_gara", "intervalli"), ("ripetute", "intervalli")]),
    ],
    "gara_lunga": [
        ("Costruire la base", "L'uscita lunga cresce poco per volta: è lei che ti porterà in fondo.", "la durata", [("soglia", "progressivo"), ("ripetute", "salite")]),
        ("Alzare il ritmo che reggi", "Tratti a ritmo sostenuto, mentre la lunga sale ancora.", "la soglia", [("soglia", "intervalli"), ("ripetute", "intervalli")]),
        ("Preparare la gara", "Ritmo gara, anche dentro l'uscita lunga: gambe già stanche, passo sotto controllo.", "il ritmo gara", [("ritmo_gara", "intervalli"), ("soglia", "continuo")]),
    ],
    "salute_attiva": [
        ("Ritrovare la regolarità", "Sedute lunghe come le tue solite, una in più per volta, e un tratto più vivace a settimana.", "cuore e fiato", [("soglia", "progressivo")]),
        ("Alzare il fiato", "Più tempo in movimento e tratti forti molto brevi, con pause uguali.", "cuore e fiato", [("ripetute", "brevi")]),
        ("Farlo durare", "Tratti sostenuti più lunghi, in settimane che ormai reggi bene.", "la tenuta", [("soglia", "intervalli")]),
    ],
    "mantenere": [("Tenere ciò che hai", "Volume fermo e uno stimolo vivace a settimana: è l'intensità, più della quantità, che conserva la forma.", "la forma che hai", [("ripetute", "brevi"), ("soglia", "intervalli")])],
}
FASI["vita_attiva"] = FASI["salute"]


def _lunedi(x: date) -> date:
    return x - timedelta(days=x.weekday())


def _divisa(settimane: int, parti: int) -> list[int]:
    """Quante settimane a ogni fase. Con almeno 4 settimane per fase si va a cicli interi: ogni fase finisce assorbendo."""
    if settimane < parti * 2:
        parti = max(1, settimane // 2)
    if settimane >= parti * CICLO:
        cicli = settimane // CICLO
        quante = [(cicli // parti + (i < cicli % parti)) * CICLO for i in range(parti)]
        quante[-1] += settimane - sum(quante)
        return quante
    return [settimane // parti + (i < settimane % parti) for i in range(parti)]


def _chiave(a: dict, gara: dict | None) -> str:
    if a["obiettivo"] == "gara":
        return "resistenza" if not gara else "gara_lunga" if gara["distanza_m"] >= 15_000 else "gara_corta"
    if a["obiettivo"] in ("salute", "vita_attiva"):  # chi si allena già non deve creare l'abitudine
        return "salute_attiva" if a.get("livello") in ("costante", "esperto") else "salute"
    return a["obiettivo"]


def fasi(a: dict, gara: dict | None, oggi: date) -> list[dict]:
    """Le fasi dal giorno della conoscenza alla fine: [{nome, scopo, allena, focus, da, a}], `da` e `a` numeri di settimana da 1."""
    inizio = _lunedi(date.fromisoformat((a.get("completata") or oggi.isoformat())[:10]) + timedelta(days=1))  # di domenica si parte dal giorno dopo
    if gara and a["obiettivo"] == "gara":
        fine = max(1, (_lunedi(gara["data"]) - inizio).days // 7 + 1)
        scarico = 2 if gara["distanza_m"] >= 15_000 else 1
        utili = max(0, fine - scarico)
    else:
        fine, scarico = int(a["orizzonte"]) if a.get("orizzonte") else SENZA_FINE, 0
        utili = fine
    elenco = FASI[_chiave(a, gara)]
    if gara and a["obiettivo"] == "gara" and utili < 6:  # poco tempo: si salta la costruzione, non il ritmo gara
        elenco = elenco[1:] if utili >= 3 else elenco[2:]
    esito, n = [], 1
    for (nome, scopo, allena, focus), quante in zip(elenco if len(_divisa(utili, len(elenco))) == len(elenco) else elenco[:1], _divisa(utili, len(elenco))) if utili else []:
        if quante:
            esito.append({"nome": nome, "scopo": scopo, "allena": allena, "focus": focus, "da": n, "a": n + quante - 1})
            n += quante
    if scarico:
        esito.append({"nome": tr("Arrivare freschi"), "scopo": tr("Il volume scende, un po' di ritmo resta. La forma ormai c'è: adesso si toglie fatica."), "allena": tr("la freschezza"), "focus": [("ritmo_gara", "intervalli")], "da": n, "a": max(n, fine)})
    return esito


def settimana(a: dict, gara: dict | None, lunedi: date, oggi: date) -> dict | None:
    """Che cosa deve ottenere quella settimana. None prima dell'inizio."""
    inizio = _lunedi(date.fromisoformat((a.get("completata") or oggi.isoformat())[:10]) + timedelta(days=1))
    if lunedi < inizio:
        return None
    if gara and a["obiettivo"] == "gara" and lunedi > gara["data"]:
        f = {"nome": tr("Dopo la gara"), "scopo": tr("Prima si recupera, poi si sceglie insieme il prossimo obiettivo."), "allena": tr("il recupero"), "focus": [], "da": 1, "a": 1}
        return {"n": (lunedi - inizio).days // 7 + 1, "nel_giro": 1, "totale": 1, "fine_data": gara["data"].isoformat(), "fasi": [f], "fase": 0, **{k: f[k] for k in ("nome", "scopo", "allena", "focus")}, "in_fase": 1, "assorbe": False,
                "gradino": PARTENZA.get(a.get("livello"), 1), "prova": False}
    elenco = fasi(a, gara, oggi)
    totale, vera = elenco[-1]["a"], (lunedi - inizio).days // 7 + 1
    giro, n = divmod(vera - 1, totale)
    n += 1
    if giro and not (a.get("orizzonte") or gara):  # senza scadenza si ricomincia dalla seconda fase: la base c'è già
        n = min(totale, n)
    i = next(i for i, f in enumerate(elenco) if f["da"] <= n <= f["a"])
    f = elenco[i]
    dentro = n - f["da"]  # settimane già fatte in questa fase
    carico = n % CICLO != 0  # le settimane di salita; la quarta assorbe
    utili = sum(1 for k in range(f["da"], n) if k % CICLO)  # gradini già saliti in questa fase
    return {"n": vera, "nel_giro": n, "totale": totale, "fine_data": gara["data"].isoformat() if gara and a["obiettivo"] == "gara" else None, "fasi": elenco, "fase": i, "nome": f["nome"], "scopo": f["scopo"], "allena": f["allena"],
            "focus": f["focus"][::-1] if a["obiettivo"] == "mantenere" and n % 2 == 0 else f["focus"], "in_fase": dentro + 1, "assorbe": not carico, "gradino": PARTENZA.get(a.get("livello"), 1) + utili + giro,
            "prova": n in (2, 5, 9) and _chiave(a, gara) in ("velocita", "resistenza", "gara_corta", "gara_lunga", "triathlon") and a.get("livello") != "inizio"}


def pieno(a: dict, gara: dict | None, tipica_s: float = 0) -> float:
    """Il volume settimanale a cui il programma tende, in secondi: oltre, il tempo dichiarato non basta."""
    q = PIENO[a["obiettivo"]]
    if a["obiettivo"] == "gara" and gara:
        q = 1.4 if gara["distanza_m"] < 15_000 else 1.7 if gara["distanza_m"] < 30_000 else 2.0
    volte = min(a["volte"], len(a["giorni"]), 6)
    minuti = min(a.get("minuti") or 45, a["durata_max_s"] / 60)
    v = volte * max(minuti * MIN, tipica_s) * q  # se le uscite vere sono più lunghe del dichiarato, valgono quelle
    return max(v, min(150 * MIN, volte * a["durata_max_s"])) if a["obiettivo"] in ("salute", "vita_attiva", "forma") else v


def lungo_massimo(a: dict, gara: dict | None, sport: str) -> int:
    """Fin dove far crescere l'uscita lunga, in secondi."""
    m = LUNGO.get(a["obiettivo"]) or LUNGO_SPORT[sport]
    if sport in ("bici", "cammino") and a["obiettivo"] in LUNGO:
        m *= 1.5
    if gara and sport == "corsa":
        m = 75 if gara["distanza_m"] < 8000 else 95 if gara["distanza_m"] < 15_000 else 125 if gara["distanza_m"] < 30_000 else 180
    return round(m * MIN)


QUOTA_LUNGO = {1: 1.0, 2: 0.6, 3: 0.48, 4: 0.42, 5: 0.38, 6: 0.36}
