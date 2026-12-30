"""Gli allenamenti per l'orologio: si rileggono con il decoder ufficiale di Garmin, e un orologio finto parla MTP byte per byte."""

import io
import struct
import zipfile
from datetime import datetime

import pytest
from garmin_fit_sdk import Decoder, Stream

import coach
import mtp
import orologio
import sedute
from test_coach import LUN, SOGLIE

import analisi

ZONE = analisi.intervalli_zone(SOGLIE["corsa"])


def leggi(dati: bytes) -> dict:
    d = Decoder(Stream.from_byte_array(bytearray(dati)))
    assert d.is_fit() and d.check_integrity()
    m, errori = Decoder(Stream.from_byte_array(bytearray(dati))).read()
    assert not errori
    return m


def seduta(tipo="soglia", sport="corsa", durata=3600, lavoro=1800, **contesto):
    s = coach.crea(LUN, sport, tipo, durata, {"soglie": SOGLIE, **contesto}, lavoro)
    assert s
    s["scheda"] = sedute.scheda(s, contesto.get("atleta"), {}, 0)
    return s


def srotola(passi: list[dict]) -> list[tuple]:
    """Ciò che l'orologio farà davvero, un tratto dopo l'altro."""
    esito, volte, i = [], {}, 0
    while i < len(passi):
        p = passi[i]
        if p["duration_type"] == "repeat_until_steps_cmplt":
            volte[i] = volte.get(i, 1) + 1
            i = p["duration_value"] if volte[i] <= p["target_value"] else i + 1
            continue
        esito.append((p["wkt_step_name"], p["duration_value"] / 1000))
        i += 1
    return esito


@pytest.mark.parametrize("tipo,sport,contesto", [
    ("soglia", "corsa", {}), ("ripetute", "corsa", {}), ("ripetute", "bici", {}), ("facile", "bici", {}), ("lungo", "corsa", {}), ("recupero", "cammino", {}), ("facile", "nuoto", {}),
    ("ripetute", "corsa", {"variante": 1}), ("soglia", "corsa", {"variante": 2}), ("ripetute", "nuoto", {"variante": 0}), ("facile", "corsa", {"facile": "allunghi"}),
])
def test_l_orologio_fa_la_seduta_del_coach(tipo, sport, contesto):
    s = seduta(tipo, sport, **contesto)
    m = leggi(orologio.file_fit(s, ZONE))
    assert m["file_id_mesgs"][0]["type"] == "workout"
    w, passi = m["workout_mesgs"][0], m["workout_step_mesgs"]
    assert w["num_valid_steps"] == len(passi) and [p["message_index"] for p in passi] == list(range(len(passi)))
    assert w["sport"] == orologio.SPORT[sport][0] and w["wkt_name"].startswith(f"{LUN.day:02d}/{LUN.month:02d} ")
    fatto = srotola(orologio.passi(s, ZONE))
    assert fatto == [(orologio._testo(b["testo"], 48), b["durata_s"]) for b in s["struttura"]]
    assert sum(t for _, t in fatto) == s["durata_s"]


def test_le_ripetute_uguali_diventano_un_solo_ripeti():
    s = seduta("ripetute", variante=1)
    assert s["formato"] == "brevi" and len(s["struttura"]) > 16
    assert len(orologio.passi(s, ZONE)) <= 12


def test_battiti_con_cento_in_piu_e_solo_dove_servono():
    s = seduta()
    passi = leggi(orologio.file_fit(s, ZONE))["workout_step_mesgs"]
    duro = next(p for p in passi if p.get("intensity") == "interval")
    assert (duro["custom_target_value_low"], duro["custom_target_value_high"]) == (s["zona"]["fc_da"] + 100, s["zona"]["fc_a"] + 100)
    assert all(p["target_type"] == "open" for p in passi if p.get("intensity") in ("warmup", "cooldown", "recovery"))
    facile = next(p for p in orologio.passi(seduta("facile"), ZONE) if p["wkt_step_name"] == "facile e regolare")
    assert facile["custom_target_value_low"] == ZONE[0]["da"] + 100 and facile["custom_target_value_high"] == ZONE[1]["a"] + 100


