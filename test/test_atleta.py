"""Prima conoscenza, diario e regole: ciò che si racconta deve cambiare il piano, e sempre verso la prudenza."""

import json
import random
import re

import pytest
from test_coach import LUN, G, chiedi, dati, gara, popola, regolare, uscita, verifica

import archivio
import atleta
import coach
import sedute
from lingua import minuscola

COMPLETA = {"modo": "nuovo", "obiettivo": "resistenza", "orizzonte": "12", "livello": "costante", "sport": ["corsa", "bici"], "volte": 4, "minuti": 45, "giorni": [1, 3, 5, 6], "durata_max_s": 7200,
            "salute": "nessuna", "fastidi": [], "attrezzi": [], "luoghi": ["salite"], "motivi": ["testa"], "mobilita": True}


def voce(giorno, scritto="2026-03-01T10:00:00", **altro):
    return {"giorno": giorno, "scritto": scritto, "dolore": None, "dove": None, "sintomi": False, "sport": "corsa", "rpe": 4, "energia": 4, "verso": "in_linea", **altro}


def regole(a=None, diario=(), piani=(), detti=(), oggi=LUN, via=None):
    return atleta.regole(a or {}, list(diario), list(piani), list(detti), oggi, via)


# --- Risposte ---

@pytest.mark.parametrize("campi", [
    {"modo": "x"}, {"obiettivo": 3}, {"obiettivo": ["gara"]}, {"livello": None}, {"sport": ["forza"]}, {"sport": "corsa"}, {"sport": [["corsa"]]}, {"volte": 0}, {"volte": 8}, {"volte": True}, {"volte": None},
    {"giorni": []}, {"giorni": [7]}, {"giorni": [True]}, {"giorni": "1"}, {"eta": 13}, {"eta": 101}, {"eta": "abc"}, {"eta": float("nan")}, {"salute": "boh"}, {"fastidi": ["cuore"]}, {"durata_max_s": 60}, {"ore_sett": 99}, {"minuti": 5}, {"vasca_m": 3}])
def test_risposte_sbagliate(campi):
    with pytest.raises(ValueError) as errore:
        atleta.valida(campi)
    assert str(errore.value)[0].isupper()


def test_risposte_giuste_e_a_passi():
    assert atleta.valida(COMPLETA) == COMPLETA
    assert atleta.valida({"giorni": [6, 1, 1], "eta": "", "note_corpo": "  a   b " + "x" * 999}) == {"giorni": [1, 6], "eta": None, "note_corpo": ("a b " + "x" * 999)[:300]}
    assert atleta.valida({"sconosciuto": 1}) == {}
    assert atleta.mancano({}) and not atleta.mancano(COMPLETA)


@pytest.mark.parametrize("campi", [{}, {"rpe": 0}, {"rpe": 11}, {"rpe": 5, "dolore": 11}, {"rpe": 5, "dolore": -1}, {"rpe": 5, "energia": 6}, {"rpe": 5, "dove": "naso"}, {"rpe": "tanto"}])
def test_racconto_sbagliato(campi):
    with pytest.raises(ValueError):
        atleta.valida_racconto(campi)


def test_racconto_zero_non_e_assente():
    assert atleta.valida_racconto({"rpe": 5, "dolore": 0, "dove": "ginocchio"}) == {"rpe": 5, "energia": None, "dolore": 0, "dove": None, "sintomi": False, "note": None}


# --- Dolore e sintomi ---

def test_sintomo_ferma_finche_un_medico_non_dice_di_si():
    v = voce(LUN - G(1), sintomi=True)
    assert "112" in regole(diario=[v])["fermo"]
    # Non scade col tempo e non lo cancella un racconto tranquillo.
    assert regole(diario=[v], oggi=LUN + G(200))["fermo"]
    assert regole(diario=[v, voce(LUN + G(3), "2026-03-05T10:00:00", dolore=0)], oggi=LUN + G(4))["fermo"]
    assert regole(detti=[{"giorno": LUN - G(1), "scritto": "2026-03-01T10:00:00", "dolore": None, "sintomi": True}])["serve_medico"]
    # Con il via libera si riparte; un sintomo nuovo ferma di nuovo.
    r = regole(diario=[v], via="2026-03-02T09:00:00")
    assert not r["fermo"] and not r["serve_medico"]
    assert regole(diario=[v, voce(LUN, "2026-03-02T18:00:00", sintomi=True)], via="2026-03-02T09:00:00")["fermo"]


