"""Prove dell'efficienza con un atleta sintetico di cui si conosce il vero cambiamento."""

import json
import math
import random
import sys
import threading
from datetime import date, timedelta
from pathlib import Path

import pytest
from flask import Flask, jsonify

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import api_analisi
import api_efficienza
import archivio
import efficienza as eff

OGGI = date(2026, 12, 27)
CAMPI = {"uscite", "tendenza", "a_battito", "curva", "motivo", "in_calcolo", "sport", "metodo", "terreni", "escluse", "adesso", "mancano"}


def corsa(minuti=45, v=3.0, forma=1.0, pendenza=lambda d: 0.0, costo=eff.costo_pendenza, scarto_fc=0.0, seme=0, passo=1, soste=(),
          deriva=0.1, sforzo_costante=True, rumore=True, distanza0=0.0, cadenza=None, tapis=False):
    """Atleta con battito = 75 + 25·(velocità in piano)/forma + deriva, con ritardo di 57,6 s. Sforzo costante: in salita rallenta."""
    caso = random.Random(seme)
    f = {k: [] for k in ("t", "dist", "lat", "lng", "quota", "fc", "temperatura")}
    d, q, onda, attuale, errore = 0.0, 100.0, 0.0, 85.0, 0.0
    for t in range(minuti * 60 + 1):
        fermo = any(a <= t < b for a, b in soste)
        i = pendenza(d)
        onda = 0.98 * onda + caso.gauss(0, 0.012) * rumore
        piano = 0.0 if fermo else v * (1 + onda)
        reale = piano / costo(i) if sforzo_costante else piano
        bersaglio = 75 + 25 * reale * costo(i) / forma + scarto_fc + deriva * t / 60
        attuale += (bersaglio - attuale) / eff.TAU
        d += reale
        q += reale * i
        errore = 0.95 * errore + caso.gauss(0, 0.1) * rumore
        if t % passo == 0:
            f["t"].append(t)
            f["dist"].append(round(d, 1))
            f["lat"].append(41.9 + (distanza0 + d) / 111_195)
            f["lng"].append(12.5)
            f["quota"].append(round(q + errore, 1))
            f["fc"].append(round(attuale + caso.gauss(0, 0.7) * rumore))
            f["temperatura"].append(15)
    if cadenza:
        f["cadenza"] = [cadenza(t) for t in f["t"]]
    return f


def colline(ampiezza):
    return lambda d: ampiezza * math.sin(d / 180)


def esito(**k):
    return eff.calcola(corsa(**k), "corsa", "Corsa")


def uscita(codice, giorno, r):
    return {"id": codice, "giorno": giorno, "nome": f"Uscita {codice}", "metodo": r["metodo"], "blocchi": r["blocchi"],
            "disaccoppiamento": r["disaccoppiamento"], "salita_m_km": 5.0}


# --- Una sola uscita ------------------------------------------------------------

def test_velocita_vera_recuperata():
    r = esito(v=3.0, deriva=0, rumore=False)
    assert r["motivo"] is None
    assert eff.ef(r["blocchi"]) == pytest.approx(3.0 / 150, rel=0.01)
    assert r["blocchi"][0][0] >= 360  # il riscaldamento non c'è


def test_collinoso_e_piano_danno_ef_simile():
    piano = eff.ef(esito()["blocchi"])
    for ampiezza in (0.03, 0.06, 0.09):
        assert eff.ef(esito(pendenza=colline(ampiezza), seme=1)["blocchi"]) == pytest.approx(piano, rel=0.015)
        # Anche a velocità costante, con lo sforzo che cambia a ogni collina.
        assert eff.ef(esito(pendenza=colline(ampiezza), seme=2, sforzo_costante=False, v=2.9)["blocchi"]) == pytest.approx(piano, rel=0.03)