@pytest.mark.parametrize("sport,contesto", [("nuoto", {}), ("corsa", {"variante": 1})])
def test_niente_battiti_in_acqua_e_nei_tratti_brevi(sport, contesto):
    assert all(p["target_type"] == "open" for p in orologio.passi(seduta("ripetute", sport, **contesto), ZONE) if p.get("intensity") == "interval")


def test_senza_zone_resta_lo_sforzo_scritto():
    s = coach.crea(LUN, "corsa", "soglia", 3600, {"soglie": {}}, 1800)
    passi = orologio.passi(s, None)
    assert all(p["target_type"] == "open" for p in passi) and any("6-7 su 10" in p.get("notes", "") for p in passi)


def test_chi_inizia_alterna_corsa_e_cammino():
    s = seduta("facile", durata=2400, atleta={"livello": "inizio", "settimana_piano": 1})
    fatto = srotola(orologio.passi(s, ZONE))
    assert ("corsa lenta", 120) in fatto and ("cammino", 120) in fatto
    assert sum(t for _, t in fatto) == 2400


def test_forza_con_serie_pause_ed_esercizi():
    s = seduta("forza", "forza", 2700, atleta={"attrezzi": ["manubri"], "livello": "regolare"})
    m = leggi(orologio.file_fit(s))
    assert (m["workout_mesgs"][0]["sport"], m["workout_mesgs"][0]["sub_sport"]) == ("training", "strength_training")
    passi = m["workout_step_mesgs"]
    assert [p["target_value"] for p in passi if p["duration_type"] == "repeat_until_steps_cmplt"] == [e["serie"] for e in s["scheda"]["esercizi"] if e["serie"] > 1]
    assert sum("exercise_category" in p for p in passi) == len(s["scheda"]["esercizi"])


def test_nomi_diversi_a_ogni_invio():
    s = seduta()
    a, b = (orologio.nome_file(s, datetime(2026, 1, 5, 7, 45, x)) for x in (0, 1))
    assert a != b and a == f"coach-{LUN.isoformat()}-soglia-074500.fit"


def test_testo_tagliato_senza_rompere_le_lettere():
    assert orologio._testo("4 × 6 min – è", 100) == "4 x 6 min - è"
    assert orologio._testo("èèè", 5) == "èè"


# --- Orologio come disco ---

@pytest.fixture
def disco(tmp_path, monkeypatch):
    g = tmp_path / "volume" / "GARMIN"
    g.mkdir(parents=True)
    (g / "GarminDevice.xml").write_text("<Device><Model><Description>Orologio di prova</Description></Model></Device>")
    monkeypatch.setattr(orologio, "_dischi", lambda: [tmp_path / "volume"])
    monkeypatch.setattr(mtp, "collegato", lambda: None)
    return g


def test_copia_su_disco(disco):
    assert orologio.collegato() == "Orologio di prova"
    orologio.copia({"a.fit": b"1234"})
    assert (disco / "NewFiles" / "a.fit").read_bytes() == b"1234"
    with pytest.raises(orologio.ErroreApp):
        orologio.copia({"a.fit": b"altro"})  # non si sostituisce niente
    assert (disco / "NewFiles" / "a.fit").read_bytes() == b"1234"


def test_un_disco_qualsiasi_non_e_un_orologio(disco):
    (disco / "GarminDevice.xml").unlink()
    assert orologio.collegato() is None
    with pytest.raises(orologio.ErroreApp, match="Non vedo"):
        orologio.copia({"a.fit": b"1"})
    assert not (disco / "NewFiles").exists()


# --- Orologio finto in MTP ---

