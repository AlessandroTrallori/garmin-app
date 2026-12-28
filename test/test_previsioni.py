"""Prove delle previsioni: atleti finti con prestazioni note e vincoli che devono valere sempre."""

import json
import math
import random
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest
from flask import Flask, jsonify

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import api_analisi
import api_previsioni
import archivio
import previsioni as P

OGGI = date(2026, 3, 31)
SOGLIA = {"fc": 170, "riposo": 50, "massima": 190, "origine": "misurata o impostata in Garmin"}
RIF = P.riferimenti(SOGLIA)
T10 = 2700.0  # 45:00 sui 10 km
ZONE = [{"sport": "DEFAULT", "maxHeartRateUsed": 190, "restingHeartRateUsed": 50, "lactateThresholdHeartRateUsed": 170}]


def vero(distanza, k=1.07):
    return T10 * (distanza / 10_000) ** k


def traccia(metri, v, fc=150.0, passo=5, pendenza=0.0, seme=None, pausa_a=None):
    """Corsa a velocità costante. `pendenza` positiva = salita."""
    caso, f, t, d = random.Random(seme), {k: [] for k in ("t", "dist", "quota", "fc")}, 0, 0.0
    while True:
        f["t"].append(t)
        f["dist"].append(d)
        f["quota"].append(100 + d * pendenza + (caso.gauss(0, 0.3) if seme is not None else 0))
        f["fc"].append(fc)
        if d >= metri:
            return f
        d += v * passo
        t += passo
        if pausa_a and d >= pausa_a:
            t, pausa_a = t + 120, None


def corsa(codice, giorni_fa, flussi, temperatura=None):
    return {"id": codice, "giorno": OGGI - timedelta(days=giorni_fa), "temperatura": temperatura, "lettura": P.leggi_traccia(flussi)}


def gara(codice, giorni_fa, distanza, tempo=None, fc=None, **k):
    tempo = tempo or vero(distanza)
    fc = fc or 50 + 120 * (tempo / 3600) ** -0.03
    return corsa(codice, giorni_fa, traccia(distanza + 30, distanza / tempo, fc, **k))


def facile(codice, giorni_fa, metri=8000, impegno=0.8, **k):
    """Passo e battito coerenti con l'atleta da 45:00, secondo la stessa proporzione del modello."""
    v1h = 10_000 * (3600 / T10) ** (1 / 1.07) / 3600
    return corsa(codice, giorni_fa, traccia(metri, v1h * impegno**P.CORREZIONE_FC, 50 + 120 * impegno, **k))


def stima(corse, giorno=OGGI, rif=RIF):
    return P.stima(P.prove_corse(corse, rif), giorno)


ALLENAMENTI = [facile(i, 4 * i + 1, impegno=0.74 + 0.02 * (i % 5)) for i in range(10)]


# --- Lettura della traccia ---

def test_sforzo_a_passo_costante():
    letta = P.leggi_traccia(traccia(10_200, 4.0, 160))
    sforzi = {s["distanza_m"]: s for s in letta["sforzi"]}
    assert sforzi[5000]["tempo_s"] == pytest.approx(1250, abs=1)
    assert sforzi[10_000]["grezzo_s"] == pytest.approx(2500, abs=1)
    assert sforzi[5000]["fc"] == pytest.approx(160)
    assert letta["stabile"]["velocita"] == pytest.approx(4, abs=0.01)


def test_salita_corretta_e_discesa_segnalata():
    su = P.leggi_traccia(traccia(6000, 3.0, pendenza=0.04))["sforzi"][0]
    giu = P.leggi_traccia(traccia(6000, 3.0, pendenza=-0.04))["sforzi"][0]
    assert su["tempo_s"] < su["grezzo_s"] and su["discesa"] == 0
    assert giu["tempo_s"] > giu["grezzo_s"] and giu["discesa"] == pytest.approx(40, abs=1)
    # In salita e in discesa non ci sono tratti «stabili in piano».
    assert P.leggi_traccia(traccia(6000, 3.0, pendenza=0.04))["stabile"] is None


