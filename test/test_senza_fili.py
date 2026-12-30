"""L'invio senza fili: un Intervals.icu finto legge il testo delle sedute con le sue regole e tiene un calendario."""

import os
import json
import re

import pytest
import requests

import archivio
import orologio
import senza_fili
from test_coach import LUN, SOGLIE
from test_orologio import ZONE, seduta

import lingua

PASSO = re.compile(r"- (?P<nome>[^\d]+) (?:(?P<m>\d+)m)?(?:(?P<s>\d+)s)?(?: (?P<da>\d+)-(?P<a>\d+)% (?P<base>LTHR|HR)| freeride)? intensity=(?:active|interval|recovery|warmup|cooldown)")


def leggi(testo: str) -> dict:
    """Le regole pubblicate: righe col trattino = passi, «Nx» in testa a un blocco = ripetizioni, riga vuota = fine del blocco."""
    passi, durata = [], 0
    for blocco in testo.split("\n\n"):
        righe, volte = blocco.split("\n"), 1
        if not righe[0].startswith("- "):
            volte = int(re.search(r"(\d+)x$", righe.pop(0))[1])
        letti = []
        for r in righe:
            m = PASSO.fullmatch(r)
            assert m, r
            letti.append({"nome": m["nome"], "duration": 60 * int(m["m"] or 0) + int(m["s"] or 0), "hr": (int(m["da"]), int(m["a"]), m["base"]) if m["da"] else None})
        durata += volte * sum(x["duration"] for x in letti)
        passi.append({"reps": volte, "steps": letti}) if volte > 1 else passi.extend(letti)
    return {"duration": durata, "steps": passi}


class Servizio:
    def __init__(self):
        self.atleta = {"icu_garmin_training": True, "icu_garmin_upload_workouts": True, "sportSettings": [{"id": 1, "types": ["Run"], "lthr": 170, "max_hr": 190}, {"id": 2, "types": ["Ride"], "lthr": None, "max_hr": None}, {"id": 3, "types": [], "other": True, "max_hr": 190}]}
        self.eventi = {"altra": {"external_id": "altra", "start_date_local": f"{LUN}T00:00:00"}, "mano": {"external_id": None, "start_date_local": f"{LUN}T00:00:00"}}
        self.chieste, self.stato, self.sordo = [], 200, False

    def __call__(self, metodo, url, auth=None, json=None, **altro):
        assert url.startswith("https://intervals.icu/api/v1/athlete/0") and altro["allow_redirects"] is False and altro["timeout"]
        percorso = url.removeprefix("https://intervals.icu/api/v1/athlete/0")
        self.chieste.append((metodo, percorso, json))
        r = requests.Response()
        r.status_code = self.stato if auth == ("API_KEY", "buona") else 403
        r._content = __import__("json").dumps(self.fai(metodo, percorso, json) if r.status_code == 200 else {}).encode()
        return r

    def fai(self, metodo, percorso, corpo):
        if percorso == "":
            return self.atleta
        if percorso.startswith("/sport-settings/"):
            return {}
        if percorso.startswith("/events?"):
            da, a = re.findall(r"\d{4}-\d\d-\d\d", percorso)
            return [e for e in self.eventi.values() if da <= e["start_date_local"][:10] <= a]
        if percorso == "/events/bulk?upsert=true":
            for e in corpo:
                self.eventi[e["external_id"]] = {**e, "workout_doc": {} if self.sordo else leggi(e["description"])}
            return [self.eventi[e["external_id"]] for e in corpo]
        assert (metodo, percorso) == ("PUT", "/events/bulk-delete")
        for e in corpo:
            self.eventi.pop(e["external_id"], None)
        return {"eventsDeleted": len(corpo)}


@pytest.fixture
def servizio(tmp_path, monkeypatch):
    s = Servizio()
    monkeypatch.setattr(archivio, "FILE_ENV", tmp_path / ".env")
    monkeypatch.setattr(senza_fili.requests, "request", s)
    yield s
    lingua.imposta("it")


