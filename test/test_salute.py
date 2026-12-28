"""La sezione Salute: niente consigli senza dati, il Coach comanda sullo sforzo, il prima e dopo non corre."""

import json
import random
from datetime import timedelta

import pytest

import api_coach
import api_salute
import archivio
import salute
from test_coach import LUN, uscita

G = timedelta
LIBERA = {"fermo": None, "serve_medico": False, "riposa": False}


def giorni(n=120, seme=1, **campi):
    """n giorni fino a oggi. Ogni campo è un valore, una coppia (media, oscillazione) o una funzione dei giorni fa."""
    caso = random.Random(seme)
    base = {"passi": (8500, 900), "min_moderati": (30, 8), "min_vigorosi": (3, 1), "sonno_s": (27000, 1500), "inizio_min": (-30, 12), "fine_min": (430, 12), "sveglio_s": (1200, 200),
            "fc_riposo": (54, 1), "hrv_ms": (60, 4), "stress": (28, 3), "stress_medio_s": 6000, "stress_alto_s": 1000, "stress_totale_s": 80000, "spo2": (96, 0.5), **campi}

    def uno(v, i):
        return v(i) if callable(v) else caso.gauss(*v) if isinstance(v, tuple) else v

    return {LUN - G(i): {k: x for k, v in base.items() if (x := uno(v, i)) is not None} for i in range(n)}


def periodo(attivita=(), esclusi=(), **campi):
    return salute.Periodo(giorni(**campi), list(attivita), LUN, esclusi)


def scegli(p, risposte=None, imparato=None, attive=(), guida=LIBERA):
    return salute.opportunita(p, risposte or {}, imparato or {}, set(attive), guida)


def tutte(o):
    return {r["chiave"]: r for r in [*o["principali"], *o["altre"], *o["in_corso"]]}


def nuova(chiave="passi", fa=40, livello=0, base=4000.0, finita=None, codice=1, **altro):
    a = salute.azione(chiave, base, livello, periodo())
    return {"id": codice, "chiave": chiave, "livello": livello, "azione": {**a, "giorni": [0, 1, 2, 3, 4], **altro}, "base": base, "iniziata": LUN - G(fa), "finita": finita, "stato": "chiusa" if finita else "attiva"}


PIGRO = {"passi": (4000, 500), "min_moderati": 5, "min_vigorosi": 0, "sonno_s": (22000, 1500), "fine_min": (430, 70), "inizio_min": (20, 80), "stress_medio_s": 25000}
TUTTE_LE_RISPOSTE = {"sedere": "tante", "luce": "poca", "caffe": "21", "alcol": "4", "forza": "no"}


# --- Statistica ----------------------------------------------------------------------------------

def test_oscillazioni_non_sono_cambiamenti():
    caso = random.Random(3)
    falsi = sum(salute.confronta([caso.gauss(60, 6) for _ in range(28)], [caso.gauss(60, 6) for _ in range(28)], "hrv_ms")["chiaro"] for _ in range(200))
    assert falsi <= 10  # al massimo 1 su 20 quando non è cambiato nulla
    c = salute.confronta([caso.gauss(7000, 900) for _ in range(28)], [caso.gauss(9500, 900) for _ in range(28)], "passi")
    assert c["chiaro"] and c["bene"] and 1800 < c["differenza"] < 3200


def test_differenza_reale_ma_minuscola_non_conta():
    c = salute.confronta([54 + i % 2 * 0.1 for i in range(28)], [54.8 + i % 2 * 0.1 for i in range(28)], "fc_riposo")
    assert abs(c["differenza"]) > c["margine"] and not c["chiaro"]


def test_confronto_con_pochi_giorni():
    assert salute.confronta([1.0] * 13, [2.0] * 28, "hrv_ms") is None


def test_hrv_diversa_non_e_buona_ne_cattiva():
    c = salute.confronta([60.0, 61.0] * 14, [80.0, 81.0] * 14, "hrv_ms")
    assert c["chiaro"] and c["bene"] is None


