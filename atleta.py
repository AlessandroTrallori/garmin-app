"""Chi si allena: prima conoscenza, abitudini, diario, e come tutto questo cambia le regole del coach. Funzioni pure.

`regole` è il ponte con `coach.ideale`: traduce risposte e diario in pochi interruttori dichiarati.
"""

from __future__ import annotations

from collections import Counter
from datetime import date, timedelta
from statistics import mean, median

from analisi import numero, polarizzazione
from coach import DURE, GIORNI, MIN, RESISTENZA, SPORT_COACH, _elenco, _quante, dura, lunedi_di, tempo
from sedute import EVITA, RPE

g = timedelta

OBIETTIVI = {
    "salute": ("Salute e cuore", "muoversi con regolarità, abbastanza a lungo ogni settimana"),
    "vita_attiva": ("Una vita più attiva", "rendere il movimento un'abitudine che resta"),
    "forma": ("Forma generale", "un po' di tutto: fiato, forza e mobilità"),
    "resistenza": ("Durare di più", "uscite più lunghe con la stessa fatica"),
    "velocita": ("Andare più veloce", "tenere ritmi più alti"),
    "gara": ("Una gara o un evento", "arrivare in forma a una data precisa"),
    "triathlon": ("Triathlon", "far convivere nuoto, bici e corsa"),
    "mantenere": ("Mantenere", "restare come adesso, senza aumentare"),
}
LIVELLI = {"inizio": "Sto iniziando", "saltuario": "Mi alleno ogni tanto", "costante": "Mi alleno con costanza da mesi", "esperto": "Mi alleno da anni, anche con programmi"}
ORIZZONTI = {"4": "Un mese", "12": "Tre mesi", "26": "Sei mesi", "52": "Un anno", "": "Senza scadenza"}
ATTREZZI = {"manubri": "Manubri", "elastici": "Elastici", "palestra": "Palestra completa"}
LUOGHI = {"salite": "Salite vicino a casa", "piscina": "Piscina", "rulli": "Rulli o cyclette", "montagna": "Montagna o sentieri"}
FASTIDI = {"ginocchio": "Ginocchio", "schiena": "Schiena", "anca": "Anca", "coscia": "Coscia", "polpaccio_achille": "Polpaccio o tendine d'Achille", "piede_caviglia": "Piede o caviglia",
           "spalla": "Spalla", "gomito_polso": "Gomito o polso", "collo": "Collo"}
MOTIVI = {"testa": "Staccare la testa", "salute": "Stare meglio", "sfida": "Superare un limite", "compagnia": "Stare con altre persone", "natura": "Stare all'aperto", "aspetto": "Vedere il corpo cambiare"}
SALUTE = ("nessuna", "si_ok", "si_no", "non_dico")
VERSIONE = 1
DOLORE_FERMA, DOLORE_SOSPENDE, DOLORE_PRUDENZA = 7, 4, 1


# --- Le risposte -----------------------------------------------------------------------------------

def _scelte(v: object, ammesse, cosa: str) -> list[str]:
    if not isinstance(v, list) or any(x not in ammesse for x in v):
        raise ValueError(cosa)
    return [x for x in ammesse if x in v]


def _una(v: object, ammesse, cosa: str) -> str:
    if not isinstance(v, str) or v not in ammesse:
        raise ValueError(cosa)
    return v


def _testo(v: object, massimo: int = 300) -> str:
    return " ".join(str(v or "").split())[:massimo]


def _tra(v: object, da: float, a: float, cosa: str, facoltativo: bool = True) -> float | None:
    if v in (None, "") and facoltativo:
        return None
    x = numero(v)
    if x is None or isinstance(v, bool) or not da <= x <= a:
        raise ValueError(cosa)
    return x


def valida(campi: dict) -> dict:
    """Controlla solo i campi presenti: la conoscenza avviene a passi. Lancia ValueError con un testo già pronto."""
    e: dict = {}
    for k, v in campi.items():
        if k == "modo":
            e[k] = _una(v, ("abitudini", "nuovo"), "Scegli da dove partire.")
        elif k == "obiettivo":
            e[k] = _una(v, OBIETTIVI, "Scegli l'obiettivo principale.")
        elif k == "orizzonte":
            e[k] = _una(v, ORIZZONTI, "Il tempo che ti dai non è valido.")
        elif k in ("breve", "medio", "lungo_termine", "note_corpo"):
            e[k] = _testo(v)
        elif k == "livello":
            e[k] = _una(v, LIVELLI, "Scegli l'esperienza che ti somiglia di più.")
        elif k == "sport":
            e[k] = _scelte(v, SPORT_COACH, "Sport non valido.")
            if not any(x in RESISTENZA for x in e[k]):
                raise ValueError("Scegli almeno uno tra corsa, bici, nuoto e cammino: la sola forza non basta per costruire una settimana.")
        elif k == "sport_nuovi":
            e[k] = _scelte(v, SPORT_COACH, "Sport non valido.")
        elif k == "volte":
            e[k] = int(_tra(v, 1, 7, "Quante volte a settimana? Da 1 a 7.", False))
        elif k == "minuti":
            e[k] = int(_tra(v, 10, 480, "Quanto dura di solito una seduta? Tra 10 minuti e 8 ore.", False))
        elif k == "fuori_garmin":
            e[k] = bool(v)
        elif k == "giorni":
            if not isinstance(v, list) or not v or any(isinstance(x, bool) or not isinstance(x, int) or not 0 <= x <= 6 for x in v):
                raise ValueError("Scegli almeno un giorno in cui puoi allenarti.")
            e[k] = sorted(set(v))
        elif k == "durata_max_s":
            e[k] = round(_tra(v, 20 * MIN, 8 * 3600, "La durata massima deve essere tra 20 minuti e 8 ore.", False))
        elif k == "ore_sett":
            e[k] = _tra(v, 0.5, 30, "Le ore a settimana: tra mezz'ora e 30.")
        elif k == "lungo":
            e[k] = None if v is None else int(_tra(v, 0, 6, "Il giorno dell'uscita lunga non è valido.", False))
        elif k == "eta":
            x = _tra(v, 14, 100, "L'età: tra 14 e 100 anni, oppure lascia vuoto.")
            e[k] = int(x) if x else None
        elif k == "salute":
            e[k] = _una(v, SALUTE, "Scegli una risposta sulla salute, anche «preferisco non dirlo».")
        elif k == "fastidi":
            e[k] = _scelte(v, FASTIDI, "Zona del corpo non valida.")
        elif k == "attrezzi":
            e[k] = _scelte(v, ATTREZZI, "Attrezzatura non valida.")
        elif k == "luoghi":
            e[k] = _scelte(v, LUOGHI, "Luogo non valido.")
        elif k == "motivi":
            e[k] = _scelte(v, MOTIVI, "Motivazione non valida.")
        elif k == "mobilita":
            e[k] = bool(v)
        elif k == "vasca_m":
            x = _tra(v, 10, 100, "La lunghezza della vasca: tra 10 e 100 metri.")
            e[k] = int(x) if x else None
        elif k == "passo":
            e[k] = int(_tra(v, 0, 9, "Passo non valido.", False))
    return e