@pytest.fixture
def collegato(cliente, servizio):
    assert cliente.put("/api/coach/orologio/chiave", json={"chiave": " buona "}).get_json() == {"garmin": "pronto"}
    servizio.chieste.clear()
    return cliente


CASI = [("soglia", "corsa", {}), ("ripetute", "corsa", {}), ("ripetute", "bici", {}), ("facile", "bici", {"facile": "agilita"}), ("lungo", "corsa", {}), ("recupero", "cammino", {}), ("facile", "nuoto", {}),
        ("ripetute", "corsa", {"variante": 1}), ("soglia", "corsa", {"variante": 2}), ("ripetute", "nuoto", {"variante": 0}), ("facile", "corsa", {"facile": "allunghi"}), ("facile", "corsa", {"atleta": {"livello": "inizio"}})]


@pytest.mark.parametrize("quale", ["it", "en"])
@pytest.mark.parametrize("tipo,sport,contesto", CASI)
def test_il_testo_si_rilegge_uguale(tipo, sport, contesto, quale):
    s = seduta(tipo, sport, **contesto)
    lingua.imposta(quale)
    try:
        letta = leggi(senza_fili.testo(s, ZONE, {"lthr": 170}))
    finally:
        lingua.imposta("it")
    assert letta["duration"] == s["durata_s"]
    distesi = [x["duration"] for p in letta["steps"] for x in (p["steps"] * p["reps"] if "reps" in p else [p])]
    volute, i, elenco = [], 0, orologio.passi(s, ZONE)
    for p in elenco:
        if p["duration_type"] == "repeat_until_steps_cmplt":
            volute += volute[-2:] * (p["target_value"] - 1)
        else:
            volute.append(p["duration_value"] / 1000)
    assert distesi == volute


def test_i_battiti_tornano_con_la_soglia_di_intervals():
    s = seduta()
    duro = next(x for p in leggi(senza_fili.testo(s, ZONE, {"lthr": 170}))["steps"] for x in p.get("steps", [p]) if x["hr"])
    da, a, base = duro["hr"]
    assert base == "LTHR" and abs(da * 1.7 - s["zona"]["fc_da"]) <= 1 and abs(a * 1.7 - s["zona"]["fc_a"]) <= 1
    assert "% HR" in senza_fili.testo(s, ZONE, {"max_hr": 190}) and "%" not in senza_fili.testo(s, ZONE, {})


def test_senza_chiave_si_propone_il_collegamento(cliente, servizio):
    r = cliente.get("/api/coach/orologio").get_json()
    assert r["garmin"] is None and r["sedute"] and not servizio.chieste
    assert cliente.post("/api/coach/orologio", json={"chiavi": [r["sedute"][0]["chiave"]]}).status_code == 400


@pytest.mark.parametrize("chiave", ["", "con spazi", "è", "cattiva", "a\nB=1"])
def test_una_chiave_sbagliata_non_si_salva(cliente, servizio, chiave):
    archivio.salva_chiave("garmin-segreta")
    assert cliente.put("/api/coach/orologio/chiave", json={"chiave": chiave}).status_code == 400
    assert archivio.FILE_ENV.read_text() == "GARMIN_PERSONAL_API_KEY=garmin-segreta\n" or archivio.leggi_chiave() == "garmin-segreta" and archivio.leggi_segreto(senza_fili.CHIAVE) is None


def test_le_due_chiavi_convivono(collegato):
    archivio.salva_chiave("garmin-1")
    assert (archivio.leggi_chiave(), archivio.leggi_segreto(senza_fili.CHIAVE)) == ("garmin-1", "buona")
    archivio.salva_chiave("garmin-2")
    assert archivio.leggi_segreto(senza_fili.CHIAVE) == "buona"
    if os.name == "posix":  # Windows non ha questi permessi: lì il file eredita quelli della cartella personale
        assert archivio.FILE_ENV.stat().st_mode & 0o777 == 0o600
    collegato.delete("/api/coach/orologio/chiave")
    assert (archivio.leggi_chiave(), archivio.leggi_segreto(senza_fili.CHIAVE)) == ("garmin-2", None)


