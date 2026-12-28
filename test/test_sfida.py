"""Prove della sfida: tracce sintetiche con un distacco noto in ogni punto."""

import json
import math
import random
import sys
from datetime import date
from pathlib import Path

import pytest
from flask import Flask, jsonify

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import analisi
import api_analisi
import api_sfida
import archivio
import sfida

LAT, LNG = 41.9, 12.5
KX = 111_195 * math.cos(math.radians(LAT))


def strada(vertici, passo=1.0):
    """Spezzata in metri -> funzione metri -> (x, y), e lunghezza."""
    cumulate = [0.0]
    for p, q in zip(vertici, vertici[1:]):
        cumulate.append(cumulate[-1] + math.dist(p, q))

    def dove(m):
        for i in range(1, len(vertici)):
            if m <= cumulate[i] or i == len(vertici) - 1:
                q = (m - cumulate[i - 1]) / (cumulate[i] - cumulate[i - 1])
                return tuple(a + (b - a) * q for a, b in zip(vertici[i - 1], vertici[i]))
    return dove, cumulate[-1]


def percorri(vertici, velocita, *, ogni=1, soste=(), rumore=0.0, seme=1, buco=None, da=0.0, a=None, quota=None, con_dist=True, attesa=0):
    """Traccia lungo la strada. `velocita(m)` in m/s; `soste` = [(metri, secondi)]; `buco` = metri senza GPS."""
    dove, lunga = strada(vertici)
    a = lunga if a is None else a
    caso, soste = random.Random(seme), sorted(soste)
    f = {k: [] for k in ("t", "dist", "lat", "lng", "quota", "fc")}
    m, t, fermo, ex, ey = da, 0.0, attesa, 0.0, 0.0

    def scrivi(t, m):
        nonlocal ex, ey
        # L'errore del GPS è lento, non salta a ogni secondo.
        ex, ey = 0.9 * ex + caso.gauss(0, rumore * 0.44), 0.9 * ey + caso.gauss(0, rumore * 0.44)
        x, y = dove(m)
        via = buco and buco[0] <= m <= buco[1]
        for k, v in (("t", t), ("dist", m - da), ("lat", None if via else LAT + (y + ey) / 111_195), ("lng", None if via else LNG + (x + ex) / KX),
                     ("quota", quota(m) if quota else 50.0), ("fc", 150)):
            f[k].append(v)

    prossimo = 0.0
    while m < a:
        if t >= prossimo - 1e-9:
            scrivi(t, m)
            prossimo += ogni
        t += 0.25
        if fermo > 0:
            fermo -= 0.25
        else:
            m += velocita(m) * 0.25
            if soste and m >= soste[0][0]:
                fermo = soste.pop(0)[1]
    scrivi(t, a)
    if not con_dist:
        del f["dist"]
    return f


def a_metro(esito, m):
    return sfida.interpola([p[0] for p in esito["distacco"]], [p[1] for p in esito["distacco"]], m)


L_STRADA = [(0, 0), (1500, 0), (1500, 900), (2600, 1300), (4000, 1300)]  # 4970 m circa
ANELLO = [(0, 0), (1000, 0), (1000, 1000), (0, 1000), (0, 0)]
# Due anelli che si toccano al centro: l'incrocio si passa due volte, in direzioni diverse.
OTTO = [(-800, 0), (800, 0), (800, 700), (0, 700), (0, -700), (-800, -700), (-800, 0)]


@pytest.mark.parametrize("ogni_b", [1, 3, 7])
@pytest.mark.parametrize("rumore", [0, 3])
def test_distacco_costante_noto(ogni_b, rumore):
    a = percorri(L_STRADA, lambda m: 4.0, rumore=rumore, seme=1)
    b = percorri(L_STRADA, lambda m: 3.8, ogni=ogni_b, rumore=rumore, seme=2)
    e = sfida.confronta(a, b)
    lunga = e["comune"]["distanza_m"]
    assert lunga == pytest.approx(strada(L_STRADA)[1], abs=25)
    errori = [abs(a_metro(e, m) - (m / 3.8 - m / 4.0)) for m in range(100, int(lunga), 50)]
    # 3 m di errore GPS indipendente per traccia valgono circa 1 s a questo passo.
    assert sum(errori) / len(errori) < (1.2 if rumore else 0.2)
    assert max(errori) < (3 if rumore else 0.5)
    assert e["esito"]["vincitore"] == "a"
    assert e["esito"]["secondi"] == pytest.approx(lunga / 3.8 - lunga / 4, abs=2)


