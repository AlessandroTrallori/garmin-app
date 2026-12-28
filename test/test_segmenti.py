"""Prove dei segmenti con percorsi sintetici: gli orari veri ai traguardi sono noti."""

import json
import math
import random
import statistics
import sys
import threading
from bisect import bisect_left
from pathlib import Path

import pytest
from flask import Flask, jsonify

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import api_analisi
import api_segmenti
import archivio
import segmenti

LAT, LNG = 41.9, 12.5
KY = 111_195
KX = KY * math.cos(math.radians(LAT))
RETTILINEO = [(0, 0), (3000, 0)]
QUADRATO = [(0, 0), (1000, 0), (1000, 600), (0, 600), (0, 0)]


def strada(vertici):
    """Punti ogni 2 m su una spezzata con gli angoli smussati, e metri dall'inizio."""
    punti = [vertici[0]]
    for a, b in zip(vertici, vertici[1:]):
        n = round(math.dist(a, b) / 2)
        punti += [(a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n) for k in range(1, n + 1)]
    for _ in range(6):
        punti = [punti[0], *(((a[0] + 2 * b[0] + c[0]) / 4, (a[1] + 2 * b[1] + c[1]) / 4) for a, b, c in zip(punti, punti[1:], punti[2:])), punti[-1]]
    metri = [0.0]
    for a, b in zip(punti, punti[1:]):
        metri.append(metri[-1] + math.dist(a, b))
    return punti, metri


class Uscita:
    """Una traccia con velocità variabile, errore GPS correlato nel tempo, soste e buchi."""

    def __init__(self, vertici, seme=0, v=3.2, ogni=1, errore=3.0, soste=(), buchi=(), quota=None):
        caso, (punti, self.metri) = random.Random(seme), strada(vertici)
        self.ore, ritmo = [0.0], 0.0
        for a, b in zip(self.metri, self.metri[1:]):
            ritmo = 0.995 * ritmo + caso.gauss(0, 0.01)
            self.ore.append(self.ore[-1] + (b - a) / (v * max(0.4, 1 + ritmo)) + sum(s for m, s in soste if a < m <= b))
        f = {k: [] for k in ("t", "dist", "lat", "lng", "quota", "fc", "potenza")}
        ex = ey = t = 0.0
        while t <= self.ore[-1]:
            j = min(len(punti) - 1, max(1, bisect_left(self.ore, t)))
            q = (t - self.ore[j - 1]) / (self.ore[j] - self.ore[j - 1])
            m, x, y = (p + q * (r - p) for p, r in ((self.metri[j - 1], self.metri[j]), (punti[j - 1][0], punti[j][0]), (punti[j - 1][1], punti[j][1])))
            resta = math.exp(-ogni / 20)
            ex, ey = (resta * e + caso.gauss(0, errore * math.sqrt(1 - resta**2)) for e in (ex, ey))
            perso = any(a <= m <= b for a, b in buchi)
            for k, valore in (("t", round(t, 1)), ("dist", round(m, 1)), ("lat", None if perso else LAT + (y + ey) / KY), ("lng", None if perso else LNG + (x + ex) / KX),
                              ("quota", quota(m) if quota else 50.0), ("fc", 150), ("potenza", 200)):
                f[k].append(valore)
            t += ogni
        self.flussi = f

    def ora(self, m):
        j = bisect_left(self.metri, m)
        return self.ore[j - 1] + (self.ore[j] - self.ore[j - 1]) * (m - self.metri[j - 1]) / (self.metri[j] - self.metri[j - 1])

    def tra(self, da, a):
        return self.ora(a) - self.ora(da)


def cerca(origine, da, a, uscita, sport="corsa"):
    dati = segmenti.riferimento(origine.flussi, da, a, sport)
    return segmenti.Ricerca(dati, sport).trova(segmenti.Traccia(uscita.flussi))


# --- Precisione e casi difficili ------------------------------------------------------

@pytest.mark.parametrize("sport, v, ogni, tetto", [("corsa", 3.2, 1, 1.5), ("corsa", 3.2, 6, 1.8), ("bici", 8, 1, 1.0), ("bici", 8, 10, 1.2)])
def test_tempo_preciso_con_rumore(sport, v, ogni, tetto):
    errori = []
    for seme in range(30):
        p = cerca(Uscita(QUADRATO, seme, v, ogni), 400, 2600, u := Uscita(QUADRATO, seme + 500, v * 1.1, ogni), sport)
        assert len(p) == 1
        errori.append(abs(p[0]["tempo_s"] - u.tra(400, 2600)))
    assert statistics.median(errori) < tetto