def test_correlazione():
    x = [random.Random(i).random() for i in range(80)]
    assert salute.correlazione(x, x)[0] == pytest.approx(1)
    assert salute.correlazione(x, [-v for v in x])[0] == pytest.approx(-1)
    assert salute.correlazione(x, [5.0] * 80) == (0.0, 1.0)


def test_relazione_vera_trovata_e_falsa_no():
    caso = random.Random(8)
    passi = {i: caso.gauss(8000, 2500) for i in range(-1, 121)}
    p = periodo(passi=lambda i: max(500, passi[i]), sonno_s=lambda i: 25000 + 0.6 * (passi.get(i + 1, 8000) - 8000) + caso.gauss(0, 600))
    trovate, provate = salute.relazioni(p)
    assert "passi_sonno" in {r["chiave"] for r in trovate} and provate >= 3
    assert "più lungo" in next(r for r in trovate if r["chiave"] == "passi_sonno")["titolo"]
    assert all("non una causa" in r["interpretazione"] for r in trovate)
    a_vuoto = sum(len(salute.relazioni(periodo(seme=s))[0]) for s in range(20))
    assert a_vuoto <= 4  # 20 persone senza alcun legame vero


def test_due_andamenti_lenti_non_sembrano_un_legame():
    caso = random.Random(2)
    p = periodo(passi=lambda i: 10000 - 40 * i + caso.gauss(0, 500), sonno_s=lambda i: 28000 - 60 * i + caso.gauss(0, 900))
    assert "passi_sonno" not in {r["chiave"] for r in salute.relazioni(p)[0]}


def test_regolarita():
    fissa = salute.regolarita(periodo(inizio_min=-30, fine_min=430))
    assert fissa["indice"] == 100 and fissa["var_fine"] == 0
    assert salute.regolarita(periodo(**PIGRO))["indice"] < 90
    assert salute.regolarita(periodo(n=13)) is None


# --- Abitudini -------------------------------------------------------------------------------------

def test_oggi_non_e_finito():
    p = periodo(passi=lambda i: 300 if i == 0 else 9000)
    assert salute.abitudine(p, "passi")["giorno"] == 9000 and salute.abitudine(p, "passi")["insolito"] is None


def test_giorno_insolito_non_e_una_tendenza():
    a = salute.abitudine(periodo(fc_riposo=lambda i: 66 if i == 0 else 54 + i % 2), "fc_riposo")
    assert a["insolito"] == "sopra" and not a["tendenza"]["chiaro"]


def test_orologio_sul_comodino():
    p = periodo(passi=lambda i: 40 if i % 3 == 0 else 9000, stress_totale_s=lambda i: 3600 if i % 3 == 0 else 80000)
    assert min(p.ultimi("passi", 28)) == 9000


def test_scritte_leggibili():
    assert salute.azione("passi", 5000.0, 1, periodo())["titolo"] == "Almeno 6.500 passi"
    assert salute.ora(-30) == "23:30" and salute.valore(8118, "passi") == "8.118 passi"


# --- Opportunità --------------------------------------------------------------------------------------

@pytest.mark.parametrize("n", [0, 1, 13])
def test_niente_consigli_con_pochi_giorni(n):
    p = periodo(n=n, **PIGRO)
    assert not [r for r in tutte(scegli(p)).values() if r["origine"] == "misurato"]
    assert not salute.attenzioni(p) and not salute.relazioni(p)[0]
    assert {a["stato"] for a in salute.quadro(p, scegli(p))} == {"ignoto"}


def test_al_massimo_cinque_e_complete():
    o = scegli(periodo([uscita(LUN - G(3))], **PIGRO), TUTTE_LE_RISPOSTE)
    assert 3 <= len(o["principali"]) <= 5 and len(tutte(o)) > 5
    aree = [r["area"] for r in o["principali"]]
    assert all(aree.count(a) <= 2 for a in aree)
    punti = [r["punti"] for r in o["principali"]]
    assert punti == sorted(punti, reverse=True)
    for r in tutte(o).values():
        assert all(r[k] for k in ("osservazione", "interpretazione", "atteso", "fonti", "priorita", "verifica", "azione")) and r["azione"]["volte"] >= 1


