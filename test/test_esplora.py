"""Prove di «Esplora nuovi percorsi» su una città finta: nessun accesso a internet."""

import json
import math
import random
import sys
import time
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

import pytest
from flask import Flask, jsonify

RADICE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RADICE), str(RADICE / "strumenti")]
import api_analisi
import api_esplora
import archivio
import esplora
import mappa_finta
import strade

CASA = (12.4964, 41.9028)
MINORE_ = (strade.MINORE, strade.PAVIMENTATO, 0)


@pytest.fixture
def mappa(monkeypatch, tmp_path):
    monkeypatch.setattr(strade, "_scarica", mappa_finta.scarica)
    monkeypatch.setattr(archivio, "DATI", tmp_path)
    monkeypatch.setattr(strade, "_indirizzo", None)


@pytest.fixture
def citta(mappa):
    return strade.zona(*CASA, 4500, False)


def ricerca(citta, attivita="corsa", usati=None, **altro):
    rete, quote = citta
    return esplora.Ricerca(rete, quote, attivita, usati or [0] * len(rete.metri), CASA, **altro)


def cerca(ric, filtri=None, metri=6000, basi=(), evitare=(), pesi=None, seme=1):
    metro = esplora.Metro(ric.attivita, esplora.abitudini([], ric.attivita))
    return esplora.cerca(ric, metro, filtri or {}, metri, 10, pesi or {}, list(basi), list(evitare), random.Random(seme))


# --- Riquadri e rete

def test_coordinate_avanti_e_indietro():
    x, y = strade.unita(*CASA)
    assert strade.gradi(x, y) == pytest.approx(CASA, abs=1e-9)
    x2, _ = strade.unita(CASA[0] + 0.01, CASA[1])
    assert (x2 - x) * strade.metri_unita(y) == pytest.approx(0.01 * 111_320 * math.cos(math.radians(CASA[1])), rel=0.002)


def test_lettura_riquadro():
    b = mappa_finta.riquadro({"transportation": [({"class": "path", "oneway": -1}, 2, [(0, 0), (10, -5), (4096, 7)])], "building": [({"a": 1}, 3, [(0, 0), (5, 0), (5, 5), (0, 0)])]})
    letti = strade.leggi_riquadro(b, {"transportation"})
    assert letti == {"transportation": [({"class": "path", "oneway": -1}, [[(0, 0), (10, -5), (4096, 7)]])]}


def test_riquadro_rovinato():
    with pytest.raises((ValueError, IndexError)):
        strade.leggi_riquadro(b"\x1a\xff\x01\x0a", {"transportation"})


def test_ritaglio():
    assert strade._ritaglia([(-10, 5), (10, 5)], 100) == [[(0, 5), (10, 5)]]
    assert strade._ritaglia([(10, 10), (150, 10), (150, 20), (10, 20)], 100) == [[(10, 10), (100, 10)], [(100, 20), (10, 20)]]
    assert strade._ritaglia([(-10, -10), (-5, -5)], 100) == []


def test_incrocio_senza_vertice_comune():
    tratti = strade.annoda([([(0, 50), (100, 50)], 0, MINORE_), ([(50, 0), (50, 100)], 0, MINORE_)])
    assert len(tratti) == 4 and all((50, 50) in (p[0], p[-1]) for p, _ in tratti)


def test_innesto_a_t_impreciso():
    tratti = strade.annoda([([(0, 50), (100, 50)], 0, MINORE_), ([(50, 52), (50, 100)], 0, MINORE_)])
    assert len(tratti) == 3


def test_ponte_non_si_collega_sotto():
    ponte = ([(50, 0), (50, 100)], ("bridge", 1), (strade.MINORE, 1, strade.PONTE))
    tratti = strade.annoda([([(0, 50), (100, 50)], (None, 0), MINORE_), ponte, ([(50, 100), (50, 200)], (None, 0), MINORE_)])
    assert len(tratti) == 3  # il ponte tocca solo la strada che continua


