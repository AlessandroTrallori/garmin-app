"""Le sedute complete: varianti della parte centrale, esercizi, consigli e il perché fisiologico. Funzioni pure.

`coach.crea` decide sport, tipo, durata e quanta intensità; qui si sceglie la forma del lavoro intenso (`formato`)
e si scrive la scheda da seguire (`scheda`). Nessun valore è inventato: senza zone o passi restano le sensazioni.
"""

from __future__ import annotations

from lingua import tr

MIN = 60


def minuti(s: float) -> str:
    """90 -> «1 min 30 s»"""
    m, r = divmod(round(s), 60)
    return " ".join(x for x in (tr("{} min", m) if m else "", f"{r} s" if r else "") if x)


def passo(s_km: float) -> str:
    return f"{int(s_km // 60)}:{int(s_km % 60):02d}"


# --- La forma del lavoro intenso -------------------------------------------------------------

# formato: (nome nel titolo, [(ripetute, secondi, recupero)…] dal più impegnativo)
FORMATI = {
    "soglia": {
        "continuo": [(1, 25 * MIN, 0), (1, 20 * MIN, 0), (1, 15 * MIN, 0), (1, 12 * MIN, 0), (1, 10 * MIN, 0)],
        "progressivo": [(1, 24 * MIN, 0), (1, 20 * MIN, 0), (1, 15 * MIN, 0), (1, 12 * MIN, 0), (1, 10 * MIN, 0)],
        "prova": [(1, 20 * MIN, 0), (1, 12 * MIN, 0)],
        "serie": [(6, 4 * MIN, MIN), (5, 4 * MIN, MIN), (4, 4 * MIN, MIN), (3, 4 * MIN, MIN), (2, 5 * MIN, MIN)],
    },
    "ripetute": {
        "brevi": [(20, 30, 30), (16, 30, 30), (12, 30, 30), (10, 30, 30), (8, 30, 30)],
        "salite": [(10, MIN, 2 * MIN), (8, MIN, 2 * MIN), (6, MIN, 2 * MIN), (5, MIN, 2 * MIN), (4, MIN, 2 * MIN)],
        "salite_lunghe": [(6, 3 * MIN, 3 * MIN), (5, 3 * MIN, 3 * MIN), (4, 3 * MIN, 3 * MIN), (3, 3 * MIN, 3 * MIN), (2, 3 * MIN, 3 * MIN)],
        "vasche": [(14, MIN, MIN), (12, MIN, MIN), (10, MIN, MIN), (8, MIN, MIN), (6, MIN, MIN), (5, MIN, MIN)],
    },
}


def da_gradino(schemi: list, gradino: int | None) -> list:
    """Gli schemi sono scritti dal più al meno impegnativo: si parte da quello del gradino raggiunto, mai più su."""
    return schemi if gradino is None else schemi[max(0, len(schemi) - 1 - gradino):]


def formati(tipo: str, sport: str, luoghi: list[str]) -> list[str]:
    """I modi in cui quella seduta può essere fatta, nell'ordine in cui si alternano. «intervalli» è quello di base."""
    if tipo == "soglia":
        return ["serie", "intervalli"] if sport == "nuoto" else ["intervalli", "continuo", "progressivo"]
    if tipo == "ripetute":
        if sport == "nuoto":
            return ["vasche"]
        salite = {"corsa": ["salite"], "bici": ["salite_lunghe"]}.get(sport, []) if "salite" in luoghi else []
        return ["intervalli", "brevi", *salite]
    return ["intervalli"]


