"""Le sedute del coach sull'orologio senza cavo, passando da Intervals.icu.

Garmin accetta allenamenti solo dai servizi autorizzati. Intervals.icu lo è, è gratuito e ha un'API ufficiale con una
chiave personale: l'app scrive le sedute nel suo calendario, lui le passa a Garmin Connect e da lì all'orologio.
Escono dal computer solo giorno, titolo, durate e limiti di battito delle sedute scelte, e solo dopo che chi usa
l'app ha incollato la sua chiave.
"""

from __future__ import annotations

import logging
import re
from datetime import date, timedelta

import requests

import archivio
import orologio
from archivio import ErroreApp
from lingua import tr

INDIRIZZO = "https://intervals.icu/api/v1/athlete/0"  # 0 = l'atleta della chiave
CHIAVE = "INTERVALS_API_KEY"
SEGNO = "coach-allenamenti:"  # le nostre sedute si riconoscono da qui: le altre del calendario non si toccano
tipi_intervals = {"corsa": "Run", "bici": "Ride", "nuoto": "Swim", "cammino": "Walk"}  # la forza non passa: a Garmin arriva solo la prima riga
GIORNI_AVANTI = 7  # Intervals.icu passa a Garmin solo i prossimi sette giorni
# Nel testo di Intervals.icu un numero prima della durata verrebbe letto come durata.
SENZA_NUMERI = {"6 allunghi da 15 secondi, ripartendo con calma": "allunghi, ripartendo con calma", "4 × 2 min di pedalata più rapida, stesso sforzo": "pedalata più rapida, stesso sforzo"}


def _chiama(metodo: str, percorso: str = "", chiave: str | None = None, **altro):
    chiave = chiave or archivio.leggi_segreto(CHIAVE)
    if not chiave:
        raise ErroreApp(tr("Prima collega Intervals.icu."))
    try:
        r = requests.request(metodo, INDIRIZZO + percorso, auth=("API_KEY", chiave), timeout=25, allow_redirects=False, **altro)
    except requests.RequestException as e:
        logging.warning("Intervals.icu: %s", type(e).__name__)
        raise ErroreApp(tr("Non riesco a raggiungere Intervals.icu. Controlla la connessione e riprova.")) from None
    if r.status_code in (401, 403):
        raise ErroreApp(tr("Intervals.icu non accetta la chiave. Copiala di nuovo dalle sue impostazioni."))
    if r.status_code == 429:
        raise ErroreApp(tr("Intervals.icu chiede di aspettare un po'. Riprova tra qualche minuto."))
    if r.status_code != 200:
        logging.warning("Intervals.icu: %s %s, risposta %s", metodo, percorso.split("?")[0], r.status_code)
        raise ErroreApp(tr("Intervals.icu ha risposto con un errore ({}). Riprova più tardi.", r.status_code))
    try:
        return r.json()
    except ValueError:
        raise ErroreApp(tr("Intervals.icu ha risposto in un modo che non capisco. Riprova più tardi.")) from None


# --- Il collegamento ---------------------------------------------------------------------------------------

def _garmin(atleta: dict) -> str:
    """A che punto è il passaggio verso Garmin, come lo dice Intervals.icu."""
    if not atleta.get("icu_garmin_training"):
        return "da_collegare"
    return "pronto" if atleta.get("icu_garmin_upload_workouts") else "da_accendere"


def collega(chiave: str) -> str:
    chiave = chiave.strip()
    if not chiave or len(chiave) > 200 or not chiave.isascii() or not chiave.isprintable() or any(c.isspace() for c in chiave):
        raise ErroreApp(tr("La chiave è vuota o contiene spazi. Copiala di nuovo da Intervals.icu."))
    atleta = _chiama("GET", chiave=chiave)  # si salva solo una chiave accettata
    archivio.salva_segreto(CHIAVE, chiave)
    return _garmin(atleta)


def scollega() -> None:
    archivio.salva_segreto(CHIAVE, None)


def stato(oggi: date) -> dict:
    """`garmin`: None senza chiave, altrimenti da_collegare, da_accendere o pronto. `inviate`: {chiave seduta: errore o None}."""
    if not archivio.leggi_segreto(CHIAVE):
        return {"garmin": None, "inviate": {}}
    return {"garmin": _garmin(_chiama("GET")), "inviate": {k: _errore(e) for k, e in _nostre(oggi, oggi + timedelta(days=100)).items()}}


def _errore(evento: dict) -> str | None:
    """L'ultimo rifiuto di Garmin su quella seduta, se c'è."""
    errori = [e.get("message") for e in evento.get("push_errors") or [] if isinstance(e, dict) and "garmin" in str(e.get("service", "")).lower()]
    return str(errori[-1])[:200] if errori and errori[-1] else None


def _nostre(da: date, a: date) -> dict[str, dict]:
    eventi = _chiama("GET", f"/events?oldest={da.isoformat()}&newest={a.isoformat()}")
    return {e["external_id"][len(SEGNO):]: e for e in eventi if str(e.get("external_id") or "").startswith(SEGNO)}