NECESSARI = {"modo": "da dove partire", "obiettivo": "l'obiettivo", "livello": "la tua esperienza", "sport": "gli sport", "volte": "quante volte a settimana", "giorni": "i giorni liberi",
             "durata_max_s": "la durata massima", "salute": "la domanda sulla salute"}


def mancano(a: dict) -> list[str]:
    return [nome for k, nome in NECESSARI.items() if not a.get(k)]


def preferenze(a: dict) -> dict:
    """Le stesse scelte che la pagina del coach già mostrava: un posto solo dove cambiarle."""
    sport = [s for s in SPORT_COACH if s in {*a["sport"], *(a.get("sport_nuovi") or [])}]
    lungo = a.get("lungo")
    return {"giorni": a["giorni"], "sport": sport, "durata_max_s": a["durata_max_s"], "lungo": lungo if lungo in a["giorni"] else None}


# --- Le abitudini ------------------------------------------------------------------------------------

def abitudini(attivita: list[dict], oggi: date) -> dict:
    """Le ultime otto settimane intere, come sono andate davvero."""
    lunedi = lunedi_di(oggi)
    mie = [r for r in attivita if lunedi - g(56) <= r["giorno"] < lunedi and r["durata_s"]]
    tutte = [r for r in attivita if r["durata_s"] and r["giorno"] < lunedi]
    n, totale = len(mie), sum(r["durata_s"] for r in mie)
    settimane = [sum(r["durata_s"] for r in mie if lunedi - g(7 * (8 - i)) <= r["giorno"] < lunedi - g(7 * (7 - i))) for i in range(8)]
    attive = sum(x > 0 for x in settimane)
    per_sport = Counter()
    for r in mie:
        per_sport[r["sport"]] += r["durata_s"]
    giorni = Counter(r["giorno"].weekday() for r in mie)
    zone = [sum(r["zone"][i] for r in mie if r.get("zone")) for i in range(5)] if any(r.get("zone") for r in mie) else None
    p = polarizzazione(zone) if zone else None
    prima, dopo = sum(settimane[:4]), sum(settimane[4:])
    lunga = max((r for r in mie if r["sport"] in RESISTENZA), key=lambda r: r["durata_s"], default=None)
    allenati = {r["giorno"] for r in mie}
    fila = massima = 0
    for i in range(56):
        fila = fila + 1 if lunedi - g(56 - i) in allenati else 0
        massima = max(massima, fila)
    intense = sum(dura(r) is True for r in mie)
    forza = sum(r["sport"] == "forza" for r in mie)
    bene, manca = [], []
    if attive >= 7:
        bene.append(f"Costanza: movimento in {attive} settimane su 8.")
    elif n:
        manca.append(f"Regolarità: {8 - attive} settimane su 8 sono vuote. È la prima cosa da costruire, prima dell'intensità." if attive < 7 and 8 - attive > 1 else "Regolarità: una settimana su 8 è vuota.")
    if lunga and lunga["durata_s"] >= 75 * MIN:
        bene.append(f"Resistenza: la seduta più lunga è di {tempo(lunga['durata_s'])}.")
    elif lunga:
        manca.append(f"Resistenza: la seduta più lunga è di {tempo(lunga['durata_s'])}; c'è spazio per allungarne una alla settimana, poco per volta.")
    if p and p["facile"] >= 0.75:
        bene.append(f"Intensità ben distribuita: {round(p['facile'] * 100)}% del tempo sul facile.")
    elif p:
        manca.append(f"Intensità: solo il {round(p['facile'] * 100)}% del tempo è facile. Molte uscite finiscono a metà strada, troppo forti per recuperare e troppo piano per migliorare la velocità.")
    if forza >= 8:
        bene.append("Forza presente quasi ogni settimana.")
    elif n:
        vecchia = max((r["giorno"] for r in tutte if r["sport"] == "forza"), default=None)
        fatta = _quante(forza, "seduta", "sedute") + " in 8 settimane" if forza else "nessuna seduta nelle ultime 8 settimane" + (f", l'ultima è del {vecchia.day}/{vecchia.month}" if vecchia else "")
        manca.append(f"Forza: {fatta}. Ne basta una, meglio due, alla settimana.")
    if n >= 6 and massima >= 5:
        manca.append(f"Recupero: fino a {massima} giorni di fila senza una pausa.")
    elif n >= 6 and massima <= 3:
        bene.append("Recupero: c'è quasi sempre un giorno libero ogni due o tre.")
    con_fc = sum(r.get("carico") is not None for r in mie)
    return {
        "n": n, "settimane_attive": attive, "per_settimana": round(n / 8, 1), "minuti_settimana": round(totale / 8 / 60), "minuti_seduta": round(median(r["durata_s"] for r in mie) / 60) if mie else None,
        "settimane": [{"inizio": (lunedi - g(7 * (8 - i))).isoformat(), "durata_s": round(x)} for i, x in enumerate(settimane)],
        "sport": [{"sport": s, "quota": round(x / totale, 3), "n": sum(r["sport"] == s for r in mie)} for s, x in per_sport.most_common()], "giorni": [giorni.get(i, 0) for i in range(7)],
        "intensita": p, "intense": intense, "piu_lunga_s": lunga["durata_s"] if lunga else None, "andamento": round(dopo / prima - 1, 2) if prima >= 60 * MIN and attive >= 4 else None,
        "bene": bene, "da_migliorare": manca, "senza_fc": n - con_fc, "storico": len(tutte),
    }