def test_scambio_simmetrico():
    a, b = percorri(L_STRADA, lambda m: 4.0, rumore=3), percorri(L_STRADA, lambda m: 3.7, rumore=3, seme=9)
    x, y = sfida.confronta(a, b), sfida.confronta(b, a)
    assert (x["esito"]["vincitore"], y["esito"]["vincitore"]) == ("a", "b")
    assert x["esito"]["secondi"] == pytest.approx(y["esito"]["secondi"], abs=2)


def test_sorpasso_nel_punto_giusto():
    # B parte forte e poi cala: i tempi si pareggiano a 2000 m.
    a = percorri(L_STRADA, lambda m: 4.0, rumore=2)
    b = percorri(L_STRADA, lambda m: 5.0 if m < 1000 else 10 / 3, rumore=2, seme=5)
    e = sfida.confronta(a, b)
    assert a_metro(e, 1000) == pytest.approx(-50, abs=2)
    assert a_metro(e, 2000) == pytest.approx(0, abs=2)
    assert a_metro(e, 3000) == pytest.approx(50, abs=2)
    assert [x["chi"] for x in e["svolte"]] == ["b", "a"]
    assert e["svolte"][0]["a_m"] == pytest.approx(1000, abs=80)


def test_partenze_diverse_e_attesa_iniziale():
    # B parte 300 m più avanti sulla stessa strada e aspetta 40 s prima di muoversi.
    a = percorri(L_STRADA, lambda m: 4.0, rumore=2)
    b = percorri(L_STRADA, lambda m: 4.0, da=300, attesa=40, rumore=2, seme=3)
    e = sfida.confronta(a, b)
    assert e["comune"]["da_m"] == pytest.approx(300, abs=15)
    assert e["tracce"]["a"]["t"][0] == 0 == e["tracce"]["b"]["t"][0]
    assert e["esito"]["vincitore"] == "pari" or e["esito"]["secondi"] < 2.5
    assert e["comune"]["quota_a"] < 0.97 and e["comune"]["quota_b"] > 0.98


@pytest.mark.parametrize("vertici", [OTTO, ANELLO, ANELLO + ANELLO[1:]])
def test_incroci_e_giri_non_fanno_saltare(vertici):
    a = percorri(vertici, lambda m: 3.5, rumore=4)
    b = percorri(vertici, lambda m: 3.2, rumore=4, seme=8, ogni=2)
    e = sfida.confronta(a, b)
    lunga = strada(vertici)[1]
    assert e["comune"]["distanza_m"] == pytest.approx(lunga, abs=25)
    for m in range(100, int(lunga) - 50, 100):
        assert a_metro(e, m) == pytest.approx(m / 3.2 - m / 3.5, abs=2.5)
    for k in "ab":
        assert all(y >= x for x, y in zip(e["tracce"][k]["strada"], e["tracce"][k]["strada"][1:]))


def test_andata_e_ritorno_sulla_stessa_strada():
    bastone = [(0, 0), (2000, 0), (0, 0)]
    e = sfida.confronta(percorri(bastone, lambda m: 4.0, rumore=3), percorri(bastone, lambda m: 3.6, rumore=3, seme=4))
    assert e["comune"]["distanza_m"] == pytest.approx(4000, abs=40)
    assert a_metro(e, 3000) == pytest.approx(3000 / 3.6 - 750, abs=2.5)


def test_verso_opposto_dice_perche():
    a, b = percorri(ANELLO, lambda m: 4.0, rumore=3), percorri(ANELLO[::-1], lambda m: 4.0, rumore=3)
    with pytest.raises(archivio.ErroreApp, match="senso opposto"):
        sfida.confronta(a, b)