def struttura(tipo: str, sport: str, formato: str, durata: int, lavoro_max: float, k: int, gradino: int | None = None) -> dict | None:
    """Blocchi, titolo e testi per un formato; None se non ci sta: allora il coach usa gli intervalli di base.

    `gradino`: a che punto della salita siamo (0 = la versione più leggera); None = la più impegnativa che ci sta."""
    minimo = (20 if tipo == "ripetute" else 15) * MIN
    for n, lavoro, pausa in da_gradino(FORMATI.get(tipo, {}).get(formato, []), gradino):
        gruppi = 2 if formato == "brevi" and n >= 12 else 1
        extra = (3 * MIN - pausa) if gruppi == 2 else 0
        centro = n * lavoro + (n - 1) * pausa + extra
        resto = durata - centro
        if n * lavoro > lavoro_max or resto < minimo:
            continue
        # I riscaldamenti restano a minuti interi: l'avanzo di mezzo minuto va nel defaticamento.
        fine = 10 * MIN if resto >= 25 * MIN else 5 * MIN
        inizio = min(20 * MIN, (resto - fine) // MIN * MIN) if resto - fine >= 25 * MIN else (resto - fine) // MIN * MIN
        avanzo = resto - fine - inizio
        blocchi = [{"testo": "riscaldamento", "durata_s": inizio, "zona": 2}]
        if formato == "progressivo":
            primo = round(lavoro * 0.6 / MIN) * MIN
            blocchi += [{"testo": "a ritmo medio", "durata_s": primo, "zona": 3}, {"testo": "a ritmo soglia", "durata_s": lavoro - primo, "zona": k}]
        else:
            nome = {"prova": "di prova, al massimo che riesci a tenere", "continuo": "a ritmo soglia", "serie": "a ritmo sostenuto", "brevi": "forti", "vasche": "forti"}.get(formato, "in salita, forti")
            for i in range(n):
                blocchi.append({"testo": nome, "durata_s": lavoro, "zona": k})
                if i < n - 1:
                    blocchi.append({"testo": "recupero piano", "durata_s": 3 * MIN if gruppi == 2 and i == n // 2 - 1 else pausa, "zona": 1})
        if avanzo >= 5 * MIN:
            blocchi.append({"testo": "facile", "durata_s": avanzo, "zona": 2})
            avanzo = 0
        blocchi.append({"testo": "defaticamento", "durata_s": fine + avanzo, "zona": 1})
        di = {"corsa": tr(" di corsa"), "bici": tr(" in bici"), "nuoto": tr(" a nuoto")}.get(sport, "")
        t = minuti(lavoro)
        testi = {
            "continuo": (f"{tr('Tempo run') if sport == 'corsa' else tr('Ritmo sostenuto')}, {t}", tr("{} di fila a ritmo soglia", t), tr("{}{} a ritmo sostenuto, senza pause", t, di)),
            "prova": (tr("Prova, {}", t), tr("{} di prova al ritmo più alto che riesci a tenere", t), tr("Oggi ci si misura: {}{}", t, di)),
            "progressivo": (tr("Progressivo, {}", t), tr("{} in progressione: {} a ritmo medio e il resto a ritmo soglia", t, minuti(round(lavoro * 0.6 / MIN) * MIN)), tr("Progressivo{}, {}", di, t)),
            "serie": (tr("Serie sostenute, {} × {}", n, t), tr("{} × {} a ritmo sostenuto ({} di recupero)", n, t, minuti(pausa)), tr("Serie{}, {} volte {}", di, n, t)),
            "vasche": (tr("Serie veloci, {} × {}", n, t), tr("{} × {} forti ({} di recupero)", n, t, minuti(pausa)), tr("Serie veloci{}, {} volte {}", di, n, t)),
            "brevi": (tr("Tratti forti, {} × 30 s", f'2 × {n // 2}' if gruppi == 2 else n), (tr("2 serie da {} × ", n // 2) if gruppi == 2 else f"{n} × ") + tr("30 s forti e 30 s piano") + (tr(", con 3 min piano tra le serie") if gruppi == 2 else ""),
                      tr("Ripetute brevi{}, {} volte 30 secondi", di, n)),
            "salite": (tr("Salite, {} × {}", n, t), tr("{} × {} in salita, forti (recupero in discesa, piano, circa {})", n, t, minuti(pausa)), tr("Ripetute in salita, {} volte {}", n, t)),
            "salite_lunghe": (tr("Salite in bici, {} × {}", n, t), tr("{} × {} in salita, forti ({} di recupero in discesa)", n, t, minuti(pausa)), tr("Ripetute in salita{}, {} volte {}", di, n, t)),
        }[formato]
        return {"blocchi": blocchi, "titolo": testi[0], "centro": testi[1], "testa": testi[2], "formato": formato}
    return None


# Un'uscita facile resta facile, ma una alla settimana ha qualcosa da imparare: (titolo, nome del blocco, minuti)
TOCCHI = {"allunghi": ("Corsa facile con allunghi", "6 allunghi da 15 secondi, ripartendo con calma", 8), "agilita": ("Bici facile, pedalata agile", "4 × 2 min di pedalata più rapida, stesso sforzo", 12)}


def con_tocco(piana: list, tocco: str) -> list:
    """Toglie dal tratto facile lo spazio per il tocco: la durata non cambia e la zona resta facile."""
    _, nome, durata = TOCCHI[tocco]
    return [y for b in piana for y in ([{**b, "durata_s": b["durata_s"] - durata * MIN}, {"testo": nome, "durata_s": durata * MIN, "zona": 2}] if b["testo"] == "facile e regolare" else [b])]


def con_ritmo_gara(durata: int, lavoro_max: float, k: int) -> tuple[list, str, str] | None:
    """L'uscita lunga con tratti a ritmo gara nella seconda metà; None se non ce n'è lo spazio."""
    for n, m in ((3, 10), (2, 10), (2, 8), (2, 5)):
        if n * m * MIN > lavoro_max or durata < 70 * MIN:
            continue
        centro = (n * m + (n - 1) * 5) * MIN
        blocchi = [{"testo": "avvio molto facile", "durata_s": 10 * MIN, "zona": 1}, {"testo": "facile e regolare", "durata_s": durata - centro - 20 * MIN, "zona": 2}]
        for i in range(n):
            blocchi += [{"testo": "a ritmo gara", "durata_s": m * MIN, "zona": k}] + ([{"testo": "recupero piano", "durata_s": 5 * MIN, "zona": 2}] if i < n - 1 else [])
        return [*blocchi, {"testo": "defaticamento", "durata_s": 10 * MIN, "zona": 1}], tr("Corsa lunga con {} × {} min a ritmo gara", n, m), tr("{} × {} min a ritmo gara (5 min piano)", n, m)
    return None


# --- Prove di efficacia ---------------------------------------------------------------------------

SOLIDA, DISCRETA, ORIENTATIVA = "buone prove", "prove limitate", "indicazione pratica"
FONTI = {
    "facile": (DISCRETA, "In 17 studi (437 persone) tenere quasi tutto il tempo sul facile dà un piccolo vantaggio sul consumo massimo di ossigeno, non sulle prove a tempo. Su chi si allena poche ore le prove sono deboli.",
               "Sports Medicine, 2024", None),
    "lungo": (DISCRETA, "In un grande studio su chi corre, il rischio di infortunio cresceva quando una singola uscita superava di oltre il 10% la più lunga dell'ultimo mese. È un'osservazione: non dimostra la causa.",
              "British Journal of Sports Medicine, 2025", None),
    "ripetute": (SOLIDA, "In 28 studi (723 persone) le ripetute hanno alzato il consumo massimo di ossigeno poco più del lavoro continuo. In 53 studi i vantaggi maggiori venivano da tratti di almeno 2 minuti e almeno 15 minuti di lavoro in tutto.",
                 "Milanović, 2015; Wen, 2019", "https://pubmed.ncbi.nlm.nih.gov/30733142/"),
    "brevi": (SOLIDA, "In 53 studi anche i tratti fino a 30 secondi hanno migliorato il consumo massimo di ossigeno rispetto a chi non si allenava; per il massimo guadagno servono tratti più lunghi.",
              "Wen, 2019", "https://pubmed.ncbi.nlm.nih.gov/30733142/"),
    "salite": (DISCRETA, "In uno studio su 20 persone già allenate, sei settimane di ripetute in salita hanno migliorato in media del 2% il tempo sui 5 km. Un solo studio, piccolo e senza chi facesse altro.",
               "Barnes, 2013", "https://pubmed.ncbi.nlm.nih.gov/23538293/"),
    "soglia": (ORIENTATIVA, "Il lavoro vicino alla soglia è usato da quasi tutti i programmi di resistenza. Quanto farne, e in che forma, dipende più dall'esperienza che da prove nette.", None, None),
    "forza_corsa": (DISCRETA, "In 31 studi (652 persone che corrono) la forza con carichi alti ha migliorato un poco l'economia di corsa; i salti aiutano alle velocità più basse; i carichi medi no. Certezza da moderata a bassa.",
                    "Llanos-Lagos, Sports Medicine 2024", "https://pmc.ncbi.nlm.nih.gov/articles/PMC11052887"),
    "forza_bici": (DISCRETA, "In 17 studi (262 persone che pedalano) la forza con carichi alti ha migliorato un poco efficienza e prestazione. Certezza bassa.",
                   "Revisione di 17 studi", "https://pmc.ncbi.nlm.nih.gov/articles/PMC12881108/"),
    "forza": (SOLIDA, "L'Organizzazione mondiale della sanità consiglia agli adulti lavoro di forza per tutti i grandi muscoli almeno due giorni a settimana, oltre a 150–300 minuti di attività moderata.",
              "OMS, linee guida 2020", "https://www.ncbi.nlm.nih.gov/books/NBK566048/"),
    "nuoto": (DISCRETA, "Nell'acqua la resistenza è alta e la bracciata spreca molta energia: la tecnica spiega gran parte della differenza di fatica tra chi nuota bene e chi inizia.",
              "Zamparo, 2020", "https://cris.unibo.it/retrieve/handle/11585/740386/2988a26c-eb93-4a07-9411-b900c7a2d652/Zamparo2020MODIFICATO.pdf"),
    "mobilita": (ORIENTATIVA, "Serve a muoversi meglio, non a prevenire i dolori: in una revisione di 5 studi lo stretching non ha ridotto l'indolenzimento, e non ci sono prove che eviti gli infortuni.",
                 "Herbert e Gabriel, BMJ 2002", "https://pubmed.ncbi.nlm.nih.gov/12202327/"),
    "recupero": (ORIENTATIVA, "Muoversi piano è un'abitudine comune e innocua. Non ci sono prove nette che acceleri il recupero: se manca la voglia, riposare va altrettanto bene.", None, None),
    "gara": (SOLIDA, "In 14 studi ridurre il volume mantenendo un po' di intensità prima della gara ha migliorato le prove a tempo.", "PLOS One, 2023", None),
    "zuccheri": "Oltre le 2 ore gli studi su persone allenate indicano fino a 60 g di carboidrati l'ora; a ritmo tranquillo ne bastano meno (Jeukendrup, 2014).",
}


def _prova(chiave: str) -> dict:
    livello, testo, fonte, url = FONTI[chiave]
    return {"livello": livello, "testo": testo, "fonte": fonte, "url": url}


# --- Forza, centro e mobilità -----------------------------------------------------------------------

# schema di movimento: attrezzo -> (nome, come si fa). L'ordine degli attrezzi va dal più al meno impegnativo.
ESERCIZI = {
    "squat": {"palestra": ("Squat con bilanciere", "schiena ferma, scendi finché resta comoda"), "manubri": ("Squat con un manubrio al petto", "gomiti dentro le ginocchia, talloni a terra"),
              "corpo": ("Squat lento", "3 secondi in discesa, talloni a terra")},
    "affondo": {"palestra": ("Affondi indietro con manubri", "passo lungo, il peso sulla gamba davanti"), "manubri": ("Affondi indietro con manubri", "passo lungo, il peso sulla gamba davanti"),
                "corpo": ("Affondi indietro", "passo lungo, il peso sulla gamba davanti")},
    "stacco": {"palestra": ("Stacco rumeno con bilanciere", "schiena dritta, sedere indietro, ginocchia morbide"), "manubri": ("Stacco rumeno con manubri", "schiena dritta, sedere indietro, ginocchia morbide"),
               "corpo": ("Stacco su una gamba, senza pesi", "lento, il bacino resta orizzontale")},
    "ponte": {"palestra": ("Ponte per i glutei con peso", "un secondo fermo in alto"), "manubri": ("Ponte per i glutei con un manubrio", "un secondo fermo in alto"), "corpo": ("Ponte su una gamba", "un secondo fermo in alto, bacino pari")},
    "spinta": {"palestra": ("Panca piana", "scapole ferme, scendi controllando"), "manubri": ("Panca con manubri, anche a terra", "gomiti a 45 gradi dal busto"), "corpo": ("Piegamenti", "mani su un rialzo se servono più facili")},
    "tirata": {"palestra": ("Rematore al cavo", "tira con i gomiti, petto aperto"), "manubri": ("Rematore con manubrio", "una mano su un appoggio, schiena piatta"), "elastici": ("Rematore con elastico", "elastico fissato in basso, petto aperto"),
               "corpo": ("Angelo prono", "a pancia in giù, braccia dalla testa ai fianchi senza toccare terra")},
    "sopra": {"palestra": ("Spinte sopra la testa", "costole basse, glutei attivi"), "manubri": ("Spinte sopra la testa con manubri", "costole basse, glutei attivi"), "elastici": ("Spinte sopra la testa con elastico", "un piede sull'elastico"),
              "corpo": ("Piegamenti a V rovesciata", "sedere in alto, testa verso il pavimento")},
    "trazione": {"palestra": ("Trazioni o lat machine", "petto verso la sbarra"), "elastici": ("Tirate dall'alto con elastico", "elastico fissato in alto, gomiti ai fianchi")},
    "polpacci": {"palestra": ("Alzate sui polpacci con peso", "tutta l'escursione, 2 secondi in discesa"), "manubri": ("Alzate sui polpacci con manubrio", "su un gradino, 2 secondi in discesa"), "corpo": ("Alzate su un polpaccio", "su un gradino, 2 secondi in discesa")},
    "plank": {"corpo": ("Plank", "corpo dritto, respira")},
    "laterale": {"corpo": ("Plank laterale", "un lato per volta, bacino alto")},
    "coleottero": {"corpo": ("Coleottero", "schiena a terra, braccio e gamba opposti si allungano piano")},
}
MODELLI = [["squat", "tirata", "stacco", "spinta", "plank", "polpacci", "trazione"], ["affondo", "sopra", "ponte", "tirata", "laterale", "coleottero", "polpacci"]]
A_TEMPO = {"plank": "30–45 s", "laterale": "20–30 s per lato"}
PER_LATO = {"affondo", "polpacci"}
# Zone dove ora c'è fastidio: gli esercizi che le caricano di più restano fuori.
EVITA = {
    "ginocchio": {"squat", "affondo"}, "schiena": {"stacco", "squat"}, "anca": {"affondo", "stacco"}, "spalla": {"spinta", "sopra", "trazione"}, "gomito_polso": {"spinta", "tirata", "trazione", "sopra", "plank"},
    "polpaccio_achille": {"polpacci", "affondo"}, "piede_caviglia": {"polpacci", "affondo"}, "coscia": {"squat", "affondo", "stacco"}, "collo": {"sopra", "spinta"},
}
MOBILITA = [("Caviglia al muro", "ginocchio verso il muro, tallone a terra: 8 volte per lato"), ("Affondo con apertura", "gomito verso il piede, poi braccio al soffitto: 5 volte per lato"),
            ("Gatto e cammello", "lento, seguendo il respiro: 8 volte"), ("Rotazioni del busto da un fianco", "ginocchia ferme, il braccio si apre: 6 volte per lato"),
            ("Bacino in ginocchio", "un ginocchio a terra, glutei attivi: 40 s per lato"), ("Allungamento dietro la coscia", "gamba su un rialzo basso, schiena dritta: 40 s per lato")]


def esercizi_forza(durata: int, atleta: dict, turno: int) -> dict:
    """Quali esercizi, quante serie e quanto recupero, secondo attrezzi, esperienza e zone da proteggere."""
    attrezzi = atleta.get("attrezzi") or []
    livello = atleta.get("livello") or "saltuario"
    ordine = [a for a in ("palestra", "manubri", "elastici") if a in attrezzi] + ["corpo"]
    esclusi = set().union(*(EVITA.get(z, set()) for z in atleta.get("fastidi") or []))
    pesante = livello == "esperto" and "palestra" in attrezzi
    serie, ripetizioni, pausa = (2, "10–12", 60) if livello == "inizio" else (4, "4–6", 150) if pesante else (3, "8–10", 90)
    posti = max(3, min(7, int((durata - 10 * MIN) // (serie * (45 + pausa)))))
    voci = []
    for schema in MODELLI[turno % 2]:
        if schema in esclusi or len(voci) >= posti:
            continue
        scelta = next((ESERCIZI[schema][a] for a in ordine if a in ESERCIZI[schema]), None)
        if scelta is None:
            continue
        rip = A_TEMPO.get(schema) or (tr("8 per lato, lento") if schema == "coleottero" else "8–12" if schema == "polpacci" and pesante else ripetizioni) + (tr(" per lato") if schema in PER_LATO and schema != "coleottero" else "")
        voci.append({"nome": scelta[0], "serie": min(serie, 3) if schema in A_TEMPO or schema == "coleottero" else serie, "ripetizioni": rip, "come": scelta[1]})
    return {"esercizi": voci, "pausa_s": pausa, "pesante": pesante, "esclusi": bool(esclusi & set(MODELLI[turno % 2]))}


CORRI_CAMMINA = [(2, 2), (3, 2), (4, 2), (5, 1), (8, 1), (10, 1)]  # minuti di corsa e di cammino, due settimane per gradino
PASSO_FORZA = ["Settimana di base: scegli un peso che lascia due o tre ripetizioni di margine e segnalo.", "Stesso peso della settimana scorsa, una o due ripetizioni in più per serie.", "Se le ripetizioni in più sono riuscite, aumenta un poco il peso e torna a quelle di partenza.", "Settimana leggera: stessi pesi, una serie in meno per esercizio."]


# --- La scheda ---------------------------------------------------------------------------------------

OBIETTIVO = {
    "facile": ("Aumentare la resistenza di base con poca fatica.", "Il cuore spinge più sangue a ogni battito e i muscoli usano meglio l'ossigeno. Succede anche a ritmo tranquillo: andare più forte costa solo più recupero."),
    "lungo": ("Abituare corpo e testa a durare.", "Con il passare dei minuti i muscoli imparano a risparmiare le scorte e a usare più grassi; tendini e articolazioni si adattano al carico."),
    "soglia": ("Tenere più a lungo un ritmo sostenuto.", "Alleni la capacità di smaltire ciò che si accumula quando lo sforzo sale: con il tempo lo stesso ritmo pesa meno."),
    "ripetute": ("Alzare la potenza aerobica massima.", "Nei tratti forti cuore e respiro lavorano vicino al massimo: è lo stimolo più diretto per il consumo massimo di ossigeno."),
    "ritmo_gara": ("Riconoscere il ritmo della gara.", "Il corpo impara quel ritmo e lo sforzo che gli corrisponde: partire troppo forte diventa meno probabile."),
    "recupero": ("Muoversi senza aggiungere fatica.", "Non è un allenamento che costruisce: tiene viva l'abitudine e scioglie le gambe."),
    "forza": ("Muscoli e tendini più forti.", "Un muscolo più forte usa una parte minore della sua forza a ogni passo o pedalata, e regge meglio il carico."),
}
RPE = {"recupero": (1, 2), "facile": (2, 4), "lungo": (3, 5), "soglia": (6, 7), "ripetute": (8, 9), "ritmo_gara": (6, 8), "forza": (5, 8)}
PARLARE = {"recupero": "si chiacchiera senza pensarci", "facile": "si parla a frasi intere", "lungo": "si parla a frasi intere, anche alla fine", "soglia": "solo poche parole per volta",
           "ripetute": "parlare non viene", "ritmo_gara": "poche parole per volta", "forza": "a fine serie restano due o tre ripetizioni"}


def _tempo(blocchi: list, testo: str) -> int:
    return sum(b["durata_s"] for b in blocchi if b["testo"] == testo)


def _intensita(s: dict, passi: dict) -> list[dict]:
    da, a = (8, 9) if s.get("formato") == "test_soglia" else RPE[s["tipo"]]
    voci = [{"nome": tr("Sforzo"), "valore": tr("{}–{} su 10", da, a), "nota": tr("al massimo una parola per volta") if s.get("formato") == "test_soglia" else PARLARE[s["tipo"]]}]
    z = s.get("zona")
    if z:
        fc = tr("{}–{} bpm", z['fc_da'], z['fc_a']) if z.get("fc_a") else tr("da {} bpm", z['fc_da'])
        voci.append({"nome": tr("Battito"), "valore": fc, "nota": tr("nei tratti brevi sale in ritardo: vale lo sforzo") if s.get("formato") in ("brevi", "salite", "vasche") else tr("zona {}", z['da']) if z["da"] == z["a"] else tr("zone {}–{}", z['da'], z['a'])})
    p = (passi or {}).get(s["sport"], {}).get("facile" if s["tipo"] in ("lungo", "recupero") else s["tipo"])
    if p and s.get("formato") not in ("salite", "salite_lunghe", "test_soglia"):
        voci.append({"nome": tr("Velocità") if s["sport"] == "bici" else tr("Passo"), "valore": p["testo"], "nota": p["nota"]})
    return voci


def scheda(s: dict, atleta: dict | None = None, passi: dict | None = None, turno: int = 0) -> dict:
    """Tutto ciò che serve per fare la seduta: obiettivo, riscaldamento, parte centrale, recuperi, defaticamento, consigli."""
    atleta = atleta or {}
    tipo, sport, durata = s["tipo"], s["sport"], s["durata_s"] or 0
    blocchi, formato = s.get("struttura") or [], s.get("formato") or "intervalli"
    obiettivo, adattamento = OBIETTIVO[tipo]
    esito = {"obiettivo": obiettivo, "adattamento": adattamento, "riscaldamento": [], "centrale": [], "recuperi": None, "defaticamento": [], "consigli": [], "esercizi": [],
             "intensita": _intensita(s, passi or {}), "dopo": None, "piu_facile": None, "piu_difficile": None}
    ris, fine = _tempo(blocchi, "riscaldamento"), _tempo(blocchi, "defaticamento")
    piano = {"corsa": tr("corsa molto facile"), "bici": tr("pedalata agile"), "nuoto": tr("nuoto sciolto, stile che preferisci"), "cammino": tr("passo tranquillo")}.get(sport, "movimento leggero")

    if tipo == "forza":
        f = esercizi_forza(durata, atleta, turno)
        esito["riscaldamento"] = [tr("5 min di movimento leggero: cyclette, corda o camminata veloce"), tr("una serie leggera del primo esercizio")]
        esito["esercizi"], esito["pausa_s"] = f["esercizi"], f["pausa_s"]
        esito["centrale"] = [f"{e['serie']} × {e['ripetizioni']} · {tr(e['nome'])}: {tr(e['come'])}" for e in f["esercizi"]]
        esito["recuperi"] = tr("{} tra le serie. Con meno pausa si alza meno peso.", minuti(f['pausa_s']))
        esito["defaticamento"] = [tr("2–3 min di respiro tranquillo e movimenti ampi")]
        esito["consigli"] = [*([PASSO_FORZA[(atleta["settimana_piano"] - 1) % 4]] if atleta.get("settimana_piano") else []), tr("Fermati quando ti restano due o tre ripetizioni: non serve arrivare allo sfinimento."), tr("Se completi tutte le serie con margine per due volte, aumenta un poco il peso o le ripetizioni.")]
        if f["esclusi"]:
            esito["consigli"].insert(0, tr("Ho tolto gli esercizi che caricano di più le zone che danno fastidio. Se uno di questi fa male, saltalo."))
        esito["piu_facile"], esito["piu_difficile"] = tr("una serie in meno per esercizio"), tr("un po' più di peso, non più esercizi")
        esito["prova"] = _prova("forza_corsa" if f["pesante"] and "corsa" in (atleta.get("sport") or []) else "forza_bici" if f["pesante"] and "bici" in (atleta.get("sport") or []) else "forza")
        return esito

    # Riscaldamento e defaticamento
    if tipo in ("soglia", "ripetute", "ritmo_gara"):
        esito["riscaldamento"] = [tr("{} di {}, crescendo piano", minuti(ris), piano)] if ris else []
        if sport == "corsa":
            esito["riscaldamento"].append(tr("negli ultimi minuti 3–4 allunghi di 15 secondi, sciolti"))
        elif sport == "bici":
            esito["riscaldamento"].append(tr("negli ultimi minuti 3 accelerazioni di 20 secondi con gamba agile"))
        elif sport == "nuoto":
            esito["riscaldamento"].append(tr("comprendi 4 vasche di solo stile con attenzione alla presa dell'acqua"))
        esito["defaticamento"] = [tr("{} di {}, finché il respiro torna tranquillo", minuti(fine), piano)] if fine else []
    elif tipo == "recupero":
        esito["riscaldamento"], esito["defaticamento"] = [tr("non serve: si parte già piano")], [tr("finisci quando le gambe sono sciolte, anche prima")]
    else:
        avvio = _tempo(blocchi, "avvio molto facile") or min(10 * MIN, durata // 5 // MIN * MIN)
        esito["riscaldamento"], esito["defaticamento"] = [tr("i primi {} ancora più piano", minuti(avvio))], [tr("{} finali sempre più tranquilli", minuti(fine or 5 * MIN))]

    if not blocchi:  # scritta a mano o salvata da una versione vecchia: solo indicazioni generali
        esito["centrale"] = [tr("Segui ciò che hai scritto nel calendario.")]
    elif tipo in ("soglia", "ripetute", "ritmo_gara"):
        esito["centrale"], esito["recuperi"] = _centrale(s, formato, sport)
    elif sport == "nuoto" and tipo != "recupero":
        esito["centrale"], esito["recuperi"] = _nuoto_facile(blocchi, tipo, atleta, turno)
    else:
        corpo = _tempo(blocchi, "facile e regolare") or durata
        esito["centrale"] = [{
            "facile": tr("{} a ritmo tranquillo e costante", minuti(corpo)), "lungo": tr("{} continui; se il terreno sale, rallenta e tieni lo stesso sforzo", minuti(corpo)), "recupero": tr("{} a ritmo minimo", minuti(corpo)),
        }[tipo]]
        if tipo == "facile" and sport == "corsa" and atleta.get("livello") == "inizio":
            corri, cammina = CORRI_CAMMINA[min(len(CORRI_CAMMINA) - 1, (max(1, atleta.get("settimana_piano") or 1) - 1) // 2)]
            esito["corri_cammina"] = [corri, cammina]
            esito["centrale"] = [tr("{} alternando {} {} di corsa lenta e {} di cammino; se il respiro sale troppo, cammina prima", minuti(corpo), corri, tr('minuto') if corri == 1 else tr('minuti'), cammina), tr("ogni due settimane il tratto di corsa si allunga; se per te è già facile, cammina solo quando serve")]
        if tipo == "facile" and sport == "bici":
            esito["centrale"].append(tr("rapporto leggero, pedalata agile e senza strappi"))
        if formato == "con_ritmo":
            duri = [b for b in blocchi if b["testo"] == "a ritmo gara"]
            esito["centrale"].append(tr("poi {} × {} al ritmo che vuoi tenere in gara, con 5 min piano in mezzo: a gambe già stanche insegna più di qualsiasi ripetuta", len(duri), minuti(duri[0]['durata_s'])))
        if formato == "allunghi":
            esito["centrale"].append(tr("verso la fine 6 allunghi di 15 secondi: accelera sciolto, mai al massimo, poi un minuto pianissimo"))
        if formato == "agilita":
            esito["centrale"].append(tr("poi 4 × 2 min con un rapporto più leggero e gambe più rapide, senza che il fiato salga; 1 min normale tra uno e l'altro"))
        if tipo == "lungo" and sport == "bici" and atleta.get("obiettivo") == "triathlon":
            esito["centrale"].append(tr("se stai bene, subito dopo 10 min di corsa molto facile: abitua le gambe al cambio"))
        if tipo in ("facile", "lungo") and sport == "cammino":
            esito["centrale"].append(tr("cerca un percorso con salita: è lì che il battito sale abbastanza") if tipo == "facile" else tr("scegli un giro con dislivello simile a quelli che già fai, non molto di più"))
        esito["recuperi"] = tr("Nessuna pausa programmata: fermarsi un minuto non rovina niente.") if tipo != "recupero" else tr("Nessuno: è tutta recupero. Fermati quando vuoi.")

    esito["consigli"] = _consigli(s, formato, atleta, durata)
    esito["piu_facile"], esito["piu_difficile"] = {
        "soglia": (tr("togli l'ultima ripetuta, non rallentare le altre") if formato in ("intervalli", "serie") else tr("fermati qualche minuto prima, sempre allo stesso ritmo"), tr("resta sul ritmo giusto: aggiungere qui costa caro domani")),
        "ripetute": (tr("togli una o due ripetute appena il ritmo cala"), tr("chiudi con la sensazione di poterne fare ancora una")),
        "ritmo_gara": (tr("accorcia i tratti di un terzo"), tr("non andare più forte del ritmo previsto")),
        "lungo": (tr("taglia di un quarto, oppure cammina un po'"), tr("non allungare: il limite di oggi protegge le settimane dopo")),
        "facile": (tr("basta anche metà: conta esserci"), tr("se è troppo facile va bene così, è il suo scopo")),
        "recupero": (tr("riposa e basta"), tr("non aumentare")),
    }[tipo]
    if formato == "test_soglia":
        esito["piu_facile"], esito["piu_difficile"] = tr("fermati e rifallo un altro giorno: un test a metà non vale"), tr("accelera solo negli ultimi 5 minuti")
    if tipo in ("facile", "recupero") and atleta.get("mobilita", True) and atleta:
        i = turno % 2
        esito["dopo"] = {"titolo": tr("Mobilità, circa 8 minuti"), "voci": [f"{tr(n)}: {tr(c)}" for n, c in MOBILITA[i::2] + MOBILITA[1 - i:1 - i + 1]], "prova": _prova("mobilita")}
    chiave = "gara" if tipo == "ritmo_gara" else formato.split("_")[0] if tipo == "ripetute" and formato in ("brevi", "salite", "salite_lunghe") else "nuoto" if sport == "nuoto" and tipo in ("facile", "lungo") else tipo
    esito["prova"] = _prova(chiave)
    return esito


def _centrale(s: dict, formato: str, sport: str) -> tuple[list, str | None]:
    duri = [b for b in s["struttura"] if (b["zona"] or 0) >= 3]
    n, lavoro = len(duri), duri[0]["durata_s"] if duri else 0
    pause = [b["durata_s"] for b in s["struttura"] if b["testo"] == "recupero piano"]
    pausa = minuti(min(pause)) if pause else None
    recupero = {"corsa": tr("corsetta lentissima o cammino"), "bici": tr("pedalata leggera"), "nuoto": tr("a bordo vasca o molto sciolto")}.get(sport, "molto piano")
    if formato == "test_soglia":
        return [tr("{} da soli, al ritmo più alto che riesci a tenere uguale fino in fondo", minuti(lavoro)), tr("i primi 10 minuti un filo sotto, poi tieni: contano gli ultimi 20")], tr("Nessuno: è un tratto unico.")
    if formato == "prova":
        return [tr("{} al ritmo più alto che riesci a tenere uguale fino in fondo", minuti(lavoro)), tr("i primi 5 minuti sembrano facili: è giusto così; il resto si decide a metà")], tr("Nessuno: è un tratto unico.")
    if formato == "continuo":
        return [tr("{} senza fermarti, allo stesso ritmo dall'inizio alla fine", minuti(lavoro)), tr("se alla metà già cerchi l'aria, il ritmo è troppo alto: rallenta subito")], tr("Nessuno: è un tratto unico.")
    if formato == "progressivo":
        return [tr("{} a ritmo medio: respiro più profondo, ancora sotto controllo", minuti(duri[0]['durata_s'])), tr("{} a ritmo soglia, senza finire in volata", minuti(duri[-1]['durata_s']))], tr("Nessuno: ogni tratto continua nel successivo.")
    if formato == "brevi":
        gruppi = 2 if len(set(pause)) > 1 else 1
        return [tr("{} × 30 secondi forti e 30 secondi piano", tr("2 serie da {}", n // 2) if gruppi == 2 else n), tr("forte non vuol dire scatto: la decima deve riuscire come la prima")], tr("30 s di {}", recupero) + (tr(", 3 min tra le due serie.") if gruppi == 2 else ".")
    if formato in ("salite", "salite_lunghe"):
        return [tr("{} × {} in salita, forti ma composti", n, minuti(lavoro)), tr("pendenza moderata, circa 4–6%: si deve poter spingere senza perdere la postura") if sport == "corsa" else tr("resta in sella, pedalata piena; in piedi solo per cambiare posizione")], tr("Circa {} scendendo piano. Riparti quando il respiro è tornato.", pausa)
    if formato == "vasche":
        return [tr("{} × {} forti: conta le vasche della prima e prova a ripeterle", n, minuti(lavoro)), tr("se la bracciata si accorcia, rallenta: la forma viene prima")], tr("{} {}.", pausa, recupero)
    if formato == "serie":
        return [tr("{} × {} a ritmo sostenuto e regolare", n, minuti(lavoro)), tr("tieni lo stesso numero di bracciate per vasca dall'inizio alla fine") if sport == "nuoto" else tr("stesso ritmo in tutte")], tr("{} {}.", pausa, recupero)
    nome = {"soglia": tr("a ritmo soglia"), "ripetute": tr("forti"), "ritmo_gara": tr("al ritmo che vuoi tenere in gara")}[s["tipo"]]
    return [f"{n} × {minuti(lavoro)} {nome}", tr("l'ultima allo stesso ritmo della prima: se cala, la prima era troppo veloce")], tr("{} di {}.", pausa, recupero) if pausa else None


def _nuoto_facile(blocchi: list, tipo: str, atleta: dict, turno: int) -> tuple[list, str]:
    corpo = _tempo(blocchi, "facile e regolare")
    tecnica = min(15 * MIN, corpo // 3 // MIN * MIN)
    esercizi = [[tr("un braccio per volta, l'altro disteso"), tr("pugni chiusi per una vasca, poi mano aperta")], [tr("battuta di gambe sul fianco, un braccio avanti"), tr("bracciata in recupero con le dita che sfiorano l'acqua")], [tr("conta le bracciate e prova a farne una in meno"), tr("respirazione ogni tre bracciate")]][turno % 3]
    vasche = tr(" (vasca da {} m)", atleta['vasca_m']) if atleta.get("vasca_m") else ""
    centro = [tr("{} di tecnica{}: {}; {}", minuti(tecnica), vasche, esercizi[0], esercizi[1])] if tecnica >= 5 * MIN else []
    centro.append(f"{minuti(corpo - tecnica if centro else corpo)} " + (tr("in tratti lunghi e regolari, fermandoti il meno possibile") if tipo == "lungo" else tr("in tratti di 2–4 vasche, sciolti e puliti")))
    return centro, tr("15–20 s a bordo vasca tra i tratti; di più se il respiro non torna.")


def _consigli(s: dict, formato: str, atleta: dict, durata: int) -> list[str]:
    sport, tipo, voci = s["sport"], s["tipo"], []
    duro = tipo in ("soglia", "ripetute", "ritmo_gara")
    if tipo == "facile":
        voci.append(tr("Se non riesci a parlare a frasi intere, rallenta: è l'errore più comune.") if sport != "nuoto" else tr("Meglio poche vasche pulite che tante scomposte."))
    if formato == "test_soglia":
        voci += [tr("Scegli un percorso piano e senza incroci; con la fascia toracica il risultato è più preciso."), tr("Arrivaci riposando il giorno prima. Se qualcosa fa male o ti gira la testa, fermati: il test si rifà.")]
    elif formato == "prova":
        voci.append(tr("Rifalla sempre nello stesso posto e nelle stesse condizioni: conta il confronto con la volta prima, non il numero di oggi.") + (tr(" Le stime della pagina Previsioni si aggiornano da sole.") if sport == "corsa" else ""))
    elif duro:
        voci.append(tr("Oggi conta la qualità: se le gambe non rispondono già nel riscaldamento, trasformala in un'uscita facile."))
    if tipo == "recupero":
        voci.append(tr("Se la voglia manca, riposa: va altrettanto bene."))
    if tipo == "lungo":
        voci.append(tr("Parti più piano di quanto ti sembra giusto."))
    if durata >= 90 * MIN:
        voci.append(tr("Porta da bere e qualcosa da mangiare. ") + tr(FONTI["zuccheri"]) if durata >= 120 * MIN else tr("Porta da bere: bevi quando hai sete."))
    if sport == "bici":
        voci.append(tr("Casco, luci e una camera d'aria.") if tipo == "lungo" else tr("Se fai i tratti forti su strada, scegline una senza incroci.") if duro else tr("Dopo una sosta lunga, riparti con un rapporto leggero."))
    if sport == "cammino" and tipo == "lungo":
        voci.append(tr("In montagna guarda il meteo, di' a qualcuno dove vai e parti presto: il ritorno vale metà della fatica."))
    if sport == "corsa" and formato == "salite":
        voci.append(tr("In discesa vai davvero piano: è lì che le gambe prendono più colpi."))
    if sport == "nuoto" and duro:
        voci.append(tr("Senza un passo di riferimento affidabile uso il tempo e lo sforzo, non i metri."))
    if atleta.get("fastidi"):
        voci.append(tr("Un fastidio che resta sotto 3 su 10 e non cresce si può tenere d'occhio; se aumenta, fermati."))
    return voci[:4]