def test_chi_sta_bene_non_riceve_consigli_forzati():
    p = periodo([uscita(LUN - G(d), "forza") for d in (2, 5, 9, 12, 16, 19, 23, 26)])
    o = scegli(p, {"sedere": "poche", "luce": "tanta", "caffe": "12", "alcol": "0", "forza": "2"})
    assert not tutte(o) and len(o["bene"]) >= 8


def test_dati_esclusi_non_si_usano():
    p = periodo(esclusi=["movimento", "sonno", "attivita", "cuore", "stress"], **PIGRO)
    assert not tutte(scegli(p))
    assert any("escluso per tua scelta" in x["testo"] for x in scegli(p)["ignoto"])


def test_il_coach_ferma_lo_sforzo():
    p = periodo([uscita(LUN - G(3))], **PIGRO)
    for guida in ({**LIBERA, "fermo": "Dolore forte: niente sedute."}, {**LIBERA, "serve_medico": True}, {**LIBERA, "riposa": True}):
        o = tutte(scegli(p, TUTTE_LE_RISPOSTE, guida=guida))
        for k, r in o.items():
            assert bool(r["sospesa"]) == bool(salute.CATALOGO[k]["sforzo"])
    assert o["passi"]["sospesa"] and not o["sonno_regolare"]["sospesa"]


def test_recupero_prima_dell_allenamento():
    p = periodo([uscita(LUN - G(3))], **{**PIGRO, "hrv_ms": lambda i: (44 if i < 14 else 62) + i % 3, "fc_riposo": lambda i: (61 if i < 14 else 54) + i % 2})
    o = scegli(p)
    assert o["principali"][0]["chiave"] == "recupero" and o["principali"][0]["azione"] is None
    assert tutte(o)["minuti"]["sospesa"]


def test_una_misura_sola_peggiorata_non_e_recupero():
    assert "recupero" not in tutte(scegli(periodo(hrv_ms=lambda i: (44 if i < 14 else 62) + i % 3)))


def test_azione_in_corso_non_si_ripropone():
    o = scegli(periodo(**PIGRO), attive={"passi"})
    assert [r["chiave"] for r in o["in_corso"]] == ["passi"] and "passi" not in {r["chiave"] for r in [*o["principali"], *o["altre"]]}


@pytest.mark.parametrize("chiave", salute.CATALOGO)
def test_catalogo(chiave):
    c = salute.CATALOGO[chiave]
    assert all(f in salute.FONTI for f in c["fonti"]) and c["solidita"] in salute.SOLIDITA
    for livello in (-1, 0, 1, 2):
        a = salute.azione(chiave, {"minuti": 60, "forza": 0, "alcol": 4, "caffe": 1410}.get(chiave, 400.0), livello, periodo())
        if a:
            assert 1 <= a["volte"] <= 7 and len(salute._giorni_adatti(chiave, a["volte"], periodo())) == a["volte"]


def test_fonti_complete():
    for f in salute.FONTI.values():
        assert f["url"].startswith("https://") and all(f[k] for k in ("autori", "anno", "titolo", "dove", "tipo", "risultato", "limiti", "letto")) and f["solidita"] in salute.SOLIDITA


# --- Quando sentire un medico ---------------------------------------------------------------------------

def test_attenzioni_solo_se_durano():
    assert not salute.attenzioni(periodo(fc_riposo=lambda i: 110 if i < 4 else 54 + i % 2))
    lunghe = salute.attenzioni(periodo(fc_riposo=lambda i: 68 if i < 14 else 54 + i % 2))
    assert [x["chiave"] for x in lunghe] == ["battito_salito"] and "Non è una diagnosi" in lunghe[0]["testo"] and "medico" in lunghe[0]["testo"]