def test_costo_pendenza():
    assert P.costo_pendenza(0) == 1
    assert P.costo_pendenza(0.05) == pytest.approx(1.30, abs=0.01)
    valori = [P.costo_pendenza(i / 100) for i in range(-15, 31)]
    assert valori == sorted(valori) and min(valori) > 0.7


def test_pausa_e_gps_impossibile():
    con_pausa = P.leggi_traccia(traccia(5100, 3.0, pausa_a=2500))
    s = {x["distanza_m"]: x for x in con_pausa["sforzi"]}[5000]
    assert s["grezzo_s"] == pytest.approx(5000 / 3 + 120, abs=10) and s["pausa_s"] > 100
    rotta = traccia(8000, 3.0)
    rotta["dist"] = [d + (2000 if d > 4000 else 0) for d in rotta["dist"]]  # salto di 2 km
    s = {x["distanza_m"]: x for x in P.leggi_traccia(rotta)["sforzi"]}
    assert 5000 not in s and s[3000]["grezzo_s"] == pytest.approx(1000, abs=2)
    assert P.leggi_traccia(traccia(6000, 9.0))["sforzi"] == []  # 9 m/s per 3 km: più del record del mondo


def test_tracce_vuote_o_rovinate():
    for f in ({}, {"t": []}, {"t": [0, 1], "dist": [None, None]}, {"t": [0, 5, 10], "dist": [0, 0, 0]}, {"t": [0], "dist": [5]}):
        assert P.leggi_traccia(f)["sforzi"] == []
    senza_battito = traccia(6000, 3.0)
    del senza_battito["fc"], senza_battito["quota"]
    letta = P.leggi_traccia(senza_battito)
    assert letta["stabile"] is None and letta["sforzi"][0]["fc"] is None


# --- Atleta con prestazioni note ---

@pytest.mark.parametrize("corse", [
    [gara(100, 10, 10_000), *ALLENAMENTI], [gara(100, 20, 5000)], [gara(100, 10, 5000), gara(101, 30, P.MEZZA), *ALLENAMENTI], ALLENAMENTI,
])
def test_atleta_noto_recuperato(corse):
    s = stima(corse)
    for distanza in (5000, 10_000, P.MEZZA):
        p = P.prevedi(s, distanza)
        assert p["min_s"] <= vero(distanza) <= p["max_s"]
        assert p["tempo_s"] == pytest.approx(vero(distanza), rel=0.03)


def test_corse_facili_non_diventano_la_previsione():
    """Riegel sul miglior 5 km facile darebbe un tempo molto più lento del vero."""
    ingenuo = min(s["tempo_s"] for c in ALLENAMENTI for s in c["lettura"]["sforzi"] if s["distanza_m"] == 5000)
    previsto = P.prevedi(stima(ALLENAMENTI), 5000)["tempo_s"]
    assert ingenuo > 1.12 * vero(5000)
    assert previsto < 0.92 * ingenuo


def test_sforzi_duri_stringono_il_margine():
    solo_facili, con_gara = P.prevedi(stima(ALLENAMENTI), 10_000), P.prevedi(stima([gara(100, 10, 10_000), *ALLENAMENTI]), 10_000)
    assert con_gara["margine_pct"] < 0.7 * solo_facili["margine_pct"]


def test_esponente_personale_con_prudenza():
    k_vero = 1.12
    corse = [gara(1, 10, 5000, T10 * 0.5**k_vero), gara(2, 20, 10_000), gara(3, 30, P.MEZZA, T10 * (P.MEZZA / 10_000) ** k_vero)]
    assert 1.075 < stima(corse)["k"] < k_vero
    assert stima(ALLENAMENTI)["k"] == pytest.approx(P.ESPONENTE, abs=1e-6)
    assert stima([gara(1, 10, 5000), gara(2, 12, 5000)])["k"] == pytest.approx(P.ESPONENTE, abs=0.002)