def consiglio_modo(ab: dict) -> dict:
    if ab["settimane_attive"] >= 5 and ab["per_settimana"] >= 1.5:
        return {"modo": "abitudini", "perche": f"C'è già una routine: {str(ab['per_settimana']).replace('.', ',')} sedute a settimana in {ab['settimane_attive']} settimane su 8. Conviene migliorarla, non rifarla."}
    if not ab["n"]:
        return {"modo": "nuovo", "perche": "Nelle ultime 8 settimane Garmin non ha sedute: ha più senso costruire insieme un inizio."}
    return {"modo": "nuovo", "perche": f"Nelle ultime 8 settimane vedo {_quante(ab['n'], 'seduta', 'sedute')}, con {8 - ab['settimane_attive']} settimane vuote: non c'è ancora una routine da migliorare. Partirei da un piano nuovo, vicino a ciò che già fai."}


def suggerimenti(a: dict, forza_fatta: int = 0) -> list[dict]:
    """Le risposte che rendono il piano più povero di quanto l'obiettivo chieda, e dove cambiarle (`passo` della conoscenza)."""
    voci, sport = [], {*(a.get("sport") or []), *(a.get("sport_nuovi") or [])}
    if a.get("volte") == 1 and a.get("obiettivo") != "mantenere":
        voci.append({"passo": 3, "testo": "Hai chiesto una seduta a settimana: tiene viva l'abitudine, ma il piano resta quasi vuoto e i progressi saranno pochi. Con due o tre, anche brevi, cambia molto."})
    if a.get("obiettivo") in ("forma", "salute", "vita_attiva") and "forza" not in sport:
        voci.append({"passo": 2, "testo": ("La forza non è tra i tuoi sport, quindi nel piano non c'è" + (f", ma negli ultimi quattro mesi ne hai fatte {forza_fatta} sedute: se vuoi le metto in programma. " if forza_fatta >= 2 else ". ") + "Per questo obiettivo conta: l'Organizzazione mondiale della sanità la consiglia almeno due giorni a settimana.")})
    if "bici" in sport and a.get("durata_max_s") and a["durata_max_s"] < 120 * MIN and (a.get("minuti") or 0) >= 60:
        voci.append({"passo": 3, "testo": f"L'uscita lunga in bici si ferma a {tempo(a['durata_max_s'])}, il massimo che hai indicato. Se nel fine settimana hai più tempo, alzalo: è lì che la resistenza cresce di più."})
    return voci


