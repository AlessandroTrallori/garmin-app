"""Verdetto, test della soglia e il loro effetto sul piano."""

import json
from datetime import timedelta

import pytest

import analisi
import api_verdetto
import archivio
import coach
import verdetto
from test_coach import LUN, ZONE

MIN = 60
S = analisi.soglie(ZONE, None, [], [])
Z = analisi.intervalli_zone(S["corsa"])


def traccia(blocchi, giri=True, passo=5):
    """[(secondi, bpm, m/s)] -> flussi e giri."""
    f, g, t = {"t": [], "fc": [], "velocita": []}, [], 0
    for n, (sec, fc, v) in enumerate(blocchi, 1):
        g.append({"n": n, "inizio_s": t, "tempo_s": sec, "distanza_m": sec * v})
        for x in range(t, t + sec, passo):
            f["t"].append(x), f["fc"].append(fc), f["velocita"].append(v)
        t += sec
    return f, g if giri else [{"n": 1, "inizio_s": 0, "tempo_s": t, "distanza_m": 1000}]


def seduta(tipo="soglia", durata=60 * MIN, **altro):
    return coach.crea(LUN, "corsa", tipo, durata, {"soglie": S, **altro}, 40 * MIN)


def prova(s, duri, tolti=0, giri=True, durata=None):
    """Esegue la seduta con quel battito nei tratti intensi, lasciando fuori gli ultimi `tolti` blocchi."""
    blocchi = [(b["durata_s"], duri if (b["zona"] or 0) >= 3 else 120, 3.5 if (b["zona"] or 0) >= 3 else 2.5) for b in s["struttura"]]
    blocchi = blocchi[:len(blocchi) - tolti] if tolti else blocchi
    f, g = traccia(blocchi, giri)
    isto = {}
    for x in f["fc"]:
        isto[str(x)] = isto.get(str(x), 0) + 5
    return verdetto.giudica(s, {"durata_s": durata or sum(b[0] for b in blocchi)}, f, g, isto, Z)