def test_strade_diverse():
    lontano = [(x + 3000, y + 3000) for x, y in ANELLO]
    with pytest.raises(archivio.ErroreApp, match="strada in comune"):
        sfida.confronta(percorri(ANELLO, lambda m: 4.0), percorri(lontano, lambda m: 4.0))
    # Un solo incrocio non è strada in comune.
    croce = [(500, -1500), (500, 1500)]
    with pytest.raises(archivio.ErroreApp, match="strada in comune"):
        sfida.confronta(percorri([(-1500, 0), (2500, 0)], lambda m: 4.0), percorri(croce, lambda m: 4.0))


def test_senza_gps():
    vuota = {"t": list(range(600)), "fc": [120] * 600}
    with pytest.raises(archivio.ErroreApp, match="GPS"):
        sfida.confronta(percorri(ANELLO, lambda m: 4.0), vuota)
    with pytest.raises(archivio.ErroreApp, match="GPS"):
        sfida.confronta({}, vuota)


def test_le_soste_contano_e_sono_segnalate():
    a = percorri(L_STRADA, lambda m: 4.0, rumore=2)
    b = percorri(L_STRADA, lambda m: 4.0, soste=[(2500, 90)], rumore=2, seme=6)
    e = sfida.confronta(a, b, ("Il 12 dic", "L’8 dic"))
    assert a_metro(e, 2400) == pytest.approx(0, abs=2)
    assert a_metro(e, 2600) == pytest.approx(90, abs=2)
    assert len(e["soste"]["b"]) == 1 and not e["soste"]["a"]
    assert e["soste"]["b"][0] == {"m": pytest.approx(2500, abs=15), "secondi": pytest.approx(90, abs=2)}
    assert e["esito"]["altrimenti"]["secondi"] < 2.5
    assert [(x["chi"], x["testo"][:22], x["tratto"]) for x in e["svolte"]] == [("a", "L’8 dic si ferma 1 min", "km 2,5")]


def test_senza_soste_l_orologio_si_ferma():
    a = percorri(L_STRADA, lambda m: 4.0, soste=[(900, 40)], rumore=2)
    b = percorri(L_STRADA, lambda m: 4.4, soste=[(2500, 90), (3100, 200)], rumore=2, seme=6)
    con, senza = sfida.confronta(a, b), sfida.confronta(a, b, conta_soste=False)
    assert con["esito"]["vincitore"] == "a" and senza["esito"]["vincitore"] == "b"
    assert con["esito"]["altrimenti"] == {k: senza["esito"][k] for k in ("vincitore", "secondi")}
    assert senza["esito"]["altrimenti"] == {k: con["esito"][k] for k in ("vincitore", "secondi")}
    assert senza["esito"]["soste_b_s"] == con["esito"]["soste_b_s"] == pytest.approx(290, abs=4)
    for k in "ab":
        t = senza["tracce"][k]["t"]
        assert not senza["soste"][k] and t[0] == 0 and all(q > p for p, q in zip(t, t[1:]))
        assert t[-1] == pytest.approx(senza["esito"][f"tempo_{k}_s"], abs=0.1)
        assert con["esito"][f"tempo_{k}_s"] - t[-1] == pytest.approx(con["esito"][f"soste_{k}_s"], abs=0.2)
    assert con["comune"] == senza["comune"] and not any(x["sosta"] for x in senza["svolte"])


def test_sosta_con_registrazione_in_pausa():
    # Con la pausa automatica il tempo salta e la distanza no.
    b = percorri(L_STRADA, lambda m: 4.0)
    b["t"] = [t + (60 if d >= 2000 else 0) for t, d in zip(b["t"], b["dist"])]
    e = sfida.confronta(percorri(L_STRADA, lambda m: 4.0), b)
    assert e["esito"]["secondi"] == pytest.approx(60, abs=1.5)
    assert len(e["soste"]["b"]) == 1