# --- Vincoli ---

def caso_qualunque(seme):
    c = random.Random(seme)
    corse = []
    for i in range(c.randint(1, 14)):
        metri, v, fc = c.choice([3500, 5200, 8000, 12_000, 22_000]), c.uniform(2.0, 4.6), c.uniform(115, 185)
        corse.append(corsa(i, c.randint(0, 200), traccia(metri, v, fc, passo=10, pendenza=c.choice([0, 0, 0.01, -0.01, 0.03]), seme=seme)))
    corse.append(corsa(99, c.randint(0, 100), traccia(6000, c.uniform(2.2, 4), c.uniform(120, 180), passo=10)))
    return corse


@pytest.mark.parametrize("seme", range(25))
def test_vincoli_logici(seme):
    corse = caso_qualunque(seme)
    s = stima(corse)
    distanze = [1500, 3000, 5000, 7500, 10_000, 15_000, P.MEZZA, 30_000, P.MARATONA]
    tutte = [P.prevedi(s, d) for d in distanze]
    for p in tutte:
        assert 0 < p["min_s"] <= p["tempo_s"] <= p["max_s"]
    for campo in ("tempo_s", "min_s", "max_s"):
        assert all(a[campo] < b[campo] for a, b in zip(tutte, tutte[1:]))
    passi = [p["tempo_s"] / d for p, d in zip(tutte, distanze)]
    assert all(a <= b + 1e-3 for a, b in zip(passi, passi[1:]))
    # Mai peggio di un tempo recente su quella distanza o su una più lunga (se non era in discesa).
    for c in corse:
        if (OGGI - c["giorno"]).days <= P.RECORD_FRESCO:
            for x in c["lettura"]["sforzi"]:
                if x["discesa"] <= 3:
                    for d, p in zip(distanze, tutte):
                        if d <= x["distanza_m"]:
                            assert p["tempo_s"] <= x["grezzo_s"] + 1


def test_ordine_dei_dati_indifferente():
    corse = [*caso_qualunque(3), gara(50, 12, 10_000)]
    prima = stima(corse)
    for seme in range(5):
        mescolate = corse[:]
        random.Random(seme).shuffle(mescolate)
        assert stima(mescolate) == prima


def test_risultato_continuo():
    """Un battito in più o in meno sposta la previsione di poco, anche vicino ai confini del metodo."""
    def tempo(fc, giorni=10):
        return P.prevedi(stima([gara(100, giorni, 5000, 1300, fc=fc), *ALLENAMENTI]), 10_000)
    valori = [tempo(150 + i / 2) for i in range(60)]
    for a, b in zip(valori, valori[1:]):
        assert abs(a["tempo_s"] - b["tempo_s"]) <= 0.01 * a["tempo_s"]
        assert abs(a["max_s"] - b["max_s"]) <= 0.02 * a["max_s"]
    eta = [tempo(172, g)["tempo_s"] for g in range(1, 200)]
    assert all(abs(a - b) <= 0.004 * a for a, b in zip(eta, eta[1:]))


def test_il_margine_si_allarga():
    base = P.prevedi(stima([gara(100, 10, 10_000)]), 10_000)["margine_pct"]
    assert P.prevedi(stima([gara(100, 90, 10_000)]), 10_000)["margine_pct"] > base  # dati vecchi
    assert P.prevedi(stima([gara(100, 10, 10_000, fc=140)]), 10_000)["margine_pct"] > base  # poco impegno
    assert P.prevedi(stima([gara(100, 10, 10_000)]), P.MEZZA)["margine_pct"] > base  # distanza lontana
    assert P.prevedi(stima(ALLENAMENTI[:2]), 10_000)["margine_pct"] > P.prevedi(stima(ALLENAMENTI), 10_000)["margine_pct"]  # pochi dati
    caldo = {**gara(100, 10, 10_000), "temperatura": 34}
    assert P.prevedi(stima([caldo]), 10_000)["margine_pct"] > base