def discussione(a: dict, ab: dict, gare: list[dict], oggi: date) -> list[dict]:
    """Ciò che il coach direbbe prima di dire sì: le cose che non tornano, con che cosa farà lui."""
    voci = []

    def dici(peso: str, testo: str) -> None:
        voci.append({"peso": peso, "testo": testo})

    volte, giorni, sport = a.get("volte") or 0, a.get("giorni") or [], a.get("sport") or []
    nuovi = [s for s in a.get("sport_nuovi") or [] if s not in sport]
    obiettivo, livello = a.get("obiettivo"), a.get("livello")
    if a.get("salute") == "si_no":
        dici("stop", "Prima di allenarti con un programma serve il parere di un medico. Finché non c'è, non preparo sedute: resto a disposizione per guardare i tuoi dati.")
    elif a.get("salute") == "non_dico":
        dici("attenzione", "Va bene non dirlo. Per prudenza preparo solo sedute facili: se hai dubbi sulla salute, parlane con un medico prima di aumentare.")
    if volte > len(giorni) > 0:
        dici("attenzione", f"Vorresti {volte} sedute ma i giorni liberi sono {len(giorni)}: mi baso sui giorni, senza mettere due allenamenti di resistenza insieme.")
    if volte >= 7:
        dici("attenzione", "Sette giorni su sette no: almeno uno resta libero. È lì che il corpo si adatta.")
    for v in suggerimenti(a) if a.get("sport") else []:
        dici("onesto", v["testo"])
    if ab["n"] and volte > ab["per_settimana"] + 1.5:
        dici("attenzione", f"Oggi le sedute sono circa {str(ab['per_settimana']).replace('.', ',')} a settimana e ne vorresti {volte}. Ci arriviamo aggiungendone una alla volta."
             + ("" if a.get("fuori_garmin") else " Se ti alleni anche senza orologio, torna indietro e segnalo: cambia il punto di partenza."))
    if a.get("ore_sett") and a.get("minuti") and volte and volte * a["minuti"] / 60 > a["ore_sett"] * 1.15:
        dici("attenzione", f"{volte} sedute da {a['minuti']} minuti fanno più delle {str(a['ore_sett']).rstrip('0').rstrip('.').replace('.', ',')} ore che hai: comanda il tetto di ore, le sedute saranno più corte.")
    if obiettivo == "velocita" and volte == 2:
        dici("onesto", "Con due sedute a settimana la velocità migliora poco. Tre, anche brevi, cambierebbero molto più di un lavoro durissimo.")
    if obiettivo == "velocita" and livello == "inizio":
        dici("onesto", "Vuoi andare più forte, ma all'inizio il guadagno più grande viene dal ritmo facile e dalla costanza. L'intensità arriva dopo qualche settimana.")
    if obiettivo == "triathlon" and not {"corsa", "bici", "nuoto"} <= {*sport, *nuovi}:
        assenti = [s for s in ("nuoto", "bici", "corsa") if s not in {*sport, *nuovi}]
        dici("attenzione", f"Per il triathlon manca {_elenco(assenti)}: torna agli sport e aggiungi ciò che vuoi introdurre.")
    if obiettivo == "gara":
        gara = min((x for x in gare if x["data"] >= oggi), key=lambda x: x["data"], default=None)
        if not gara:
            dici("attenzione", "Per preparare una gara mi servono data e distanza: aggiungila dalla pagina del coach, in fondo. Senza, costruisco solo la base.")
        else:
            settimane = (gara["data"] - oggi).days // 7
            if gara["distanza_m"] >= 15_000 and settimane < 8 and (ab["piu_lunga_s"] or 0) < 75 * MIN:
                dici("onesto", f"{gara['nome']} è tra {settimane} settimane e la seduta più lunga è di {tempo(ab['piu_lunga_s'] or 0)}. È poco tempo: l'obiettivo sensato è finirla stando bene, non il cronometro.")
    if len({*sport, *nuovi} - {"forza"}) > max(2, volte):
        dici("onesto", f"Sono tanti sport per {volte} sedute: ognuno riceverebbe pochissimo. Il coach li alterna di settimana in settimana.")
    if nuovi:
        dici("ok", f"{_elenco([NOMI_SPORT[s].capitalize() for s in nuovi])}: si introduce con sedute brevi e facili, al posto di altro e non in più." + (" Per il nuoto qualche lezione vale più di molte vasche: la tecnica qui conta più del fiato." if "nuoto" in nuovi else ""))
    if a.get("fastidi"):
        dici("attenzione", f"Tengo conto del fastidio ({_elenco([FASTIDI[x].lower() for x in a['fastidi']])}): niente esercizi di forza che caricano lì. Se il fastidio dura da più di due settimane, è una cosa da far vedere.")
    if ab["intensita"] and ab["intensita"]["facile"] < 0.7:
        dici("onesto", f"I dati dicono che solo il {round(ab['intensita']['facile'] * 100)}% del tempo è davvero facile. Ti chiederò di rallentare spesso, e all'inizio sembrerà troppo piano.")
    if (a.get("eta") or 0) >= 55:
        dici("ok", "Una sola seduta intensa a settimana e la forza come appuntamento fisso: con gli anni si perde soprattutto muscolo, e il recupero chiede più tempo.")
    if obiettivo in ("salute", "vita_attiva") and volte and (a.get("minuti") or 0) * volte < 150:
        dici("onesto", f"{volte} sedute da {a.get('minuti') or '?'} minuti sono sotto i 150 minuti a settimana consigliati dall'Organizzazione mondiale della sanità. Vanno bene per partire: ci si arriva poco alla volta, e contano anche le camminate.")
    if not any(v["peso"] in ("stop", "attenzione", "onesto") for v in voci):
        dici("ok", "Obiettivo, tempo e abitudini vanno d'accordo: si può partire.")
    return voci


NOMI_SPORT = {"corsa": "corsa", "bici": "bici", "nuoto": "nuoto", "cammino": "cammino e trekking", "forza": "forza"}


# --- Il diario -------------------------------------------------------------------------------------------

def valida_racconto(c: dict) -> dict:
    """Ciò che si racconta di una seduta: tutto facoltativo tranne lo sforzo."""
    rpe = _tra(c.get("rpe"), 1, 10, "Quanto è stata dura, da 1 a 10?", False)
    energia, dolore = _tra(c.get("energia"), 1, 5, "Come stavi dopo: da 1 a 5."), _tra(c.get("dolore"), 0, 10, "Il dolore: da 0 a 10.")
    dove = c.get("dove") or None
    if dove is not None:
        _una(dove, FASTIDI, "Zona del corpo non valida.")
    return {"rpe": int(rpe), "energia": int(energia) if energia else None, "dolore": int(dolore) if dolore is not None else None, "dove": dove if dolore else None, "sintomi": bool(c.get("sintomi")), "note": _testo(c.get("note"), 500) or None}


def valida_oggi(c: dict) -> dict:
    energia = _tra(c.get("energia"), 1, 5, "Come stai oggi: da 1 a 5.")
    dolore = _tra(c.get("dolore"), 0, 10, "Il dolore: da 0 a 10.")
    dove = c.get("dove") or None
    if dove is not None:
        _una(dove, FASTIDI, "Zona del corpo non valida.")
    tempo_max = _tra(c.get("tempo_max_s"), 5 * MIN, 8 * 3600, "Il tempo che hai oggi non è valido.")
    return {"energia": int(energia) if energia else None, "dolore": int(dolore) if dolore is not None else None, "dove": dove if dolore else None, "sintomi": bool(c.get("sintomi")), "tempo_max_s": round(tempo_max) if tempo_max else None}