@pytest.mark.parametrize("p, atteso", [
    ({"class": "motorway"}, None), ({"class": "service", "service": "driveway"}, None), ({"class": "minor", "access": "no"}, None),
    ({"class": "path", "subclass": "corridor"}, None), ({"class": "rail"}, None),
    ({"class": "path", "subclass": "footway", "bicycle": "designated"}, strade.BICI_SI), ({"class": "track", "foot": "no"}, strade.NO_PIEDI),
    ({"class": "minor", "access": "no", "foot": "yes"}, strade.NO_BICI),
])
def test_accessi(p, atteso):
    esito = strade._attributi(p)
    assert esito is None if atteso is None else esito[2] == atteso


def test_rete_cucita_tra_riquadri(citta):
    rete, _ = citta
    ric = ricerca(citta)
    assert len(ric.lontananza) > 0.9 * sum(bool(v) for v in rete.vicini)
    assert all(len(v) != 1 for v in rete.vicini)
    assert not any(n == "Via driveway" for n in rete.nome)


def test_quote(citta):
    _, quote = citta
    x, y = strade.unita(*CASA)
    assert quote(x, y) == pytest.approx(mappa_finta.altezza(x, y), abs=1)


def test_senso_unico():
    pezzo = {"tratti": [[[0, 0, 100, 0], strade.MINORE, 1, strade.SENSO_UNICO, 0, 0, 0, None], [[100, 0, 100, 100, 0, 0], strade.MINORE, 1, 0, 0, 0, 0, None]], "nomi": [], "luoghi": []}
    piedi, bici = (strade.componi({(0, 8000): pezzo}, b) for b in (False, True))
    assert sorted(len(v) for v in piedi.vicini) == [2, 2] and sorted(len(v) for v in bici.vicini) == [1, 2]


def test_riquadri_salvati_una_volta(mappa, monkeypatch):
    richieste = []
    monkeypatch.setattr(strade, "_scarica", lambda s, i: richieste.append(i) or mappa_finta.scarica(s, i))
    strade.riquadri("strade", [(8760, 6088)])
    strade.riquadri("strade", [(8760, 6088)])
    assert len(richieste) == 2  # indice e riquadro


def test_senza_rete_usa_la_mappa_vecchia(mappa, monkeypatch):
    strade.riquadri("strade", [(8760, 6088)])
    monkeypatch.setattr(strade, "SCADENZA", -1)

    def niente(*_):
        raise archivio.ErroreApp(strade.SENZA_RETE)
    monkeypatch.setattr(strade, "_scarica", niente)
    monkeypatch.setattr(strade, "_indirizzo", None)
    assert strade.riquadri("strade", [(8760, 6088)])
    with pytest.raises(archivio.ErroreApp):
        strade.riquadri("strade", [(8760, 6088), (8761, 6088)])


# --- Ricerca

def test_proposte_diverse_e_della_lunghezza_giusta(citta):
    ric = ricerca(citta)
    scelte, _ = cerca(ric)
    assert len(scelte) >= 5 and {"nuovo", "natura", "sfida", "destinazione"} <= {p["tipo"] for p in scelte}
    assert len({p["titolo"] for p in scelte}) == len(scelte)
    for i, p in enumerate(scelte):
        assert all(esplora.somiglianza(p["impronta"], q["impronta"]) < 0.5 for q in scelte[:i])
        if p["tipo"] == "nuovo":
            assert p["distanza_m"] == pytest.approx(6000, rel=0.3)
        if p["forma"] == "anello":
            assert math.dist(p["punti"][0], p["punti"][-1]) < 5


def test_percorso_continuo_e_misura_vera(citta):
    ric = ricerca(citta)
    for p in cerca(ric)[0]:
        salti = [math.dist(a, b) for a, b in zip(p["punti"], p["punti"][1:])]
        assert sum(salti) * ric.u == pytest.approx(p["distanza_m"], rel=0.01)
        nodo = ric.inizio
        for e, j in p["tratti"]:
            assert {nodo, j} == {ric.rete.da[e], ric.rete.a[e]}
            nodo = j