class Orologio:
    """Risponde ai pacchetti come da specifica MTP: comandi, dati, risposte, pacchetti vuoti."""

    def __init__(self, pacchetto=512, rifiuta=None, perde=False):
        self.pacchetto, self.rifiuta, self.perde = pacchetto, rifiuta, perde
        self.oggetti = {1: ("Music", 0x3001, 0, b""), 2: ("GARMIN", 0x3001, 0, b""), 3: ("Activity", 0x3001, 2, b""), 4: ("NewFiles", 0x3001, 2, b""), 5: ("GARMIN", 0x3000, 0, b"x")}
        self.entrata, self.uscita, self.attesa, self.sessione, self.comandi = b"", [], None, False, []

    def scrivi(self, b):
        self.entrata += bytes(b)
        assert len(self.entrata) >= 12
        lungo = struct.unpack_from("<I", self.entrata)[0]
        if len(self.entrata) < lungo or (lungo % self.pacchetto == 0 and b):
            return  # manca ancora qualcosa, anche solo il pacchetto vuoto
        assert len(self.entrata) == lungo
        _, tipo, codice, numero = struct.unpack_from("<IHHI", self.entrata)
        corpo, self.entrata = self.entrata[12:], b""
        if tipo == 1:
            p = struct.unpack(f"<{len(corpo) // 4}I", corpo)
            self.comandi.append(codice)
            if codice in (0x100C, 0x100D):
                self.attesa = (codice, p)
                return
            self.rispondi(codice, numero, *self.fai(codice, p))
        else:
            assert tipo == 2 and self.attesa[0] == codice
            self.rispondi(codice, numero, *self.ricevi(codice, self.attesa[1], corpo))

    def fai(self, codice, p):
        if codice == self.rifiuta:
            return 0x2002, None, ()
        if codice == 0x1002:
            self.sessione = True
            return 0x2001, None, ()
        assert self.sessione
        if codice == 0x1003:
            self.sessione = False
            return 0x2001, None, ()
        if codice == 0x1004:
            return 0x2001, struct.pack("<II", 1, 0x20001), ()
        if codice == 0x1007:
            assert p[0] == 0x20001
            dentro = [k for k, o in self.oggetti.items() if o[2] == (0 if p[2] == 0xFFFFFFFF else p[2])]
            return 0x2001, struct.pack(f"<{len(dentro) + 1}I", len(dentro), *dentro), ()
        if codice == 0x1008:
            nome, formato, padre, dati = self.oggetti[p[0]]
            testo = (nome + "\0").encode("utf-16-le")
            return 0x2001, struct.pack("<IHHIHIIIIIIIHII", 0x20001, formato, 0, len(dati), 0, 0, 0, 0, 0, 0, 0, padre, 0, 0, 0) + bytes([len(nome) + 1]) + testo + b"\0\0\0", ()
        raise AssertionError(hex(codice))

    def ricevi(self, codice, p, corpo):
        if codice == self.rifiuta:
            return 0x200C, None, ()
        if codice == 0x100C:
            campi = struct.unpack_from("<IHHIHIIIIIIIHII", corpo)
            n = corpo[52]
            self.nuovo = 100 + len(self.oggetti)
            self.promesso = campi[3]
            assert campi[0] == p[0] and campi[11] == p[1] and corpo[53 + 2 * n:] == b"\0\0\0"
            self.oggetti[self.nuovo] = (corpo[53:53 + 2 * n].decode("utf-16-le").rstrip("\0"), campi[1], p[1], b"")
            return 0x2001, None, (*p, self.nuovo)
        nome, formato, padre, _ = self.oggetti[self.nuovo]
        assert len(corpo) == self.promesso
        self.oggetti[self.nuovo] = (nome, formato, padre, b"" if self.perde else corpo)
        return 0x2001, None, ()

    def rispondi(self, codice, numero, esito, dati, parametri):
        if dati is not None:
            tutto = struct.pack("<IHHI", 12 + len(dati), 2, codice, numero) + dati
            self.uscita.append(tutto)
            if len(tutto) % self.pacchetto == 0:
                self.uscita.append(b"")
        self.uscita.append(struct.pack("<IHHI", 12 + 4 * len(parametri), 3, esito, numero) + struct.pack(f"<{len(parametri)}I", *parametri))

    def leggi(self, n):
        return self.uscita.pop(0)


