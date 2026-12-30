"""Prove dello scaricamento con un finto server Garmin e file FIT veri creati al momento."""

import base64
import io
import json
import re
import sys
import threading
import time
import zipfile
from datetime import date, datetime, timedelta, timezone
from email.utils import format_datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse

import pytest
from garmin_fit_sdk import Encoder

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import archivio  # noqa: E402
import sincronizza  # noqa: E402
import traccia_fit  # noqa: E402

CHIAVE = "chiave-finta-segreta"
INIZIO = datetime(2026, 5, 1, 8, 0, tzinfo=timezone.utc)
SEMICERCHI = 2**31 / 180


# --- File FIT --------------------------------------------------------------------------------

def crea_fit(punti, sessioni=((0, "running"),), giri=()):
    enc = Encoder()
    enc.write_mesg({"mesg_num": 0, "type": "activity", "time_created": INIZIO})
    for t, campi in punti:
        enc.write_mesg({"mesg_num": 20, "timestamp": INIZIO + timedelta(seconds=t), **campi})
    for t, campi in giri:
        enc.write_mesg({"mesg_num": 19, "start_time": INIZIO + timedelta(seconds=t), **campi})
    for t, sport in sessioni:
        enc.write_mesg({"mesg_num": 18, "start_time": INIZIO + timedelta(seconds=t), "sport": sport})
    return bytes(enc.close())