def test_dislivello_e_attesa_della_gara():
    s = stima([gara(100, 10, 10_000), *ALLENAMENTI])
    piana, mossa = P.prevedi(s, 10_000), P.prevedi(s, 10_000, salita=250)
    assert mossa["tempo_s"] == pytest.approx(piana["tempo_s"] * 1.1**1.07, rel=0.002)  # 250 m = 1 km di piano
    assert mossa["margine_pct"] > piana["margine_pct"]
    assert P.prevedi(s, 10_000, giorni=100)["margine_pct"] > piana["margine_pct"]


def test_maratona_solo_se_sostenuta():
    corta = stima(ALLENAMENTI)
    assert P.manca_per(corta, P.MARATONA, 60_000) and P.manca_per(corta, 5000, 0) is None
    lunga = stima([facile(1, 5, metri=24_000), *ALLENAMENTI])
    assert P.manca_per(lunga, P.MARATONA, 40_000) is None
    assert "25 km a settimana" in P.manca_per(lunga, P.MARATONA, 20_000)
    # Più lenta di quanto direbbe Riegel da solo, di circa il 4%.
    riegel = P.prevedi(lunga, P.MEZZA)["tempo_s"] * 2**1.07
    assert P.prevedi(lunga, P.MARATONA)["tempo_s"] == pytest.approx(riegel * 2**0.06, rel=0.002)


def test_senza_soglia_o_senza_battito():
    s = stima([gara(1, 5, 10_000)], rif=None)
    assert s["utili"] == 0 and not P.basta(s)
    assert P.riferimenti({"fc": None, "riposo": 50}) is None
    assert P.stima([], OGGI) is None
    assert stima([gara(1, 5, 10_000)], OGGI - timedelta(days=30)) is None  # il futuro non si usa


def test_verifica_retrospettiva():
    corse = [gara(200 + i, 5 + 20 * i, d) for i, d in enumerate((5000, 10_000, 5000))] + [facile(i, 70 + 3 * i, impegno=0.8) for i in range(10)]
    v = P.verifica(P.prove_corse(corse, RIF))
    assert v["n"] == 3 and v["dentro"] == 3 and v["errore_medio_pct"] < 5
    assert P.scala_margine(v) == 1
    assert P.scala_margine({"n": 4, "somma_z2": 40}) > 1.5


def test_prova_consigliata_riduce_il_margine():
    prove = P.prove_corse(ALLENAMENTI, RIF)
    s = P.stima(prove, OGGI)
    dopo = P.con_prova(prove, s, OGGI, 5000)
    assert P.prevedi(dopo, 10_000)["margine_pct"] < 0.8 * P.prevedi(s, 10_000)["margine_pct"]
    assert P.prevedi(dopo, 10_000)["tempo_s"] == pytest.approx(P.prevedi(s, 10_000)["tempo_s"], rel=0.01)


# --- API ---

@pytest.fixture
def cliente(tmp_path, monkeypatch):
    monkeypatch.setattr(archivio, "DATI", tmp_path)
    monkeypatch.setattr(archivio, "FILE_DB", tmp_path / "garmin.db")
    monkeypatch.setattr(api_analisi, "oggi", lambda: OGGI)
    monkeypatch.setattr(api_previsioni, "oggi", lambda: OGGI)
    monkeypatch.setattr(api_analisi, "ATTESA_CALCOLI", 30)
    archivio.prepara()
    app = Flask(__name__)
    app.register_blueprint(api_analisi.api, url_prefix="/api")
    app.register_blueprint(api_previsioni.api, url_prefix="/api")
    app.register_error_handler(archivio.ErroreApp, lambda e: (jsonify(errore=str(e)), 400))
    return app.test_client()