@pytest.mark.parametrize("livello", range(11))
@pytest.mark.parametrize("dove", [None, *atleta.FASTIDI])
def test_dolore_a_gradini(livello, dove):
    r = regole(diario=[voce(LUN, dolore=livello, dove=dove)])
    assert bool(r["fermo"]) == (livello >= 7)
    assert bool(r["sospesi"]) == (4 <= livello < 7)
    assert bool(r["niente_dure"]) == (1 <= livello < 7)
    if livello and dove:
        assert minuscola(atleta.FASTIDI[dove]) in (r["fermo"] or r["avvisi"][0])
    if 4 <= livello < 7 and dove:
        assert set(r["sospesi"]) == set(atleta.CARICANO[dove])


def test_dolore_forte_resta_leggero_scade():
    assert regole(diario=[voce(LUN - G(30), dolore=5)])["sospesi"]
    assert not regole(diario=[voce(LUN - G(30), dolore=2)])["niente_dure"]
    assert not regole(diario=[voce(LUN - G(3), dolore=5), voce(LUN, dolore=0)])["sospesi"]
    # Un racconto senza risposta sul dolore non lo cancella.
    assert regole(diario=[voce(LUN - G(3), dolore=5), voce(LUN)])["sospesi"]
    lungo = regole(diario=[voce(LUN - G(k), dolore=2) for k in (20, 12, 5, 0)])
    assert any("20 giorni" in x for x in lungo["avvisi"])


# --- Come risponde il corpo ---

def test_risposta_al_carico():
    bene = [voce(LUN - G(k)) for k in range(1, 5)]
    assert atleta.risposta(bene, [], LUN)["stato"] == "buona"
    assert atleta.risposta(bene[:2], [], LUN)["stato"] == "poche_voci"
    dure = [voce(LUN - G(k), verso="piu_dura", energia=2) for k in (1, 2)]
    r = atleta.risposta(dure, [], LUN)
    assert (r["stato"], r["scarico"], r["crescita"]) == ("sovraccarico", True, 0.0)
    assert atleta.risposta([voce(LUN - G(k), verso="piu_dura") for k in (1, 2)], [], LUN)["stato"] == "fatica"
    piani = [{"data": (LUN - G(k)).isoformat(), "svolta": k == 1} for k in range(1, 6)]
    assert atleta.risposta(bene, piani, LUN)["stato"] == "discontinua"
    assert max(atleta.risposta(v, [], LUN)["crescita"] for v in (bene, dure, [])) <= 0.10


@pytest.mark.parametrize("rpe, verso", [(1, "piu_facile"), (3, "in_linea"), (9, "piu_dura")])
def test_confronto_con_il_previsto(rpe, verso):
    r = atleta.confronta({"rpe": rpe, "energia": 4}, uscita(LUN), {"tipo": "facile", "durata_s": 45 * 60})
    assert r["verso"] in (verso, "in_linea") if verso == "piu_facile" else r["verso"] == verso
    assert r["carico_sforzo"] == rpe * 45


def test_regole_solo_verso_la_prudenza():
    assert regole({**COMPLETA, "salute": "si_no"})["serve_medico"]
    assert regole({**COMPLETA, "salute": "non_dico"})["dure_max"] == 0
    assert regole({**COMPLETA, "livello": "inizio", "completata": "2026-02-20T10:00:00"})["dure_max"] == 0
    assert regole({**COMPLETA, "livello": "inizio", "completata": "2026-01-01T10:00:00"})["dure_max"] == 2
    assert regole({**COMPLETA, "eta": 60})["dure_max"] == 1
    assert regole({**COMPLETA, "obiettivo": "mantenere"})["crescita"] == 0