def test_senza_rumore_tempo_quasi_esatto():
    o, u = Uscita(QUADRATO, 1, errore=0), Uscita(QUADRATO, 2, 4.0, 5, errore=0)
    (p,) = cerca(o, 300, 1500, u)
    assert p["tempo_s"] == pytest.approx(u.tra(300, 1500), abs=0.4)
    assert (p["da_m"], p["a_m"]) == (pytest.approx(300, abs=2), pytest.approx(1500, abs=2))
    assert (p["fc_media"], p["potenza_w"]) == (150, 200)


@pytest.mark.parametrize("seme", range(4))
def test_piu_giri_nella_stessa_uscita(seme):
    giri = [*QUADRATO, *QUADRATO[1:], *QUADRATO[1:]]
    o = Uscita(giri, seme)
    lungo = o.metri[-1] / 3
    p = cerca(o, 400, 1300, u := Uscita(giri, seme + 50))
    assert len(p) == 3
    for k, x in enumerate(p):
        assert x["tempo_s"] == pytest.approx(u.tra(400 + k * lungo, 1300 + k * lungo), abs=8)
    # Anello completo: inizio e fine coincidono.
    p = cerca(o, 300, 300 + lungo, u)
    assert len(p) == 2
    assert p[0]["tempo_s"] == pytest.approx(u.tra(300, 300 + lungo), abs=8)


def test_verso_opposto_escluso():
    o, vertici = Uscita(RETTILINEO, 1), [(0, 0), (3000, 0), (0, 0)]
    assert cerca(o, 500, 1500, Uscita([(3000, 0), (0, 0)], 2)) == []
    (p,) = cerca(o, 500, 1500, Uscita(vertici, 3))
    assert p["da_m"] == pytest.approx(500, abs=20)


@pytest.mark.parametrize("seme", range(6))
def test_tratto_che_comprende_l_inversione(seme):
    vertici = [(0, 0), (3000, 0), (0, 0)]
    (p,) = cerca(Uscita(vertici, seme), 2400, 3700, u := Uscita(vertici, seme + 50))
    assert p["tempo_s"] == pytest.approx(u.tra(2400, 3700), abs=8)


@pytest.mark.parametrize("altra", [
    [(0, 45), (3000, 45)],  # strada parallela
    [(0, 0), (800, 0), (800, 45), (1500, 45), (1500, 0), (3000, 0)],  # parallela solo in mezzo
    [(0, 0), (1000, 0), (1000, 100), (1200, 100), (1200, 0), (3000, 0)],  # giro dell'isolato
    [(700, 0), (3000, 0)],  # partenza già dentro il tratto
    [(0, 0), (1900, 0)],  # finita prima dell'arrivo
])
@pytest.mark.parametrize("seme", range(3))
def test_passaggi_non_validi(altra, seme):
    assert cerca(Uscita(RETTILINEO, seme), 500, 2000, Uscita(altra, seme + 50)) == []


def test_scorciatoia_e_tratto_che_si_incrocia():
    otto = [(0, 0), (1000, 0), (1000, 500), (500, 500), (500, -500), (1500, -500)]
    o = Uscita(otto, 1)
    assert len(cerca(o, 200, 3200, Uscita(otto, 2))) == 1
    assert cerca(o, 200, 3200, Uscita([(0, 0), (500, 0), (500, -500), (1500, -500)], 3)) == []


def test_soste_dentro_contano_sui_traguardi_no():
    o = Uscita(RETTILINEO, 1)
    (p,) = cerca(o, 400, 2000, u := Uscita(RETTILINEO, 2, soste=[(1000, 300)]))
    assert p["tempo_s"] == pytest.approx(u.tra(400, 2000), abs=6)
    for dove in (395, 2005):
        (p,) = cerca(o, 400, 2000, u := Uscita(RETTILINEO, 3, soste=[(dove, 200)]))
        assert p["tempo_s"] < 560


def test_buchi_del_gps():
    o = Uscita(QUADRATO, 1)
    (p,) = cerca(o, 300, 2300, u := Uscita(QUADRATO, 2, buchi=[(1100, 1300)]))
    assert p["tempo_s"] == pytest.approx(u.tra(300, 2300), abs=6)
    assert cerca(o, 300, 2300, Uscita(QUADRATO, 3, buchi=[(900, 1700)])) == []
    assert cerca(o, 300, 2300, Uscita(QUADRATO, 4, buchi=[(200, 450)])) == []