# --- Azioni ----------------------------------------------------------------------------------------------

def test_verdetto_non_corre():
    p = periodo(passi=lambda i: 9500 + i % 5 * 100 if i <= 40 else 4000 + i % 5 * 100)
    attesi = {5: "presto", 20: "primi_segnali", 40: "funziona"}
    for fa, atteso in attesi.items():
        q = periodo(passi=lambda i, fa=fa: (9500 if i <= fa else 4000) + i % 5 * 100)
        assert salute.piano([nuova(fa=fa)], {}, q, LIBERA)[0]["risultato"]["giudizio"] == atteso
    assert salute.piano([nuova(fa=100)], {}, periodo(n=105), LIBERA)[0]["risultato"]["giudizio"] == "senza_confronto"
    assert p.ultimi("passi", 7)


def test_poca_aderenza_e_piu_facile():
    r = salute.piano([nuova(fa=40)], {}, periodo(passi=(4000, 200)), LIBERA)[0]
    assert r["aderenza"] == 0 and r["risultato"]["giudizio"] == "poca_aderenza" and r["prossimo"]["tipo"] == "facile"


def test_gradino_solo_se_cambia_qualcosa():
    p = periodo()
    assert salute.gradino(nuova(), -1, p)["prova"]["min"] < nuova()["azione"]["prova"]["min"] < salute.gradino(nuova(), 1, p)["prova"]["min"]
    assert salute.gradino(nuova("forza", base=0), -1, p) is None and salute.gradino(nuova("forza", base=0), 1, p)["volte"] == 2
    assert salute.gradino(nuova(livello=2), 1, p) is None


def test_altri_cambiamenti_si_dicono():
    q = periodo(passi=lambda i: (9500 if i <= 40 else 4000) + i % 5 * 100)
    r = salute.piano([nuova(), nuova("luce", fa=35, codice=2)], {}, q, LIBERA)[0]
    assert "un'altra abitudine" in r["risultato"]["testo"]


def test_giorni_segnati_a_mano_vincono():
    a = nuova(fa=6)
    p = periodo(passi=(4000, 200))
    assert salute.fatto(a, LUN - G(1), p, {}) is False
    assert salute.fatto(a, LUN - G(1), p, {LUN - G(1): True}) is True
    assert salute.fatto(a, LUN, periodo(passi=300), {}) is None  # la giornata non è finita


def test_aderenza_non_conta_oggi_ne_gli_stop():
    a = nuova("luce", fa=7)
    segni = {LUN - G(i): True for i in range(3, 8)}
    assert salute.aderenza(a, periodo(), segni, set())["quota"] == pytest.approx(1)
    senza = salute.aderenza(a, periodo(), segni, {LUN - G(1), LUN - G(2)})
    assert senza["quota"] == pytest.approx(1)


def test_impara():
    fallita = salute.piano([nuova()], {1: {LUN - G(i): True for i in range(1, 41)}}, periodo(passi=(4000, 200)), LIBERA)
    imparato = salute.impara(fallita)
    assert imparato["passi"]["fattore"] < 1
    prima, dopo = (tutte(scegli(periodo(**PIGRO), imparato=x))["passi"]["punti"] for x in ({}, imparato))
    assert dopo < prima


# --- API ---------------------------------------------------------------------------------------------------

@pytest.fixture
def web(cliente):
    cliente.application.register_blueprint(api_salute.api, url_prefix="/api")
    return cliente


