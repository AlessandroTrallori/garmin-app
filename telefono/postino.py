"""Porta i dati di Garmin al telefono. Gira in uno spazio GitHub privato, vedi telefono/postino.yml.

Scarica le novità, le chiude in un pacco che solo il telefono sa aprire e tiene in chiaro soltanto date ed esito.
Non stampa mai dati, chiavi o risposte di Garmin.
"""

from __future__ import annotations

import base64
import gzip
import json
import os
import re
import sys
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

os.environ["GARMIN_APP_DATI"] = os.environ.get("GARMIN_APP_DATI") or tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cryptography.hazmat.primitives import hashes, serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import ec  # noqa: E402
from cryptography.hazmat.primitives.ciphers.aead import AESGCM  # noqa: E402
from cryptography.hazmat.primitives.kdf.hkdf import HKDF  # noqa: E402

import archivio  # noqa: E402
import sincronizza  # noqa: E402

GIORNI_PRIMA = 14  # le attività recenti possono cambiare ancora
GIORNI_TENUTI = 90
FIRMA = b"OLT1"


def _pubblica(testo: str) -> ec.EllipticCurvePublicKey:
    return ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), base64.b64decode(testo, validate=True))


def chiudi(dati: bytes, telefono: str, nome: str) -> bytes:
    """Il pacco si apre solo con la metà segreta che sta nel telefono e non ne esce mai."""
    usa_e_getta = ec.generate_private_key(ec.SECP256R1())
    segreto = HKDF(hashes.SHA256(), 32, salt=b"", info=b"oltrepasso").derive(usa_e_getta.exchange(ec.ECDH(), _pubblica(telefono)))
    punto = usa_e_getta.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    nonce = os.urandom(12)
    return FIRMA + punto + nonce + AESGCM(segreto).encrypt(nonce, dati, nome.encode())


def _scarica(chiave: str, dal: date | None) -> list[str]:
    """Riempie un archivio nuovo con tutto (dal = None) o solo con le novità. Restituisce gli avvisi."""
    archivio.prepara()
    if dal:
        archivio.salva_profilo("sincronizzazione", {"salute": {f.nome: {"recente": dal.isoformat(), "fine": True} for f in sincronizza.FONTI}})
    with sincronizza.SessioneCortese() as sessione:
        garmin = sincronizza.Garmin(sessione, chiave)
        sincronizza._scarica_attivita(garmin)
        if dal:
            with archivio.database() as db:
                db.execute("DELETE FROM attivita WHERE inizio < ?", ((dal - timedelta(days=GIORNI_PRIMA)).isoformat(),))
        sincronizza._scarica_profilo(garmin)
        negate = sincronizza._scarica_salute_recente(garmin)
        sincronizza._scarica_tracce(garmin, riprova=False)
        if not dal:
            sincronizza._scarica_salute_storica(garmin, negate)
    return sincronizza.stato()["avvisi"]


def _pacco(avvisi: list[str]) -> bytes:
    with archivio.database() as db:
        contenuto = {
            "versione": 1, "avvisi": avvisi,
            "attivita": [list(r) for r in db.execute("SELECT id, inizio, dati_garmin, scaricata_il FROM attivita")],
            "salute": [list(r) for r in db.execute("SELECT giorno, fonte, dati_garmin, scaricata_il FROM salute")],
            "tracce": [[r["id"], r["stato"], base64.b64encode(r["dati"]).decode() if r["dati"] else None, r["letta_il"]] for r in db.execute("SELECT * FROM tracce")],
            "profilo": {k: v for k in ("zone_fc", "impostazioni") if (v := archivio.leggi_profilo(k)) is not None},
        }
    return gzip.compress(json.dumps(contenuto, ensure_ascii=False).encode())


def _leggi(file: Path) -> dict:
    try:
        x = json.loads(file.read_text(encoding="utf-8"))
        return x if isinstance(x, dict) else {}
    except (OSError, ValueError):
        return {}


def main(spazio: Path) -> int:
    ora = datetime.now(timezone.utc).replace(microsecond=0)
    stato = _leggi(spazio / "stato.json")
    telefono = os.environ.get("TELEFONO", "").strip()
    if telefono:
        _pubblica(telefono)  # un valore sbagliato si ferma qui
    elif not (telefono := stato.get("telefono", "")):
        print("Nessun telefono collegato: non c'è niente da fare.")
        return 0
    nuovo = telefono != stato.get("telefono")
    tutto = nuovo or os.environ.get("TUTTO") == "true" or not stato.get("riuscito")
    esito = {**stato, "telefono": telefono, "ultimo": ora.isoformat(), "errore": None}
    if re.fullmatch(r"[\w-]{1,40}", richiesta := os.environ.get("RICHIESTA", "")):
        esito["richiesta"] = richiesta
    try:
        if not (chiave := os.environ.get("CHIAVE_GARMIN", "").strip()):
            raise archivio.ErroreApp("manca")
        avvisi = _scarica(chiave, None if tutto else date.fromisoformat(stato["riuscito"][:10]))
        nome = f"{ora:%Y%m%dT%H%M%SZ}{'-tutto' if tutto else ''}.bin"
        cartella = spazio / "pacchi"
        cartella.mkdir(parents=True, exist_ok=True)
        if nuovo:  # quelli di prima li apriva solo l'altro telefono
            for vecchio in cartella.glob("*.bin"):
                vecchio.unlink()
        (cartella / nome).write_bytes(chiudi(_pacco(avvisi), telefono, nome))
        limite = f"{ora - timedelta(days=GIORNI_TENUTI):%Y%m%dT%H%M%SZ}"
        for vecchio in cartella.glob("*.bin"):
            if vecchio.name < limite:
                vecchio.unlink()
        esito["riuscito"] = ora.isoformat()
    except archivio.ErroreApp as errore:
        testo = str(errore)
        esito["errore"] = {"manca": "manca", sincronizza.CHIAVE_RIFIUTATA: "chiave", sincronizza.SENZA_RETE: "rete", sincronizza.TROPPE_RICHIESTE: "troppe"}.get(testo, "garmin")
    except Exception as errore:
        esito["errore"] = "imprevisto"
        print(f"Errore imprevisto: {type(errore).__name__}")
    (spazio / "stato.json").write_text(json.dumps(esito, indent=1), encoding="utf-8")
    print("Esito:", esito["errore"] or "fatto")
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