def test_punti_isolati_impazziti():
    u = Uscita(QUADRATO, 5)
    for i in range(50, len(u.flussi["t"]) - 1, 90):
        u.flussi["lat"][i] += 0.004
    u.flussi["lat"][20], u.flussi["lng"][21] = 0, None
    assert len(cerca(Uscita(QUADRATO, 6), 300, 2300, u)) == 1


def test_senza_flusso_distanza():
    o, u = Uscita(QUADRATO, 1, errore=0.5, ogni=4), Uscita(QUADRATO, 2, errore=0.5, ogni=4)
    del o.flussi["dist"], u.flussi["dist"]
    (p,) = cerca(o, 400, 1500, u)
    assert p["tempo_s"] == pytest.approx(u.tra(400, 1500), abs=8)


def test_messaggi_per_i_tratti_inadatti():
    f = Uscita(RETTILINEO, 1).flussi
    casi = [
        (f, 500, 650, "corsa", "almeno 200 m"), (f, 500, 800, "bici", "almeno 400 m in bici"), (f, 0, 210, "corsa", "primi e gli ultimi 30 m"),
        ({"t": [0, 1, 2]}, 0, 500, "corsa", "non ha un percorso GPS"), (Uscita(RETTILINEO, 1, buchi=[(900, 1500)]).flussi, 500, 2000, "corsa", "si è interrotto"),
    ]
    for flussi, da, a, sport, testo in casi:
        with pytest.raises(archivio.ErroreApp, match=testo):
            segmenti.riferimento(flussi, da, a, sport)


def test_quota_pendenza_e_salite():
    def colle(m):
        return 100 + max(0, min(1000, m - 800)) * 0.06

    u = Uscita(RETTILINEO, 1, quota=colle)
    r = segmenti.riferimento(u.flussi, 800, 1800, "corsa")
    assert r["pendenza"] == pytest.approx(6, abs=0.3) and r["dislivello_m"] == pytest.approx(60, abs=3)
    (s,) = segmenti.salite(u.flussi, "corsa")
    assert (s["da_m"], s["a_m"]) == (pytest.approx(800, abs=60), pytest.approx(1800, abs=60))
    assert segmenti.salite(Uscita(RETTILINEO, 1).flussi, "corsa") == []
    senza = {k: v for k, v in u.flussi.items() if k != "quota"}
    r = segmenti.riferimento(senza, 800, 1800, "corsa")
    assert (r["pendenza"], r["dislivello_m"], r["quota"]) == (None, None, [])


def test_dislivello_ignora_il_rumore():
    assert segmenti.salita([10, 10.4, 10, 10.5, 10.1]) == 0
    assert segmenti.salita([10, 20, 15, 25]) == 20
    assert segmenti.salita([25, 10]) == 0


# --- API -------------------------------------------------------------------------------

@pytest.fixture
def cliente(tmp_path, monkeypatch):
    monkeypatch.setattr(archivio, "DATI", tmp_path)
    monkeypatch.setattr(archivio, "FILE_DB", tmp_path / "garmin.db")
    monkeypatch.setattr(api_analisi, "ATTESA_CALCOLI", 30)
    monkeypatch.setattr(api_segmenti, "ATTESA", 30)
    archivio.prepara()
    app = Flask(__name__)
    app.register_blueprint(api_segmenti.api, url_prefix="/api")
    app.register_error_handler(archivio.ErroreApp, lambda e: (jsonify(errore=str(e)), 400))
    return app.test_client()


def aggiungi(codice, uscita, giorno, tipo="running"):
    dati = {"activityName": f"Uscita {codice}", "activityType": {"typeKey": tipo}, "startTimeLocal": f"{giorno} 08:00:00", "distance": uscita.metri[-1], "duration": uscita.ore[-1]}
    with archivio.database() as db:
        db.execute("INSERT OR REPLACE INTO attivita VALUES (?,?,?,?)", (codice, f"{giorno} 08:00:00", json.dumps(dati), "x"))
        db.execute("INSERT OR REPLACE INTO tracce VALUES (?, 'ok', ?, 'x')", (codice, archivio.impacca({"flussi": uscita.flussi})))


def righe(tabella):
    with archivio.database() as db:
        return db.execute(f"SELECT COUNT(*) FROM {tabella}").fetchone()[0]


TRATTO = {"attivita_id": 1, "da_m": 400, "a_m": 1600}