def test_manda_aggiorna_e_toglie_solo_le_proprie(collegato, servizio):
    chiavi = [s["chiave"] for s in collegato.get("/api/coach/orologio").get_json()["sedute"] if s["senza_fili"]]
    vecchia = senza_fili.SEGNO + f"{LUN}.sparita"
    servizio.eventi[vecchia] = {"external_id": vecchia, "start_date_local": f"{LUN}T00:00:00"}
    for volta in (1, 0):
        assert collegato.post("/api/coach/orologio", json={"chiavi": chiavi}).get_json() == {"mandate": len(chiavi), "tolte": volta, "garmin": "pronto"}
        assert set(servizio.eventi) == {"altra", "mano", *(senza_fili.SEGNO + k for k in chiavi)}
    r = collegato.get("/api/coach/orologio").get_json()
    assert set(r["inviate"]) == set(chiavi)
    servizio.eventi[senza_fili.SEGNO + chiavi[0]]["push_errors"] = [{"service": "GARMIN", "message": "troppi passi"}]
    assert collegato.get("/api/coach/orologio").get_json()["inviate"][chiavi[0]] == "troppi passi"


def test_escono_solo_i_dati_della_seduta(collegato, servizio):
    chiave = next(s["chiave"] for s in collegato.get("/api/coach/orologio").get_json()["sedute"] if s["senza_fili"])
    servizio.chieste.clear()
    collegato.post("/api/coach/orologio", json={"chiavi": [chiave]})
    scritti = [c for m, p, c in servizio.chieste if m != "GET" and "bulk?" in p]
    assert len(scritti) == 1 and set(scritti[0][0]) == {"category", "type", "name", "start_date_local", "external_id", "target", "description"}


def test_una_seduta_letta_male_non_resta(collegato, servizio):
    servizio.sordo = True
    chiave = next(s["chiave"] for s in collegato.get("/api/coach/orologio").get_json()["sedute"] if s["senza_fili"])
    r = collegato.post("/api/coach/orologio", json={"chiavi": [chiave]})
    assert r.status_code == 400 and "non ha letto bene" in r.get_json()["errore"]
    assert set(servizio.eventi) == {"altra", "mano"}


def test_soglia_scritta_solo_dove_manca(servizio):
    archivio.salva_segreto(senza_fili.CHIAVE, "buona")
    for sport, scritta in (("corsa", False), ("bici", True)):
        servizio.chieste.clear()
        s = seduta("soglia", sport)
        senza_fili.manda([s], {s["chiave"]}, {sport: ZONE}, {sport: SOGLIE[sport]["fc"] if sport in SOGLIE else 165}, LUN, LUN)
        assert [p for m, p, _ in servizio.chieste if "sport-settings/" in p] == (["/sport-settings/2?recalcHrZones=true"] if scritta else [])


@pytest.mark.parametrize("campi,atteso", [({"icu_garmin_training": False}, "da_collegare"), ({"icu_garmin_upload_workouts": False}, "da_accendere")])
def test_a_che_punto_e_garmin(collegato, servizio, campi, atteso):
    servizio.atleta |= campi
    assert collegato.get("/api/coach/orologio").get_json()["garmin"] == atteso


@pytest.mark.parametrize("stato", [429, 500, 302])
def test_servizio_guasto(collegato, servizio, stato):
    servizio.stato = stato
    r = collegato.get("/api/coach/orologio")
    assert r.status_code == 200 and r.get_json()["garmin"] == "ignoto" and "Intervals.icu" in r.get_json()["errore"]


def test_senza_rete(collegato, monkeypatch):
    def giu(*_, **__):
        raise requests.ConnectionError("https://API_KEY:buona@intervals.icu")
    monkeypatch.setattr(senza_fili.requests, "request", giu)
    r = collegato.get("/api/coach/orologio").get_json()
    assert "Non riesco a raggiungere" in r["errore"] and "buona" not in json.dumps(r)