# --- Il piano con le regole ---

@pytest.mark.parametrize("seme", range(120))
def test_piano_con_persone_casuali(seme):
    caso = random.Random(seme)
    sport = [s for s in coach.SPORT_COACH if caso.random() < 0.5]
    if not any(s in coach.RESISTENZA for s in sport):
        sport.insert(0, caso.choice(coach.RESISTENZA))
    a = {**COMPLETA, "modo": caso.choice(["abitudini", "nuovo"]), "obiettivo": caso.choice([*atleta.OBIETTIVI]), "livello": caso.choice([*atleta.LIVELLI]), "volte": caso.randint(1, 7), "minuti": caso.choice([20, 45, 90]),
         "giorni": sorted(caso.sample(range(7), caso.randint(1, 7))), "durata_max_s": caso.choice([1800, 3600, 7200, 10800]), "sport": sport, "salute": caso.choice(["nessuna", "nessuna", "nessuna", *atleta.SALUTE]),
         "fastidi": caso.sample([*atleta.FASTIDI], caso.randint(0, 2)), "luoghi": caso.sample([*atleta.LUOGHI], caso.randint(0, 4)), "attrezzi": caso.sample([*atleta.ATTREZZI], caso.randint(0, 3)),
         "eta": caso.choice([None, 25, 70]), "fuori_garmin": caso.random() < 0.2, "ore_sett": caso.choice([None, 2, 6]), "completata": f"{LUN - G(caso.randint(0, 60))}T10:00:00"}
    assert atleta.valida(a).keys() >= COMPLETA.keys()
    oggi = LUN + G(caso.randint(0, 6))
    attivita = regolare(oggi, caso.choice([0, 1, 4, 10]), sorted(caso.sample(range(7), caso.randint(1, 5))), caso.choice([30, 50]), caso.choice([s for s in sport if s != "forza"]))
    diario = [voce(r["giorno"], dolore=caso.choice([None, None, None, 0, 1, 3, 5, 8]), dove=caso.choice([None, *atleta.FASTIDI]), sintomi=caso.random() < 0.02, energia=caso.choice([None, 1, 3, 5]), sport=r["sport"],
                   verso=caso.choice(["in_linea", "piu_dura"])) for r in attivita[-8:]]
    sento = caso.choice([None, {"energia": 1, "dolore": None, "dove": None, "sintomi": False, "tempo_max_s": None}, {"energia": None, "dolore": None, "dove": None, "sintomi": False, "tempo_max_s": 1200}])
    r = regole(a, diario, oggi=oggi)
    speciali = caso.choice([{}, {LUN.isoformat(): {"ore_max_s": 5400, "leggera": False, "giorni": None}}, {LUN.isoformat(): {"ore_max_s": None, "leggera": True, "giorni": [2, 4]}}])
    d = dati(oggi, attivita, preferenze={**atleta.preferenze(a)}, regole=r, atleta=a, sento=sento, diario=diario, speciali=speciali, cambi={}, gare=[gara(LUN + G(20))] if caso.random() < 0.2 else [])
    p = coach.piano(d, LUN)
    speciale = speciali.get(LUN.isoformat()) or {}
    verifica(p, {**d, "preferenze": {**d["preferenze"], "giorni": speciale.get("giorni") or d["preferenze"]["giorni"]}} if not sento or not sento["tempo_max_s"] else _senza_minimo(d, speciale))
    proposte = [s for s in p["sedute"] if s["stato"] == "proposta"]
    if r["fermo"]:
        assert not proposte and p["settimana"]["fermo"] and p["oggi"]["titolo"] == "Per ora ci si ferma" and p["oggi"]["seduta"] is None
    for s in proposte:
        assert s["sport"] not in r["sospesi"]
        assert s["tipo"] not in coach.DURE or (s["sport"] not in r["niente_dure"] and r["dure_max"] and not speciale.get("leggera"))
    assert sum(s["tipo"] in coach.DURE for s in proposte) <= r["dure_max"]
    if speciale.get("ore_max_s"):
        assert sum(s["durata_s"] for s in proposte if s["tipo"] != "forza") <= max(speciale["ore_max_s"], 1200) + 60
    for s in proposte:  # ogni seduta si spiega da capo a fondo
        x = sedute.scheda(s, a, {}, seme)
        assert all(x[k] for k in ("obiettivo", "adattamento", "riscaldamento", "recuperi", "defaticamento", "consigli", "intensita", "piu_facile", "piu_difficile")) and (x["centrale"] or x["esercizi"])
        testo = json.dumps(x, ensure_ascii=False)
        assert not re.search(r"\b(None|nan)\b", testo)