def test_atleta_che_segue_minetti_resta_vicino():
    """Se il corpo seguisse la curva dell'ossigeno, su saliscendi normali l'errore resterebbe piccolo."""
    piano = eff.ef(esito()["blocchi"])
    r = esito(pendenza=colline(0.04), costo=eff.costo_minetti)
    assert eff.ef(r["blocchi"]) == pytest.approx(piano, rel=0.05)


def test_senza_correzione_le_colline_ingannerebbero():
    r = esito(pendenza=colline(0.09))
    reale = sum(b[3] for b in r["blocchi"]) / len(r["blocchi"])
    corretta = sum(b[2] for b in r["blocchi"]) / len(r["blocchi"])
    assert reale < 0.97 * corretta


def test_soste_e_ripresa_non_spostano_il_valore():
    pieno = esito(deriva=0)
    con_soste = esito(deriva=0, soste=[(900, 960), (1500, 1590), (2000, 2030)])
    assert eff.ef(con_soste["blocchi"]) == pytest.approx(eff.ef(pieno["blocchi"]), rel=0.012)
    for inizio, *_ in con_soste["blocchi"]:
        for a, b in ((900, 960), (1500, 1590), (2000, 2030)):
            assert inizio + 60 <= a + 15 or inizio >= b + 90


def test_registrazione_rada_equivalente():
    assert eff.ef(esito(passo=7)["blocchi"]) == pytest.approx(eff.ef(esito()["blocchi"]), rel=0.01)


def test_salto_gps_escluso():
    f = corsa()
    f["dist"] = [d + (900 if k > 1500 else 0) for k, d in enumerate(f["dist"])]
    r = eff.calcola(f, "corsa", "Corsa")
    assert eff.ef(r["blocchi"]) == pytest.approx(eff.ef(esito()["blocchi"]), rel=0.01)


def test_camminata_esclusa_dalla_cadenza():
    f = corsa(cadenza=lambda t: 110 if 1200 <= t < 1800 else 165)
    r = eff.calcola(f, "corsa", "Corsa")
    assert not any(1200 <= b[0] < 1900 for b in r["blocchi"])
    lento = eff.calcola(corsa(v=1.7, cadenza=lambda t: 155), "corsa", "Corsa")
    assert lento["motivo"] is None  # chi corre piano non cammina


def test_disaccoppiamento_noto():
    fermo = esito(minuti=60, deriva=0, rumore=False)["disaccoppiamento"]
    assert fermo == pytest.approx(0, abs=0.4)
    # 0,3 battiti al minuto: tra i centri delle due metà passano circa 27 minuti, cioè 8 battiti su 159.
    assert esito(minuti=60, deriva=0.3, rumore=False)["disaccoppiamento"] == pytest.approx(5, abs=0.6)
    assert esito(minuti=30)["disaccoppiamento"] is None
    assert esito(minuti=60, soste=[(k, k + 60) for k in range(700, 3500, 300)])["disaccoppiamento"] is None


@pytest.mark.parametrize("cambia, motivo", [
    (lambda f: f.pop("fc"), "senza_fc"), (lambda f: f.pop("quota"), "senza_quota"), (lambda f: (f.pop("dist"), f.pop("lat")), "senza_distanza"),
    (lambda f: f.update(fc=[None] * len(f["t"])), "senza_fc"), (lambda f: f.update(t=[None] * len(f["t"])), "breve"), (lambda f: f.clear(), "breve"),
    (lambda f: f.update(cadenza=list(f["fc"])), "fc_copiata"), (lambda f: f.update(fc=[None if k % 100 else 150 for k in f["t"]]), "pochi_minuti"),
    (lambda f: f.update(dist=[0.0] * len(f["t"])), "pochi_minuti"),
])
def test_dati_mancanti(cambia, motivo):
    f = corsa()
    if motivo == "fc_copiata":
        f = corsa(v=3.6)
    cambia(f)
    assert eff.calcola(f, "corsa", "Corsa")["motivo"] == motivo