def test_buco_gps():
    a = percorri(L_STRADA, lambda m: 4.0, rumore=2)
    b = percorri(L_STRADA, lambda m: 3.6, rumore=2, seme=7, buco=(1200, 1900))  # dentro c'è una curva
    for x, y, segno in ((a, b, 1), (b, a, -1)):
        e = sfida.confronta(x, y)
        assert e["comune"]["distanza_m"] == pytest.approx(strada(L_STRADA)[1], abs=20)
        assert a_metro(e, 1550) == pytest.approx(segno * (1550 / 3.6 - 1550 / 4), abs=4)
        assert a_metro(e, 4000) == pytest.approx(segno * (4000 / 3.6 - 1000), abs=2)
        assert len(e["deviazioni"]) == 1


def test_deviazione_breve_resta_nella_sfida():
    # B gira intorno a un isolato: 200 m in più, poi rientra.
    deviata = [(0, 0), (1500, 0), (1500, 400), (1600, 400), (1600, 600), (1500, 600), (1500, 900), (2600, 1300), (4000, 1300)]
    e = sfida.confronta(percorri(L_STRADA, lambda m: 4.0, rumore=2), percorri(deviata, lambda m: 4.0, rumore=2, seme=3))
    assert e["comune"]["distanza_m"] == pytest.approx(strada(L_STRADA)[1], abs=20)
    assert e["esito"]["secondi"] == pytest.approx(50, abs=2)
    assert a_metro(e, 1800) == pytest.approx(0, abs=2)


def test_percorsi_che_si_dividono():
    altra = [*L_STRADA[:3], (1500, 3500)]  # insieme per 2400 m, poi altrove
    e = sfida.confronta(percorri(L_STRADA, lambda m: 4.0, rumore=2), percorri(altra, lambda m: 3.5, rumore=2, seme=2))
    assert e["comune"]["distanza_m"] == pytest.approx(2400, abs=50)
    assert e["esito"]["secondi"] == pytest.approx(2400 / 3.5 - 600, abs=6)
    assert e["comune"]["quota_a"] < 0.6


def test_meno_giri_dell_altro():
    tre = ANELLO + ANELLO[1:] + ANELLO[1:]
    e = sfida.confronta(percorri(tre, lambda m: 4.0, rumore=2), percorri(ANELLO + ANELLO[1:], lambda m: 3.8, rumore=2, seme=2))
    assert e["comune"]["distanza_m"] == pytest.approx(8000, abs=60)
    assert e["comune"]["da_m"] == pytest.approx(0, abs=30)
    assert a_metro(e, 5000) == pytest.approx(5000 / 3.8 - 1250, abs=3)


def test_senza_contametri_e_punti_impossibili():
    a = percorri(L_STRADA, lambda m: 4.0, con_dist=False)
    b = percorri(L_STRADA, lambda m: 3.8)
    b["lat"][300], b["lng"][600] = 45.2, 0.0
    e = sfida.confronta(a, b)
    assert e["esito"]["secondi"] == pytest.approx(strada(L_STRADA)[1] * (1 / 3.8 - 1 / 4), abs=2)


def test_tracce_corte():
    corta = [(0, 0), (400, 0)]
    e = sfida.confronta(percorri(corta, lambda m: 4.0), percorri(corta, lambda m: 3.6))
    assert e["esito"]["secondi"] == pytest.approx(11, abs=1.5)
    minima = [(0, 0), (60, 0)]
    with pytest.raises(archivio.ErroreApp):
        sfida.confronta(percorri(minima, lambda m: 4.0), percorri(minima, lambda m: 3.6))


def test_dislivello_nel_testo():
    quota = lambda m: 50 + max(0, min(m - 1000, 1000)) * 0.06  # noqa: E731  salita tra 1000 e 2000 m
    a = percorri(L_STRADA, lambda m: 4.0, quota=quota)
    b = percorri(L_STRADA, lambda m: 3.0 if 1000 < m < 2000 else 4.0, quota=quota)
    e = sfida.confronta(a, b, ("Il 12 dic", "Il 3 dic"))
    assert len(e["svolte"]) == 1
    assert e["svolte"][0]["testo"] == "Il 12 dic guadagna 1 min 22 s in salita"


def test_uscite_identiche_pari():
    a = percorri(L_STRADA, lambda m: 4.0)
    e = sfida.confronta(a, a)
    assert e["esito"]["vincitore"] == "pari" and e["svolte"] == []