def riempi(n=60, passi=4000):
    caso = random.Random(5)
    with archivio.database() as db:
        for i in range(n):
            g = (LUN - G(i)).isoformat()
            mezzanotte = ((LUN - G(i)) - type(LUN)(1970, 1, 1)).days * 86400
            giornaliero = {"movement": {"steps": {"value": round(caso.gauss(passi, 300))}}, "intensityMinutes": {"moderate": 5, "vigorous": 0}, "heartRate": {"restingValue": 54}, "stress": {"avgLevel": 30}}
            sonno = {"dailySleepDTO": {"sleepTimeSeconds": 25000, "sleepStartTimestampLocal": (mezzanotte - 1800) * 1000, "sleepEndTimestampLocal": (mezzanotte + 25200) * 1000}}
            for fonte, d in (("giornaliero", giornaliero), ("sonno", sonno)):
                db.execute("INSERT INTO salute (giorno, fonte, dati_garmin, scaricata_il) VALUES (?,?,?,?)", (g, fonte, json.dumps(d), g))


def test_api_vuota(web):
    r = web.get("/api/salute")
    assert r.status_code == 200
    j = r.get_json()
    assert j["giorni_totali"] == 0 and not j["piano"] and not j["scoperte"] and not [o for o in j["opportunita"]["principali"] if o["origine"] == "misurato"]


def test_api_giro_completo(web):
    riempi()
    j = web.get("/api/salute").get_json()
    assert "passi" in {o["chiave"] for o in j["opportunita"]["principali"]} and j["giornata"]["sonno"]["inizio"] == -30
    codice = web.post("/api/salute/azioni", json={"chiave": "passi"}).get_json()["id"]
    assert "già nel tuo piano" in web.post("/api/salute/azioni", json={"chiave": "passi"}).get_json()["errore"]
    assert web.put("/api/salute/diario", json={"azione": codice, "giorno": LUN.isoformat(), "fatto": True}).status_code == 200
    j = web.get("/api/salute").get_json()
    assert j["piano"][0]["giorni"][0]["fatto"] is True and j["opportunita"]["in_corso"][0]["chiave"] == "passi"
    assert web.patch(f"/api/salute/azioni/{codice}", json={"giorni": [1, 4]}).status_code == 200
    assert web.get("/api/salute").get_json()["piano"][0]["azione"]["volte"] == 2
    nuovo = web.patch(f"/api/salute/azioni/{codice}", json={"gradino": -1}).get_json()["id"]
    assert nuovo != codice and [a["livello"] for a in web.get("/api/salute").get_json()["piano"]] == [-1]
    web.patch(f"/api/salute/azioni/{nuovo}", json={"chiudi": True})
    j = web.get("/api/salute").get_json()
    assert not j["piano"] and len(j["concluse"]) == 2
    web.delete(f"/api/salute/azioni/{codice}")
    assert len(web.get("/api/salute").get_json()["concluse"]) == 1


def test_api_due_azioni_al_massimo(web):
    riempi()
    web.put("/api/salute/risposte", json={"luce": "poca", "sedere": "tante"})
    assert [web.post("/api/salute/azioni", json={"chiave": k}).status_code for k in ("passi", "luce", "pause")] == [200, 200, 400]


def test_api_stop_del_coach(web, monkeypatch):
    riempi()
    vero = api_salute._guida
    monkeypatch.setattr(api_salute, "_guida", lambda *a: {**vero(*a), "fermo": "Dolore forte."})
    assert web.post("/api/salute/azioni", json={"chiave": "passi"}).get_json()["errore"] == "Dolore forte."


def test_api_errori(web):
    riempi()
    codice = web.post("/api/salute/azioni", json={"chiave": "passi"}).get_json()["id"]
    domani, ieri = (LUN + G(1)).isoformat(), (LUN - G(1)).isoformat()
    for metodo, dove, corpo, atteso in [
        ("post", "azioni", {"chiave": "volare"}, 400), ("post", "azioni", {}, 400), ("patch", "azioni/999", {"chiudi": True}, 404), ("patch", f"azioni/{codice}", {}, 400), ("patch", f"azioni/{codice}", {"giorni": []}, 400),
        ("patch", f"azioni/{codice}", {"giorni": [9]}, 400), ("put", "diario", {"azione": codice, "giorno": domani, "fatto": True}, 400), ("put", "diario", {"azione": codice, "giorno": ieri, "fatto": True}, 400),
        ("put", "diario", {"azione": codice, "giorno": "boh", "fatto": True}, 400), ("put", "diario", {"azione": codice, "giorno": LUN.isoformat(), "fatto": "sì"}, 400), ("put", "diario", {"azione": 77, "giorno": LUN.isoformat(), "fatto": True}, 404),
        ("put", "risposte", {"caffe": "sempre"}, 400), ("put", "risposte", {"altro": "x"}, 400), ("put", "dati", {"esclusi": ["tutto"]}, 400), ("put", "dati", {}, 400),
    ]:
        assert getattr(web, metodo)(f"/api/salute/{dove}", json=corpo).status_code == atteso, (dove, corpo)


