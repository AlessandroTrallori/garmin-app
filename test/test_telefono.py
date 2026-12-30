"""Il giro dei dati verso il telefono: da un finto Garmin al pacco che solo il telefono apre."""

import base64
import gzip
import json
import sys
from pathlib import Path

import pytest

pytest.importorskip("cryptography")
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

sys.path[:0] = [str(Path(__file__).resolve().parent.parent / "telefono"), str(Path(__file__).resolve().parent)]
import archivio
import postino
from test_sincronizza import CHIAVE, FIT, garmin  # noqa: F401


def telefono():
    segreta = ec.generate_private_key(ec.SECP256R1())
    return segreta, base64.b64encode(segreta.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)).decode()


def apri(segreta, file):
    b = file.read_bytes()
    assert b[:4] == b"OLT1"
    comune = segreta.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), b[4:69]))
    chiave = HKDF(hashes.SHA256(), 32, salt=b"", info=b"oltrepasso").derive(comune)
    return json.loads(gzip.decompress(AESGCM(chiave).decrypt(b[69:81], b[81:], file.name.encode())))


@pytest.fixture
def giro(garmin, monkeypatch, tmp_path):  # noqa: F811
    spazio = tmp_path / "spazio"
    spazio.mkdir()
    n = [0]

    def corri(**ambiente):
        for nome in ("TELEFONO", "TUTTO", "RICHIESTA"):
            monkeypatch.setenv(nome, ambiente.get(nome, ""))
        monkeypatch.setenv("CHIAVE_GARMIN", ambiente.get("CHIAVE_GARMIN", CHIAVE))
        # Ogni giro parte da un computer vuoto, come su GitHub.
        n[0] += 1
        monkeypatch.setattr(archivio, "FILE_DB", tmp_path / f"{n[0]}.db")
        monkeypatch.setattr(archivio, "CARTELLA_FIT", tmp_path / f"fit{n[0]}")
        assert postino.main(spazio) == 0
        return json.loads((spazio / "stato.json").read_text()) if (spazio / "stato.json").exists() else None
    corri.spazio, corri.garmin = spazio, garmin
    corri.pacchi = lambda: sorted((spazio / "pacchi").glob("*.bin"))
    return corri


def test_primo_giro_porta_tutto_e_in_chiaro_non_resta_nulla(giro):
    for k in range(1, 41):
        giro.garmin.aggiungi(k, k * 5)
    giro.garmin.file = {1: FIT}
    segreta, pubblica = telefono()
    stato = giro(TELEFONO=pubblica, RICHIESTA="abc-1")
    assert stato["errore"] is None and stato["richiesta"] == "abc-1" and set(stato) == {"telefono", "ultimo", "errore", "richiesta", "riuscito"}
    (file,) = giro.pacchi()
    d = apri(segreta, file)
    assert file.name.endswith("-tutto.bin") and len(d["attivita"]) == 40 and len(d["salute"]) > 1000 and d["profilo"]["zone_fc"]
    assert {t[0]: t[1] for t in d["tracce"]}[1] == "ok"
    for f in giro.spazio.rglob("*"):
        assert not f.is_file() or (CHIAVE.encode() not in f.read_bytes() and b"Corsa" not in f.read_bytes())
    with pytest.raises(Exception):
        apri(telefono()[0], file)


def test_poi_solo_le_novita(giro, monkeypatch):
    for k in range(1, 41):
        giro.garmin.aggiungi(k, k * 5)
    segreta, pubblica = telefono()
    giro(TELEFONO=pubblica)
    (giro.spazio / "pacchi" / giro.pacchi()[0].name).rename(giro.spazio / "pacchi" / "20990101T000000Z-tutto.bin")
    giro.garmin.aggiungi(99, 0)
    giro.garmin.richieste.clear()
    giro()
    d = apri(segreta, next(f for f in giro.pacchi() if "tutto" not in f.name))
    assert 99 in [a[0] for a in d["attivita"]] and len(d["attivita"]) <= 4
    assert len({s[0] for s in d["salute"]}) <= 8 and giro.garmin.conta("download") == len(d["attivita"])


def test_errori_senza_dettagli(giro, capsys):
    segreta, pubblica = telefono()
    assert giro() is None  # nessun telefono: non chiama Garmin
    assert giro.garmin.richieste == []
    assert giro(TELEFONO=pubblica, CHIAVE_GARMIN="")["errore"] == "manca"
    stato = giro(CHIAVE_GARMIN="sbagliata")
    assert stato["errore"] == "chiave" and "riuscito" not in stato and "sbagliata" not in capsys.readouterr().out
    assert giro()["errore"] is None and giro.pacchi()[0].name.endswith("-tutto.bin")  # il primo riuscito porta tutto
    with pytest.raises(ValueError):
        giro(TELEFONO="non-una-chiave")


def test_telefono_nuovo_riparte_da_capo(giro):
    giro.garmin.aggiungi(1, 1)
    giro(TELEFONO=telefono()[1])
    segreta, pubblica = telefono()
    giro(TELEFONO=pubblica)
    (file,) = giro.pacchi()
    assert apri(segreta, file)["attivita"]