def test_strade_note_evitate(citta):
    rete, _ = citta
    ric = ricerca(citta)
    primo = cerca(ric)[0][0]
    usati = [0] * len(rete.metri)
    for e, _ in primo["tratti"]:
        usati[e] = 5
    for p in cerca(ricerca(citta, usati=usati))[0]:
        if p["tipo"] == "nuovo":
            assert p["nuovo"] > 0.8


def test_zona_vietata(citta):
    x, y = strade.unita(CASA[0] + 0.012, CASA[1])
    ric = ricerca(citta, vietate=[(CASA[0] + 0.012, CASA[1], 500)])
    scelte, _ = cerca(ric)
    assert scelte
    assert all(math.hypot(a - x, b - y) * ric.u > 495 for p in scelte for a, b in esplora.campioni(p["punti"]))


def test_filtri_rispettati(citta):
    filtri = {"distanza_min": 7, "distanza_max": 9, "forma": "anello"}
    scelte, _ = cerca(ricerca(citta), filtri)
    assert scelte and all(7000 <= p["distanza_m"] <= 9000 and p["forma"] == "anello" for p in scelte)
    scelte, _ = cerca(ricerca(citta), {"forma": "linea"})
    assert scelte and all(p["forma"] == "linea" for p in scelte)
    ric = ricerca(citta, terreno="asfalto")
    scelte, info = cerca(ric, {"terreno": "asfalto"})
    assert all(p["terreno"] == "asfalto" for p in scelte) and (scelte or info["scarti"])
    scelte, info = cerca(ricerca(citta), {"dislivello_min": 3000})
    assert not scelte and info["scarti"]["dislivello"] and info["vicino"]


def test_non_si_ripete(citta):
    ric = ricerca(citta)
    prime, _ = cerca(ric, seme=1)
    dopo, _ = cerca(ric, evitare=[(p["impronta"], 0.6) for p in prime], seme=1)
    assert dopo and all(esplora.somiglianza(a["impronta"], b["impronta"]) <= 0.6 for a in dopo for b in prime)


def uscita_da(p, ric):
    punti = [strade.gradi(x, y)[::-1] for x, y in esplora.campioni(p["punti"], 25)]
    caso = random.Random(4)
    punti = [(a + caso.gauss(0, 3) / 111_320, b + caso.gauss(0, 3) / 80_000) for a, b in punti]
    return {"id": 1, "nome": "Giro solito", "linea": [q[::-1] for q in punti], "caselle": esplora.caselle(punti)}


def test_variante_di_un_giro_noto(citta):
    rete, _ = citta
    ric = ricerca(citta)
    base = uscita_da(next(p for p in cerca(ric)[0] if p["tipo"] == "nuovo"), ric)
    usati = esplora.usi(rete, Counter(base["caselle"]))
    varianti = [p for p in cerca(ricerca(citta, usati=usati), basi=[base])[0] if p["tipo"] == "variante"]
    assert varianti
    for p in varianti:
        in_comune = esplora.quota_dentro(p["punti"], base["caselle"])
        assert 0.1 < in_comune < 0.85 and "Giro solito" in p["perche"][0]


def test_traccia_riconosciuta_sulla_mappa(citta):
    """Un'uscita con l'errore del GPS deve risultare quasi tutta già percorsa, e il resto no."""
    rete, _ = citta
    ric = ricerca(citta)
    p = cerca(ric)[0][0]
    usati = esplora.usi(rete, Counter(uscita_da(p, ric)["caselle"]))
    percorsi = {e for e, _ in p["tratti"]}
    assert sum(rete.metri[e] for e in percorsi if usati[e]) > 0.9 * sum(rete.metri[e] for e in percorsi)
    assert sum(rete.metri[e] for e in range(len(usati)) if usati[e] and e not in percorsi) < 0.1 * p["distanza_m"]


