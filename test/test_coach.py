"""Il coach: regole che non si trattano, casi limite, scritture nel calendario."""

import json
import os
import random
import sys
import threading
from datetime import date, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import analisi
import api_analisi
import api_coach
import archivio
import coach

G = timedelta
LUN = date(2026, 3, 2)  # lunedì
ZONE = [{"sport": "DEFAULT", "zone1Floor": 97, "zone2Floor": 117, "zone3Floor": 136, "zone4Floor": 156, "zone5Floor": 175,
         "maxHeartRateUsed": 195, "restingHeartRateUsed": 50, "lactateThresholdHeartRateUsed": 172}]
SOGLIE = analisi.soglie(ZONE, None, [], [])
SENZA_SOGLIE = analisi.soglie(None, None, [], [])
PREFERENZE = {"giorni": [1, 3, 5, 6], "sport": ["corsa"], "durata_max_s": 7200, "lungo": 6}


def uscita(giorno, sport="corsa", minuti=45, codice=None, **altro):
    return {"id": codice or giorno.toordinal() * 10 + len(sport), "giorno": giorno, "inizio": f"{giorno}T08:00:00", "sport": sport, "nome": f"{sport} {giorno.day}",
            "durata_s": minuti * 60, "distanza_m": minuti * 160.0, "carico": minuti * 0.7, "alto_s": 0, "zone": None, **altro}


def dati(oggi, attivita=(), **altro):
    attivita = [r for r in attivita if r["giorno"] <= oggi]
    return {"oggi": oggi, "attivita": attivita, "ha_storico": bool(attivita), "salute": {}, "tsb": {}, "giorni_storico": 100, "soglie": SOGLIE, "velocita": {}, "piani": [],
            "istantanee": {}, "gare": [], "preferenze": PREFERENZE, **altro}


def regolare(fino, settimane=10, giorni=(1, 3, 5, 6), minuti=45, sport="corsa"):
    inizio = coach.lunedi_di(fino) - G(7 * settimane)
    return [uscita(inizio + G(i), sport, minuti) for i in range(7 * settimane) if (inizio + G(i)).weekday() in giorni]


def gara(giorno, distanza=10_000, **altro):
    return {"id": 1, "data": giorno, "nome": "Gara di prova", "distanza_m": distanza, "dislivello_m": None, "tempo_obiettivo_s": None, **altro}


def verifica(p, d, a_mano=()):
    """Le regole che valgono sempre, qualunque cosa sia successa."""
    w, pref, oggi = p["settimana"], d["preferenze"], d["oggi"]
    proposte = [s for s in p["sedute"] if s["stato"] == "proposta"]
    inizio, fine = date.fromisoformat(w["inizio"]), date.fromisoformat(w["fine"])
    for s in proposte:
        x = date.fromisoformat(s["data"])
        assert max(oggi, inizio) <= x <= fine
        assert x.weekday() in pref["giorni"]
        assert s["sport"] in pref["sport"]
        assert s["durata_s"] <= max(pref["durata_max_s"], 1200)
        assert s["durata_s"] >= 1200 and s["durata_s"] % 300 == 0
        assert sum(b["durata_s"] for b in s["struttura"]) == s["durata_s"] and all(b["durata_s"] > 0 for b in s["struttura"])
        assert s["chiave"].startswith(s["data"]) and s["tipo"] in coach.TIPI
        if s["tipo"] in coach.DURE:
            assert coach.secondi_duri(s["struttura"]) > 0
        else:
            assert coach.secondi_duri(s["struttura"]) == 0
    chiavi = [s["chiave"] for s in p["sedute"]]
    assert len(chiavi) == len(set(chiavi))
    di_resistenza = [s for s in proposte if s["tipo"] != "forza"]
    assert len({s["data"] for s in di_resistenza}) == len(di_resistenza)
    # Mai due giorni intensi di fila, contando fatto, calendario e gare: almeno uno dei due non sarebbe del coach.
    nuove_dure = {date.fromisoformat(s["data"]) for s in proposte if s["tipo"] in coach.DURE}
    altre = {date.fromisoformat(s["data"]) for s in p["sedute"] if s["tipo"] in coach.DURE and s["stato"] in ("in_calendario", "svolta")}
    altre |= {r["giorno"] for r in d["attivita"] if coach.dura(r) is not False} | {date.fromisoformat(m["data"]) for m in p["a_mano"] if m["impegnativo"] and m["data"] >= oggi.isoformat()}
    altre |= {x["data"] for x in d["gare"] if x["data"] >= oggi}
    for x in nuove_dure:
        assert not {x - G(1), x + G(1)} & (nuove_dure | altre), (x, nuove_dure, altre)
        assert not any(s["tipo"] == "lungo" and abs((date.fromisoformat(s["data"]) - x).days) < 2 for s in proposte)
    # Volume entro il tetto; ciò che resta non supera ciò che manca.
    assert w["obiettivo"]["durata_s"] <= w["tetto_s"] + 1
    nuovo = sum(s["durata_s"] for s in di_resistenza)
    assert nuovo <= max(0, w["obiettivo"]["durata_s"] - w["svolto"]["durata_s"]) + 60
    # Quota intensa entro il 20% di tutta la settimana.
    duro = sum(coach.secondi_duri(s["struttura"]) for s in di_resistenza)
    if duro:
        assert duro <= 0.2001 * (w["svolto"]["durata_s"] + w["atteso_s"]) + 1
    # Almeno un giorno libero, salvo che lo abbia già occupato chi usa l'app.
    presi = {r["data"] for r in p["svolte"] if r["durata_s"] >= 600} | {m["data"] for m in p["a_mano"]} | {s["data"] for s in p["sedute"] if s["stato"] != "saltata"}
    if proposte:
        assert len(presi) <= 6
    # Le proporzioni si guardano sulla settimana ideale: i segnali di oggi possono accorciare una sola seduta.
    ideali = [s for s in coach.ideale(d, inizio)["sedute"] if s["tipo"] != "forza"] if inizio <= oggi else []
    for s in (s for s in ideali if s["tipo"] == "lungo"):
        stesse = [x["durata_s"] for x in ideali if x["sport"] == s["sport"] and x is not s]
        assert not stesse or s["durata_s"] <= 1.5 * max(stesse) + 600
    if w["inizio_dolce"] or w["tipo"] in ("ripresa", "scarico"):
        assert not nuove_dure
    json.dumps({k: v for k, v in p.items()}, default=str)