def test_nomi():
    assert sfida.nomi_uscite("2026-12-11T08:00:00", "2026-01-01T08:00:00") == ("L’11 dic", "L’1º gen")
    assert sfida.nomi_uscite("2026-12-11T08:00:00", "2025-12-12T08:00:00") == ("L’11 dic 2026", "Il 12 dic 2025")
    assert sfida.nomi_uscite("2026-12-11T08:05:00", "2026-12-11T18:30:00") == ("L’uscita delle 08:05", "L’uscita delle 18:30")


# --- API ---------------------------------------------------------------------------

@pytest.fixture
def cliente(tmp_path, monkeypatch):
    monkeypatch.setattr(archivio, "DATI", tmp_path)
    monkeypatch.setattr(archivio, "FILE_DB", tmp_path / "garmin.db")
    monkeypatch.setattr(api_analisi, "oggi", lambda: date(2026, 3, 31))
    monkeypatch.setattr(api_analisi, "ATTESA_CALCOLI", 30)
    archivio.prepara()
    app = Flask(__name__)
    app.register_blueprint(api_sfida.api, url_prefix="/api")
    app.register_error_handler(archivio.ErroreApp, lambda e: (jsonify(errore=str(e)), 400))
    return app.test_client()


def aggiungi(codice, giorno, flussi, tipo="running"):
    d = {"activityId": codice, "activityName": f"Uscita {codice}", "activityType": {"typeKey": tipo}, "startTimeLocal": f"{giorno} 08:00:00",
         "distance": flussi["dist"][-1], "duration": flussi["t"][-1]}
    with archivio.database() as db:
        db.execute("INSERT INTO attivita VALUES (?,?,?,?)", (codice, d["startTimeLocal"], json.dumps(d), "x"))
        db.execute("INSERT INTO tracce VALUES (?,?,?,?)", (codice, "ok", archivio.impacca({"flussi": flussi, "giri": []}), "x"))


def test_api(cliente):
    aggiungi(1, "2026-01-10", percorri(L_STRADA, lambda m: 3.6, rumore=2, seme=1))
    aggiungi(2, "2026-02-10", percorri(L_STRADA, lambda m: 4.2, rumore=2, seme=2))
    aggiungi(3, "2026-02-20", percorri(L_STRADA[::-1], lambda m: 4.0, rumore=2, seme=3))
    aggiungi(4, "2026-02-25", percorri([*L_STRADA[:3], (1500, 2600)], lambda m: 4.0, rumore=2, seme=4))
    aggiungi(5, "2026-03-01", percorri(L_STRADA, lambda m: 3.9, rumore=2, seme=5))
    aggiungi(6, "2026-03-02", percorri(L_STRADA, lambda m: 8.0, rumore=2, seme=6), tipo="cycling")
    trovati = cliente.get("/api/sfida/avversari/5").json["avversari"]
    assert [(x["id"], x["etichetta"]) for x in trovati] == [(2, "migliore"), (1, "tempo più vicino"), (4, "tratto in comune")]
    assert trovati[0]["quota_comune"] > 0.95 and trovati[2]["quota_comune"] < 0.7
    assert cliente.get("/api/sfida/avversari/2").json["avversari"][0]["etichetta"] == "migliore tra le altre"
    e = cliente.get("/api/sfida/5/2").json
    assert e["a"]["id"] == 5 and e["esito"]["vincitore"] == "b" and not any(k[0] == "_" for k in e["a"])
    assert cliente.get("/api/sfida/5/3").status_code == 400
    assert "opposto" in cliente.get("/api/sfida/5/3").json["errore"]
    assert cliente.get("/api/sfida/5/3").status_code == 400  # anche la seconda volta, dalla memoria
    assert cliente.get("/api/sfida/5/5").status_code == 400
    assert cliente.get("/api/sfida/5/99").status_code == 404
    assert cliente.get("/api/sfida/avversari/99").status_code == 404
    assert analisi.SPIEGAZIONI is not api_sfida.SPIEGAZIONI