def apri(o):
    s = mtp.Sessione(o.scrivi, o.leggi, o.pacchetto)
    s.chiedi(mtp.APRI, 1)
    return s


@pytest.mark.parametrize("quanti", [1, 499, 500, 501, 512, 1012, 40_000])
def test_mtp_aggiunge_il_file_in_newfiles(quanti):
    o = Orologio()
    s, dati = apri(o), bytes(i % 251 for i in range(quanti))
    memoria, dove = s.nuovi_file()
    assert (memoria, dove) == (0x20001, 4)
    s.aggiungi(memoria, dove, "coach.fit", dati)
    assert o.oggetti[105] == ("coach.fit", 0x3000, 4, dati)
    assert not o.uscita and not o.entrata


def test_mtp_non_cancella_e_non_scarica_niente():
    o = Orologio()
    s = apri(o)
    s.aggiungi(*s.nuovi_file(), "coach.fit", b"abc")
    assert set(o.comandi) <= {0x1002, 0x1004, 0x1007, 0x1008, 0x100C, 0x100D}


@pytest.mark.parametrize("o", [Orologio(rifiuta=0x100C), Orologio(rifiuta=0x100D), Orologio(perde=True)])
def test_mtp_un_rifiuto_o_una_copia_vuota_sono_errori(o):
    s = apri(o)
    with pytest.raises(mtp.ErroreMtp):
        s.aggiungi(*s.nuovi_file(), "coach.fit", b"abc")


def test_mtp_senza_newfiles():
    o = Orologio()
    del o.oggetti[4]
    with pytest.raises(mtp.ErroreMtp):
        apri(o).nuovi_file()


@pytest.mark.parametrize("occupato,atteso", [(True, "Un altro programma"), (False, "non è riuscita")])
def test_errori_del_cavo_in_parole_semplici(monkeypatch, occupato, atteso):
    def guasto(*_):
        raise mtp.ErroreMtp("x", occupato)
    monkeypatch.setattr(orologio, "_dischi", list)
    monkeypatch.setattr(mtp, "collegato", lambda: "Garmin")
    monkeypatch.setattr(mtp, "copia", guasto)
    with pytest.raises(orologio.ErroreApp, match=atteso):
        orologio.copia({"a.fit": b"1"})


# --- Le pagine ---

def test_dal_coach_all_orologio_con_il_cavo(cliente, disco):
    assert cliente.get("/api/coach/orologio/cavo").get_json() == {"orologio": "Orologio di prova"}
    chiavi = [s["chiave"] for s in cliente.get("/api/coach/orologio").get_json()["sedute"]]
    assert chiavi and cliente.post("/api/coach/orologio/cavo", json={"chiavi": chiavi}).get_json() == {"mandate": len(chiavi)}
    arrivati = sorted((disco / "NewFiles").iterdir())
    assert len(arrivati) == len(chiavi)
    for f in arrivati:
        assert leggi(f.read_bytes())["file_id_mesgs"][0]["type"] == "workout"


def test_scarica_uno_o_piu_file(cliente, disco):
    chiavi = [s["chiave"] for s in cliente.get("/api/coach/orologio").get_json()["sedute"]]
    leggi(cliente.get("/api/coach/orologio/file", query_string={"chiave": chiavi[0]}).data)
    if len(chiavi) > 1:
        assert len(zipfile.ZipFile(io.BytesIO(cliente.get("/api/coach/orologio/file", query_string={"chiave": chiavi}).data)).namelist()) == len(chiavi)


@pytest.mark.parametrize("corpo", [{}, {"chiavi": []}, {"chiavi": ["2020-01-01.facile"]}, {"chiavi": [3]}])
def test_richieste_sbagliate(cliente, disco, corpo):
    assert cliente.post("/api/coach/orologio/cavo", json=corpo).status_code == 400
    assert not (disco / "NewFiles").exists()