def salva(codice, giorni_fa, flussi=None, tipo="running", **campi):
    giorno = OGGI - timedelta(days=giorni_fa)
    d = {"activityId": codice, "activityName": f"Uscita {codice}", "activityType": {"typeKey": tipo}, "startTimeLocal": f"{giorno} 08:00:00", **campi}
    if flussi:
        d = {"distance": flussi["dist"][-1], "duration": flussi["t"][-1], "averageHR": flussi["fc"][0], **d}
    with archivio.database() as db:
        db.execute("INSERT INTO attivita VALUES (?,?,?,?)", (codice, d["startTimeLocal"], json.dumps(d), "x"))
        if flussi:
            db.execute("INSERT INTO tracce VALUES (?,?,?,?)", (codice, "ok", archivio.impacca({"flussi": flussi, "giri": []}), "x"))


def leggi(cliente):
    r = cliente.get("/api/previsioni")
    assert r.status_code == 200
    return r.json


def test_api_vuota(cliente):
    d = leggi(cliente)
    assert d["distanze"] == [] and d["storia"] == [] and d["gare"] == []
    assert "nessuna corsa" in d["motivo"] and d["prova"]["consigliata"]


def test_api_dice_quanto_manca(cliente):
    archivio.salva_profilo("zone_fc", ZONE)
    for i in range(2):
        salva(i + 1, 3 + i, traccia(6000, 3.0, 145))
    d = leggi(cliente)
    assert d["distanze"] == [] and "ce ne sono 2" in d["motivo"]
    salva(9, 1, traccia(6000, 3.0, 145))
    assert [x["distanza_m"] for x in leggi(cliente)["distanze"]] == [5000, 10_000]


def test_api_senza_soglia(cliente):
    for i in range(4):
        salva(i + 1, 3 + i, traccia(6000, 3.0, 145))
    assert "soglia" in leggi(cliente)["motivo"]


def test_api_corse_vecchie_o_al_coperto(cliente):
    archivio.salva_profilo("zone_fc", ZONE)
    for i in range(4):
        salva(i + 1, 150 + i, traccia(6000, 3.0, 145))
    assert "ultimi quattro mesi" in leggi(cliente)["motivo"]
    for i in range(4):
        salva(i + 11, 3 + i, traccia(6000, 3.0, 145), tipo="treadmill_running")
    assert leggi(cliente)["distanze"] == []


def test_api_completa(cliente):
    archivio.salva_profilo("zone_fc", ZONE)
    for i in range(10):
        salva(i + 1, 7 * i + 2, traccia(8000, 3.0 + 0.02 * i, 146, seme=i))
    salva(50, 20, traccia(10_050, 10_000 / T10, 171, seme=50))
    d = leggi(cliente)
    assert [x["distanza_m"] for x in d["distanze"]] == [5000, 10_000, P.MEZZA]
    dieci = d["distanze"][1]
    assert dieci["tempo_s"] <= dieci["record_s"] + 1 and dieci["record_nota"] is None
    assert dieci["fonti"][0]["attivita_id"] == 50 and sum(f["peso"] for f in dieci["fonti"]) <= 1.001
    assert d["non_ancora"][0]["etichetta"] == "Maratona"
    assert d["motivo"] is None and d["metodo"]["origine"] == "predefinito"
    # Prima della gara la previsione usa solo i dati di allora.
    date_storia = [x["data"] for x in d["storia"]]
    assert date_storia == sorted(date_storia) and date_storia[-1] == OGGI.isoformat()
    prima = next(x for x in d["storia"] if x["data"] < (OGGI - timedelta(days=20)).isoformat())
    larghezza = lambda x: x["margini"]["10000"][1] - x["margini"]["10000"][0]  # noqa: E731
    assert larghezza(prima) > larghezza(d["storia"][-1])


GARA = {"data": "2026-05-10", "nome": " Dieci  colli ", "distanza_m": 10_000, "dislivello_m": 120, "tempo_obiettivo_s": 2760}