def _senza_minimo(d, speciale):
    return {**d, "preferenze": {**d["preferenze"], "giorni": speciale.get("giorni") or d["preferenze"]["giorni"]}}


def test_fermo_vince_su_gara_e_uscita_fatta():
    r = regole(diario=[voce(LUN, sintomi=True)])
    for altro in ({"attivita": [uscita(LUN)]}, {"gare": [gara(LUN)]}, {"gare": [gara(LUN + G(1))]}):
        d = dati(LUN, altro.get("attivita", ()), regole=r, sento=None, diario=[], speciali={}, cambi={}, atleta=None, gare=altro.get("gare", []))
        o = coach.piano(d, LUN)["oggi"]
        assert o["titolo"] == "Per ora ci si ferma" and "medico" in o["perche"][0]


def test_forza_vecchia_non_sparisce():
    corse = regolare(LUN)
    frase = lambda x: next(v for v in atleta.abitudini(x, LUN)["da_migliorare"] if v.startswith("Forza"))  # noqa: E731
    assert "nessuna seduta nelle ultime 8 settimane, l'ultima è del 22/12" in frase([uscita(LUN - G(70), "forza"), *corse])
    assert "l'ultima" not in frase(corse) and "una seduta in 8 settimane" in frase([uscita(LUN - G(10), "forza"), *corse])


# --- API ---

def presenta(c, **altro):
    chiedi(c, "put", "coach/atleta", {**COMPLETA, **altro})
    chiedi(c, "post", "coach/atleta/stato", {"stato": "completa"})


def test_api_conoscenza_a_passi(cliente):
    popola()
    assert chiedi(cliente, "get", "coach")["conoscenza"]["stato"] == "da_fare"
    x = chiedi(cliente, "get", "coach/atleta")
    assert x["atleta"] == {} and x["consiglio"] and x["abitudini"]["n"] and x["mancano"]
    chiedi(cliente, "put", "coach/atleta", {"obiettivo": "salute"})
    assert chiedi(cliente, "get", "coach")["conoscenza"]["stato"] == "in_corso"
    assert "Manca ancora" in chiedi(cliente, "post", "coach/atleta/stato", {"stato": "completa"}, 400)["errore"]
    chiedi(cliente, "put", "coach/atleta", {"obiettivo": "volare"}, 400)
    presenta(cliente)
    p = chiedi(cliente, "get", "coach")
    assert p["conoscenza"] == {"stato": "completa", "obiettivo": "Durare di più", "modo": "nuovo"} and p["percorso"] and all(s["scheda"] for s in p["sedute"])
    assert p["preferenze"]["giorni"] == COMPLETA["giorni"]
    chiedi(cliente, "delete", "coach/atleta")
    assert chiedi(cliente, "get", "coach")["conoscenza"]["stato"] == "da_fare"


def test_api_salute_vale_anche_se_si_salta(cliente):
    popola()
    chiedi(cliente, "put", "coach/atleta", {"salute": "si_no"})
    chiedi(cliente, "post", "coach/atleta/stato", {"stato": "saltata"})
    p = chiedi(cliente, "get", "coach")
    assert p["settimana"]["fermo"] and p["stato"]["serve_medico"] and not [s for s in p["sedute"] if s["stato"] == "proposta"]
    chiedi(cliente, "post", "coach/via_libera", {})
    p = chiedi(cliente, "get", "coach")
    assert not p["settimana"]["fermo"] and [s for s in p["sedute"] if s["stato"] == "proposta"]