# --- Simulazione ---

@pytest.mark.parametrize("seme", [int(x) for x in os.environ["SEMI"].split(",")] if "SEMI" in os.environ else range(80))
def test_regole_su_molte_settimane_casuali(seme):
    caso = random.Random(seme)
    giorni = sorted(caso.sample(range(7), caso.randint(1, 7)))
    sport = [s for s in coach.SPORT_COACH if caso.random() < 0.5]
    if not any(s in coach.RESISTENZA for s in sport):
        sport.insert(0, caso.choice(coach.RESISTENZA))
    pref = {"giorni": giorni, "sport": sport, "durata_max_s": caso.choice([1200, 1800, 2700, 3600, 5400, 9000]), "lungo": caso.choice([None, caso.choice(giorni)])}
    oggi = LUN - G(7 * 14)
    attivita, piani, viste, codice = [], [], {}, 0
    gare = [gara(LUN + G(caso.randint(-40, 40)), caso.choice([5000, 10_000, 21_097, 42_195])) for _ in range(caso.choice([0, 1, 2]))]
    abitudine, soglie = caso.uniform(0.1, 0.7), caso.choice([SOGLIE, SOGLIE, SENZA_SOGLIE])
    con_salute, obbedienza = caso.random() < 0.7, caso.choice([0.3, 0.8, 1.0])
    pausa = {oggi + G(i) for i in range(30, 30 + caso.choice([0, 0, 16, 35]))}
    while oggi < LUN + G(35):
        d = dati(oggi, attivita, soglie=soglie, gare=gare, preferenze=pref, piani=piani, istantanee=viste, giorni_storico=60)
        if con_salute:
            d["salute"] = {(oggi - G(i)).isoformat(): {"hrv_ms": caso.gauss(58, 6), "hrv_base_min": 50, "hrv_base_max": 66, "fc_riposo": caso.gauss(52, 2), "sonno_s": caso.gauss(25000, 4500)}
                           for i in range(35) if caso.random() < 0.8}
            d["tsb"] = {oggi.isoformat(): caso.uniform(-40, 15), coach.lunedi_di(oggi).isoformat(): caso.uniform(-30, 10)}
        questa = coach.lunedi_di(oggi)
        p = coach.piano(d, questa)
        verifica(p, d)
        if caso.random() < 0.15:
            verifica(coach.piano(d, questa + G(7 * caso.randint(1, 5))), d)
        # Ogni tanto si mette qualcosa in calendario, si scrive un piano a mano o si cambia idea sui giorni.
        if caso.random() < 0.3:
            for s in p["sedute"]:
                if s["stato"] == "proposta" and caso.random() < 0.6:
                    codice += 1
                    piani.append({"id": codice, "data": s["data"], "sport": s["sport"], "titolo": s["titolo"], "durata_s": s["durata_s"], "distanza_m": None, "note": None, "origine": "coach"})
                    viste[codice] = {**s, "stato": "in_calendario", "pianificato_id": codice}
            dopo = coach.piano(d, questa)
            verifica(dopo, d)
            # I giorni restano quelli; al massimo una seduta intensa, tolta per i segnali di oggi, trova posto in un altro.
            assert {s["data"] for s in dopo["sedute"]} <= {s["data"] for s in p["sedute"]}
            cambiate = [s for s in dopo["sedute"] if s["chiave"] not in {x["chiave"] for x in p["sedute"]}]
            assert len(cambiate) <= 1
            if cambiate and not coach.allarmi(coach.segnali(d), True):
                assert any("già fatto più" in x for x in p["settimana"]["perche"])
        if caso.random() < 0.06:
            codice += 1
            piani.append({"id": codice, "data": (oggi + G(caso.randint(0, 9))).isoformat(), "sport": caso.choice([*coach.SPORT_COACH, "tutti", "altro"]),
                          "titolo": caso.choice(["Ripetute 6x3", "Fondo lento", "Uscita lunga"]), "durata_s": caso.choice([None, 1800, 7200]), "distanza_m": None, "note": None, "origine": None})
        # Che cosa succede davvero oggi.
        if oggi not in pausa:
            s = p["oggi"]["seduta"]
            if s and s["sport"] in coach.SPORT_COACH and caso.random() < obbedienza:
                attivita.append(uscita(oggi, s["sport"], (s["durata_s"] or 2700) // 60, alto_s=900 if s["tipo"] in coach.DURE else 0, carico=caso.choice([None, 40])))
            elif caso.random() < abitudine * 0.4:
                attivita.append(uscita(oggi, caso.choice(analisi.SPORT), caso.randint(5, 150), alto_s=caso.choice([None, 0, 1200]), carico=caso.choice([None, 30, 160])))
        oggi += G(1)


def test_seguendo_il_coach_il_volume_cresce_piano_e_ogni_tanto_scarica():
    storia, oggi = regolare(LUN), LUN
    tipi, volumi = [], []
    for _ in range(16):
        d = dati(LUN, storia, giorni_storico=200)
        d.update(oggi=oggi, attivita=storia)
        p = coach.piano(d, oggi)
        tipi.append(p["settimana"]["tipo"])
        volumi.append(p["settimana"]["obiettivo"]["durata_s"])
        storia = storia + [uscita(date.fromisoformat(s["data"]), s["sport"], s["durata_s"] // 60, alto_s=900 if s["tipo"] in coach.DURE else 0) for s in p["sedute"]]
        oggi += G(7)
    assert tipi[0] == "scarico" and set(tipi) == {"scarico", "costruzione"}
    for i in range(12):
        assert "scarico" in tipi[i:i + 5]
    piene = [v for v, t in zip(volumi, tipi) if t == "costruzione"]
    assert all(b <= a * 1.11 + 300 for a, b in zip(piene, piene[1:])) and piene[-1] > piene[0]
    assert all(v < 0.75 * piene[0] * 1.6 for v, t in zip(volumi, tipi) if t == "scarico")


# --- Stabilità e adattamento ---

TRE_GIORNI = {**PREFERENZE, "giorni": [1, 3, 6]}


def senza_scarico(fino, **k):
    """Storico con una settimana leggera recente: la prossima è di costruzione."""
    storia = regolare(fino, **k)
    leggera = coach.lunedi_di(fino) - G(14)
    return [r for r in storia if not (leggera <= r["giorno"] < leggera + G(7) and r["giorno"].weekday() != 1)]


def test_il_piano_non_cambia_se_viene_seguito():
    storia = senza_scarico(LUN)
    primo = coach.piano(dati(LUN, storia), LUN)
    assert primo["settimana"]["tipo"] == "costruzione"
    assert [s["tipo"] in coach.DURE for s in primo["sedute"]].count(True) == 1
    chiavi = [s["chiave"] for s in primo["sedute"]]
    for i in range(1, 7):
        fatte = [uscita(date.fromisoformat(s["data"]), "corsa", s["durata_s"] // 60, alto_s=900 if s["tipo"] in coach.DURE else 0) for s in primo["sedute"] if s["data"] < (LUN + G(i)).isoformat()]
        p = coach.piano(dati(LUN + G(i), storia + fatte), LUN)
        assert [s["chiave"] for s in p["sedute"]] == chiavi
        assert all(s["stato"] == ("svolta" if s["data"] < (LUN + G(i)).isoformat() else "proposta") for s in p["sedute"])


def test_le_sedute_saltate_non_si_accumulano():
    storia = senza_scarico(LUN)
    primo = {s["chiave"]: s for s in coach.piano(dati(LUN, storia), LUN)["sedute"]}
    p = coach.piano(dati(LUN + G(5), storia), LUN)
    resto = [s for s in p["sedute"] if s["stato"] == "proposta"]
    assert len(resto) == sum(k[:10] >= (LUN + G(5)).isoformat() for k in primo)
    assert sum(s["durata_s"] for s in resto) <= sum(s["durata_s"] for s in primo.values() if s["data"] >= (LUN + G(5)).isoformat())


def test_chi_fa_di_piu_trova_meno():
    storia = senza_scarico(LUN)
    primo = coach.piano(dati(LUN, storia), LUN)
    extra = [uscita(LUN, "corsa", 100), uscita(LUN + G(2), "corsa", 60)]
    p = coach.piano(dati(LUN + G(3), storia + extra), LUN)
    assert p["settimana"]["svolto"]["durata_s"] == 160 * 60
    assert p["settimana"]["atteso_s"] < sum(s["durata_s"] for s in primo["sedute"] if s["data"] >= (LUN + G(3)).isoformat())
    assert any("Hai già fatto più" in x or "già piena" in x for x in p["settimana"]["perche"])


def test_dopo_un_giorno_duro_niente_intensita():
    storia = senza_scarico(LUN) + [uscita(LUN + G(i), "corsa", 40, alto_s=1200) for i in (0,)]
    assert coach.ideale(dati(LUN, storia, preferenze=TRE_GIORNI), LUN)["sedute"][0]["tipo"] in coach.DURE
    p = coach.piano(dati(LUN + G(1), storia, preferenze=TRE_GIORNI), LUN)
    assert next(s for s in p["sedute"] if s["data"] == (LUN + G(1)).isoformat())["tipo"] == "facile"


def test_piano_a_mano_intenso_viene_rispettato():
    a_mano = {"id": 5, "data": (LUN + G(3)).isoformat(), "sport": "corsa", "titolo": "Ripetute in pista", "durata_s": 3000, "distanza_m": None, "note": None, "origine": None}
    d = dati(LUN, senza_scarico(LUN), piani=[a_mano])
    p = coach.piano(d, LUN)
    verifica(p, d)
    assert not any(s["tipo"] in coach.DURE for s in p["sedute"]) and p["a_mano"][0]["impegnativo"]
    assert (LUN + G(3)).isoformat() not in {s["data"] for s in p["sedute"]}


def test_attivita_doppie_nello_stesso_giorno():
    storia = senza_scarico(LUN)
    martedi = LUN + G(1)
    doppie = [uscita(martedi, "corsa", 30, codice=1), uscita(martedi, "corsa", 20, codice=2)]
    piani = [{"id": 9, "data": martedi.isoformat(), "sport": "corsa", "titolo": "A", "durata_s": 1800, "distanza_m": None, "note": None, "origine": "coach"}]
    p = coach.piano(dati(martedi, storia + doppie, piani=piani), LUN)
    assert p["oggi"]["fatto"] and "50 min" in p["oggi"]["perche"][0]
    assert [s["svolta_id"] for s in p["sedute"] if s["pianificato_id"] == 9] == [1]
    assert p["settimana"]["svolto"]["durata_s"] == 50 * 60 and len(p["svolte"]) == 2


# --- Tipi di settimana ---

def test_ripresa_dopo_una_pausa():
    storia = regolare(LUN - G(21))
    prima = 4 * 45 * 60
    p = coach.piano(dati(LUN, storia), LUN)
    assert p["settimana"]["tipo"] == "ripresa" and p["settimana"]["obiettivo"]["durata_s"] <= 0.6 * prima
    assert {s["tipo"] for s in p["sedute"]} <= {"facile", "lungo"}


def test_gara_domani_oggi_passata_e_vicina():
    storia = senza_scarico(LUN)
    sabato = LUN + G(5)
    p = coach.piano(dati(sabato, storia, gare=[gara(sabato + G(1))]), LUN)
    assert p["oggi"]["consiglio"] == "riposo" and p["oggi"]["seduta"] is None and "domani" in p["oggi"]["titolo"]
    assert p["settimana"]["tipo"] == "gara" and p["gara"]["giorni_mancanti"] == 1 and p["gare"]
    assert not any(s["stato"] == "proposta" for s in p["sedute"])
    p = coach.piano(dati(sabato, storia, gare=[gara(sabato)]), LUN)
    assert p["oggi"]["consiglio"] == "intenso" and "Gara di prova" in p["oggi"]["titolo"]
    # Passata e corsa davvero: recupero. Passata senza uscita: come se non ci fosse.
    corsa = uscita(LUN - G(1), "corsa", 110, codice=77, distanza_m=21_100.0, alto_s=3000)
    senza = [r for r in storia if r["giorno"] != LUN - G(1)]
    p = coach.piano(dati(LUN, [*senza, corsa], gare=[gara(LUN - G(1), 21_097)]), LUN)
    assert p["settimana"]["tipo"] == "ripresa" and "recupero dopo" in p["settimana"]["perche"][0] and p["gara"] is None
    assert min(s["data"] for s in p["sedute"]) >= (LUN + G(2)).isoformat()
    p = coach.piano(dati(LUN, senza, gare=[gara(LUN - G(1), 21_097)]), LUN)
    assert p["settimana"]["tipo"] != "ripresa"


def test_avvicinamento_riduce_il_volume():
    storia = senza_scarico(LUN)
    normale = coach.piano(dati(LUN, storia), LUN)["settimana"]
    d = dati(LUN, storia, gare=[gara(LUN + G(13), 21_097)])
    prima, dopo = coach.piano(d, LUN)["settimana"], coach.piano(d, LUN + G(7))["settimana"]
    assert prima["tipo"] == "avvicinamento" and dopo["tipo"] == "gara"
    assert dopo["obiettivo"]["durata_s"] < prima["obiettivo"]["durata_s"] < normale["obiettivo"]["durata_s"]
    for k in (LUN, LUN + G(7)):
        verifica(coach.piano(d, k), d)


def test_con_una_gara_vicina_la_corsa_non_resta_fuori():
    """Un solo giorno e la bici come sport principale: senza gara tocca alla bici, con la gara alla corsa."""
    pref = {**PREFERENZE, "giorni": [6], "sport": ["corsa", "bici"]}
    storia = regolare(LUN, giorni=(1, 5, 6), minuti=90, sport="bici") + regolare(LUN, giorni=(3,), minuti=40)
    sport = lambda gare, st=storia: [s["sport"] for s in coach.piano(dati(LUN, st, preferenze=pref, gare=gare), LUN)["sedute"]]
    assert sport([]) == ["bici"]
    assert sport([gara(LUN + G(27))]) == ["corsa"]
    assert sport([gara(LUN + G(100))]) == ["bici"]


def test_ritmo_gara_con_obiettivo():
    s = coach.crea(LUN, "corsa", "ritmo_gara", 3600, {"soglie": SOGLIE, "gara": gara(LUN, tempo_obiettivo_s=3000)}, 1800)
    assert "5:00 al km" in s["sensazione"] and s["zona"]["fc_a"] <= 195


# --- Dati mancanti ---

def test_database_vuoto_e_inizio_dolce():
    d = dati(LUN, [], preferenze=coach.preferenze_dedotte([], LUN), soglie=SENZA_SOGLIE, giorni_storico=0)
    p = coach.piano(d, LUN)
    verifica(p, d)
    assert p["settimana"]["inizio_dolce"] and p["affidabilita"]["livello"] == "bassa"
    assert len(p["sedute"]) == 3 and all(s["tipo"] == "facile" and s["durata_s"] == 1800 and s["zona"] is None for s in p["sedute"])
    assert {x["stato"] for x in p["segnali"]} == {"assente"}


def test_senza_soglie_solo_sensazioni():
    p = coach.piano(dati(LUN, senza_scarico(LUN), soglie=SENZA_SOGLIE), LUN)
    assert all(s["zona"] is None and s["sensazione"] and s["carico_previsto"] is None for s in p["sedute"])
    assert "bpm" not in json.dumps(p) and p["settimana"]["obiettivo"]["carico"] is None


def test_solo_bici_e_un_solo_giorno():
    storia = regolare(LUN, giorni=(2, 5), minuti=90, sport="bici")
    dedotte = coach.preferenze_dedotte(storia, LUN)
    assert dedotte["sport"] == ["bici"] and {2, 5} <= set(dedotte["giorni"])
    d = dati(LUN, storia, preferenze=dedotte)
    p = coach.piano(d, LUN)
    verifica(p, d)
    assert {s["sport"] for s in p["sedute"]} == {"bici"}
    d = dati(LUN, storia, preferenze={"giorni": [2], "sport": ["bici"], "durata_max_s": 3600, "lungo": None})
    p = coach.piano(d, LUN)
    verifica(p, d)
    assert [(s["data"], s["durata_s"] <= 3600, s["tipo"]) for s in p["sedute"]] == [((LUN + G(2)).isoformat(), True, "facile")]


def test_sport_nuovo_parte_da_poco():
    """Molta bici non autorizza molta corsa."""
    storia = regolare(LUN, giorni=(1, 3, 6), minuti=120, sport="bici")
    p = coach.piano(dati(LUN, storia, preferenze={**PREFERENZE, "sport": ["corsa"]}), LUN)
    assert p["sedute"] and all(s["durata_s"] <= 1800 for s in p["sedute"])


def test_cambio_anno():
    lun = date(2026, 12, 28)
    d = dati(date(2026, 12, 31), regolare(lun))
    p = coach.piano(d, lun)
    verifica(p, d)
    assert p["settimana"]["fine"] == "2027-01-03"
    assert any(s["data"].startswith("2027-01") for s in p["sedute"])


# --- Segnali ---

def salute(oggi, buchi=(), **di_oggi):
    base = {"hrv_ms": 58, "hrv_base_min": 50, "hrv_base_max": 66, "fc_riposo": 52, "sonno_s": 27000}
    notti = {(oggi - G(i)).isoformat(): {**base, "hrv_ms": 58 + i % 3} for i in range(1, 30) if i not in buchi}
    return {**notti, oggi.isoformat(): {**base, **di_oggi}}


def stati(d):
    return {v["chiave"]: v["stato"] for v in coach.segnali(d)}


def test_segnali_e_attenuazione():
    martedi = LUN + G(1)
    storia = [r for r in senza_scarico(LUN) if r["giorno"] < LUN - G(1)]
    d = dati(martedi, storia, salute=salute(martedi), tsb={martedi.isoformat(): 0}, giorni_storico=90, preferenze=TRE_GIORNI)
    assert set(stati(d).values()) == {"bene"}
    piena = coach.piano(d, LUN)
    assert piena["oggi"]["consiglio"] == "intenso"
    seduta = piena["oggi"]["seduta"]
    d["salute"] = salute(martedi, hrv_ms=44)
    una = coach.piano(d, LUN)["oggi"]
    assert una["seduta"]["durata_s"] < seduta["durata_s"] and coach.secondi_duri(una["seduta"]["struttura"]) < coach.secondi_duri(seduta["struttura"])
    d["salute"] = salute(martedi, hrv_ms=44, sonno_s=5.5 * 3600)
    assert coach.piano(d, LUN)["oggi"]["consiglio"] == "facile"
    d["salute"] = salute(martedi, hrv_ms=44, sonno_s=5.5 * 3600, fc_riposo=60)
    p = coach.piano(d, LUN)
    assert p["oggi"]["consiglio"] == "riposo" and p["oggi"]["seduta"] is None
    assert martedi.isoformat() not in {s["data"] for s in p["sedute"]}


def test_dato_assente_non_vale_bene():
    d = dati(LUN, regolare(LUN), salute={LUN.isoformat(): {"hrv_ms": None, "sonno_s": 27000}}, giorni_storico=20)
    s = stati(d)
    assert s["hrv"] == s["fc_riposo"] == s["tsb"] == "assente" and s["sonno"] == "bene"
    d["salute"] = salute(LUN, buchi=range(4, 30), hrv_base_min=None, hrv_base_max=None)
    s = stati(d)
    assert s["hrv"] == "neutro" and s["fc_riposo"] == "neutro"


def test_la_seduta_in_calendario_resta_anche_se_oggi_si_attenua():
    martedi = LUN + G(1)
    storia = [r for r in senza_scarico(LUN) if r["giorno"] < LUN - G(1)]
    d = dati(martedi, storia, salute=salute(martedi), tsb={martedi.isoformat(): 0}, preferenze=TRE_GIORNI)
    s = coach.piano(d, LUN)["oggi"]["seduta"]
    d["piani"] = [{"id": 3, "data": s["data"], "sport": s["sport"], "titolo": s["titolo"], "durata_s": s["durata_s"], "distanza_m": None, "note": None, "origine": "coach"}]
    d["istantanee"] = {3: s}
    d["salute"] = salute(martedi, hrv_ms=44)
    p = coach.piano(d, LUN)
    scritta = next(x for x in p["sedute"] if x["pianificato_id"] == 3)
    assert scritta["durata_s"] == s["durata_s"] and scritta["chiave"] == s["chiave"] == p["oggi"]["seduta"]["chiave"]
    assert p["oggi"]["seduta"]["durata_s"] < s["durata_s"]


def test_zone_dalle_soglie_e_struttura():
    s = coach.crea(LUN, "corsa", "soglia", 3600, {"soglie": SOGLIE}, 1800)
    assert (s["zona"]["fc_da"], s["zona"]["fc_a"]) == (163, 172) and s["zona"]["da"] == 4
    assert "3 × 10 min" in s["dettaglio"] and s["carico_previsto"] > 0
    f = coach.crea(LUN, "corsa", "facile", 2700, {"soglie": SOGLIE})
    assert f["zona"] == {"da": 1, "a": 2, "fc_da": 97, "fc_a": 135}


# --- API ---

def popola(giorni=(1, 3, 5, 6)):
    with archivio.database() as db:
        for r in senza_scarico(LUN, giorni=giorni):
            x = {"activityId": r["id"], "activityName": "Corsa", "activityType": {"typeKey": "running"}, "startTimeLocal": f"{r['giorno']} 08:00:00", "duration": r["durata_s"],
                 "distance": r["distanza_m"], "averageHR": 125}
            db.execute("INSERT INTO attivita VALUES (?,?,?,?)", (r["id"], x["startTimeLocal"], json.dumps(x), "x"))


def chiedi(c, metodo, percorso, corpo=None, codice=200):
    r = getattr(c, metodo)(f"/api/{percorso}", json=corpo) if corpo is not None else getattr(c, metodo)(f"/api/{percorso}")
    assert r.status_code == codice, r.json
    return r.json


def righe():
    with archivio.database() as db:
        return [dict(r) for r in db.execute("SELECT * FROM pianificati ORDER BY id")]


def test_api_vuota(cliente):
    p = chiedi(cliente, "get", "coach")
    assert p["settimana"]["inizio"] == LUN.isoformat() and p["settimana"]["inizio_dolce"] and p["gara"] is None and p["in_calcolo"] == 0
    assert set(p) >= {"oggi", "settimana", "sedute", "segnali", "affidabilita", "preferenze", "gara"}


def test_domenica_mostra_la_prossima(cliente, monkeypatch):
    popola()
    monkeypatch.setattr(api_analisi, "oggi", lambda: LUN + G(6))
    p = chiedi(cliente, "get", "coach")
    assert p["settimana"]["inizio"] == (LUN + G(7)).isoformat() and p["oggi"]["data"] == (LUN + G(6)).isoformat()
    assert chiedi(cliente, "get", f"coach?settimana={LUN + G(2)}")["settimana"]["inizio"] == LUN.isoformat()


def test_calendario_idempotente(cliente):
    popola()
    a_mano = chiedi(cliente, "post", "pianificati", {"data": (LUN + G(4)).isoformat(), "sport": "bici", "titolo": "Giro con gli amici"})["id"]
    p = chiedi(cliente, "get", "coach")
    chiavi = [s["chiave"] for s in p["sedute"]]
    prima = chiedi(cliente, "post", "coach/calendario", {"settimana": LUN.isoformat(), "chiavi": chiavi[:2]})
    assert len(prima["aggiunte"]) == 2
    # Aggiungerne una parte non sposta le altre.
    assert [s["chiave"] for s in chiedi(cliente, "get", "coach")["sedute"]] == chiavi
    seconda = chiedi(cliente, "post", "coach/calendario", {"settimana": LUN.isoformat(), "chiavi": chiavi + chiavi})
    assert len(seconda["aggiunte"]) == len(chiavi) - 2 and sorted(seconda["gia_presenti"]) == sorted(chiavi[:2])
    assert not chiedi(cliente, "post", "coach/calendario", {"settimana": LUN.isoformat(), "chiavi": chiavi})["aggiunte"]
    assert len(righe()) == len(chiavi) + 1
    q = chiedi(cliente, "get", "coach")
    assert [s["chiave"] for s in q["sedute"]] == chiavi and {s["stato"] for s in q["sedute"]} == {"in_calendario"}
    assert all(s["struttura"] for s in q["sedute"])
    # Il calendario comune continua a leggerle.
    assert sum(x["origine"] == "coach" for x in chiedi(cliente, "get", f"calendario?da={LUN}&a={LUN + G(6)}")["pianificati"]) == len(chiavi)
    tolte = chiedi(cliente, "delete", "coach/calendario", {"settimana": LUN.isoformat()})["tolte"]
    assert [r["id"] for r in righe()] == [a_mano]
    for _ in range(2):
        chiedi(cliente, "post", "coach/calendario/ripristina", {"ids": tolte})
    assert len(righe()) == len(chiavi) + 1 and chiedi(cliente, "get", "coach") == q


def test_calendario_due_richieste_insieme(cliente):
    popola()
    chiavi = [s["chiave"] for s in chiedi(cliente, "get", "coach")["sedute"]]
    esiti = []
    fili = [threading.Thread(target=lambda: esiti.append(cliente.application.test_client().post("/api/coach/calendario", json={"settimana": LUN.isoformat(), "chiavi": chiavi}).status_code)) for _ in range(6)]
    for f in fili:
        f.start()
    for f in fili:
        f.join()
    assert esiti == [200] * 6 and len(righe()) == len(chiavi)


def test_calendario_tutto_o_niente(cliente, monkeypatch):
    popola()
    chiavi = [s["chiave"] for s in chiedi(cliente, "get", "coach")["sedute"]]
    vero, fatte = api_coach._scrivi, []

    def rotto(db, s, codice=None):
        if fatte:
            raise archivio.ErroreApp("disco pieno")
        fatte.append(vero(db, s, codice))
        return fatte[-1]

    monkeypatch.setattr(api_coach, "_scrivi", rotto)
    chiedi(cliente, "post", "coach/calendario", {"settimana": LUN.isoformat(), "chiavi": chiavi}, 400)
    assert righe() == []


def test_calendario_non_tocca_svolte_e_a_mano(cliente, monkeypatch):
    popola()
    chiavi = [s["chiave"] for s in chiedi(cliente, "get", "coach")["sedute"]]
    chiedi(cliente, "post", "coach/calendario", {"settimana": LUN.isoformat(), "chiavi": chiavi})
    a_mano = chiedi(cliente, "post", "pianificati", {"data": (LUN + G(4)).isoformat(), "sport": "corsa", "titolo": "Mia"})["id"]
    primo = chiavi[0][:10]
    with archivio.database() as db:
        x = {"activityId": 1, "activityType": {"typeKey": "running"}, "startTimeLocal": f"{primo} 08:00:00", "duration": 2400, "averageHR": 125}
        db.execute("INSERT INTO attivita VALUES (1,?,?,'x')", (x["startTimeLocal"], json.dumps(x)))
    monkeypatch.setattr(api_analisi, "oggi", lambda: LUN + G(6))
    p = chiedi(cliente, "get", f"coach?settimana={LUN}")
    assert {s["chiave"]: s["stato"] for s in p["sedute"]}[chiavi[0]] == "svolta" and "saltata" in {s["stato"] for s in p["sedute"]}
    chiedi(cliente, "delete", "coach/calendario", {"settimana": LUN.isoformat()})
    assert {r["data"] for r in righe() if r["origine"] == "coach"} == {primo} and a_mano in {r["id"] for r in righe()}
    # Una sola, per numero; quelle scritte a mano da qui non si toccano.
    chiedi(cliente, "delete", "coach/calendario", {"id": a_mano}, 404)
    assert a_mano in {r["id"] for r in righe()}


def test_errori(cliente):
    for corpo in ({}, {"chiavi": []}, {"chiavi": [1]}, {"chiavi": ["2020-01-01.facile"]}):
        chiedi(cliente, "post", "coach/calendario", corpo, 400)
    for s in ("ieri", "2020-01-06", "2027-01-04"):
        chiedi(cliente, "get", f"coach?settimana={s}", None, 400)
    buone = {"giorni": [1, 6], "sport": ["bici", "forza"], "durata_max_s": 5400, "lungo": 6}
    for cambio in ({"giorni": []}, {"giorni": [7]}, {"giorni": [True]}, {"sport": ["forza"]}, {"sport": ["sci"]}, {"durata_max_s": 60}, {"durata_max_s": None}, {"lungo": 3}, {"lungo": "x"}):
        chiedi(cliente, "put", "coach/preferenze", {**buone, **cambio}, 400)
    assert chiedi(cliente, "put", "coach/preferenze", buone)["dedotte"] is False
    p = chiedi(cliente, "get", "coach")
    assert p["preferenze"] == {**buone, "dedotte": False} and {s["sport"] for s in p["sedute"]} <= {"bici", "forza"}


def test_gare(cliente):
    x = {"nome": " Mezza ", "data": (LUN + G(20)).isoformat(), "distanza_m": 21097.5, "tempo_obiettivo_s": 6300}
    uno, due = chiedi(cliente, "post", "gare", x), chiedi(cliente, "post", "gare", x)
    assert uno == due and uno["giorni_mancanti"] == 20 and uno["nome"] == "Mezza"
    assert chiedi(cliente, "get", "gare")["gare"] == [uno] and chiedi(cliente, "get", "coach")["gara"] == uno
    for cambio in ({"nome": ""}, {"data": "x"}, {"distanza_m": None}, {"distanza_m": 5}, {"dislivello_m": -3}, {"tempo_obiettivo_s": 5}):
        chiedi(cliente, "post", "gare", {**x, **cambio}, 400)
    chiedi(cliente, "delete", f"gare/{uno['id']}")
    chiedi(cliente, "delete", f"gare/{uno['id']}", None, 404)
    passata = {**x, "data": (LUN - G(1)).isoformat()}
    chiedi(cliente, "post", "gare", passata, 400)
    assert chiedi(cliente, "post", "gare", {**passata, "ripristina": True})["giorni_mancanti"] == -1


def test_spiegazioni_complete():
    for k, v in coach.SPIEGAZIONI.items():
        assert k.startswith("coach") and set(v) == {"titolo", "breve", "formula", "dati", "limiti"} and all(v.values())
