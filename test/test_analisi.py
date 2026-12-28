"""Prove dei calcoli: i valori attesi sono ricavati a mano."""

import json
import math
import random
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest
from flask import Flask, jsonify

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import analisi
import api_analisi
import archivio

OGGI = date(2026, 3, 31)  # martedì
ZONE = [{"sport": "DEFAULT", "zone1Floor": 100, "zone2Floor": 120, "zone3Floor": 140, "zone4Floor": 160, "zone5Floor": 180,
         "maxHeartRateUsed": 200, "restingHeartRateUsed": 50, "lactateThresholdHeartRateUsed": 170}]
PAGINE = ("attivita", "riepiloghi", "record", "zone", "forma", "recupero", "calendario", "obiettivi", "mappa_calore", "percorsi", "spiegazioni")


@pytest.fixture
def cliente(tmp_path, monkeypatch):
    monkeypatch.setattr(archivio, "DATI", tmp_path)
    monkeypatch.setattr(archivio, "FILE_DB", tmp_path / "garmin.db")
    monkeypatch.setattr(api_analisi, "oggi", lambda: OGGI)
    monkeypatch.setattr(api_analisi, "ATTESA_CALCOLI", 30)
    archivio.prepara()
    app = Flask(__name__)
    app.register_blueprint(api_analisi.api, url_prefix="/api")
    app.register_error_handler(archivio.ErroreApp, lambda e: (jsonify(errore=str(e)), 400))
    return app.test_client()