def confronta(racconto: dict, r: dict, prevista: dict | None) -> dict:
    """La seduta fatta contro quella prevista, e una lettura che non guarda solo il numero."""
    rpe, durata = racconto["rpe"], r["durata_s"] or 0
    tipo = prevista["tipo"] if prevista else None
    frasi, verso = [], "in_linea"
    if tipo in RPE:
        da, a = RPE[tipo]
        if rpe > a + 1:
            verso = "piu_dura"
            frasi.append(f"Sforzo {rpe} su 10, previsto {da}–{a}: è costata più del dovuto.")
        elif rpe < da - 1:
            verso = "piu_facile"
            frasi.append(f"Sforzo {rpe} su 10, previsto {da}–{a}: hai margine.")
        else:
            frasi.append(f"Sforzo {rpe} su 10, dentro il previsto ({da}–{a}).")
    if prevista and prevista.get("durata_s") and durata:
        q = durata / prevista["durata_s"]
        if q < 0.8:
            frasi.append(f"{tempo(durata)} su {tempo(prevista['durata_s'])} previsti: conta ciò che hai fatto, il resto non si recupera.")
        elif q > 1.2:
            frasi.append(f"{tempo(durata)} contro {tempo(prevista['durata_s'])} previsti: più lunga del piano. Le prossime ne tengono conto.")
        else:
            frasi.append(f"{tempo(durata)}, come previsto.")
    if not prevista:
        frasi.append(f"Sforzo {rpe} su 10 per {tempo(durata)}.")
        if dura(r) is False and rpe >= 7:
            verso = "piu_dura"
            frasi.append("Il battito dice facile, le sensazioni no: succede con stanchezza, caldo, poco sonno o un inizio di malanno. Ascolta le sensazioni.")
    if racconto.get("energia") and racconto["energia"] <= 2 and verso == "in_linea":
        frasi.append("Ma alla fine le energie erano poche: un'altra così e alleggerisco.")
    return {"verso": verso, "testo": " ".join(frasi), "carico_sforzo": round(rpe * durata / 60)}


def dolore_attuale(voci: list[dict], oggi: date, via_libera: str | None = None) -> dict | None:
    """Che cosa vale oggi, tra dolore e sintomi raccontati. Ogni voce: {giorno, scritto, dolore, dove, sintomi, sport}.

    Un sintomo d'allarme non scade: resta finché chi usa l'app non dichiara il via libera di un medico. Un dolore da 4 in su
    resta finché una voce più nuova non dice che è sceso. Un fastidio leggero si dimentica dopo 10 giorni di silenzio.
    """
    voci = sorted((x for x in voci if x["giorno"] <= oggi), key=lambda x: (x["giorno"], x.get("scritto") or ""))
    aperti = [x for x in voci if x.get("sintomi") and (not via_libera or (x.get("scritto") or "") > via_libera)]
    con_livello = [x for x in voci if x.get("dolore") is not None]
    ultima = con_livello[-1] if con_livello else None
    if ultima and (not ultima["dolore"] or (ultima["dolore"] < DOLORE_SOSPENDE and (oggi - ultima["giorno"]).days > 10)):
        ultima = None
    if not ultima and not aperti:
        return None
    dal = (ultima or aperti[-1])["giorno"]
    for x in reversed(con_livello if ultima else []):  # da quanto dura: si risale fino all'ultima volta senza dolore
        if not x["dolore"]:
            break
        dal = x["giorno"]
    return {"livello": ultima["dolore"] if ultima else 0, "dove": ultima.get("dove") if ultima else None, "sport": ultima.get("sport") if ultima else None, "sintomi": bool(aperti),
            "giorno": (aperti[-1] if aperti else ultima)["giorno"], "dal": dal}


# Quali sport caricano di più una zona: con dolore vero si fermano questi, non tutto.
CARICANO = {"ginocchio": ("corsa", "bici", "cammino"), "schiena": ("corsa", "bici", "forza"), "anca": ("corsa", "bici", "cammino"), "coscia": ("corsa", "bici", "cammino", "forza"), "polpaccio_achille": ("corsa", "cammino"),
            "piede_caviglia": ("corsa", "cammino"), "spalla": ("nuoto", "forza"), "gomito_polso": ("nuoto", "forza"), "collo": ("nuoto", "bici", "forza")}


def risposta(diario: list[dict], piani_coach: list[dict], oggi: date) -> dict:
    """Come il corpo sta rispondendo, nelle ultime tre settimane: è questo che decide se si cresce, non una percentuale fissa."""
    recenti = [x for x in diario if oggi - g(21) <= x["giorno"] <= oggi]
    dure = [x for x in recenti if (oggi - x["giorno"]).days <= 14 and x.get("verso") == "piu_dura"]
    stanche = [x for x in recenti if (oggi - x["giorno"]).days <= 10 and (x.get("energia") or 5) <= 2]
    passati = [p for p in piani_coach if oggi - g(21) <= date.fromisoformat(p["data"]) < oggi]
    fatti = sum(p["svolta"] for p in passati)
    aderenza = fatti / len(passati) if len(passati) >= 4 else None
    base = {"voci": len(recenti), "aderenza": round(aderenza, 2) if aderenza is not None else None, "piu_dure": len(dure), "stanche": len(stanche)}
    if len(dure) >= 2 and len(stanche) >= 2:
        return {**base, "stato": "sovraccarico", "crescita": 0.0, "scarico": True, "lavoro": 0.75, "testo": "Più sedute del previsto sono costate troppo e le energie sono basse: questa settimana si alleggerisce."}
    if len(dure) >= 2 or len(stanche) >= 2:
        return {**base, "stato": "fatica", "crescita": 0.0, "scarico": False, "lavoro": 0.75, "testo": ("Due o più sedute sono state più dure del previsto" if len(dure) >= 2 else "Più di una volta le energie erano basse") + ": il volume resta fermo e i tratti intensi si accorciano."}
    if aderenza is not None and aderenza < 0.6:
        return {**base, "stato": "discontinua", "crescita": 0.0, "scarico": False, "lavoro": 1.0, "testo": f"Delle ultime {len(passati)} sedute in calendario ne sono state fatte {fatti}: prima si rende il piano fattibile, poi si cresce."}
    if len(recenti) >= 4 and not dure and not stanche and (aderenza is None or aderenza >= 0.8):
        return {**base, "stato": "buona", "crescita": 0.10, "scarico": False, "lavoro": 1.0, "testo": f"Le ultime {len(recenti)} sedute raccontate sono andate come previsto: c'è margine per crescere, fino al 10%."}
    return {**base, "stato": "poche_voci" if len(recenti) < 4 else "stabile", "crescita": 0.08, "scarico": False, "lavoro": 1.0,
            "testo": "Per ora il tempo cresce con misura, circa l'8% a settimana oltre alle sedute che si aggiungono. " + ("Racconta come vanno le sedute: con qualche risposta in più il coach può adattarsi a te." if len(recenti) < 4 else "Le risposte sono miste: meglio non avere fretta.")}