def test_soglia_giusta_forte_piano_e_interrotta():
    s = seduta()
    da, a = s["zona"]["fc_da"], s["zona"]["fc_a"]
    assert prova(s, (da + a) // 2)["esito"] == "riuscita"
    assert prova(s, a + 3)["esito"] == "riuscita"  # dentro la tolleranza
    assert prova(s, a + 8)["esito"] == "troppo_forte"
    assert prova(s, da - 10)["esito"] == "troppo_piano"
    v = prova(s, a - 1, tolti=4)
    assert v["esito"] == "incompleta" and any(p["fatto_s"] == 0 for p in v["parti"])


def test_senza_giri_non_si_inventa():
    v = prova(seduta(), 200, giri=False)
    assert v["esito"] == "ignoto" and not v["parti"]


def test_giri_automatici_dentro_un_tratto():
    assert verdetto.allinea([{"durata_s": 600, "zona": 2}, {"durata_s": 600, "zona": 4}], [{"tempo_s": x} for x in (300, 300, 200, 200, 200, 40)]) is not None
    assert verdetto.allinea([{"durata_s": 600, "zona": 2}, {"durata_s": 600, "zona": 4}], [{"tempo_s": x} for x in (400, 400, 400)]) is None


def test_ripetute_corte_il_battito_basso_non_si_giudica():
    s = seduta("ripetute")
    assert s["struttura"][1]["durata_s"] < verdetto.CORTO
    assert prova(s, 130)["esito"] == "riuscita"


def test_facile():
    s = seduta("facile", 40 * MIN)
    tetto = s["zona"]["fc_a"]

    def corri(fc, quota=1.0):
        n = int(40 * MIN * quota)
        return verdetto.giudica(s, {"durata_s": n}, {}, [], {str(fc): n} if fc else None, Z)
    assert corri(tetto)["esito"] == "riuscita"
    assert corri(tetto + 10)["esito"] == "troppo_forte"
    assert corri(tetto, 0.5)["esito"] == "incompleta"
    assert corri(None)["esito"] == "ignoto"
    assert "più del previsto" in corri(tetto, 1.5)["nota"]


def test_calo_tra_le_ripetute():
    s = seduta("ripetute")
    v, blocchi = iter((4.0, 3.9, 3.5, 3.3, 3.2, 3.1)), []
    for b in s["struttura"]:
        blocchi.append((b["durata_s"], 170, next(v) if b["zona"] == 5 else 2.0))
    f, g = traccia(blocchi)
    assert "più lento" in verdetto.giudica(s, {"durata_s": s["durata_s"]}, f, g, None, Z)["nota"]


# --- Il test --------------------------------------------------------------------------------

T = coach.test_soglia(LUN, "corsa", S["corsa"], 90 * MIN)


def test_misura_ultimi_venti():
    f, g = traccia([(900, 130, 2.5), (600, 160, 3.5), (1200, 172, 3.5), (600, 120, 2.0)])
    g[1:3] = [{**g[1], "tempo_s": 1800}]
    x = verdetto.misura_soglia(f, g, T["struttura"])
    assert x["fc"] == 172 and not x["problemi"]
    senza = verdetto.misura_soglia(f, [], T["struttura"])  # niente giri: la finestra più alta
    assert senza["fc"] == 172 and senza["note"]


def test_misura_non_valida():
    corta = traccia([(900, 130, 2.5), (900, 170, 3.5)])
    assert verdetto.misura_soglia(*corta, T["struttura"])["fc"] is None
    cala = traccia([(900, 130, 2.5), (900, 175, 3.5), (900, 160, 3.0), (600, 120, 2.0)], giri=False)
    assert verdetto.misura_soglia(cala[0], [{"inizio_s": 0, "tempo_s": 900}, {"inizio_s": 900, "tempo_s": 1800}, {"inizio_s": 2700, "tempo_s": 600}], T["struttura"])["fc"] is None
    f, g = traccia([(900, 130, 2.5), (1800, 170, 3.5), (600, 120, 2.0)])
    f["fc"] = [None if 2000 < t < 2400 else x for t, x in zip(f["t"], f["fc"])]
    assert verdetto.misura_soglia(f, g, T["struttura"])["fc"] is None


def test_il_test_non_ha_limiti_sull_orologio():
    import orologio
    assert all("custom_target_value_low" not in p for p in orologio.passi(T, Z) if p["wkt_step_name"].startswith("test"))
    assert sum(b["durata_s"] for b in T["struttura"]) == T["durata_s"] == 55 * MIN


def test_soglia_misurata_vale_solo_per_il_suo_sport():
    prima = analisi.soglie(ZONE, None, [], [])
    dopo = analisi.soglie(ZONE, None, [], [], misurate={"corsa": {"fc": 166, "data": "2026-01-05"}})
    assert dopo["corsa"]["fc"] == 166 and "5/01/2026" in dopo["corsa"]["origine"] and dopo["bici"] == prima["bici"]
    assert dopo["corsa"]["limiti"] == prima["corsa"]["limiti"]
    assert analisi.soglie(ZONE, None, [], [], misurate={"corsa": {"fc": 300}})["corsa"] == prima["corsa"]


# --- Il piano --------------------------------------------------------------------------------

def test_da_ripetere_frena_e_basta():
    v = [{"giorno": LUN - timedelta(days=n), "tipo": "soglia", "titolo": "Soglia", "esito": e} for n, e in ((5, "incompleta"), (12, "riuscita"), (19, "troppo_forte"), (26, "incompleta"), (60, "incompleta"))]
    assert verdetto.da_ripetere(v, LUN)["soglia"]["passi"] == 2
    assert verdetto.da_ripetere(v, LUN - timedelta(days=5)).get("soglia", {})["passi"] == 2  # la settimana della seduta non cambia
    assert not verdetto.da_ripetere([{**v[0], "giorno": LUN}], LUN)
    assert not verdetto.da_ripetere(v[1:2], LUN)
    for grado in range(9):
        base = {"soglie": S, "gradino": grado, "forme": {"soglia": "intervalli"}, "variante": 0}
        normale, frenata = (coach.secondi_duri(coach.crea(LUN, "corsa", "soglia", 75 * MIN, {**base, **x}, 40 * MIN)["struttura"]) for x in ({}, {"ripeti": {"soglia": {"passi": 1}}}))
        assert frenata <= normale


# --- Le API ------------------------------------------------------------------------------------

def metti(codice, giorno, blocchi, sport="running", giri=True):
    f, g = traccia(blocchi, giri)
    n = sum(b[0] for b in blocchi)
    with archivio.database() as db:
        d = {"activityId": codice, "activityName": "Uscita", "startTimeLocal": f"{giorno.isoformat()} 08:00:00", "activityType": {"typeKey": sport}, "duration": n, "distance": 9000, "averageHR": 140, "maxHR": 175}
        db.execute("INSERT INTO attivita VALUES (?,?,?,?)", (codice, d["startTimeLocal"], json.dumps(d), "x"))
        db.execute("INSERT INTO tracce VALUES (?,'ok',?,'x')", (codice, archivio.impacca({"flussi": f, "giri": g})))


@pytest.fixture
def pronto(cliente):
    atleta = {"versione": 1, "stato": "completa", "obiettivo": "resistenza", "orizzonte": 12, "livello": "costante", "volte": 4, "minuti": 60, "giorni": [0, 1, 2, 3, 4, 5, 6], "sport": ["corsa"], "durata_max_s": 90 * MIN,
              "modo": "equilibrato", "salute": "no", "completata": (LUN - timedelta(days=20)).isoformat() + "T08:00:00", "luoghi": [], "attrezzi": [], "fastidi": [], "motivi": []}
    archivio.salva_profilo("coach_atleta", atleta)
    archivio.salva_profilo("coach_preferenze", {"giorni": [0, 1, 2, 3, 4, 5, 6], "sport": ["corsa"], "durata_max_s": 90 * MIN, "lungo": None})
    for i, n in enumerate((3, 6, 9, 12, 16, 19, 23)):
        metti(100 + i, LUN - timedelta(days=n), [(3000, 135, 2.8)])
    return cliente


def test_senza_seduta_niente_verdetto(cliente):
    metti(1, LUN - timedelta(days=30), [(1800, 130, 2.5)])
    assert cliente.get("/api/verdetto/1").json == {"verdetto": None}
    assert cliente.get("/api/verdetto/9").status_code == 404


def test_seduta_mandata_all_orologio(pronto):
    s = coach.crea(LUN - timedelta(days=1), "corsa", "soglia", 60 * MIN, {"soglie": S}, 40 * MIN)
    api_verdetto.ricorda_inviate([s], {s["chiave"]}, LUN - timedelta(days=7), LUN)
    metti(1, LUN - timedelta(days=1), [(b["durata_s"], 200 if (b["zona"] or 0) >= 3 else 120, 3) for b in s["struttura"]])
    v = pronto.get("/api/verdetto/1").json["verdetto"]
    assert v["esito"] == "troppo_forte" and v["origine"] == "orologio" and v["effetto"]
    api_verdetto.ricorda_inviate([], set(), LUN - timedelta(days=7), LUN)  # tolta dal piano: non si confronta più
    assert pronto.get("/api/verdetto/1").json["verdetto"] is None or pronto.get("/api/verdetto/1").json["verdetto"]["origine"] == "proposta"


def test_giro_completo_del_test(pronto, monkeypatch):
    import api_analisi
    x = pronto.get("/api/coach/soglia").json
    assert x["sport"][0]["ostacolo"] is None and x["giorno"] and not x["test"]
    r = pronto.post("/api/coach/soglia/test", json={"sport": "corsa"})
    assert r.status_code == 200, r.json
    assert pronto.post("/api/coach/soglia/test", json={"sport": "corsa"}).status_code == 400
    giorno = LUN.fromisoformat(r.json["data"])
    piano = pronto.get(f"/api/coach?settimana={coach.lunedi_di(giorno)}").json
    test = next(s for s in piano["sedute"] if s.get("formato") == "test_soglia")
    assert test["scheda"]["centrale"] and test["stato"] == "in_calendario"
    vicine = [s for s in piano["sedute"] if s["tipo"] in coach.DURE and s is not test and abs((LUN.fromisoformat(s["data"]) - giorno).days) <= 1]
    assert not vicine
    monkeypatch.setattr(api_analisi, "oggi", lambda: giorno)
    metti(50, giorno, [(900, 130, 2.5), (1800, 168, 3.6), (600, 120, 2.0)])
    v = pronto.get("/api/verdetto/50").json["verdetto"]
    assert v["soglia"]["fc"] == 168 and not v["soglia"]["usata"]
    assert pronto.get("/api/coach/soglia").json["risultato"]["fc"] == 168
    assert pronto.post("/api/coach/soglia", json={"attivita_id": 100}).status_code == 400
    assert pronto.post("/api/coach/soglia", json={"attivita_id": 50}).json == {"fc": 168}
    x = pronto.get("/api/coach/soglia").json
    assert x["sport"][0]["fc"] == 168 and x["sport"][0]["misurata"] and x["risultato"] is None
    assert pronto.delete("/api/coach/soglia", json={"sport": "corsa"}).status_code == 200
    assert not pronto.get("/api/coach/soglia").json["sport"][0]["misurata"]


@pytest.mark.parametrize("cambio", [{"livello": "inizio"}, {"salute": "si_no"}])
def test_test_negato(pronto, cambio):
    archivio.salva_profilo("coach_atleta", {**archivio.leggi_profilo("coach_atleta"), **cambio})
    assert pronto.post("/api/coach/soglia/test", json={"sport": "corsa"}).status_code == 400


def test_dolore_ferma_il_test(pronto):
    assert pronto.put("/api/coach/oggi", json={"energia": 3, "dolore": 5, "dove": "ginocchio", "sintomi": False}).status_code == 200
    assert pronto.post("/api/coach/soglia/test", json={"sport": "corsa"}).status_code == 400
