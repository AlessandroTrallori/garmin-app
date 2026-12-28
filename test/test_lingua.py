"""La lingua dell'app: ogni testo ha la sua traduzione, i numeri e i codici non cambiano."""

import re
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "strumenti"))

import archivio
import lingua
import sedute
import server
import testi


@pytest.fixture(autouse=True)
def italiano():
    yield
    lingua.imposta("it")


@pytest.fixture
def pulito(tmp_path, monkeypatch):
    monkeypatch.setattr(archivio, "DATI", tmp_path)
    monkeypatch.setattr(archivio, "FILE_DB", tmp_path / "garmin.db")
    archivio.prepara()
    return tmp_path


def test_nessun_testo_resta_senza_traduzione():
    assert [t for t in testi.pagine() if t not in testi.traduzioni_pagine()] == []
    assert [t for t in testi.programma() if t not in lingua.testi()] == []


@pytest.mark.parametrize("quali", ["pagine", "programma"])
def test_i_valori_e_gli_spazi_sono_gli_stessi(quali):
    for it, en in (testi.traduzioni_pagine() if quali == "pagine" else lingua.testi()).items():
        posti = {int(n) for n in re.findall(r"\{(\d)\}", en)}
        assert posti <= set(range(it.count("{}"))), it
        assert not re.search(r"[{}]", re.sub(r"\{\d\}", "", en)), it
        assert (it[:1] == " ", it[-1:] == " ") == (en[:1] == " ", en[-1:] == " "), it
        assert en.strip(), it


def test_i_numeri_non_cambiano_traducendo():
    """Una dose, una soglia o un limite devono essere uguali nelle due lingue."""
    cifre = lambda t: sorted(re.findall(r"\d+", re.sub(r"\{\d?\}", "", t)))  # noqa: E731
    diversi = [it for d in (lingua.testi(), testi.traduzioni_pagine()) for it, en in d.items() if cifre(it) != cifre(en)]
    assert [t for t in diversi if t not in NUMERI_IN_PAROLE] == []


NUMERI_IN_PAROLE = {"1 volta a settimana"}  # «Once a week»


def test_i_blocchi_delle_sedute_hanno_un_nome_inglese():
    pagine = testi.traduzioni_pagine()
    sorgente = "".join((Path(server.__file__).parent / f"{x}.py").read_text(encoding="utf-8") for x in ("coach", "sedute"))
    nomi = set(re.findall(r'\{"testo": "([^"]+)"', sorgente)) | {t[1] for t in sedute.TOCCHI.values()}
    assert nomi and not [n for n in nomi if n not in pagine]


def test_tr():
    assert lingua.tr("Prova, {}", "5 min") == "Prova, 5 min"
    assert lingua.virgola("1.5 km") == "1,5 km"
    lingua.imposta("en")
    assert lingua.tr("Prova, {}", "5 min") == "Test, 5 min"
    assert lingua.virgola("1.5 km") == "1.5 km"
    assert lingua.tr("Un testo mai visto: {}", 3) == "Un testo mai visto: 3"
    with pytest.raises(archivio.ErroreApp):
        lingua.imposta("fr")


def test_codici_e_nomi_propri_non_si_traducono():
    lingua.imposta("en")
    dato = {"id": 1, "nome": "Corsa facile", "sport": "corsa", "tipo": "facile", "punti": [1, 2], "titolo": "Corsa facile"}
    assert lingua.traduci(dato) == {**dato, "titolo": lingua.testi()["Corsa facile"]}


SALVATI = [
    "Tocca Borgo, Prati e Villa Ada. Tratti principali: Via Appia, Viale Libia e Via Cola di Rienzo. 3,0 km tra boschi, prati o parchi.",
    "Parte come «Giro del parco», poi dopo 1,9 km cambia strada: 5,7 km mai percorsi.",
    "63% più lungo della tua uscita tipica.",
    "Anello a nord",
    "Variante da Prati",
    "20 minuti all'aperto entro mezzogiorno",
    "Almeno 6.500 passi",
    "10 min avvio molto facile, 50 min facile e regolare, 5 min defaticamento",
    "15 min di riscaldamento, 4 × 6 min a ritmo soglia (2 min di recupero piano), 10 min di defaticamento",
]


@pytest.mark.parametrize("testo", SALVATI)
def test_un_testo_salvato_segue_la_lingua_e_torna_uguale(testo):
    assert lingua.rileggi(testo, "it") == testo
    lingua.imposta("en")
    inglese = lingua.rileggi(testo, "it")
    assert inglese != testo
    lingua.imposta("it")
    assert lingua.rileggi(inglese, "en") == testo


def test_calendario_cambia_solo_cio_che_ha_scritto_il_coach():
    lingua.imposta("en")
    riga = {"id": 1, "titolo": "Corsa facile", "note": "Corsa facile", "origine": None, "lingua": None}
    assert lingua.rileggi_piano(riga) == {"id": 1, "titolo": "Corsa facile", "note": "Corsa facile", "origine": None}
    assert lingua.rileggi_piano({**riga, "origine": "coach"})["titolo"] == lingua.testi()["Corsa facile"]


def test_prima_apertura_e_scelta(pulito):
    c, testata = server.app.test_client(), {"Host": server.HOST_AMMESSI[0] if isinstance(server.HOST_AMMESSI, (list, tuple)) else sorted(server.HOST_AMMESSI)[0], "X-App": "garmin"}
    assert '<html lang="en">' in c.get("/", headers={**testata, "Accept-Language": "en-US,en;q=0.9"}).get_data(as_text=True)
    assert c.post("/api/lingua", json={"lingua": "it"}, headers=testata).status_code == 200
    # Una volta scelta, il browser non conta più.
    assert '<html lang="it">' in c.get("/", headers={**testata, "Accept-Language": "en-US,en;q=0.9"}).get_data(as_text=True)
    assert c.post("/api/lingua", json={"lingua": "fr"}, headers=testata).status_code == 400


def test_dove_l_app_era_gia_in_uso_resta_l_italiano(pulito):
    with archivio.database() as db:
        db.execute("INSERT INTO attivita (id, inizio, dati_garmin, scaricata_il) VALUES (1, '2026-01-01T10:00:00', '{}', '2026-01-01')")
    assert lingua.prepara("en") == "it"


def test_calendario_vecchio_senza_colonna_lingua(pulito):
    db = sqlite3.connect(next(pulito.glob("garmin.db")))
    db.execute("ALTER TABLE pianificati DROP COLUMN lingua")
    db.commit()
    db.close()
    archivio.prepara()
    with archivio.database() as db:
        assert "lingua" in {r["name"] for r in db.execute("PRAGMA table_info(pianificati)")}