def test_api_dolore_di_ieri_vale_oggi(cliente, monkeypatch):
    import api_analisi
    popola()
    chiedi(cliente, "put", "coach/oggi", {"dolore": 8, "dove": "ginocchio"})
    monkeypatch.setattr(api_analisi, "oggi", lambda: LUN + G(1))
    assert chiedi(cliente, "get", "coach")["settimana"]["fermo"]
    chiedi(cliente, "put", "coach/oggi", {"tempo_max_s": 1800})  # parlare d'altro non lo cancella
    assert chiedi(cliente, "get", "coach")["settimana"]["fermo"]
    chiedi(cliente, "put", "coach/oggi", {"dolore": 0})
    assert not chiedi(cliente, "get", "coach")["settimana"]["fermo"]
    chiedi(cliente, "delete", "coach/oggi")  # annullare riporta a ieri
    assert chiedi(cliente, "get", "coach")["settimana"]["fermo"]


def test_api_sintomo_e_via_libera(cliente, monkeypatch):
    popola()
    ore = iter(f"2026-03-02T10:00:{i:02}" for i in range(60))
    monkeypatch.setattr(archivio, "adesso", lambda: next(ore))
    chiedi(cliente, "put", "coach/oggi", {"sintomi": True})
    chiedi(cliente, "put", "coach/oggi", {"energia": 5, "sintomi": True})
    p = chiedi(cliente, "get", "coach")
    assert p["stato"]["serve_medico"] and p["oggi"]["titolo"] == "Per ora ci si ferma"
    chiedi(cliente, "post", "coach/via_libera", {})
    p = chiedi(cliente, "get", "coach")
    assert not p["settimana"]["fermo"] and not p["sento"]["sintomi"]
    chiedi(cliente, "put", "coach/oggi", {"sintomi": True})
    assert chiedi(cliente, "get", "coach")["settimana"]["fermo"]


def test_api_diario(cliente):
    popola()
    p = chiedi(cliente, "get", "coach")
    codice = p["diario"]["da_raccontare"][0]["id"]
    assert chiedi(cliente, "get", f"diario/{codice}")["voce"] is None
    chiedi(cliente, "get", "diario/999", codice=404)
    chiedi(cliente, "post", f"diario/{codice}", {}, 400)
    r = chiedi(cliente, "post", f"diario/{codice}", {"rpe": 4, "energia": 4, "dolore": 0, "note": "<b>bene</b>"})
    assert r["voce"]["note"] == "<b>bene</b>" and r["effetto"] and not r["fermo"]
    p = chiedi(cliente, "get", "coach")
    assert codice not in [x["id"] for x in p["diario"]["da_raccontare"]] and p["diario"]["ultime"][0]["attivita_id"] == codice
    chiedi(cliente, "delete", f"diario/{codice}")
    assert chiedi(cliente, "get", f"diario/{codice}")["voce"] is None


def test_api_settimana_e_altra_forma(cliente):
    popola()
    presenta(cliente)
    chiedi(cliente, "put", "coach/settimana", {"settimana": LUN.isoformat(), "leggera": True})
    p = chiedi(cliente, "get", "coach")
    assert p["speciale"]["leggera"] and p["settimana"]["tipo"] == "scarico" and not any(s["tipo"] in coach.DURE for s in p["sedute"])
    chiedi(cliente, "put", "coach/settimana", {"settimana": LUN.isoformat(), "ore_max_s": 60}, 400)
    chiedi(cliente, "put", "coach/settimana", {"settimana": LUN.isoformat()})
    p = chiedi(cliente, "get", "coach")
    assert p["speciale"] is None
    for s in [s for s in p["sedute"] if s["altre_forme"]]:
        durate = [(x["data"], x["durata_s"], x["tipo"]) for x in p["sedute"]]
        chiedi(cliente, "post", "coach/altra_forma", {"chiave": s["chiave"]})
        q = chiedi(cliente, "get", "coach")
        nuova = next(x for x in q["sedute"] if x["chiave"] == s["chiave"])
        assert nuova["titolo"] != s["titolo"] or nuova["scheda"]["esercizi"] != s["scheda"]["esercizi"]
        assert [(x["data"], x["durata_s"], x["tipo"]) for x in q["sedute"]] == durate
        p = q
    chiedi(cliente, "post", "coach/altra_forma", {"chiave": 3}, 400)