# --- Numeri e gusti

def test_salita():
    assert esplora.salita([0, 1, 0, 1, 0]) == 0
    assert esplora.salita([0, 10, 8, 20, 5, 15]) == pytest.approx(30)
    assert esplora.salita([10, 0]) == 0


def test_durata_e_difficolta():
    u = {"distanza_m": 10_000, "durata_s": 3600, "dislivello_m": 100, "partenza": (41.9, 12.5), "arrivo": (41.9, 12.5)}
    ab = esplora.abitudini([u] * 4, "corsa")
    metro = esplora.Metro("corsa", ab)
    assert metro.durata(10_000, 100) == pytest.approx(3600)
    assert [metro.difficolta(m, 0, 0) for m in (5000, 10_800, 18_000, 25_000)] == ["facile", "media", "molto", "molto"]
    assert metro.difficolta(12_000, 0, 1) == "molto" or metro.difficolta(12_000, 0, 1) == "impegnativa"
    assert ab["anelli"] == 1


def test_i_giudizi_spostano_i_gusti():
    ripido = dict.fromkeys(esplora.GUSTI, 0.0) | {"salita": 1.2, "natura": 1.0}
    pesi = esplora.impara([(ripido, 1, None)] * 4)
    assert pesi["salita"] > 0.3 and "più salita" in esplora.racconta_gusti(pesi)
    pesi = esplora.impara([(ripido, -1, "salita")])
    assert pesi["salita"] < -0.3 and pesi["natura"] == 0
    assert esplora.impara([]) == dict.fromkeys(esplora.GUSTI, 0.0)


def test_buco_gps_non_inventa_strada():
    c = esplora.caselle([(41.9, 12.5), (41.92, 12.5)])
    assert len(c) <= 18


# --- API

@pytest.fixture
def client(mappa, monkeypatch, tmp_path):
    monkeypatch.setattr(archivio, "FILE_DB", tmp_path / "garmin.db")
    app = Flask(__name__)
    app.register_blueprint(api_analisi.api, url_prefix="/api")
    app.register_blueprint(api_esplora.api, url_prefix="/api")
    app.register_error_handler(archivio.ErroreApp, lambda e: (jsonify(errore=str(e)), 400))
    archivio.prepara()
    api_esplora._lavoro.update(attiva=False, errore=None, attivita=None)
    yield app.test_client()
    aspetta(app.test_client())


def aspetta(client):
    for _ in range(600):
        if not client.get("/api/esplora/lavoro").json["attiva"]:
            return
        time.sleep(0.05)
    raise AssertionError("ricerca mai finita")


def salva_uscita(codice, punti, giorno="2026-12-01", tipo="running"):
    """Un'uscita salvata come arriva da Garmin, a 3 m/s, dai punti (lng, lat)."""
    f, m = {k: [] for k in ("t", "dist", "lat", "lng", "quota")}, 0.0
    for i, (lng, lat) in enumerate(punti):
        if i:
            m += math.hypot((lng - punti[i - 1][0]) * math.cos(math.radians(lat)), lat - punti[i - 1][1]) * 111_320
        for k, v in zip(f, (round(m / 3, 1), round(m, 1), lat, lng, 100)):
            f[k].append(v)
    d = {"activityId": codice, "activityName": "Giro solito", "activityType": {"typeKey": tipo}, "startTimeLocal": f"{giorno} 07:00:00", "distance": m, "duration": m / 3, "elevationGain": 20}
    with archivio.database() as db:
        db.execute("INSERT OR REPLACE INTO attivita VALUES (?, ?, ?, ?)", (codice, d["startTimeLocal"], json.dumps(d), "x"))
        db.execute("INSERT OR REPLACE INTO tracce VALUES (?, 'ok', ?, ?)", (codice, archivio.impacca({"flussi": f, "giri": []}), "x"))