def test_ciclo_completo(cliente):
    assert cliente.get("/api/segmenti").json == {"segmenti": [], "in_calcolo": 0}
    assert cliente.get("/api/segmenti/suggeriti").json == {"suggeriti": [], "in_calcolo": 0}
    aggiungi(1, Uscita(QUADRATO, 1), "2026-01-01")
    aggiungi(2, Uscita(QUADRATO, 2, 3.6), "2026-01-05")
    aggiungi(3, Uscita(QUADRATO, 3, 8), "2026-01-06", "road_biking")
    aggiungi(4, Uscita(QUADRATO[::-1], 4), "2026-01-07")

    a = cliente.post("/api/segmenti/anteprima", json=TRATTO).json
    assert [p["attivita_id"] for p in a["passaggi"]] == [2, 1] and a["id"] is None and righe("segmenti") == 0
    codice = cliente.post("/api/segmenti", json={**TRATTO, "nome": "  Il  viale "}).json["id"]
    assert "già" in cliente.post("/api/segmenti", json={**TRATTO, "nome": "Altro"}).json["errore"]
    (s,) = cliente.get("/api/segmenti").json["segmenti"]
    assert s["nome"] == "Il viale" and s["n"] == 2 and s["migliore"]["attivita_id"] == 2 and s["ultimo"]["posizione"] == 1 and s["ultimo"]["distacco_s"] == 0

    # Un'attività nuova si aggancia da sola.
    aggiungi(5, Uscita(QUADRATO, 5, 3.0), "2026-01-09")
    d = cliente.get(f"/api/segmenti/{codice}").json
    assert [p["posizione"] for p in d["passaggi"]] == [1, 2, 3] and d["ultimo"]["attivita_id"] == 5 and d["ultimo"]["distacco_s"] > 0
    qui = cliente.get("/api/segmenti?attivita=5").json["segmenti"][0]["qui"]
    assert qui[0]["posizione"] == 3 and qui[0]["fine_s"] - qui[0]["inizio_s"] == pytest.approx(qui[0]["tempo_s"], abs=0.11)
    assert cliente.get("/api/segmenti?attivita=3").json["segmenti"] == []

    # Traccia cambiata: il passaggio si ricalcola. Attività tolta: sparisce.
    aggiungi(5, Uscita(QUADRATO, 5, 4.5), "2026-01-09")
    assert cliente.get(f"/api/segmenti/{codice}").json["migliore"]["attivita_id"] == 5
    with archivio.database() as db:
        db.execute("DELETE FROM attivita WHERE id = 5")
        db.execute("DELETE FROM tracce WHERE id = 5")
    assert cliente.get(f"/api/segmenti/{codice}").json["n"] == 2
    assert righe("passaggi") == 3  # anche l'uscita al contrario è stata controllata

    assert cliente.patch(f"/api/segmenti/{codice}", json={"nome": "Viale"}).json["nome"] == "Viale"
    assert cliente.delete(f"/api/segmenti/{codice}").json["ok"]
    assert righe("segmenti") == righe("passaggi") == 0
    assert cliente.get(f"/api/segmenti/{codice}").status_code == 404
    torna = cliente.post("/api/segmenti", json={**TRATTO, "nome": "Viale", "ripristina": codice}).json
    assert torna == {"id": codice, "nome": "Viale"}
    assert cliente.get(f"/api/segmenti/{codice}").json["n"] == 2


def test_richieste_sbagliate(cliente):
    aggiungi(1, Uscita(QUADRATO, 1), "2026-01-01")
    with archivio.database() as db:
        db.execute("INSERT INTO attivita VALUES (9, '2026-01-02', '{\"activityType\":{\"typeKey\":\"running\"},\"startTimeLocal\":\"2026-01-02 08:00:00\"}', 'x')")
    for corpo in ({}, {**TRATTO, "da_m": "x"}, {**TRATTO, "a_m": 100}, {**TRATTO, "attivita_id": 77}, {**TRATTO, "attivita_id": 9}, {**TRATTO, "attivita_id": True}, {**TRATTO, "da_m": -5},
                  {**TRATTO, "a_m": 450}, {**TRATTO, "da_m": float("nan")}):
        r = cliente.post("/api/segmenti/anteprima", json=corpo)
        assert r.status_code == 400 and r.json["errore"], corpo
    for nome in (None, "", "   ", "x" * 81, 5):
        assert cliente.post("/api/segmenti", json={**TRATTO, "nome": nome}).status_code == 400
    assert cliente.get("/api/segmenti?attivita=x").status_code == 400
    for metodo in ("get", "delete"):
        assert getattr(cliente, metodo)("/api/segmenti/99").status_code == 404
    assert cliente.patch("/api/segmenti/99", json={"nome": "a"}).status_code == 404


