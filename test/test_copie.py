"""Copia di sicurezza: che cosa contiene, quante ne restano, come si torna indietro."""

import json
import zipfile
from datetime import date, timedelta

import pytest

import archivio
import copie


@pytest.fixture
def dati(tmp_path, monkeypatch):
    d = tmp_path / "dati"
    monkeypatch.setattr(archivio, "DATI", d)
    monkeypatch.setattr(archivio, "FILE_DB", d / "garmin.db")
    monkeypatch.setattr(archivio, "FILE_ENV", d / ".env")
    monkeypatch.setattr(copie.Path, "home", lambda: tmp_path / "casa")
    archivio.prepara()
    archivio.salva_chiave("segreta")
    archivio.salva_profilo("x", "prima")
    return d


def test_copia_e_ritorno(dati):
    nome = copie.crea()
    with zipfile.ZipFile(dati / "copie" / nome) as z:
        assert z.namelist() == ["garmin.db"] and b"segreta" not in z.read("garmin.db")
    archivio.salva_profilo("x", "dopo")
    copie.ripristina(nome)
    assert archivio.leggi_profilo("x") == "prima" and archivio.leggi_chiave() == "segreta"
    prima = next(x for x in copie.elenco() if x["prima"])
    copie.ripristina(prima["nome"])
    assert archivio.leggi_profilo("x") == "dopo"


def test_copia_rovinata_non_tocca_niente(dati):
    nome = copie.crea()
    (dati / "copie" / nome).write_bytes(b"non uno zip")
    with pytest.raises(archivio.ErroreApp):
        copie.ripristina(nome)
    with zipfile.ZipFile(dati / "copie" / nome, "w") as z:
        z.writestr("garmin.db", b"non un database" * 500)
    with pytest.raises(archivio.ErroreApp):
        copie.ripristina(nome)
    assert archivio.leggi_profilo("x") == "prima" and not [x for x in copie.elenco() if x["prima"]]


def test_solo_i_propri_file(dati):
    cartella = dati / "copie"
    cartella.mkdir()
    (cartella / "mio.zip").write_text("x")
    a = date.today()
    for n in range(1, 60):
        (cartella / f"oltrepasso-{(a - timedelta(days=n)).isoformat()}.zip").write_text("x")
    copie.crea()
    giorni = {x["data"] for x in copie.elenco()}
    assert (cartella / "mio.zip").exists() and {(a - timedelta(days=n)).isoformat() for n in range(7)} <= giorni and len(giorni) <= 10
    for nome in ("../garmin.db", "mio.zip", "/etc/passwd"):
        with pytest.raises(archivio.ErroreApp):
            copie.percorso(nome)


def test_un_mese_resta_un_anno():
    a = date(2026, 12, 30)
    tenute = copie.da_tenere([a - timedelta(days=n) for n in range(700)])
    assert len(tenute) <= 7 + 12 and date(2026, 3, 1) in tenute and min(tenute) >= date(2026, 1, 1)


def test_cambio_cartella_e_giornaliera(dati, tmp_path):
    copie.scegli("documenti")
    assert len(list((tmp_path / "casa/Documents/Oltrepasso").iterdir())) == 1 and copie.stato()["luogo"] == "documenti"
    with pytest.raises(archivio.ErroreApp):
        copie.scegli("icloud")
    copie.giornaliera()
    assert len(copie.elenco()) == 1
    # Cartella non scrivibile: si torna a quella di prima e si dice.
    (dati / "copie").write_text("un file al posto della cartella")
    with pytest.raises(archivio.ErroreApp):
        copie.scegli("app")
    assert copie.luogo() == "documenti" and json.loads((dati / "copie.json").read_text())["errore"] is False