def test_tipi_esclusi():
    assert eff.calcola(corsa(), "corsa", "Tapis roulant")["motivo"] == "chiuso"
    assert eff.calcola(corsa(), "bici", "Bici elettrica")["motivo"] == "elettrica"
    assert eff.calcola(corsa(minuti=8), "corsa", "Corsa")["motivo"] == "breve"


def test_buchi_sparsi_non_rompono():
    f, caso = corsa(), random.Random(3)
    for nome in ("fc", "quota", "dist", "temperatura"):
        f[nome] = [None if caso.random() < 0.2 else v for v in f[nome]]
    r = eff.calcola(f, "corsa", "Corsa")
    assert eff.ef(r["blocchi"]) == pytest.approx(eff.ef(esito()["blocchi"]), rel=0.02)


# --- Bici ------------------------------------------------------------------------

def bici(watt_kg=2.5, minuti=60, pendenza=lambda d: 0.06 if (d // 3000) % 2 == 0 else -0.04, potenza=False, fc=150):
    f = {k: [] for k in ("t", "dist", "quota", "fc", "lat", "lng")}
    d, q = 0.0, 100.0
    for t in range(minuti * 60 + 1):
        i = pendenza(d)
        v = 11.0
        if i > 0:
            v = 3.0
            for _ in range(20):
                v -= (eff._watt_kg(v, i) - watt_kg) / (9.81 * (i + 0.005) + 0.0075 * v * v)
        d, q = d + v, q + v * i
        for nome, valore in (("t", t), ("dist", d), ("quota", round(q, 1)), ("fc", fc), ("lat", 41.9 + d / 111_195), ("lng", 12.5)):
            f[nome].append(valore)
    if potenza:
        f["potenza"] = [200 + (t % 7) for t in f["t"]]
    return f


def test_bici_salite_diverse_stessa_potenza():
    attesa = eff._al_sei_per_cento(2.5)
    assert eff._watt_kg(attesa, 0.06) == pytest.approx(2.5, rel=1e-6)
    for i in (0.05, 0.06, 0.09):
        r = eff.calcola(bici(pendenza=lambda d, i=i: i if (d // 3000) % 2 == 0 else -0.04), "bici", "Bici")
        assert r["metodo"] == "salita"
        assert sum(b[2] for b in r["blocchi"]) / len(r["blocchi"]) == pytest.approx(attesa, rel=0.02)


def test_bici_in_pianura_non_da_numeri():
    assert eff.calcola(bici(pendenza=lambda d: 0.002), "bici", "Bici")["motivo"] == "senza_salita"


def test_bici_con_potenza():
    r = eff.calcola(bici(potenza=True), "bici", "Bici")
    assert r["metodo"] == "potenza"
    assert eff.ef(r["blocchi"]) == pytest.approx(203 / 150, rel=0.01)


# --- Più uscite ---------------------------------------------------------------------

def stagione(n, giorni, miglioramento, seme, sd_fc=3.0, minuti=40):
    """n uscite con giornate storte (battito spostato di ±3), percorsi e andature diverse."""
    caso, uscite = random.Random(seme), []
    date_ = sorted(caso.sample(range(giorni), n))
    for k, g in enumerate(date_):
        forma = 1 + miglioramento * g / giorni
        r = eff.calcola(corsa(minuti=minuti, v=forma * caso.uniform(2.75, 3.25), forma=forma, seme=seme * 1000 + k, passo=5,
                              scarto_fc=caso.gauss(0, sd_fc), pendenza=colline(caso.uniform(0, 0.05))), "corsa", "Corsa")
        uscite.append(uscita(k + 1, OGGI - timedelta(days=giorni - 1 - g), r))
    return uscite


def test_miglioramento_noto_recuperato():
    tendenze = [eff.riassumi(stagione(36, 170, 0.08, seme), OGGI)["tendenza"] for seme in range(12)]
    # Con giornate storte da ±3 battiti (±4% di velocità) la singola stagione oscilla: contano media, intervalli e verdetti.
    assert sum(t["variazione_pct"] for t in tendenze) / 12 == pytest.approx(8, abs=1.2)
    assert sum(t["min_pct"] <= 8 <= t["max_pct"] for t in tendenze) >= 10
    assert sum(t["riconoscibile"] and t["min_pct"] > 0 for t in tendenze) >= 7
    assert not any(t["riconoscibile"] and t["max_pct"] < 0 for t in tendenze)


def test_correre_piu_forte_non_e_migliorare():
    """Stessa forma, andature sempre più veloci: l'EF sale, la velocità a battito fisso no."""
    uscite = []
    for k in range(16):
        r = eff.calcola(corsa(v=2.8 + 0.025 * k, seme=k, minuti=40), "corsa", "Corsa")
        uscite.append(uscita(k + 1, OGGI - timedelta(days=5 * (15 - k)), r))
    esito_ = eff.riassumi(uscite, OGGI)
    assert esito_["uscite"][-1]["ef"] > 1.03 * esito_["uscite"][0]["ef"]
    assert abs(esito_["tendenza"]["variazione_pct"]) < 1.5


def test_curva_e_battito_scelto():
    esito_ = eff.riassumi(stagione(30, 150, 0.1, 5), OGGI)
    comuni = [c for c in esito_["curva"] if len(c["periodi"]) == 2 and min(p["minuti"] for p in c["periodi"].values()) >= 30]
    assert comuni and sum(c["periodi"]["recente"]["valore"] > c["periodi"]["prima"]["valore"] for c in comuni) >= len(comuni) - 1
    scelto = esito_["a_battito"]["fc"]
    assert next(b for b in esito_["battiti"] if b["fc"] == scelto)["uscite"] == max(b["uscite"] for b in esito_["battiti"])
    altro = eff.riassumi(stagione(30, 150, 0.1, 5), OGGI, 145)
    assert altro["a_battito"]["fc"] == 145


def test_falsi_positivi():
    """Senza miglioramento, su molte stagioni inventate, un cambiamento deve comparire di rado."""
    def serie(caso, n, giorni, memoria):
        date_, z, prima, punti = sorted(caso.sample(range(giorni), n)), caso.gauss(0, 1), None, []
        for g in date_:
            r = math.exp(-(g - prima) / memoria) if memoria and prima is not None else 0
            z, prima = r * z + math.sqrt(1 - r * r) * caso.gauss(0, 1), g
            punti.append((OGGI - timedelta(days=giorni - 1 - g), 3 * math.exp(0.03 * z)))
        return punti

    for n, giorni, memoria, limite in ((10, 70, 0, 0.05), (25, 170, 0, 0.06), (60, 180, 0, 0.06), (25, 170, 5, 0.09), (60, 180, 5, 0.09)):
        caso, prove = random.Random(11), 400
        falsi = sum(bool((t := eff._tendenza(serie(caso, n, giorni, memoria), OGGI)) and t["riconoscibile"]) for _ in range(prove))
        assert falsi / prove <= limite, (n, giorni, memoria, falsi)


def test_poche_uscite_nessuna_tendenza():
    esito_ = eff.riassumi(stagione(5, 80, 0.2, 1), OGGI)
    assert esito_["tendenza"] is None and esito_["mancano"]["uscite"] == 3
    assert len(esito_["a_battito"]["punti"]) == 5 and esito_["adesso"]["uscite"] >= 3
    assert eff.riassumi([], OGGI)["a_battito"] is None


def test_theil_sen_casi_limite():
    assert eff.theil_sen([0, 0, 0, 0], [1, 2, 3, 4]) is None
    assert eff.theil_sen([0, 1], [1, 2]) is None
    s = eff.theil_sen(list(range(12)), [2 * k for k in range(12)])
    assert s == pytest.approx((2, 2, 2))
    y = [2.0 * k for k in range(12)]
    y[5] = 500  # una lettura assurda non sposta la stima
    assert eff.theil_sen(list(range(12)), y)[0] == pytest.approx(2, abs=0.01)


# --- API -------------------------------------------------------------------------------

@pytest.fixture
def cliente(tmp_path, monkeypatch):
    monkeypatch.setattr(archivio, "DATI", tmp_path)
    monkeypatch.setattr(archivio, "FILE_DB", tmp_path / "garmin.db")
    monkeypatch.setattr(api_analisi, "oggi", lambda: OGGI)
    monkeypatch.setattr(api_analisi, "ATTESA_CALCOLI", 30)
    monkeypatch.setattr(api_efficienza, "ATTESA", 60)
    archivio.prepara()
    app = Flask(__name__)
    app.register_blueprint(api_efficienza.api, url_prefix="/api")
    app.register_error_handler(archivio.ErroreApp, lambda e: (jsonify(errore=str(e)), 400))
    return app.test_client()


def aggiungi(codice, giorno, flussi=None, tipo="running", letta="x"):
    d = {"activityId": codice, "activityName": f"Uscita {codice}", "activityType": {"typeKey": tipo}, "startTimeLocal": f"{giorno} 08:00:00"}
    if flussi:
        d |= {"distance": flussi["dist"][-1], "duration": flussi["t"][-1], "averageHR": 150, "elevationGain": 100}
    with archivio.database() as db:
        db.execute("INSERT OR REPLACE INTO attivita VALUES (?,?,?,?)", (codice, d["startTimeLocal"], json.dumps(d), "x"))
        if flussi:
            db.execute("INSERT OR REPLACE INTO tracce VALUES (?,?,?,?)", (codice, "ok", archivio.impacca({"flussi": flussi, "giri": []}), letta))


def leggi(cliente, domanda=""):
    r = cliente.get(f"/api/efficienza{domanda}")
    assert r.status_code == 200, r.json
    json.dumps(r.json, allow_nan=False)
    assert CAMPI <= r.json.keys()
    return r.json


def test_api_vuota_e_parametri(cliente):
    d = leggi(cliente)
    assert d["motivo"] == "nessuna_attivita" and d["uscite"] == [] and d["in_calcolo"] == 0 and d["tendenza"] is None
    assert leggi(cliente, "?sport=bici")["motivo"] == "nessuna_attivita"
    for domanda in ("?sport=nuoto", "?fc=ciao", "?fc=20", "?terreno=luna", "?sport=corsa&terreno=chiuso", "?percorso=x"):
        assert cliente.get(f"/api/efficienza{domanda}").status_code == 400


def test_api_gruppi_e_motivi(cliente):
    for k in range(3):
        aggiungi(k + 1, OGGI - timedelta(days=k), corsa(seme=k, passo=5))
    aggiungi(10, OGGI, corsa(passo=5), "trail_running")
    aggiungi(11, OGGI, corsa(passo=5), "treadmill_running")
    aggiungi(12, OGGI)
    aggiungi(13, OGGI + timedelta(days=3), corsa(passo=5))
    d = leggi(cliente)
    assert [u["id"] for u in d["uscite"]] == [3, 2, 1] and d["terreno"] == "strada"
    assert {(e["motivo"], e["n"]) for e in d["escluse"]} == {("chiuso", 1), ("senza_traccia", 1)}
    assert [u["id"] for u in leggi(cliente, "?terreno=sentiero")["uscite"]] == [10]
    assert leggi(cliente, "?fc=145")["a_battito"]["fc"] == 145
    assert leggi(cliente, "?fc=200")["a_battito"]["punti"] == []


def test_api_bici(cliente):
    aggiungi(1, OGGI, bici(pendenza=lambda d: 0.001), "road_biking")
    d = leggi(cliente, "?sport=bici")
    assert d["motivo"] == "serve_potenza_o_salita" and d["uscite"] == []
    aggiungi(2, OGGI, bici(), "road_biking")
    assert leggi(cliente, "?sport=bici")["motivo"] == "serve_percorso_ripetuto"
    aggiungi(3, OGGI - timedelta(days=4), bici(watt_kg=2.4), "road_biking")
    d = leggi(cliente, "?sport=bici")
    assert d["percorso"] and [u["id"] for u in d["uscite"]] == [3, 2] and d["metodo"] == "salita"
    for k in range(4):
        aggiungi(20 + k, OGGI, bici(potenza=True), "road_biking")
    d = leggi(cliente, "?sport=bici")
    assert d["metodo"] == "potenza" and all(u["velocita_corretta_ms"] is None for u in d["uscite"])
    assert d["a_battito"]["punti"][0]["velocita_ms"] is None and d["a_battito"]["punti"][0]["valore"] > 100


def test_cache_e_invalidazione(cliente, monkeypatch):
    aggiungi(1, OGGI, corsa(passo=5))
    prima = leggi(cliente)["uscite"][0]["valore"]
    chiamate = []
    vera = eff.calcola
    monkeypatch.setattr(eff, "calcola", lambda *a: chiamate.append(1) or vera(*a))
    leggi(cliente)
    api_efficienza._file = None  # come dopo un riavvio: si rilegge dal disco
    leggi(cliente)
    assert not chiamate
    aggiungi(1, OGGI, corsa(passo=5, v=3.3), letta="y")
    assert leggi(cliente)["uscite"][0]["valore"] > prima + 0.2 and len(chiamate) == 1
    monkeypatch.setattr(eff, "VERSIONE", 999)
    with archivio.database() as db:
        db.execute("UPDATE attivita SET scaricata_il = 'z'")
    leggi(cliente)
    assert len(chiamate) == 2
    with archivio.database() as db:
        db.execute("DELETE FROM tracce")
    assert leggi(cliente)["uscite"] == []


def test_cache_rovinata_e_traccia_rovinata(cliente):
    (archivio.DATI / "efficienza.db").write_bytes(b"non sono un database" * 100)
    aggiungi(1, OGGI, corsa(passo=5))
    aggiungi(2, OGGI, corsa(passo=5))
    with archivio.database() as db:
        db.execute("UPDATE tracce SET dati = ? WHERE id = 2", (b"rotto",))
    d = leggi(cliente)
    assert [u["id"] for u in d["uscite"]] == [1] and {"motivo": "illeggibile", "n": 1} in d["escluse"]


def test_letture_insieme_a_uno_scaricamento(cliente, monkeypatch):
    monkeypatch.setattr(api_efficienza, "ATTESA", 0.05)
    monkeypatch.setattr(api_analisi, "ATTESA_CALCOLI", 0.05)
    flussi, errori, fermo = corsa(passo=5, minuti=30), [], threading.Event()

    def chiedi():
        while not fermo.is_set():
            r = cliente.application.test_client().get("/api/efficienza")
            if r.status_code != 200 or len(r.json["uscite"]) + r.json["in_calcolo"] > 40:
                errori.append(r.json)

    fili = [threading.Thread(target=chiedi) for _ in range(8)]
    for f in fili:
        f.start()
    for k in range(40):
        aggiungi(k + 1, OGGI - timedelta(days=k), flussi)
    for _ in range(600):
        d = leggi(cliente)
        if d["in_calcolo"] == 0 and len(d["uscite"]) == 40:
            break
        threading.Event().wait(0.05)
    fermo.set()
    for f in fili:
        f.join()
    assert not errori and d["in_calcolo"] == 0 and len(d["uscite"]) == 40


def test_spiegazioni():
    assert set(api_efficienza.SPIEGAZIONI) == {"efficienza", "disaccoppiamento", "velocita_corretta"}