# --- Le regole per il motore ----------------------------------------------------------------------------------

def regole(a: dict, diario: list[dict], piani_coach: list[dict], detti: list[dict], oggi: date, via_libera: str | None = None) -> dict:
    """Interruttori letti da `coach.ideale`. `detti`: dolore e sintomi segnalati fuori dal diario. Ognuno può solo rendere il piano più prudente o più adatto, mai superare i tetti del motore."""
    r = risposta(diario, piani_coach, oggi)
    d = dolore_attuale([*diario, *detti], oggi, via_libera)
    esito = {"crescita": r["crescita"], "perche_crescita": r["testo"], "scarico": r["testo"] if r["scarico"] else None, "lavoro": r["lavoro"], "fermo": None, "sospesi": [], "niente_dure": [], "avvisi": [],
             "dure_max": 2, "volte": a.get("volte"), "modo": a.get("modo"), "obiettivo": a.get("obiettivo"), "ore_max_s": round(a["ore_sett"] * 3600) if a.get("ore_sett") else None, "base": None, "risposta": r, "dolore": None, "serve_medico": a.get("salute") == "si_no" or bool(d and d["sintomi"])}
    if a.get("obiettivo") == "mantenere" and esito["crescita"] > 0:
        esito.update(crescita=0.0, perche_crescita="L'obiettivo è mantenere: il volume resta quello di adesso.")
    if a.get("obiettivo") in ("salute", "vita_attiva", "forma", "mantenere") or (a.get("eta") or 0) >= 55:
        esito["dure_max"] = 1
    if a.get("livello") == "inizio" and a.get("completata") and (oggi - date.fromisoformat(a["completata"][:10])).days < 28:
        esito["dure_max"] = 0
        esito["avvisi"].append("Nelle prime quattro settimane niente intensità: prima l'abitudine.")
    if a.get("fuori_garmin") and a.get("volte") and a.get("minuti"):
        # Ciò che si dichiara vale come punto di partenza prudente quando Garmin sa poco.
        esito["base"] = {"volume_s": round(0.8 * a["volte"] * a["minuti"] * MIN), "volte": a["volte"], "minuti": a["minuti"], "sport": [s for s in a["sport"] if s in RESISTENZA]}
    if a.get("salute") == "si_no":
        esito["fermo"] = "Hai indicato una condizione o un sintomo non ancora valutato da un medico: finché non c'è il suo parere non preparo sedute."
    elif a.get("salute") == "non_dico":
        esito["dure_max"] = 0
    if d:
        giorni, zona = (oggi - d["dal"]).days, FASTIDI.get(d["dove"], "").lower()
        dove = f" ({zona})" if zona else ""
        esito["dolore"] = {**d, "giorno": d["giorno"].isoformat(), "dal": d["dal"].isoformat()}
        if d["sintomi"] or d["livello"] >= DOLORE_FERMA:
            esito["fermo"] = ("Hai segnalato un sintomo che non va allenato: fermati e senti un medico prima di riprendere. Se è in corso adesso, con dolore al petto, svenimento o fiato che manca a riposo, chiama il 112." if d["sintomi"]
                              else f"Dolore {d['livello']} su 10{dove}: niente allenamento. Senti un medico o un fisioterapista prima di riprendere.")
        elif d["livello"] >= DOLORE_SOSPENDE:
            esito["sospesi"] = list(CARICANO.get(d["dove"], ())) or ([d["sport"]] if d["sport"] else list(RESISTENZA))
            esito["niente_dure"] = list(RESISTENZA)
            esito["avvisi"].append(f"Dolore {d['livello']} su 10{dove}: mi fermo con {_elenco([NOMI_SPORT.get(s, s) for s in esito['sospesi']])} finché non mi dici che è sceso sotto 4. Ciò che resta va bene solo se non fa male.")
        else:
            esito["niente_dure"] = list(CARICANO.get(d["dove"], ())) or ([d["sport"]] if d["sport"] else list(RESISTENZA))
            esito["avvisi"].append(f"Fastidio {d['livello']} su 10{dove}: si continua, ma solo sul facile.")
        if giorni >= 14 and not esito["fermo"]:
            esito["avvisi"].append(f"Il fastidio dura da {giorni} giorni: è ora di farlo vedere a un medico o a un fisioterapista.")
    return esito


# --- La strada verso l'obiettivo -------------------------------------------------------------------------------