def test_api_riassunto_senza_dettagli_personali(cliente):
    popola()
    presenta(cliente, fastidi=["ginocchio"], eta=97, note_corpo="segreto")
    base = chiedi(cliente, "get", "coach/riassunto")["testo"]
    assert "segreto" not in base and "ginocchio" not in base.lower() and "97" not in base
    pieno = chiedi(cliente, "get", "coach/riassunto?personali=si")["testo"]
    assert "ginocchio" in pieno.lower() and "segreto" in pieno


def test_piano_povero_viene_detto():
    a = {**COMPLETA, "obiettivo": "forma", "sport": ["corsa"], "volte": 1}
    assert [x["passo"] for x in atleta.suggerimenti(a)] == [3, 2]
    ab = atleta.abitudini(regolare(LUN), LUN)
    assert "una seduta a settimana" in " ".join(v["testo"] for v in atleta.discussione(a, ab, [], LUN))
    assert not atleta.suggerimenti({**a, "volte": 3, "sport": ["corsa", "forza"]})
    assert "4 sedute" in atleta.suggerimenti({**a, "volte": 3}, 4)[0]["testo"]
    assert atleta.suggerimenti({**a, "volte": 3, "sport": ["bici", "forza"], "minuti": 90, "durata_max_s": 5400})[0]["passo"] == 3
    # Una tappa sulla forza solo se la forza è nel piano.
    assert "Forza" not in atleta.percorso(a, [], LUN)["fasi"][1]["nome"] and "Forza" in atleta.percorso({**a, "sport": ["corsa", "forza"]}, [], LUN)["fasi"][1]["nome"]


@pytest.mark.parametrize("volte", [1, 2, 3])
def test_mai_piu_sedute_di_quante_chieste(volte):
    for storia in ([], [uscita(LUN - G(20))], regolare(LUN, 4, (1,)), regolare(LUN)):
        d = dati(LUN, storia, regole=regole({**COMPLETA, "volte": volte}), atleta=COMPLETA, sento=None, diario=[], speciali={}, cambi={})
        for x in coach.panorama(d):
            assert sum(s["sport"] != "forza" for s in x["sedute"]) <= volte


def test_api_piano_intero(cliente, monkeypatch):
    popola()
    monkeypatch.setattr(archivio, "adesso", lambda: "2026-03-02T10:00:00")
    p = chiedi(cliente, "get", "coach/piano")
    assert p["obiettivo"] is None and len(p["settimane"]) == coach.SETTIMANE_AVANTI
    presenta(cliente, orizzonte="4")
    p = chiedi(cliente, "get", "coach/piano")
    assert p["obiettivo"] == "Durare di più" and len(p["settimane"]) == 4
    for x in p["settimane"]:  # le stesse sedute che si vedono aprendo la settimana
        w = chiedi(cliente, "get", f"coach?settimana={x['inizio']}")
        attese = sorted((s["data"], s["titolo"], s["durata_s"]) for s in w["sedute"] if s["stato"] == "proposta")
        assert sorted((s["data"], s["titolo"], s["durata_s"]) for s in x["sedute"] if s["stato"] == "proposta") == attese and x["tipo"] == w["settimana"]["tipo"]
    chiedi(cliente, "put", "coach/oggi", {"sintomi": True})
    p = chiedi(cliente, "get", "coach/piano")
    assert len(p["settimane"]) == 1 and p["settimane"][0]["fermo"]