def quadrato(lato=0.012):
    a, b = CASA
    vertici = [(a, b), (a + lato, b), (a + lato, b + lato), (a, b + lato), (a, b)]
    return [(p[0] + (q[0] - p[0]) * k / 100, p[1] + (q[1] - p[1]) * k / 100) for p, q in zip(vertici, vertici[1:]) for k in range(100)]


def pronto(client, attivita="corsa"):
    client.get(f"/api/esplora?attivita={attivita}")
    aspetta(client)
    return client.get(f"/api/esplora?attivita={attivita}").json


def test_senza_uscite(client):
    d = client.get("/api/esplora").json
    assert d["proposte"] == [] and d["partenza_abituale"] is None and not d["lavoro"]["attiva"]


def test_apertura_con_proposte(client):
    for i in range(3):
        salva_uscita(i + 1, quadrato(), f"2026-12-0{i + 1}")
    d = pronto(client)
    assert d["scelta"] == "corsa" and len(d["proposte"]) >= 4 and d["lavoro"]["errore"] is None
    assert d["abituali"][0]["n"] == 3 and d["ricerca"]["stima"]["origine"] == "uscite"
    assert not {"caratteri", "quote", "impronta"} & d["proposte"][0].keys()
    lotto = [p["id"] for p in d["proposte"]]
    assert [p["id"] for p in client.get("/api/esplora").json["proposte"]] == lotto  # riaprire non cambia le proposte
    t = pronto(client, "trekking")
    assert t["proposte"] and t["ricerca"]["stima"]["origine"] == "generica"


def test_una_nuova_uscita_aggiorna_e_riconosce_il_percorso_fatto(client):
    salva_uscita(1, quadrato())
    d = pronto(client)
    p = next(x for x in d["proposte"] if x["forma"] == "anello")
    fitta = []
    for (a, b), (c, e) in zip(p["linea"], p["linea"][1:]):
        n = max(1, int(math.hypot(c - a, e - b) / 0.0002))
        fitta += [(a + (c - a) * k / n, b + (e - b) * k / n) for k in range(n)]
    salva_uscita(2, fitta, "2099-01-01")
    d2 = pronto(client)
    assert p["id"] in [x["id"] for x in d2["fatti"]] and next(x for x in d2["fatti"] if x["id"] == p["id"])["svolta_id"] == 2
    assert not {x["id"] for x in d["proposte"]} & {x["id"] for x in d2["proposte"]}


def test_preferiti_giudizi_ed_esclusioni(client):
    salva_uscita(1, quadrato())
    a, b, c = pronto(client)["proposte"][:3]
    r = client.patch(f"/api/esplora/proposte/{a['id']}", json={"preferita": True}).json
    assert r["proposta"]["preferita"]
    r = client.patch(f"/api/esplora/proposte/{b['id']}", json={"motivo": "salita"}).json
    assert r["proposta"]["giudizio"] == -1 and "meno salita" in r["gusti"]
    client.patch(f"/api/esplora/proposte/{c['id']}", json={"esclusa": True})
    d = client.get("/api/esplora").json
    assert c["id"] not in [p["id"] for p in d["proposte"]] and d["esclusi"] == 1 and [p["id"] for p in d["preferiti"]] == [a["id"]]
    client.post("/api/esplora/cerca", json={"attivita": "corsa", "filtri": {}})
    aspetta(client)
    d = client.get("/api/esplora").json
    assert [p["id"] for p in d["preferiti"]] == [a["id"]]  # restano anche dopo una nuova ricerca
    esclusa = esplora.caselle([q[::-1] for q in c["linea"]])
    assert all(esplora.quota_dentro([strade.unita(*q) for q in p["linea"]], esclusa) < 0.75 for p in d["proposte"])
    client.delete("/api/esplora/giudizi?attivita=corsa")
    d = client.get("/api/esplora").json
    assert d["esclusi"] == 0 and len(d["preferiti"]) == 1
    for corpo in ({"giudizio": 5}, {"motivo": "boh"}):
        assert client.patch(f"/api/esplora/proposte/{a['id']}", json=corpo).status_code == 400
    assert client.patch("/api/esplora/proposte/99999", json={}).status_code == 404