def test_api_scelte_e_cancellazione(web):
    riempi()
    web.put("/api/salute/risposte", json={"caffe": "21", "luce": "poca"})
    assert web.put("/api/salute/risposte", json={"caffe": None}).get_json()["risposte"] == {"luce": "poca"}
    web.put("/api/salute/dati", json={"esclusi": ["movimento"]})
    j = web.get("/api/salute").get_json()
    assert "passi" not in {o["chiave"] for o in j["opportunita"]["principali"]} and next(g for g in j["gruppi"] if g["chiave"] == "movimento")["usato"] is False
    web.post("/api/salute/azioni", json={"chiave": "luce"})
    web.delete("/api/salute/tutto")
    j = web.get("/api/salute").get_json()
    assert not j["piano"] and not j["risposte"] and all(g["usato"] for g in j["gruppi"]) and j["giorni_totali"] == 60
    with archivio.database() as db:
        assert db.execute("SELECT COUNT(*) FROM salute").fetchone()[0] == 120
        assert not api_coach._profilo(db, "salute_risposte")


@pytest.mark.parametrize("sonno", [{}, {"dailySleepDTO": None}, {"dailySleepDTO": {"sleepTimeSeconds": 0}}, {"sleepTimeSeconds": 20000, "sleepStartTimestampLocal": "rotto", "sleepEndTimestampLocal": 5}])
def test_sonno_rotto(sonno):
    assert "inizio_min" not in api_salute._notte(LUN, sonno)


def test_orari_iso_e_millisecondi():
    ms = (LUN - type(LUN)(1970, 1, 1)).days * 86_400_000
    a = api_salute._notte(LUN, {"sleepTimeSeconds": 25000, "sleepStartTimestampLocal": str(ms - 1_800_000), "sleepEndTimestampLocal": ms + 25_200_000})
    b = api_salute._notte(LUN, {"sleepTimeSeconds": 25000, "sleepStartTimestampLocal": f"{LUN - G(1)}T23:30:00", "sleepEndTimestampLocal": f"{LUN}T07:00:00.0"})
    assert (a["inizio_min"], a["fine_min"]) == (b["inizio_min"], b["fine_min"]) == (-30, 420)


def test_spiegazioni_complete():
    for k, v in salute.SPIEGAZIONI.items():
        assert k.startswith("salute_") and set(v) == {"titolo", "breve", "formula", "dati", "limiti"} and all(v.values())


@pytest.mark.parametrize("detto", [{"dolore": 8, "dove": "ginocchio"}, {"sintomi": True}])
def test_coach_e_salute_dicono_la_stessa_cosa(web, detto):
    """Un dolore forte o un sintomo raccontati al coach fermano anche le azioni con sforzo di questa sezione."""
    riempi()
    assert web.put("/api/coach/oggi", json=detto).status_code == 200
    fermo = web.get("/api/coach").get_json()["settimana"]["fermo"]
    j = web.get("/api/salute").get_json()
    assert fermo and j["guida"]["fermo"] == fermo
    voci = [x for k in ("principali", "altre", "in_corso") for x in j["opportunita"][k] if salute.CATALOGO[x["chiave"]]["sforzo"]]
    assert voci and all(x["sospesa"] == fermo for x in voci)
    assert web.post("/api/salute/azioni", json={"chiave": "passi"}).status_code == 400