def percorso(a: dict, attivita: list[dict], oggi: date) -> dict:
    """Tre tappe con un traguardo misurabile. Le mete partono da ciò che risulta il giorno della conoscenza."""
    lunedi, inizio = lunedi_di(oggi), date.fromisoformat((a.get("completata") or oggi.isoformat())[:10])
    sport = [s for s in RESISTENZA if s in {*a["sport"], *(a.get("sport_nuovi") or [])}]
    mie = [r for r in attivita if r["durata_s"] and r["giorno"] <= oggi]
    # Una settimana senza sedute appena iniziata non toglie nulla: contano le quattro intere e quella in corso.
    abituali = sum(1 for r in mie if inizio - g(56) <= r["giorno"] < inizio) / 8
    volte = max(1, min(a["volte"], len(a["giorni"]), 6, a["volte"] if a.get("fuori_garmin") else max(2, round(abituali) + 1)))  # una in più di prima, non tutte subito
    dal = max(lunedi_di(inizio), lunedi - g(28))
    settimane = [sum(1 for r in mie if x <= r["giorno"] < x + g(7) and r["durata_s"] >= 15 * MIN) for x in (dal + g(7 * i) for i in range(((lunedi - dal).days // 7) + 1))]
    regolari = sum(n >= volte for n in settimane)
    prima = [r for r in mie if inizio - g(56) <= r["giorno"] < inizio and r["sport"] in sport]
    dopo = [r for r in mie if r["giorno"] >= inizio and r["sport"] in sport]
    lunga_prima = max((r["durata_s"] for r in prima), default=20 * MIN)
    meta_lunga = min(a["durata_max_s"], max(45 * MIN, round(lunga_prima * 1.3 / 300) * 300))
    lunga_dopo = max((r["durata_s"] for r in dopo), default=0)
    fine = [r for r in mie if lunedi - g(28) <= r["giorno"] < lunedi]
    minuti = round(sum(r["durata_s"] for r in fine) / 4 / 60)
    forza = sum(1 for r in mie if r["sport"] == "forza" and r["giorno"] > oggi - g(28))
    intense = sum(1 for r in dopo if dura(r) and r["giorno"] > oggi - g(28))
    seconda = {
        "salute": ("150 minuti a settimana", "È la quantità minima di movimento moderato consigliata dall'Organizzazione mondiale della sanità.", minuti, 150, "min di media nelle ultime 4 settimane"),
        "vita_attiva": ("150 minuti a settimana", "È la quantità minima di movimento moderato consigliata dall'Organizzazione mondiale della sanità.", minuti, 150, "min di media nelle ultime 4 settimane"),
        "forma": ("Forza ogni settimana", "Quattro sedute di forza in quattro settimane, accanto alla resistenza.", forza, 4, "sedute in 4 settimane"),
        "mantenere": ("Volume stabile", "Restare vicino al volume di partenza, senza picchi.", minuti, max(30, round(sum(r["durata_s"] for r in prima) / 8 / 60)), "min di media nelle ultime 4 settimane"),
    }.get("" if a["obiettivo"] == "forma" and "forza" not in {*a["sport"], *(a.get("sport_nuovi") or [])} else a["obiettivo"], ("Una seduta più lunga", f"Arrivare a {tempo(meta_lunga)} con calma: la base di tutto il resto.", round(lunga_dopo / 60), round(meta_lunga / 60), "min, la più lunga da quando abbiamo iniziato"))
    terza = {
        "velocita": ("Tratti veloci con costanza", "Quattro sedute intense in quattro settimane, senza che le altre diventino dure.", intense, 4, "sedute in 4 settimane"),
        "gara": ("Ritmo gara e scarico", "Le ultime settimane: il ritmo della gara, poi meno volume.", None, None, ""),
        "triathlon": ("I cambi", "Bici e corsa una dopo l'altra, senza fermarsi.", None, None, ""),
        "resistenza": ("Durare ancora", "Un'altra uscita lunga più lunga, sempre di poco.", None, None, ""),
    }.get(a["obiettivo"], ("Farlo durare", "Tenere il ritmo per tre mesi: a quel punto è un'abitudine.", None, None, ""))
    fasi = [{"nome": "Regolarità", "testo": f"{_quante(volte, 'seduta', 'sedute')} a settimana per tre settimane.".capitalize(), "valore": min(regolari, 3), "meta": 3, "unita": "settimane su 3"}]
    fasi += [{"nome": n, "testo": t, "valore": v, "meta": m, "unita": u} for n, t, v, m, u in (seconda, terza)]
    aperta = False
    for f in fasi:
        fatta = f["meta"] is not None and f["valore"] >= f["meta"]
        f["stato"] = "dopo" if aperta else "fatta" if fatta else "ora"
        aperta = aperta or not fatta
    orizzonte = int(a["orizzonte"]) if a.get("orizzonte") else None
    return {"obiettivo": OBIETTIVI[a["obiettivo"]][0], "inizio": inizio.isoformat(), "settimana": max(1, (lunedi - lunedi_di(inizio)).days // 7 + 1), "settimane": orizzonte,
            "breve": a.get("breve") or None, "medio": a.get("medio") or None, "lungo_termine": a.get("lungo_termine") or None, "fasi": fasi, "in_scadenza": bool(orizzonte and (oggi - inizio).days >= 7 * orizzonte - 7)}


# --- Progressi -----------------------------------------------------------------------------------------------------

def progressi(attivita: list[dict], diario: list[dict], oggi: date) -> dict:
    """Ultime quattro settimane contro le quattro prima. Solo confronti con dati sufficienti da entrambe le parti."""
    adesso = [r for r in attivita if oggi - g(28) < r["giorno"] <= oggi and r["durata_s"]]
    prima = [r for r in attivita if oggi - g(56) < r["giorno"] <= oggi - g(28) and r["durata_s"]]
    voci = []

    def voce(nome: str, a: float, b: float, testo_a: str, testo_b: str, verso: int, nota: str = "") -> None:
        cambio = a / b - 1 if b else None
        segno = 0 if cambio is None or abs(cambio) < 0.03 else 1 if cambio > 0 else -1
        voci.append({"nome": nome, "adesso": testo_a, "prima": testo_b, "esito": "uguale" if not segno or not verso else "meglio" if segno == verso else "peggio", "nota": nota})

    if adesso and prima:
        giorni = [len({r["giorno"] for r in x}) for x in (adesso, prima)]
        voce("Giorni in movimento", *giorni, str(giorni[0]), str(giorni[1]), 1)
        ore = [sum(r["durata_s"] for r in x) for x in (adesso, prima)]
        voce("Tempo", *ore, tempo(ore[0]), tempo(ore[1]), 0)
        for s in ("corsa", "bici", "cammino"):
            # Battiti spesi per ogni chilometro nelle uscite non impegnative: a parità di percorso, meno è meglio.
            costi = [[r["fc_media"] * r["durata_s"] / 60 / (r["distanza_m"] / 1000) for r in x if r["sport"] == s and r.get("fc_media") and (r["distanza_m"] or 0) >= 2000 and dura(r) is False] for x in (adesso, prima)]
            if all(len(c) >= 3 for c in costi):
                a, b = (median(c) for c in costi)
                voce(f"Battiti per km, {NOMI_SPORT[s].split(' ')[0]} facile", a, b, str(round(a)), str(round(b)), -1, "Conta quanti battiti costa un chilometro: se scendono, lo stesso percorso pesa meno. Salite e caldo lo cambiano.")
            lunghe = [max((r["durata_s"] for r in x if r["sport"] == s), default=0) for x in (adesso, prima)]
            if all(lunghe):
                voce(f"Uscita più lunga, {NOMI_SPORT[s].split(' ')[0]}", *lunghe, tempo(lunghe[0]), tempo(lunghe[1]), 1)
    facili = [[x["rpe"] for x in diario if da < x["giorno"] <= a and x.get("tipo") in ("facile", "lungo")] for da, a in ((oggi - g(28), oggi), (oggi - g(56), oggi - g(28)))]
    if all(len(x) >= 3 for x in facili):
        a, b = (mean(x) for x in facili)
        voce("Sforzo nelle uscite facili", a, b, f"{a:.1f} su 10".replace(".", ","), f"{b:.1f} su 10".replace(".", ","), -1)
    return {"voci": voci, "motivo": None if voci else "Per un confronto servono allenamenti sia nelle ultime 4 settimane sia nelle 4 precedenti."}


# --- Il riassunto da portare altrove ----------------------------------------------------------------------------------

def riassunto_testo(a: dict | None, ab: dict, w: dict, r: dict | None, pr: dict, personali: bool) -> str:
    """Un testo che la persona può copiare, se vuole, per parlarne con chi preferisce. L'app non lo invia a nessuno."""
    righe = ["Uso un'app che legge i dati del mio orologio. Fammi da coach: ragiona su questo riassunto, fammi le domande che servono e dimmi anche ciò che non va.", ""]
    if a and a.get("obiettivo"):
        righe.append(f"Obiettivo: {OBIETTIVI[a['obiettivo']][0]}" + (f", {ORIZZONTI[a['orizzonte']].lower()}" if a.get("orizzonte") else "") + ".")
        righe += [f"{nome}: {a[k]}" for k, nome in (("breve", "A breve"), ("medio", "Tra qualche mese"), ("lungo_termine", "Più avanti")) if a.get(k)]
        righe.append(f"Esperienza: {LIVELLI[a['livello']].lower()}. Sport: {', '.join(NOMI_SPORT[s] for s in a['sport'])}" + (f"; da introdurre: {', '.join(NOMI_SPORT[s] for s in a['sport_nuovi'])}" if a.get("sport_nuovi") else "") + ".")
        righe.append(f"Tempo: {a['volte']} sedute a settimana, giorni {', '.join(GIORNI[i] for i in a['giorni'])}, al massimo {tempo(a['durata_max_s'])} per volta.")
    righe.append(f"Ultime 8 settimane: {ab['n']} sedute, {ab['settimane_attive']} settimane attive, in media {ab['minuti_settimana']} minuti a settimana.")
    if ab["sport"]:
        righe.append("Divisione del tempo: " + ", ".join(f"{NOMI_SPORT.get(x['sport'], x['sport'])} {round(x['quota'] * 100)}%" for x in ab["sport"]) + ".")
    if ab["intensita"]:
        righe.append(f"Intensità: {round(ab['intensita']['facile'] * 100)}% facile, {round(ab['intensita']['media'] * 100)}% media, {round(ab['intensita']['dura'] * 100)}% dura.")
    righe += ["", f"Settimana dal {w['settimana']['inizio']} ({w['settimana']['tipo']}):"]
    righe += [f"- {s['data']}: {s['titolo']}, {tempo(s['durata_s'])}, {s['stato'].replace('_', ' ')}" for s in w["sedute"]] or ["- nessuna seduta"]
    if pr["voci"]:
        righe += ["", "Ultime 4 settimane contro le 4 prima:"] + [f"- {v['nome']}: {v['adesso']} (prima {v['prima']})" for v in pr["voci"]]
    if personali and a:
        righe.append("")
        if a.get("eta"):
            righe.append(f"Età: {a['eta']}.")
        if a.get("fastidi"):
            righe.append(f"Zone da proteggere: {', '.join(FASTIDI[x].lower() for x in a['fastidi'])}.")
        if a.get("note_corpo"):
            righe.append(f"Note: {a['note_corpo']}")
        if r and r.get("dolore"):
            righe.append(f"Ultimo dolore segnalato: {r['dolore']['livello']} su 10.")
        if r and r["risposta"]["voci"]:
            righe.append(f"Sensazioni recenti: {r['risposta']['testo']}")
    return "\n".join(righe)


assert set(EVITA) == set(FASTIDI) and set(CARICANO) == set(FASTIDI) and DURE < set(RPE)