# --- La seduta in parole di Intervals.icu -------------------------------------------------------------------

def _soglie(impostazioni: list[dict], tipo: str) -> dict:
    return next((x for x in impostazioni if tipo in (x.get("types") or [])), None) or next((x for x in impostazioni if x.get("other")), {})


def _durata(s: int) -> str:
    m, r = divmod(round(s), 60)
    return (f"{m}m" if m else "") + (f"{r}s" if r else "")


def _riga(p: dict, tipo: str, soglie: dict) -> str:
    # Il trattino iniziale dice «passo»; nomi senza cifre, perché la prima cifra è la durata.
    nome = re.sub(r"\s+", " ", re.sub(r"[\d%^<>*#]", "", p["wkt_step_name"])).strip(" ,-") or "passo"
    limiti = ""
    if p["target_type"] == "heart_rate":
        basso, alto = p["custom_target_value_low"] - 100, p["custom_target_value_high"] - 100
        # I battiti viaggiano in percentuale della soglia (o della massima) che Intervals.icu conosce: li riconverte lui.
        base, unita = (soglie["lthr"], "LTHR") if soglie.get("lthr") else (soglie["max_hr"], "HR") if soglie.get("max_hr") else (None, "")
        if base:
            limiti = f" {round(100 * basso / base)}-{round(100 * alto / base)}% {unita}"
    if not limiti and tipo == "Ride":
        limiti = " freeride"
    return f"- {nome} {_durata(p['duration_value'] / 1000)}{limiti} intensity={p['intensity']}"


def testo(s: dict, zone: list | None, soglie: dict) -> str:
    s = {**s, "struttura": [{**b, "testo": SENZA_NUMERI.get(b["testo"], b["testo"])} for b in s["struttura"]]}
    blocchi: list[list[str]] = [[]]
    for p in orologio.passi(s, zone):
        if p["duration_type"] == "repeat_until_steps_cmplt":
            coppia = blocchi[-1][-2:]
            del blocchi[-1][-2:]
            blocchi += [[f"{tr('Ripetute')} {p['target_value']}x", *coppia], []]
        else:
            blocchi[-1].append(_riga(p, tipi_intervals[s["sport"]], soglie))
    return "\n\n".join("\n".join(b) for b in blocchi if b)


# --- L'invio ------------------------------------------------------------------------------------------------

def _capita(evento: dict, s: dict) -> bool:
    """Intervals.icu restituisce come ha letto la seduta: devono esserci i passi, e il tempo deve tornare."""
    letta = evento.get("workout_doc") or {}
    return bool(letta.get("steps")) and abs((letta.get("duration") or 0) - s["durata_s"]) <= 5


def manda(scelte: list[dict], nel_piano: set[str], zone: dict, fc_soglia: dict, da: date, a: date) -> dict:
    """Scrive le sedute e toglie quelle nostre, tra `da` e `a`, che il piano non prevede più. Ripetere non crea doppioni."""
    atleta = _chiama("GET")
    impostazioni = [x for x in atleta.get("sportSettings") or _chiama("GET", "/sport-settings") if isinstance(x, dict)]
    eventi = []
    for s in scelte:
        tipo = tipi_intervals[s["sport"]]
        soglie = _soglie(impostazioni, tipo)
        if soglie.get("id") and not soglie.get("lthr") and not soglie.get("max_hr") and fc_soglia.get(s["sport"]):
            # Account appena creato: senza una soglia i limiti di battito andrebbero persi.
            soglie["lthr"] = round(fc_soglia[s["sport"]])
            _chiama("PUT", f"/sport-settings/{soglie['id']}?recalcHrZones=true", json={"lthr": soglie["lthr"]})
        eventi.append({"category": "WORKOUT", "type": tipo, "name": tr(s["titolo"]), "start_date_local": f"{s['data']}T00:00:00", "external_id": SEGNO + s["chiave"],
                       "target": "HR", "description": testo(s, zone.get(s["sport"]), soglie)})
    scritti = {str(e.get("external_id")): e for e in _chiama("POST", "/events/bulk?upsert=true", json=eventi)}
    male = [s for s in scelte if not _capita(scritti.get(SEGNO + s["chiave"], {}), s)]
    vecchie = [k for k in _nostre(da, a) if k not in nel_piano]
    if via := [*vecchie, *(s["chiave"] for s in male)]:
        _chiama("PUT", "/events/bulk-delete", json=[{"external_id": SEGNO + k} for k in via])
    if male:
        raise ErroreApp(tr("Intervals.icu non ha letto bene {}: per non mandarti un allenamento sbagliato non è partita.", ", ".join(f"«{tr(s['titolo'])}»" for s in male)))
    return {"mandate": len(scelte), "tolte": len(vecchie), "garmin": _garmin(atleta)}