def test_gpx(client):
    salva_uscita(1, quadrato())
    p = pronto(client)["proposte"][0]
    r = client.get(f"/api/esplora/proposte/{p['id']}.gpx")
    ns = {"g": "http://www.topografix.com/GPX/1/1"}
    punti = [(float(t.get("lon")), float(t.get("lat"))) for t in ET.fromstring(r.data).findall(".//g:trkpt", ns)]
    assert punti == [tuple(q) for q in p["linea"]] and "attachment" in r.headers["Content-Disposition"]
    assert ET.fromstring(r.data).find(".//g:ele", ns) is not None
    rovescio = [(float(t.get("lon")), float(t.get("lat"))) for t in ET.fromstring(client.get(f"/api/esplora/proposte/{p['id']}.gpx?inverso=1").data).findall(".//g:trkpt", ns)]
    assert rovescio == punti[::-1]


def test_confronto_zone_e_strade(client):
    salva_uscita(1, quadrato())
    salva_uscita(2, quadrato(0.02), "2026-12-05")
    p = pronto(client)["proposte"][0]
    c = client.get(f"/api/esplora/proposte/{p['id']}/confronto").json
    assert c["uscita"]["id"] in (1, 2) and 0 <= c["uscita"]["comune"] <= 1 and len(c["scelte"]) == 2
    assert client.get(f"/api/esplora/proposte/{p['id']}/confronto?con=2").json["uscita"]["id"] == 2
    assert client.get(f"/api/esplora/proposte/{p['id']}/confronto?con=77").status_code == 404
    s = client.get("/api/esplora/strade?attivita=corsa").json
    assert s["nuove"] and s["raggio_m"] <= 3000
    z = client.post("/api/esplora/zone", json={"lng": CASA[0] + 0.01, "lat": CASA[1], "raggio_m": 700}).json
    assert client.get("/api/esplora").json["zone"][0]["id"] == z["id"]
    assert client.delete(f"/api/esplora/zone/{z['id']}").status_code == 200
    assert client.delete(f"/api/esplora/zone/{z['id']}").status_code == 404
    assert client.post("/api/esplora/zone", json={"lng": 11, "lat": 44, "raggio_m": 9}).status_code == 400


def test_filtri_e_partenza_scelta(client):
    salva_uscita(1, quadrato())
    pronto(client)
    corpo = {"attivita": "corsa", "filtri": {"durata_max": 45, "forma": "anello"}, "partenza": {"lng": CASA[0] + 0.02, "lat": CASA[1]}}
    assert client.post("/api/esplora/cerca", json=corpo).json["ok"]
    aspetta(client)
    d = client.get("/api/esplora?attivita=corsa").json
    assert d["ricerca"]["filtri"] == corpo["filtri"] and d["ricerca"]["partenza_scelta"] and all(p["durata_s"] <= 2700 for p in d["proposte"])
    for filtri in ({"distanza_min": 9, "distanza_max": 3}, {"distanza_min": "tanto"}, {"difficolta": ["boh"]}, {"terreno": "lava"}):
        assert client.post("/api/esplora/cerca", json={"attivita": "corsa", "filtri": filtri}).status_code == 400
    assert client.post("/api/esplora/cerca", json={"attivita": "volo"}).status_code == 400


def test_senza_internet_lo_dice(client, monkeypatch):
    salva_uscita(1, quadrato())

    def niente(*_):
        raise archivio.ErroreApp(strade.SENZA_RETE)
    monkeypatch.setattr(strade, "_scarica", niente)
    strade._reti.clear()
    d = pronto(client)
    assert d["proposte"] == [] and d["lavoro"]["errore"] == strade.SENZA_RETE and not d["lavoro"]["attiva"]