def corsa(secondi=1200, v=4.0, fc=150, rumore=0.0, inverti=False, seme=0):
    """Giro quadrato a velocità costante, un punto al secondo."""
    caso, lato = random.Random(seme), secondi * v / 4
    f = {k: [] for k in ("t", "dist", "lat", "lng", "quota", "fc")}
    for t in range(secondi + 1):
        s = (secondi - t if inverti else t) * v
        k, q = min(int(s // lato), 3), s - min(int(s // lato), 3) * lato
        x, y = [(q, 0), (lato, q), (lato - q, lato), (0, lato - q)][k]
        f["t"].append(t)
        f["dist"].append(t * v)
        f["lat"].append(41.9 + (y + caso.gauss(0, rumore)) / 111_195)
        f["lng"].append(12.5 + (x + caso.gauss(0, rumore)) / (111_195 * math.cos(math.radians(41.9))))
        f["quota"].append(50.0)
        f["fc"].append(fc)
    return f


def aggiungi(codice, giorno, flussi=None, tipo="running", **campi):
    d = {"activityId": codice, "activityName": f"Uscita {codice}", "activityType": {"typeKey": tipo}, "startTimeLocal": f"{giorno} 08:00:00", **campi}
    if flussi:
        d = {"distance": flussi["dist"][-1], "duration": flussi["t"][-1], **d}
    with archivio.database() as db:
        db.execute("INSERT INTO attivita VALUES (?,?,?,?)", (codice, d["startTimeLocal"], json.dumps(d), "x"))
        if flussi:
            db.execute("INSERT INTO tracce VALUES (?,?,?,?)", (codice, "ok", archivio.impacca({"flussi": flussi, "giri": []}), "x"))


def leggi(cliente, percorso):
    r = cliente.get(f"/api/{percorso}")
    assert r.status_code == 200, r.json
    return r.json


# --- Calcoli puri ---

def test_tempo_a_velocita_costante():
    t = list(range(0, 1201, 7))
    assert analisi.tempo_migliore(t, [x * 4 for x in t], 1000) == pytest.approx(250)
    assert analisi.tempo_migliore([0, 10], [0, 40], 1000) is None


def test_tempo_migliore_dentro_attivita():
    # 1 km a 3 m/s, 1 km a 5 m/s, 1 km a 3 m/s
    d = [0]
    while d[-1] < 3000:
        d.append(d[-1] + (5 if 1000 <= d[-1] < 2000 else 3))
    assert analisi.tempo_migliore(list(range(len(d))), d, 1000) == pytest.approx(200, abs=0.5)


def test_pausa_conta_nel_tempo():
    t = [0, 100, 160, 260]
    assert analisi.tempo_migliore(t, [0, 500, 500, 1000], 1000) == 260


def test_salto_gps_non_fa_record():
    f = {"t": list(range(401)), "dist": [x * 3 + (900 if x > 200 else 0) for x in range(401)]}
    m = analisi.sforzi_migliori(f, "corsa")
    assert m == {"400": 133.3}  # 400 / 3; nessun chilometro senza attraversare il salto


def test_curva_potenza():
    p = [100] * 100 + [300] * 60 + [100] * 101
    c = analisi.curva_potenza({"t": list(range(len(p))), "potenza": p})
    assert c["5"] == c["60"] == 300
    assert c["120"] == 200
    assert "300" not in c


def test_curva_potenza_non_attraversa_i_buchi():
    t = [*range(40), *range(100, 140)]
    c = analisi.curva_potenza({"t": t, "potenza": [200] * 80})
    assert c["30"] == 200 and "60" not in c


def test_carico_100_a_un_ora_di_soglia():
    s = analisi.soglie(ZONE, None, [], [])["corsa"]
    assert analisi.carico({"170": 3600}, None, 3600, s) == 100
    assert analisi.carico(None, 170, 1800, s) == 50
    assert analisi.carico(None, None, 3600, s) is None
    # x = 0,5, soglia = 0,8: 100 · 0,5/0,8 · e^(1,92 · (0,5 − 0,8))
    assert analisi.carico(None, 125, 3600, s) == pytest.approx(62.5 * math.exp(-0.576), abs=0.1)


def test_soglie_stimate_e_genere():
    z = [{"sport": "DEFAULT", "maxHeartRateUsed": 190, "restingHeartRateUsed": 50}]
    s = analisi.soglie(z, {"userData": {"gender": "FEMALE"}}, [], [])["bici"]
    assert s["fc"] == 169 and "stima" in s["origine"] and s["b"] == 1.67
    assert s["limiti"] == [95, 114, 133, 152, 171]
    vuote = analisi.soglie(None, None, [], [])["tutti"]
    assert vuote["fc"] is None and vuote["limiti"] is None


def test_zone_agli_estremi():
    assert analisi.secondi_zone({"99": 5, "100": 1, "119": 1, "120": 3, "180": 7}, [100, 120, 140, 160, 180]) == [2, 3, 0, 0, 7]


def test_forma_dopo_un_solo_carico():
    v = analisi.andamento_forma([84, 0])
    assert v[0] == pytest.approx((2, 12, 0))
    assert v[1] == pytest.approx((2 * 41 / 42, 12 * 6 / 7, -10))


def test_parziali():
    km = analisi.parziali_km(corsa(600), "corsa")
    assert [k["distanza_m"] for k in km] == [1000, 1000, 400]
    assert [k["tempo_s"] for k in km] == [250, 250, 100]
    assert all(k["fc_media"] == 150 and k["dislivello_m"] == 0 for k in km)


def test_geometria():
    g = analisi.geometria(corsa())
    assert len(g["linea"]) == 5  # un quadrato: quattro angoli più l'arrivo
    assert g["miniatura"][0] == [0, 1] and g["miniatura"][2] == [1, 0]  # y verso il basso


def test_confronto_con_pari_giorni():
    attuale, precedente, giorni = analisi.finestre_confronto(OGGI, "mese")
    assert (attuale, precedente, giorni) == (date(2026, 3, 1), date(2026, 1, 29), 31)
    assert analisi.finestre_confronto(OGGI, "settimana") == (date(2026, 3, 30), date(2026, 3, 23), 2)


@pytest.mark.parametrize("chiave, sport", [("road_biking", "bici"), ("virtual_ride", "bici"), ("gravel_cycling", "bici"), ("trail_running", "corsa"),
                                           ("hiking", "cammino"), ("lap_swimming", "nuoto"), ("motorcycling", "altro"), (None, "altro"), ("boh", "altro")])
def test_sport(chiave, sport):
    assert analisi.sport_e_tipo(chiave)[0] == sport


@pytest.mark.parametrize("flussi", [{}, {"t": []}, {"t": [0]}, {"t": [0, 1], "fc": [None, None], "lat": [None, None], "lng": [None, None], "dist": [None, 0]},
                                    {"t": [0, None, 0, 5], "dist": [0, 1, 2, None], "potenza": [None, None, 5, 5], "lat": [0, 0, 42, 42], "lng": [0, 0, 12, 12]}])
def test_tracce_povere(flussi):
    for sport in analisi.SPORT:
        assert analisi.calcola(flussi, sport)["migliori"] == {}
        assert analisi.parziali_km(analisi.ordina_tempo(flussi), sport) == []


# --- API ---

def test_database_vuoto(cliente):
    for pagina in PAGINE:
        leggi(cliente, pagina)
    assert leggi(cliente, "attivita")["attivita"] == []
    assert leggi(cliente, "forma")["oggi"]["ctl"] is None
    assert leggi(cliente, "zone")["polarizzazione"] is None
    assert cliente.get("/api/attivita/1").status_code == 404


def test_attivita_senza_alcun_dato(cliente):
    with archivio.database() as db:
        db.execute("INSERT INTO attivita VALUES (1, NULL, '{}', 'x')")
        db.execute("INSERT INTO attivita VALUES (2, '2026-03-30 10:00:00', '{\"distance\": 0, \"duration\": null, \"activityType\": null}', 'x')")
        db.execute("INSERT INTO tracce VALUES (2, 'ok', ?, 'x')", (b"rovinata",))
    for pagina in PAGINE:
        leggi(cliente, pagina)
    assert leggi(cliente, "attivita/1")["precedente"] is None
    r = leggi(cliente, "attivita/2")
    assert r["distanza_m"] is None and r["carico"] is None and r["zone_fc"] is None and r["km"] == []
    assert leggi(cliente, "riepiloghi")["periodi"][-1]["carico"] is None


def test_record_e_progressione(cliente):
    archivio.salva_profilo("zone_fc", ZONE)
    for codice, giorno, v in ((1, "2026-03-01", 3.0), (2, "2026-03-10", 4.0), (3, "2026-03-20", 3.5)):
        aggiungi(codice, giorno, corsa(v=v))
    aggiungi(4, "2026-03-21", corsa(v=5.5), tipo="treadmill_running")
    km = next(r for r in leggi(cliente, "record")["corsa"] if r["distanza_m"] == 1000)
    assert km["tempo_s"] == 250 and km["attivita_id"] == 2
    assert [x["attivita_id"] for x in km["storia"]] == [1, 2]
    assert {r["id"]: r["record"] for r in leggi(cliente, "attivita")["attivita"]} == {1: False, 2: True, 3: False, 4: False}
    d = leggi(cliente, "attivita/3")
    assert next(m for m in d["migliori"] if m["distanza_m"] == 1000)["posizione"] == 2
    assert (d["precedente"], d["successiva"]) == (2, 4)
    assert d["zone_fc"][2]["secondi"] == 1200


def test_forma_e_copertura(cliente):
    archivio.salva_profilo("zone_fc", ZONE)
    aggiungi(1, "2026-03-30", averageHR=170, duration=3600)
    aggiungi(2, "2026-03-31", duration=3600)
    f = leggi(cliente, "forma")
    assert f["copertura"] == {"con_carico": 1, "totali": 2}
    assert [g["carico"] for g in f["giorni"]] == [100, None]
    assert f["giorni"][0]["ctl"] == 2.4 and f["giorni"][0]["atl"] == 14.3
    assert f["oggi"]["tsb"] == -11.9 and len(f["proiezione"]) == 14


def test_cache_soglie_e_tracce_nuove(cliente):
    archivio.salva_profilo("zone_fc", ZONE)
    aggiungi(1, "2026-03-30", corsa(3600, fc=170))
    assert leggi(cliente, "attivita")["attivita"][0]["carico"] == 100
    with archivio.database() as db:
        salvato = db.execute("SELECT dati FROM calcoli").fetchone()[0]
    archivio.salva_profilo("zone_fc", [{**ZONE[0], "lactateThresholdHeartRateUsed": 180}])
    assert leggi(cliente, "attivita")["attivita"][0]["carico"] < 100
    with archivio.database() as db:
        assert db.execute("SELECT dati FROM calcoli").fetchone()[0] == salvato
        db.execute("UPDATE tracce SET dati = ?", (archivio.impacca({"flussi": corsa(3600, v=5, fc=180)}),))
    assert leggi(cliente, "attivita")["attivita"][0]["carico"] == 100
    assert leggi(cliente, "record")["corsa"][1]["tempo_s"] == 200


def test_percorsi_ripetuti(cliente):
    aggiungi(1, "2026-03-01", corsa(rumore=4, seme=1))
    aggiungi(2, "2026-03-02", corsa(rumore=4, seme=2))
    aggiungi(3, "2026-03-03", corsa(rumore=4, seme=3, inverti=True))
    aggiungi(4, "2026-03-04", corsa(secondi=2400))
    aggiungi(5, "2026-03-05", corsa(), tipo="cycling")
    p = leggi(cliente, "percorsi")["percorsi"]
    assert len(p) == 1 and [u["id"] for u in p[0]["uscite"]] == [1, 2, 3]
    assert leggi(cliente, "attivita/2")["percorso"] == {"id": 1, "nome": "Uscita 1", "n": 3}
    assert leggi(cliente, "attivita/4")["percorso"] is None


def test_riepiloghi_con_settimane_vuote(cliente):
    aggiungi(1, "2026-03-11", corsa())
    aggiungi(2, "2026-03-30", corsa())
    r = leggi(cliente, "riepiloghi?periodo=settimana&sport=corsa")
    assert [p["n"] for p in r["periodi"]] == [1, 0, 0, 1]
    assert r["periodi"][0]["inizio"] == "2026-03-09" and r["periodi"][1]["distanza_m"] == 0
    assert r["confronto"]["attuale"]["distanza_m"] == 4800 and r["confronto"]["giorni"] == 2


def test_recupero(cliente):
    with archivio.database() as db:
        for i in range(35):
            g = (OGGI - timedelta(days=i)).isoformat()
            db.execute("INSERT INTO salute VALUES (?,?,?,'x')", (g, "giornaliero", json.dumps(
                {"heartRate": {"restingValue": 50 if i < 7 else 54}, "stress": {"avgLevel": -1}, "movement": None})))
        db.execute("INSERT INTO salute VALUES (?,?,?,'x')", (OGGI.isoformat(), "peso", '{"weight": 62500}'))
    r = leggi(cliente, "recupero?giorni=10")
    assert len(r["giorni"]) == 10 and r["giorni"][-1]["peso_kg"] == 62.5 and r["giorni"][-1]["stress"] is None
    assert r["medie"]["fc_riposo"] == {"ultimi7": 50, "precedenti28": 54}


def test_piani(cliente):
    aggiungi(1, "2026-03-30", corsa())
    creato = cliente.post("/api/pianificati", json={"data": "2026-03-30", "sport": "corsa", "titolo": " Fondo ", "distanza_m": 5000}).json
    cliente.post("/api/pianificati", json={"data": "2026-03-30", "sport": "bici", "titolo": "Giro"})
    piani = leggi(cliente, "calendario?da=2026-03-30&a=2026-03-31")["pianificati"]
    assert [(p["titolo"], p["svolta_id"]) for p in piani] == [("Fondo", 1), ("Giro", None)]
    assert cliente.delete(f"/api/pianificati/{creato['id']}").status_code == 200
    assert cliente.delete(f"/api/pianificati/{creato['id']}").status_code == 404


def test_obiettivi(cliente):
    aggiungi(1, "2026-03-30", corsa())
    cliente.post("/api/obiettivi", json={"sport": "corsa", "metrica": "distanza_m", "periodo": "mese", "valore": 10000})
    o = leggi(cliente, "obiettivi")["obiettivi"][0]
    assert o["attuale"] == 4800 and o["quota_tempo"] == 1


@pytest.mark.parametrize("percorso, corpo", [
    ("pianificati", {}), ("pianificati", []), ("pianificati", {"data": "2026-02-30", "sport": "corsa", "titolo": "x"}),
    ("pianificati", {"data": "2026-02-20", "sport": "volo", "titolo": "x"}), ("pianificati", {"data": "2026-02-20", "sport": ["corsa"], "titolo": "x"}),
    ("pianificati", {"data": "2026-02-20", "sport": "corsa", "titolo": "x", "durata_s": -1}),
    ("obiettivi", {"sport": "corsa", "metrica": "distanza_m", "periodo": "mese", "valore": "molto"}),
    ("obiettivi", {"sport": "corsa", "metrica": "uscite", "periodo": "mese", "valore": 1.5}),
])
def test_scritture_non_valide(cliente, percorso, corpo):
    r = cliente.post(f"/api/{percorso}", json=corpo)
    assert r.status_code == 400 and r.json["errore"]


@pytest.mark.parametrize("percorso", ["zone?giorni=0", "zone?giorni=x", "riepiloghi?periodo=ora", "mappa_calore?sport=volo", "calendario?da=ieri"])
def test_letture_non_valide(cliente, percorso):
    assert cliente.get(f"/api/{percorso}").status_code == 400
