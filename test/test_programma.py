"""Il piano su misura visto da lontano: dodici settimane per persone diverse, tutte inventate."""
from datetime import date

import pytest
from test_coach import LUN, G, dati, gara, regolare, uscita

import atleta
import coach
import programma

MIN = 60
BASE = {"stato": "completa", "completata": (LUN - G(1)).isoformat(), "modo": "nuovo", "obiettivo": "resistenza", "orizzonte": "12", "livello": "costante", "sport": ["corsa"], "volte": 4, "minuti": 45, "giorni": [1, 3, 5, 6],
        "durata_max_s": 7200, "salute": "nessuna", "fastidi": [], "attrezzi": [], "luoghi": [], "motivi": ["testa"], "mobilita": True}


def persona(attivita=(), gare=(), **campi):
    a = {**BASE, **campi}
    return dati(LUN, sorted(attivita, key=lambda r: r["giorno"]), atleta=a, regole=atleta.regole(a, [], [], [], LUN, None), preferenze=atleta.preferenze(a), gare=list(gare))


def rada(**campi):
    """Un'ora circa in bici, poco più di mezz'ora di corsa, e un mese intero senza uscite."""
    voci = [(0, "bici", 65), (4, "corsa", 40), (8, "bici", 60), (13, "bici", 75), (18, "corsa", 35), (22, "bici", 60), (26, "corsa", 40), (30, "bici", 55), (58, "corsa", 35), (64, "bici", 60), (71, "corsa", 40), (78, "bici", 70), (85, "corsa", 35)]
    return persona([uscita(LUN - G(87) + G(i), s, m) for i, s, m in voci], obiettivo="forma", livello="saltuario", sport=["corsa", "bici"], **campi)


def minuti(settimana, sport=None):
    return [s["durata_s"] / MIN for s in settimana["sedute"] if sport in (None, s["sport"]) and s["sport"] != "forza"]


@pytest.mark.parametrize("volte", [1, 2, 3, 4])
def test_chi_pedala_un_ora_non_riceve_uscite_da_venti_minuti(volte):
    piano = coach.panorama(rada(volte=volte))
    assert sum(len(minuti(w, "bici")) for w in piano) >= 4
    for w in piano:
        meno = 0.8 if w["tipo"] == "scarico" else 1
        assert all(x >= 55 * meno for x in minuti(w, "bici")), w
        assert all(x >= 35 * meno - 5 for x in minuti(w, "corsa")), w
        assert len(minuti(w)) <= volte


def test_il_mese_vuoto_riduce_le_sedute_non_la_durata():
    d = rada(volte=3, giorni=[1, 3, 6])
    piano = coach.panorama(d)
    assert len(minuti(piano[0])) < 3 and max(len(minuti(w)) for w in piano[:4]) == 3
    detto = " ".join(piano[0]["partenza"])
    assert "in bici" in detto and "di corsa" in detto and "vuote" in detto and "non partono più corte del tuo solito" in detto


PERSONE = {
    "bici": lambda: persona(regolare(LUN, 10, (1, 3, 6), 75, "bici"), sport=["bici"], durata_max_s=14400),
    "veloce": lambda: persona(regolare(LUN, 10), obiettivo="velocita"),
    "mezza": lambda: persona(regolare(LUN, 12, (1, 3, 5, 6), 50), [gara(LUN + G(83), 21097)], obiettivo="gara", volte=5, giorni=[0, 1, 3, 5, 6], livello="esperto"),
    "dieci": lambda: persona(regolare(LUN, 8, (1, 3, 6), 45), [gara(LUN + G(48), 10000)], obiettivo="gara"),
    "triathlon": lambda: persona([*regolare(LUN, 10, (1, 5), 45), *regolare(LUN, 10, (6,), 100, "bici"), *regolare(LUN, 10, (2,), 40, "nuoto")], obiettivo="triathlon", volte=6, giorni=[0, 1, 2, 3, 5, 6], sport=["corsa", "bici", "nuoto"], durata_max_s=10800),
    "senza_dati": lambda: persona(volte=3, minuti=60, fuori_garmin=True, sport=["bici"], giorni=[1, 3, 6]),
    "inizio": lambda: persona(volte=3, minuti=30, livello="inizio", obiettivo="salute", giorni=[1, 3, 6]),
    "cammino": lambda: persona(regolare(LUN, 8, (1, 5), 40, "cammino"), obiettivo="vita_attiva", livello="saltuario", eta=68, sport=["cammino", "forza"], minuti=40, durata_max_s=5400),
    "rada": lambda: rada(volte=3, giorni=[1, 3, 6]),
}


@pytest.mark.parametrize("chi", [*PERSONE])
def test_regole_su_dodici_settimane(chi):
    piano = coach.panorama(PERSONE[chi]())
    assert len(piano) == 12
    dure = [date.fromisoformat(s["data"]) for w in piano for s in w["sedute"] if s["dura"]]
    assert all((b - a).days >= 2 for a, b in zip(dure, dure[1:]))
    for w in piano:
        assert w["sedute"] and w["fase"]["nome"] and w["fase"]["scopo"]
        assert len({s["data"] for s in w["sedute"]}) <= 6
        assert sum("Prova" in s["titolo"] for s in w["sedute"]) <= 1
        if w["tipo"] in ("scarico", "ripresa"):
            assert not any(s["dura"] for s in w["sedute"])