def zippa(contenuto, nome="1_ACTIVITY.fit"):
    memoria = io.BytesIO()
    with zipfile.ZipFile(memoria, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(nome, contenuto)
    return memoria.getvalue()


def punto(t, **altro):
    return t, {"position_lat": round((41.9 + t / 1e5) * SEMICERCHI), "position_long": round(12.5 * SEMICERCHI),
               "distance": t * 3.0, "heart_rate": 120, "cadence": 80, "fractional_cadence": 0.5, "enhanced_speed": 3.0,
               "enhanced_altitude": 55.4, "power": 200, "temperature": 18, **altro}


FIT = zippa(crea_fit(
    [punto(0), punto(1), punto(61)],
    giri=[(0, {"total_elapsed_time": 61, "total_timer_time": 2, "total_distance": 183, "avg_heart_rate": 121, "max_heart_rate": 130,
               "enhanced_avg_speed": 3.0, "avg_cadence": 80, "avg_power": 201, "total_ascent": 4, "sport": "running"})],
))


def test_fit_corsa_con_pausa():
    esito = traccia_fit.leggi(FIT)
    f = esito["flussi"]
    assert f["t"] == [0, 1, 61]  # la pausa resta nei secondi reali
    assert f["lat"][0] == pytest.approx(41.9, abs=1e-5) and f["lng"][0] == pytest.approx(12.5, abs=1e-5)
    assert f["cadenza"] == [161, 161, 161]
    assert f["quota"][0] == 55.4 and f["velocita"][0] == 3 and f["potenza"][0] == 200 and f["temperatura"][0] == 18
    assert esito["giri"] == [{"n": 1, "inizio_s": 0, "tempo_s": 2, "distanza_m": 183, "fc_media": 121, "fc_max": 130,
                              "velocita_ms": 3, "cadenza": 160, "potenza_w": 201, "dislivello_m": 4}]


def test_fit_valori_mancanti_e_campi_vecchi():
    punti = [(0, {"altitude": 100.0, "speed": 2.5, "heart_rate": 0xFF, "position_lat": 0, "position_long": 0}),
             (1, {"altitude": 101.0, "speed": 2.6, "heart_rate": 130, "position_lat": 0x7FFFFFFF, "position_long": 5}),
             (1, {"cadence": 90})]
    f = traccia_fit.leggi(zippa(crea_fit(punti, sessioni=((0, "cycling"),))))["flussi"]
    assert f == {"t": [0, 1], "quota": [100, 101], "velocita": [2.5, 2.6], "fc": [None, 130], "cadenza": [None, 90]}


def test_fit_multisport():
    punti = [(0, {"distance": 0, "cadence": 80}), (10, {"distance": 50, "cadence": 80}),
             (20, {"distance": 0, "cadence": 80}), (30, {"distance": 90, "cadence": 80})]
    f = traccia_fit.leggi(zippa(crea_fit(punti, sessioni=((0, "running"), (20, "cycling")))))["flussi"]
    assert f["dist"] == [0, 50, 50, 140]
    assert f["cadenza"] == [160, 160, 80, 80]


def test_fit_orologio_non_regolato():
    f = traccia_fit.leggi(zippa(crea_fit([(-9e7, {"heart_rate": 99}), punto(0), punto(1)])))["flussi"]
    assert f["t"] == [0, 1]


def test_fit_senza_record_o_senza_fit():
    assert traccia_fit.leggi(zippa(crea_fit([]))) is None
    assert traccia_fit.leggi(zippa(b"<gpx/>", "1.gpx")) is None


def test_fit_troncato_tiene_la_parte_buona():
    intero = crea_fit([punto(t) for t in range(100)])
    assert 10 < len(traccia_fit.leggi(zippa(intero[: len(intero) // 2]))["flussi"]["t"]) < 100


def test_fit_illeggibile(monkeypatch):
    for contenuto in (b"non uno zip", FIT[:100], b""):
        with pytest.raises(traccia_fit.ZipIlleggibile):
            traccia_fit.leggi(contenuto)
    with pytest.raises(traccia_fit.FileIlleggibile):
        traccia_fit.leggi(zippa(b"rumore" * 50))
    monkeypatch.setattr(traccia_fit, "MAX_FIT", 1000)
    with pytest.raises(traccia_fit.FileIlleggibile):
        traccia_fit.leggi(zippa(b"\0" * 5000))


# --- Finto Garmin ----------------------------------------------------------------------------

class Garmin:
    """Risponde come le API documentate; `guasti` sostituisce le risposte di un percorso."""

    def __init__(self):
        self.attivita, self.file = [], {}
        self.giorni_salute = 400
        self.richieste, self.guasti = [], []
        self.token_buoni, self.emessi, self.chiave_valida = set(), 0, True
        self.massimo_pagina = 100

    def aggiungi(self, codice, giorni_fa, nome="Corsa"):
        giorno = datetime.combine(date.today() - timedelta(days=giorni_fa), datetime.min.time()) + timedelta(hours=8)
        self.attivita.append({"activityId": codice, "activityName": nome, "startTimeLocal": str(giorno)})
        self.attivita.sort(key=lambda a: a["startTimeLocal"], reverse=True)

    def token(self):
        self.emessi += 1
        corpo = base64.urlsafe_b64encode(json.dumps({"exp": time.time() + 90000, "n": self.emessi}).encode()).decode().rstrip("=")
        nuovo = f"testa.{corpo}.firma"
        self.token_buoni = {nuovo}
        return nuovo

    def guasta(self, percorso, codice, volte=10**9, corpo=b"", **intestazioni):
        self.guasti.append([percorso, codice, volte, corpo, intestazioni])

    def conta(self, testo):
        return sum(testo in r for r in self.richieste)

    def rispondi(self, metodo, indirizzo, autorizzazione):
        url = urlparse(indirizzo)
        self.richieste.append(indirizzo)
        for guasto in self.guasti:
            if guasto[0] in indirizzo and guasto[2] > 0:
                guasto[2] -= 1
                return guasto[1], guasto[3], {k.replace("_", "-"): v for k, v in guasto[4].items()}
        if metodo == "POST":
            if not self.chiave_valida or autorizzazione != f"ApiKey {CHIAVE}":
                return 401, b"chiave rifiutata: " + autorizzazione.encode(), {}
            return 200, self.token().encode(), {}
        if autorizzazione.removeprefix("Bearer ") not in self.token_buoni:
            return 401, b"token scaduto", {}
        if "/download-service/" in url.path:
            contenuto = self.file.get(int(url.path.rsplit("/", 1)[1]))
            return (200, contenuto, {}) if contenuto is not None else (404, b"", {})
        dati = self.dati(url.path, {k: v[0] for k, v in parse_qs(url.query).items()})
        return (204, b"", {}) if dati is None else (200, json.dumps(dati).encode(), {})

    def dati(self, percorso, p):
        if percorso.endswith("search/activities"):
            return self.attivita[int(p["start"]):][: min(int(p["limit"]), self.massimo_pagina)]
        if "heartRateZones" in percorso:
            return [{"sport": "DEFAULT", "zone1Floor": 97}]
        if "userprofile/settings" in percorso:
            return {"displayName": "Prova"}
        da, a = re.findall(r"\d{4}-\d\d-\d\d", percorso) or (p["startDate"], p["endDate"])
        da, a = date.fromisoformat(da), date.fromisoformat(a)
        assert (a - da).days < 28
        inizio = date.today() - timedelta(days=self.giorni_salute)
        giorni = [str(da + timedelta(days=n)) for n in range((a - da).days + 1) if da + timedelta(days=n) >= inizio]
        if "dailysummaries" in percorso:
            return {"data": [{"calendarDate": g, "includesWellnessData": True, "movement": {"steps": {"value": 9000}}} for g in giorni]}
        if "dailySleepSummariesByDate" in percorso:
            return [{"calendarDate": g, "sleepTimeSeconds": 25000} for g in giorni] + [{"calendarDate": "2001-01-01", "sleepTimeSeconds": 1}]
        if "/hrv-service/" in percorso:
            return {"hrvSummaries": [{"calendarDate": g, "lastNightAvg": 60} for g in giorni]} if giorni else None
        if "bodyBattery" in percorso:
            return [{"date": g, "charged": 50, "drained": 45} for g in giorni]
        if "stats/stress" in percorso:
            return [{"calendarDate": g, "values": {"overallStressLevel": -1 if n else 0}} for n, g in enumerate(giorni)]
        if "maxmet" in percorso:
            return [{"generic": None, "cycling": {"calendarDate": g, "vo2MaxValue": 50}} for g in giorni[:1]]
        if "weight/range" in percorso:
            return {"dailyWeightSummaries": [{"summaryDate": g, "latestWeight": {"weight": 62000}} for g in giorni[:1]]}
        raise AssertionError(percorso)


@pytest.fixture
def garmin(monkeypatch, tmp_path):
    finto = Garmin()

    class Gestore(BaseHTTPRequestHandler):
        def _tutto(self):
            codice, corpo, intestazioni = finto.rispondi(self.command, self.path, self.headers.get("Authorization", ""))
            self.send_response(codice)
            for nome, valore in intestazioni.items():
                self.send_header(nome, valore)
            if codice != 204:
                self.send_header("Content-Length", str(len(corpo)))
            self.end_headers()
            self.wfile.write(corpo)

        do_GET = do_POST = _tutto

        def log_message(self, *_):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Gestore)
    threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
    for nome, valore in {
        "DATI": tmp_path, "FILE_ENV": tmp_path / ".env", "FILE_DB": tmp_path / "garmin.db",
        "FILE_TOKEN": tmp_path / "token.json", "CARTELLA_FIT": tmp_path / "fit",
    }.items():
        monkeypatch.setattr(archivio, nome, valore)
    monkeypatch.setenv("GARMIN_PERSONAL_API_BASE_URL", f"http://127.0.0.1:{server.server_port}")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    finto.attese = []
    monkeypatch.setattr(sincronizza, "_dormi", finto.attese.append)
    monkeypatch.setattr(sincronizza, "_stato", {**sincronizza._FERMO, "avvisi": []})
    archivio.prepara()
    archivio.salva_chiave(CHIAVE)
    yield finto
    server.shutdown()
    server.server_close()


def scarica(completa=False):
    sincronizza.avvia(completa)
    scadenza = time.monotonic() + 30
    while sincronizza.stato()["attiva"]:
        assert time.monotonic() < scadenza, "lo scaricamento non finisce"
        time.sleep(0.01)
    return sincronizza.stato()


def leggi(sql, *argomenti):
    with archivio.database() as db:
        return [tuple(r) for r in db.execute(sql, argomenti)]


# --- Scaricamento ----------------------------------------------------------------------------

def test_prima_volta_completa(garmin):
    for n in range(1, 251):
        garmin.aggiungi(n, n)
    garmin.massimo_pagina = 99  # il valore predefinito documentato: meno dei 100 chiesti
    garmin.file = {n: FIT for n in range(1, 249)} | {249: zippa(b"rumore" * 50)}
    # Le dieci attività della vecchia versione non significano «storico fatto».
    with archivio.database() as db:
        db.executemany("INSERT INTO attivita VALUES (?, ?, '{}', 'x')", [(n, "2020-01-01") for n in range(1, 11)])
        db.execute("INSERT INTO calcoli VALUES (3, 1, '{}')")

    esito = scarica()

    assert esito["errore"] is None and esito["ultima"] and esito["fase"] is None
    assert leggi("SELECT COUNT(*), MIN(inizio) > '2020-01-02' FROM attivita") == [(250, 1)]
    assert dict(leggi("SELECT stato, COUNT(*) FROM tracce GROUP BY stato")) == {"ok": 248, "errore": 1, "assente": 1}
    assert leggi("SELECT * FROM calcoli") == []
    assert (archivio.CARTELLA_FIT / "1.zip").read_bytes() == FIT
    assert archivio.spacchetta(leggi("SELECT dati FROM tracce WHERE id = 1")[0][0])["flussi"]["t"] == [0, 1, 61]
    assert any("illeggibili: 1" in a for a in esito["avvisi"])
    giorni = dict(leggi("SELECT fonte, COUNT(*) FROM salute GROUP BY fonte"))
    assert giorni["giornaliero"] == giorni["sonno"] == giorni["hrv"] == giorni["body_battery"] == 401
    assert 0 < giorni["stress"] < 30 and giorni["vo2max"] and giorni["peso"]
    assert json.loads(leggi("SELECT dati_garmin FROM salute WHERE fonte = 'peso' LIMIT 1")[0][0]).keys() == {"weight", "calendarDate"}
    assert archivio.leggi_profilo("zone_fc")[0]["zone1Floor"] == 97 and archivio.leggi_profilo("impostazioni")
    # L'ordine: attività, salute recente, tracce, salute passata.
    tipi = ["A" if "search/activities" in r else "T" if "download" in r else "S" if re.search("dailysummaries", r) else "" for r in garmin.richieste]
    assert re.fullmatch("A+S+T+S+", "".join(tipi))
    scaricati = [int(r.rsplit("/", 1)[1]) for r in garmin.richieste if "download" in r]
    assert scaricati == sorted(scaricati)  # dalle più recenti


def test_incrementale(garmin):
    for n in range(1, 251):
        garmin.aggiungi(n, n)
    scarica()
    garmin.richieste.clear()
    garmin.aggiungi(999, 0)
    garmin.attivita[1]["activityName"] = "Nome nuovo"
    esito = scarica()
    assert esito["errore"] is None and esito["avvisi"] == []
    assert garmin.conta("search/activities") == 2  # la prima pagina ha una novità, la seconda è già nota
    assert garmin.conta("download") == 1
    assert garmin.conta("dailysummaries") == 1  # sette giorni, e lo storico è già finito
    assert "Nome nuovo" in leggi("SELECT dati_garmin FROM attivita WHERE id = 1")[0][0]
    garmin.richieste.clear()
    scarica()
    assert garmin.conta("search/activities") == 1


def test_salute_recupera_il_periodo_saltato(garmin):
    garmin.aggiungi(1, 1)
    scarica()
    memoria = archivio.leggi_profilo("sincronizzazione")
    memoria["salute"]["sonno"]["recente"] = str(date.today() - timedelta(days=40))
    archivio.salva_profilo("sincronizzazione", memoria)
    with archivio.database() as db:
        db.execute("DELETE FROM salute WHERE giorno > ?", (str(date.today() - timedelta(days=46)),))
    scarica()
    assert leggi("SELECT COUNT(*) FROM salute WHERE fonte = 'sonno' AND giorno > ?", str(date.today() - timedelta(days=46))) == [(46,)]


def test_storico_salute_si_ferma(garmin):
    garmin.aggiungi(1, 3000)
    garmin.giorni_salute = 200
    scarica()
    # Dopo sei mesi vuoti si ferma, molto prima dei 3365 giorni possibili.
    assert 200 + 182 <= garmin.conta("dailysummaries") * 28 <= 200 + 182 + 90
    assert all(f["fine"] for f in archivio.leggi_profilo("sincronizzazione")["salute"].values())


def test_storico_salute_arriva_a_un_anno_prima(garmin):
    garmin.aggiungi(1, 10)
    garmin.giorni_salute = 5000
    scarica()
    assert leggi("SELECT MIN(giorno) FROM salute") == [(str(date.today() - timedelta(days=375)),)]


def test_interruzione_e_ripresa(garmin, monkeypatch):
    for n in range(1, 151):
        garmin.aggiungi(n, n)
    garmin.file = {n: FIT for n in range(1, 151)}
    vera = garmin.dati
    garmin.guasta("start=100", 500)
    assert "elenco" in scarica()["errore"]
    assert leggi("SELECT COUNT(*) FROM attivita") == [(100,)]  # la prima pagina è salva
    garmin.guasti.clear()

    def rompi(contenuto, conta=[0]):  # noqa: B006
        conta[0] += 1
        if conta[0] == 5:
            raise RuntimeError(CHIAVE)
        return {"flussi": {"t": [0]}, "giri": []}

    with monkeypatch.context() as m:
        m.setattr(traccia_fit, "leggi", rompi)
        assert "imprevisto" in scarica()["errore"]
    assert leggi("SELECT COUNT(*) FROM attivita") == [(150,)]
    assert leggi("SELECT COUNT(*) FROM tracce") == [(4,)]
    garmin.richieste.clear()

    # Lo storico della salute si interrompe a metà e poi riprende da lì.
    contate = []

    def dati(percorso, p):
        if "dailysummaries" in percorso and p["endDate"] < str(date.today() - timedelta(days=150)):
            contate.append(p["endDate"])
            if len(contate) == 3:
                garmin.guasta("", 429, volte=1, Retry_After="9999")
        return vera(percorso, p)

    monkeypatch.setattr(garmin, "dati", dati)
    assert "rallentare" in scarica()["errore"]
    assert garmin.conta("download") == 145  # il quinto ZIP era già sul disco
    garmin.richieste.clear()
    garmin.guasti.clear()
    assert scarica()["errore"] is None
    assert len(contate) == len(set(contate))  # nessun blocco dello storico riscaricato
    assert leggi("SELECT COUNT(*) FROM salute WHERE fonte = 'giornaliero'") == [(401,)]


@pytest.mark.parametrize("codice", [400, 403, 404, 500, 200])
def test_fonte_che_fallisce_non_ferma_il_resto(garmin, codice):
    garmin.aggiungi(1, 1)
    garmin.guasta("/hrv-service/", codice, corpo=b"<html>segreto</html>")
    esito = scarica()
    assert esito["errore"] is None and esito["ultima"]
    assert [a for a in esito["avvisi"] if "Variabilità" in a] and "segreto" not in str(esito)
    fonti = dict(leggi("SELECT fonte, COUNT(*) FROM salute GROUP BY fonte"))
    assert "hrv" not in fonti and fonti["sonno"] > 300
    garmin.guasti.clear()
    scarica()  # tornata disponibile: recupera tutto
    assert leggi("SELECT COUNT(*) FROM salute WHERE fonte = 'hrv'")[0][0] == fonti["sonno"]


def test_fonte_senza_dati(garmin):
    garmin.guasta("/hrv-service/", 204)
    assert any("Variabilità cardiaca: nessun dato" in a for a in scarica()["avvisi"])
    assert scarica()["avvisi"] == []


def test_token_scaduto_si_rinnova(garmin):
    garmin.aggiungi(1, 1)
    scarica()
    garmin.token_buoni = set()
    assert scarica()["errore"] is None
    assert garmin.emessi == 2


def test_401_ripetuto_un_solo_rinnovo(garmin):
    garmin.guasta("/hrv-service/", 401)
    garmin.guasta("/weight-service/", 401)
    esito = scarica()
    assert esito["errore"] is None and garmin.emessi == 2
    assert sum("permesso" in a for a in esito["avvisi"]) == 2


def test_chiave_revocata(garmin, caplog):
    garmin.chiave_valida = False
    esito = scarica()
    assert "chiave" in esito["errore"] and CHIAVE not in str(esito) + caplog.text


def test_verifica_chiave(garmin):
    sincronizza.verifica_chiave(CHIAVE)
    for sbagliata in ("altra", "chiavè", "a\nb"):
        with pytest.raises(archivio.ErroreApp, match="chiave") as errore:
            sincronizza.verifica_chiave(sbagliata)
        assert sbagliata not in str(errore.value)
    garmin.guasta("token", 429)
    with pytest.raises(archivio.ErroreApp, match="rallentare"):
        sincronizza.verifica_chiave(CHIAVE)


def test_troppe_richieste(garmin):
    garmin.guasta("search/activities", 429, volte=1, Retry_After="42")
    garmin.guasta("search/activities", 429, volte=1, Retry_After=format_datetime(datetime.now(timezone.utc) + timedelta(seconds=100), usegmt=True))
    garmin.guasta("search/activities", 429, volte=1)
    assert scarica()["errore"] is None
    lunghe = [a for a in garmin.attese if a > 1]
    assert lunghe[0] == 42 and 90 < lunghe[1] <= 100 and lunghe[2] == 180
    garmin.guasta("search/activities", 429)
    garmin.richieste.clear()
    assert "rallentare" in scarica()["errore"]
    assert garmin.conta("search/activities") == 4


def test_pausa_fra_richieste(garmin, monkeypatch):
    # Orologio fermo: su un computer lento una richiesta lunga accorcia la pausa che segue.
    monkeypatch.setattr(sincronizza, "time", SimpleNamespace(monotonic=lambda: 0.0))
    scarica()
    assert garmin.attese.count(sincronizza.PAUSA) >= len(garmin.richieste) - 1


def test_senza_rete(garmin, monkeypatch):
    monkeypatch.setenv("GARMIN_PERSONAL_API_BASE_URL", "http://127.0.0.1:1")
    assert "raggiungere Garmin" in scarica()["errore"]
    assert [a for a in garmin.attese if a > 1] == list(sincronizza.ATTESE_RETE)


def test_file_negati_si_riprovano(garmin):
    for n in range(1, 6):
        garmin.aggiungi(n, n)
        garmin.file[n] = FIT
    garmin.guasta("download", 403)
    esito = scarica()
    assert esito["errore"] is None and any("file delle attività" in a for a in esito["avvisi"])
    assert garmin.conta("download") == 3 and leggi("SELECT * FROM tracce") == []
    garmin.guasti.clear()
    scarica()
    assert leggi("SELECT COUNT(*) FROM tracce WHERE stato = 'ok'") == [(5,)]


def test_completa_riprova_gli_zip_rovinati(garmin):
    garmin.aggiungi(1, 1)
    garmin.file[1] = b"interrotto"
    scarica()
    assert leggi("SELECT stato FROM tracce") == [("errore",)]
    garmin.file[1] = FIT
    scarica()
    assert leggi("SELECT stato FROM tracce") == [("errore",)]
    scarica(completa=True)
    assert leggi("SELECT stato FROM tracce") == [("ok",)]


def test_uno_solo_alla_volta(garmin, monkeypatch):
    via, partiti = threading.Event(), []

    def lento(_):
        partiti.append(1)
        via.wait(5)

    monkeypatch.setattr(sincronizza, "_scarica_attivita", lento)
    for _ in range(5):
        sincronizza.avvia()
    assert sincronizza.stato()["attiva"]
    via.set()
    while sincronizza.stato()["attiva"]:
        time.sleep(0.01)
    assert len(partiti) == 1


def test_senza_chiave(garmin):
    archivio.FILE_ENV.unlink()
    assert "chiave" in scarica()["errore"]


def test_body_battery_senza_misure_non_conta():
    vuoto = {"date": "2026-01-01", "charged": 0, "drained": None, "bodyBatteryValuesArray": [[1767225600000, None]]}
    pieno = {"date": "2026-01-02", "charged": None, "drained": None, "bodyBatteryValuesArray": [[1767312000000, 55]]}
    assert [giorno for giorno, _ in sincronizza._batterie([vuoto, pieno])] == ["2026-01-02"]


def test_i_giorni_vuoti_gia_salvati_non_si_contano(tmp_path, monkeypatch):
    monkeypatch.setattr(archivio, "DATI", tmp_path)
    monkeypatch.setattr(archivio, "FILE_DB", tmp_path / "garmin.db")
    archivio.prepara()
    from server import GIORNO_PIENO
    vuoto = {"charged": None, "drained": 0, "bodyBatteryValuesArray": [[1735000000000, None], [1735000060000, "NO_DATA", None]]}
    righe = [
        ("2026-01-01", "body_battery", vuoto), ("2026-01-02", "body_battery", {}), ("2026-01-03", "body_battery", {**vuoto, "charged": 40}),
        ("2026-01-04", "body_battery", {**vuoto, "bodyBatteryValuesArray": [[1735000000000, "MEASURED", 55, 2.0]]}),
        ("2026-01-05", "body_battery", vuoto), ("2026-01-05", "sonno", {"x": 1}),
    ]
    with archivio.database() as db:
        db.executemany("INSERT INTO salute (giorno, fonte, dati_garmin, scaricata_il) VALUES (?,?,?,'x')", [(g, f, json.dumps(d)) for g, f, d in righe])
        pieni = [r[0] for r in db.execute(f"SELECT DISTINCT giorno FROM salute WHERE {GIORNO_PIENO} ORDER BY giorno")]
    assert pieni == ["2026-01-03", "2026-01-04", "2026-01-05"]