def test_bici_elettrica_a_parte(cliente):
    aggiungi(1, Uscita(QUADRATO, 1, 7), "2026-01-01", "road_biking")
    aggiungi(2, Uscita(QUADRATO, 2, 9), "2026-01-02", "e_bike_fitness")
    assert cliente.post("/api/segmenti/anteprima", json=TRATTO).json["n"] == 1


def test_traccia_rovinata_non_blocca(cliente):
    aggiungi(1, Uscita(QUADRATO, 1), "2026-01-01")
    cliente.post("/api/segmenti", json={**TRATTO, "nome": "a"})
    aggiungi(2, Uscita(QUADRATO, 2), "2026-01-02")
    api_analisi.storico(30)
    with archivio.database() as db:
        lungo = db.execute("SELECT length(dati) FROM tracce WHERE id = 2").fetchone()[0]
        db.execute("UPDATE tracce SET dati = ? WHERE id = 2", (b"x" * lungo,))
    r = cliente.get("/api/segmenti")
    assert r.status_code == 200 and r.json["segmenti"][0]["n"] == 1 and r.json["in_calcolo"] == 0


def test_tempo_scaduto_dichiara_quanto_manca(cliente, monkeypatch):
    for i in range(1, 6):
        aggiungi(i, Uscita(QUADRATO, i), f"2026-01-0{i}")
    cliente.post("/api/segmenti", json={**TRATTO, "nome": "a"})
    for i in range(6, 9):
        aggiungi(i, Uscita(QUADRATO, i), f"2026-01-0{i}")
    api_analisi.storico(30)
    monkeypatch.setattr(api_segmenti, "ATTESA", 0)
    assert cliente.get("/api/segmenti").json["in_calcolo"] > 0
    monkeypatch.setattr(api_segmenti, "ATTESA", 30)
    r = cliente.get("/api/segmenti").json
    assert r["in_calcolo"] == 0 and r["segmenti"][0]["n"] == 8


def test_suggerimenti_senza_doppioni(cliente):
    def colle(m):
        return 100 + max(0, min(1000, m - 800)) * 0.06

    for i in range(1, 5):
        aggiungi(i, Uscita([(0, 0), (8000, 0)], i, quota=colle), f"2026-01-0{i}")
    voci = cliente.get("/api/segmenti/suggeriti").json["suggeriti"]
    assert {v["n"] for v in voci} == {4} and len(voci) == 2
    colline = [v for v in voci if v["pendenza"] > 4]
    assert len(colline) == 1
    for i, a in enumerate(voci):
        for b in voci[i + 1:]:
            assert a["a_m"] <= b["da_m"] + 700 or b["a_m"] <= a["da_m"] + 700
    s = colline[0]
    cliente.post("/api/segmenti", json={k: s[k] for k in ("nome", "attivita_id", "da_m", "a_m")})
    assert all(v["pendenza"] < 4 for v in cliente.get("/api/segmenti/suggeriti").json["suggeriti"])


def test_molti_thread_insieme(cliente):
    for i in range(1, 9):
        aggiungi(i, Uscita(QUADRATO, i, ogni=3), f"2026-01-0{i}")
    codice = cliente.post("/api/segmenti", json={**TRATTO, "nome": "a"}).json["id"]
    errori, app = [], cliente.application

    def lavora(k):
        c = app.test_client()
        try:
            for giro in range(6):
                if k == 0:  # come la sincronizzazione
                    aggiungi(20 + giro, Uscita(QUADRATO, 20 + giro, ogni=5), f"2026-02-0{giro + 1}")
                elif k == 1:
                    altro = c.post("/api/segmenti", json={"nome": "b", "attivita_id": 1, "da_m": 500 + 20 * giro, "a_m": 1500}).json["id"]
                    assert c.delete(f"/api/segmenti/{altro}").status_code == 200
                else:
                    r = c.get(["/api/segmenti", f"/api/segmenti/{codice}", "/api/segmenti/suggeriti"][(k + giro) % 3])
                    assert r.status_code == 200, r.json
        except Exception as e:
            errori.append(repr(e))

    fili = [threading.Thread(target=lavora, args=(k,)) for k in range(8)]
    for f in fili:
        f.start()
    for f in fili:
        f.join()
    assert not errori
    assert cliente.get(f"/api/segmenti/{codice}").json["n"] == 14
    with archivio.database() as db:
        assert {r[0] for r in db.execute("SELECT DISTINCT segmento_id FROM passaggi")} == {codice}


def test_spiegazione_completa():
    assert set(api_segmenti.SPIEGAZIONI["segmenti"]) == {"titolo", "breve", "formula", "dati", "limiti"}