@pytest.mark.parametrize("chi", ["bici", "veloce", "triathlon", "senza_dati", "inizio", "cammino", "rada"])
def test_il_piano_cresce_davvero(chi):
    piano = [w for w in coach.panorama(PERSONE[chi]()) if w["tipo"] == "costruzione"]
    prima, dopo = piano[0], piano[-1]
    assert dopo["durata_s"] >= 1.2 * prima["durata_s"]
    assert max(minuti(dopo)) > max(minuti(prima))
    for a, b in zip(piano, piano[1:]):  # senza salti: una seduta in più al massimo, oltre a una crescita graduale
        assert b["durata_s"] <= 1.15 * a["durata_s"] + max(s["durata_s"] for s in b["sedute"])


def test_i_tratti_intensi_si_allungano_e_cambiano_con_la_fase():
    d = PERSONE["veloce"]()
    titoli = [s["titolo"] for w in coach.panorama(d) for s in w["sedute"] if s["dura"] and "Prova" not in s["titolo"]]
    assert len(set(titoli)) >= 5
    assert [f["nome"] for f in programma.fasi(d["atleta"], None, LUN)] == ["Costruire le fondamenta", "Alzare il motore", "Trasformarlo in velocità"]


def test_chi_parte_senza_dati_prima_facile_poi_qualcosa_in_piu():
    piano = coach.panorama(PERSONE["senza_dati"]())
    assert not any(s["dura"] for s in piano[0]["sedute"]) and any(s["dura"] for w in piano[2:] for s in w["sedute"])


def test_la_lunga_della_mezza_arriva_a_distanza_utile():
    piano = coach.panorama(PERSONE["mezza"]())
    assert 95 <= max(max(minuti(w)) for w in piano) <= 120
    assert any("ritmo gara" in s["titolo"].lower() for w in piano for s in w["sedute"])
    assert piano[-1]["tipo"] == "gara" and piano[-1]["durata_s"] < 0.6 * max(w["durata_s"] for w in piano)


def test_dopo_la_gara_si_recupera_e_non_si_cresce():
    piano = coach.panorama(PERSONE["dieci"]())
    i = next(i for i, w in enumerate(piano) if w["gara"])
    assert piano[i + 1]["tipo"] == "ripresa" and piano[i + 1]["fase"]["nome"] == "Dopo la gara"
    assert piano[-1]["durata_s"] <= max(w["durata_s"] for w in piano[:i])


def regolare_ma_ferma(**campi):
    """Una persona inventata che vuole cinque sedute da un'ora e mezza e ha alle spalle poche uscite e più di un mese vuoto."""
    voci = [(2, "bici", 60), (5, "corsa", 40), (8, "corsa", 35), (13, "corsa", 40), (54, "bici", 75), (58, "bici", 80), (61, "bici", 70), (68, "corsa", 35), (76, "bici", 60), (82, "corsa", 45)]
    return persona([uscita(LUN - G(i), s, m) for i, s, m in voci], obiettivo="vita_attiva", sport=["corsa", "bici"], volte=5, minuti=90, giorni=[1, 2, 3, 4, 5, 6], durata_max_s=5400, **campi)


def test_chi_ha_tempo_e_abitudine_arriva_dove_ha_chiesto():
    piano = coach.panorama(regolare_ma_ferma())
    assert not any(s["dura"] for s in piano[0]["sedute"]) and any(s["dura"] for s in piano[1]["sedute"])  # la prima dopo il vuoto è facile
    assert piano[-2]["durata_s"] >= 1.7 * piano[0]["durata_s"] and len(piano[-2]["sedute"]) == 5
    assert min(minuti(piano[-2], "bici")) >= 75 and max(minuti(piano[-2], "corsa")) <= 60  # in bici si sale più in fretta
    for w in piano:
        n = [s["sport"] for s in w["sedute"]]
        assert abs(n.count("corsa") - n.count("bici")) <= 1, n
    pieni = [w["durata_s"] for w in piano if w["tipo"] == "costruzione"]
    assert all(b <= 1.35 * a for a, b in zip(pieni, pieni[1:])), pieni


def test_un_tetto_di_ore_vince_sulle_durate_solite():
    d = rada(volte=3, giorni=[1, 3, 6])
    d["regole"] = {**d["regole"], "ore_max_s": 90 * MIN}
    assert all(sum(minuti(w)) <= 95 for w in coach.panorama(d))


def test_seguire_il_piano_non_lo_fa_cambiare():
    """La settimana prevista oggi è quella che si trova lunedì prossimo, se si fa ciò che c'è scritto."""
    d = PERSONE["bici"]()
    attesa = coach.panorama(d, 2)[1]
    fatte = [uscita(date.fromisoformat(s["data"]), s["sport"], s["durata_s"] / MIN, alto_s=900 if s["dura"] else 0) for s in coach.panorama(d, 1)[0]["sedute"]]
    dopo = coach.panorama({**d, "oggi": LUN + G(7), "attivita": [*d["attivita"], *fatte]}, 1)[0]
    assert abs(dopo["durata_s"] - attesa["durata_s"]) <= 20 * MIN and len(dopo["sedute"]) == len(attesa["sedute"])