def test_gare(cliente):
    archivio.salva_profilo("zone_fc", ZONE)
    for i in range(6):
        salva(i + 1, 5 * i + 2, traccia(8000, 3.0, 146))
    nuova = cliente.post("/api/gare", json=GARA)
    assert nuova.status_code == 200 and nuova.json["nome"] == "Dieci colli" and nuova.json["giorni_mancanti"] == 40
    ancora = cliente.post("/api/gare", json={**GARA, "dislivello_m": 130})
    assert ancora.json["id"] == nuova.json["id"] and [x["dislivello_m"] for x in cliente.get("/api/gare").json["gare"]] == [130]
    assert cliente.get("/api/gare").json["gare"][0].keys() == {"id", "data", "nome", "distanza_m", "dislivello_m", "tempo_obiettivo_s", "giorni_mancanti"}
    g = leggi(cliente)["gare"][0]
    assert g["min_s"] <= g["tempo_s"] <= g["max_s"] and g["salita_s"] > 0
    assert g["differenza_s"] == g["tempo_s"] - 2760 and g["giudizio"] in ("alla_portata", "ambizioso", "oltre_il_margine")
    cliente.post("/api/gare", json={**GARA, "nome": "Maratona", "distanza_m": 42_195, "tempo_obiettivo_s": None, "dislivello_m": None})
    lunga = next(x for x in leggi(cliente)["gare"] if x["nome"] == "Maratona")
    assert lunga["tempo_s"] is None and "Serve" in lunga["motivo"]
    assert cliente.delete(f"/api/gare/{g['id']}").status_code == 200
    assert cliente.delete(f"/api/gare/{g['id']}").status_code == 404


def test_gara_passata_trova_la_corsa(cliente):
    archivio.salva_profilo("zone_fc", ZONE)
    salva(7, 12, traccia(10_050, 3.5, 168))
    with archivio.database() as db:
        db.execute("INSERT INTO gare(data, nome, distanza_m) VALUES (?, 'Prova', 10000)", ((OGGI - timedelta(days=12)).isoformat(),))
    d = leggi(cliente)
    assert d["gare"] == [] and d["gare_passate"][0]["attivita_id"] == 7


@pytest.mark.parametrize("campo, valore, parola", [
    ("nome", "", "nome"), ("nome", 5, "nome"), ("nome", "x" * 121, "lungo"), ("data", "10/05/2026", "data"), ("data", None, "data"),
    ("data", "2026-02-30", "data"), ("data", "2026-03-30", "passata"), ("data", "9999-01-01", "plausibile"), ("distanza_m", None, "distanza"),
    ("distanza_m", "dieci", "distanza"), ("distanza_m", 10, "distanza"), ("distanza_m", True, "distanza"), ("distanza_m", 9e9, "distanza"),
    ("dislivello_m", -5, "dislivello"), ("dislivello_m", 9000, "dislivello"), ("dislivello_m", "tanto", "dislivello"),
    ("tempo_obiettivo_s", 60, "obiettivo"), ("tempo_obiettivo_s", 1e7, "obiettivo"), ("tempo_obiettivo_s", "un'ora", "obiettivo"),
])
def test_gare_non_valide(cliente, campo, valore, parola):
    r = cliente.post("/api/gare", json={**GARA, campo: valore})
    assert r.status_code == 400 and parola in r.json["errore"]
    assert cliente.get("/api/gare").json["gare"] == []


def test_gara_corpo_non_leggibile(cliente):
    assert cliente.post("/api/gare", data="ciao").status_code == 400
    assert cliente.post("/api/gare", json=[1]).status_code == 400


def test_spiegazioni_complete():
    for voce in api_previsioni.SPIEGAZIONI.values():
        assert set(voce) == {"titolo", "breve", "formula", "dati", "limiti"} and all(voce.values())
    assert "PMC5000509" in api_previsioni.SPIEGAZIONI["previsione"]["dati"]
    assert math.isclose(P.ESPONENTE, 1.07)
