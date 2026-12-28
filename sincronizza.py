"""Scarica in sottofondo attività, salute e tracce da Garmin nel database locale."""

from __future__ import annotations

import json
import logging
import os
import threading
import time
import traceback
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

import requests
from garmin_personal_api import (
    GarminPersonalApiClient,
    GarminPersonalApiError,
    HttpError,
    PersonalApiAuthenticator,
)

import archivio
import traccia_fit
from archivio import ErroreApp
from lingua import tr

PAUSA = 0.6  # secondi fra due richieste
ATTESE_429 = (15, 60, 180)
ATTESA_MASSIMA = 300
ATTESE_RETE = (2, 6)
PAGINA = 100
GIORNI_ATTIVITA_RECENTI = 14
GIORNI_SALUTE_INIZIALI = 90
GIORNI_SALUTE_RECENTI = 7
BLOCCO = 28  # il limite più stretto fra quelli documentati
GIORNI_VUOTI = 182
PRIMA_DATA = date(2008, 1, 1)
RIFIUTI_DI_FILA = 3

CHIAVE_RIFIUTATA = "Garmin non accetta la chiave: è sbagliata, scaduta o revocata. Creane una nuova e incollala qui."
SENZA_RETE = "Non riesco a raggiungere Garmin. Controlla la connessione e riprova: quanto già scaricato è salvo."
TROPPE_RICHIESTE = "Garmin chiede di rallentare. Riprova fra un'ora: quanto già scaricato è salvo."
INATTESA = "Garmin ha risposto in modo inatteso. Riprova più tardi."

_registro = logging.getLogger(__name__)
_blocco = threading.Lock()
_dormi = time.sleep
_FERMO = {"attiva": False, "fase": None, "fatto": 0, "totale": 0, "errore": None, "avvisi": []}
_stato: dict = dict(_FERMO)


# --- Interfaccia -----------------------------------------------------------------------------

def stato() -> dict:
    with _blocco:
        copia = {**_stato, "avvisi": list(_stato["avvisi"])}
    return {**copia, "ultima": _memoria().get("ultima")}


def avvia(completa: bool = False) -> None:
    """Parte in sottofondo; se uno scaricamento è già in corso non fa nulla."""
    with _blocco:
        if _stato["attiva"]:
            return
        _stato.update(_FERMO, attiva=True, fase=tr("Mi collego"), avvisi=[])
    try:
        threading.Thread(target=_esegui, args=(completa,), name="sincronizza", daemon=True).start()
    except RuntimeError:
        _aggiorna(attiva=False, fase=None)
        raise ErroreApp(tr("Non riesco ad avviare lo scaricamento. Riavvia l'app.")) from None


def verifica_chiave(chiave: str) -> None:
    with SessioneCortese(paziente=False) as sessione:
        _ottieni_token(sessione, chiave, nuovo=True)


# --- Stato -----------------------------------------------------------------------------------

def _aggiorna(**campi) -> None:
    with _blocco:
        _stato.update(campi)


def _avvisa(testo: str) -> None:
    with _blocco:
        if testo not in _stato["avvisi"]:
            _stato["avvisi"].append(testo)


def _memoria() -> dict:
    dati = archivio.leggi_profilo("sincronizzazione")
    return dati if isinstance(dati, dict) else {}


def _ricorda(**campi) -> None:
    archivio.salva_profilo("sincronizzazione", {**_memoria(), **campi})


def _esegui(completa: bool) -> None:
    errore = None
    try:
        chiave = archivio.leggi_chiave()
        if chiave is None:
            raise ErroreApp(tr("Manca la chiave Garmin."))
        if completa:
            _ricorda(attivita_complete=False, salute={})
        with SessioneCortese() as sessione:
            garmin = Garmin(sessione, chiave)
            _scarica_attivita(garmin)
            _scarica_profilo(garmin)
            negate = _scarica_salute_recente(garmin)
            _scarica_tracce(garmin, riprova=completa)
            _scarica_salute_storica(garmin, negate)
        _ricorda(ultima=archivio.adesso())
    except ErroreApp as previsto:
        errore = str(previsto)
    except Exception as imprevisto:
        # Il testo dell'errore può contenere risposte di Garmin: si annota solo dove è successo.
        punto = traceback.extract_tb(imprevisto.__traceback__)[-1]
        _registro.error("Scaricamento interrotto: %s in %s:%s", type(imprevisto).__name__, Path(punto.filename).name, punto.lineno)
        errore = tr("Lo scaricamento si è interrotto per un errore imprevisto. Riprova: quanto già scaricato è salvo.")
    finally:
        _aggiorna(attiva=False, fase=None, fatto=0, totale=0, errore=errore)


# --- Collegamento con Garmin -----------------------------------------------------------------

class Rifiuto(Exception):
    """Garmin ha risposto di no a una singola richiesta."""

    def __init__(self, codice: int | None) -> None:
        super().__init__(str(codice))
        self.codice = codice


class SessioneCortese(requests.Session):
    """Distanzia le richieste e ritenta quando serve, anche per il client ufficiale."""

    def __init__(self, paziente: bool = True) -> None:
        super().__init__()
        self._paziente = paziente
        self._ultima_richiesta: float | None = None

    def request(self, method, url, **opzioni):
        attese_rete = list(ATTESE_RETE if self._paziente else ATTESE_RETE[:1])
        attese_429 = list(ATTESE_429 if self._paziente else ())
        while True:
            self._distanzia()
            try:
                risposta = super().request(method, url, **opzioni)
            except (requests.ConnectionError, requests.Timeout, requests.exceptions.ChunkedEncodingError):
                if not attese_rete:
                    raise ErroreApp(SENZA_RETE) from None
                _dormi(attese_rete.pop(0))
                continue
            if risposta.status_code == 429:
                indicata = _retry_after(risposta.headers.get("Retry-After"))
                if not attese_429 or (indicata or 0) > ATTESA_MASSIMA:
                    raise ErroreApp(TROPPE_RICHIESTE)
                crescente = attese_429.pop(0)
                self._aspetta_garmin(crescente if indicata is None else max(1, indicata))
                continue
            if risposta.status_code >= 500 and attese_rete:
                _dormi(attese_rete.pop(0))
                continue
            return risposta

    @staticmethod
    def _aspetta_garmin(secondi: float) -> None:
        fase = _stato["fase"]
        _aggiorna(fase=tr("Pausa chiesta da Garmin"))
        _dormi(secondi)
        _aggiorna(fase=fase)

    def _distanzia(self) -> None:
        if self._ultima_richiesta is not None:
            manca = PAUSA - (time.monotonic() - self._ultima_richiesta)
            if manca > 0:
                _dormi(manca)
        self._ultima_richiesta = time.monotonic()


def _retry_after(valore: str | None) -> float | None:
    """Secondi da attendere: l'intestazione può contenere un numero o una data."""
    if not valore:
        return None
    if valore.strip().isdecimal():
        return float(valore)
    try:
        quando = parsedate_to_datetime(valore)
    except (TypeError, ValueError):
        return None
    if quando.tzinfo is None:
        quando = quando.replace(tzinfo=timezone.utc)
    return max(0.0, (quando - datetime.now(timezone.utc)).total_seconds())


def _ottieni_token(sessione: requests.Session, chiave: str, nuovo: bool = False) -> str:
    if not chiave.isascii() or not chiave.isprintable():
        raise ErroreApp(tr("La chiave contiene caratteri non validi. Copiala di nuovo da Garmin."))
    try:
        autenticazione = PersonalApiAuthenticator(session=sessione, bearer_token_cache_file=archivio.FILE_TOKEN)
        return autenticazione.obtain_token(chiave, force_refresh=nuovo).access_token
    except HttpError as errore:
        if errore.status_code in (400, 401, 403, 404):
            raise ErroreApp(CHIAVE_RIFIUTATA) from None
        raise ErroreApp(tr("Garmin ha un problema (codice {}). Riprova più tardi.", errore.status_code)) from None
    except (GarminPersonalApiError, requests.RequestException):
        raise ErroreApp(INATTESA) from None


class Garmin:
    """Client ufficiale con rinnovo del token ed errori senza dati riservati."""

    def __init__(self, sessione: requests.Session, chiave: str) -> None:
        self._sessione, self._chiave = sessione, chiave
        self._client = GarminPersonalApiClient(_ottieni_token(sessione, chiave), session=sessione)
        self._rinnovato: float | None = None

    def chiedi(self, metodo: str, *argomenti, **opzioni):
        """Chiama un metodo del client. Lancia Rifiuto se la singola richiesta non è riuscita."""
        try:
            return self._prova(metodo, *argomenti, **opzioni)
        except Rifiuto as rifiuto:
            # Un secondo 401 subito dopo il rinnovo riguarda quella richiesta, non il token.
            appena_rinnovato = self._rinnovato is not None and time.monotonic() - self._rinnovato < 600
            if rifiuto.codice != 401 or appena_rinnovato:
                raise
        self._client.update_bearer_token(_ottieni_token(self._sessione, self._chiave, nuovo=True))
        self._rinnovato = time.monotonic()
        return self._prova(metodo, *argomenti, **opzioni)

    def _prova(self, metodo: str, *argomenti, **opzioni):
        try:
            return getattr(self._client, metodo)(*argomenti, **opzioni)
        except HttpError as errore:
            raise Rifiuto(errore.status_code) from None
        except GarminPersonalApiError:
            raise Rifiuto(204) from None  # il client lo lancia per un file vuoto
        except (requests.RequestException, ValueError):
            raise Rifiuto(None) from None


# --- Attività --------------------------------------------------------------------------------

def _scarica_attivita(garmin: Garmin) -> None:
    _aggiorna(fase=tr("Attività"), fatto=0, totale=0)
    with archivio.database() as db:
        note = {riga["id"] for riga in db.execute("SELECT id FROM attivita")}
    limite = (date.today() - timedelta(days=GIORNI_ATTIVITA_RECENTI)).isoformat()
    # Senza questo segno esplicito si ripercorre tutto: anche dopo un'interruzione a metà.
    complete = _memoria().get("attivita_complete") is True
    viste: set[int] = set()
    inizio = 0
    while True:
        try:
            pagina = garmin.chiedi("search_activities", start=inizio, limit=PAGINA)
        except Rifiuto as rifiuto:
            if rifiuto.codice == 401:
                raise ErroreApp(CHIAVE_RIFIUTATA) from None
            codice = tr(" (codice {})", rifiuto.codice) if rifiuto.codice else ""
            raise ErroreApp(tr("Garmin non ha dato l'elenco delle attività{}. Riprova più tardi.", codice)) from None
        if pagina is not None and not isinstance(pagina, list):
            raise ErroreApp(INATTESA)
        attivita = {int(a["activityId"]): a for a in pagina or [] if isinstance(a, dict) and a.get("activityId")}
        if not attivita.keys() - viste:
            break
        viste |= attivita.keys()
        # Garmin può dare meno righe di quelle chieste: conta solo la pagina vuota.
        inizio += len(pagina)
        tutta_nota = attivita.keys() <= note
        piu_vecchia = min(str(a.get("startTimeLocal") or "9999") for a in attivita.values())
        ultima_pagina = complete and tutta_nota and piu_vecchia[:10] < limite
        if complete and not ultima_pagina:
            _ricorda(attivita_complete=False)
        _salva_attivita(attivita)
        _aggiorna(fatto=len(viste))
        if ultima_pagina:
            break
    _ricorda(attivita_complete=True)


def _salva_attivita(attivita: dict[int, dict]) -> None:
    ora = archivio.adesso()
    with archivio.database() as db:
        for codice, dati in attivita.items():
            testo = json.dumps(dati, ensure_ascii=False)
            prima = db.execute("SELECT dati_garmin FROM attivita WHERE id = ?", (codice,)).fetchone()
            if prima and prima["dati_garmin"] != testo:
                db.execute("DELETE FROM calcoli WHERE id = ?", (codice,))
            db.execute(
                """INSERT INTO attivita (id, inizio, dati_garmin, scaricata_il) VALUES (?, ?, ?, ?)
                   ON CONFLICT(id) DO UPDATE SET inizio = excluded.inizio, dati_garmin = excluded.dati_garmin,
                   scaricata_il = excluded.scaricata_il""",
                (codice, dati.get("startTimeLocal"), testo, ora),
            )


# --- Salute ----------------------------------------------------------------------------------

@dataclass(frozen=True)
class Fonte:
    nome: str
    etichetta: str
    metodo: str
    estrai: Callable[[object], list[tuple[str, dict]]]  # coppie (giorno, dati) che contengono misure


def _lista(risposta: object, contenitore: str | None = None) -> list[dict]:
    if contenitore and isinstance(risposta, dict):
        risposta = risposta.get(contenitore)
    if risposta is None:
        return []
    if not isinstance(risposta, list):
        raise Rifiuto(None)
    return [r for r in risposta if isinstance(r, dict)]


def _campo(dati: object, *percorso: str) -> object:
    for nome in percorso:
        dati = dati.get(nome) if isinstance(dati, dict) else None
    return dati


def _giornalieri(risposta: object) -> list[tuple[str, dict]]:
    righe = [
        r for r in _lista(risposta, "data")
        if r.get("includesWellnessData") is not False
        and (_campo(r, "movement", "steps", "value")
             or any(_campo(r, *p) is not None for p in (
                 ("heartRate", "restingValue"), ("stress", "avgLevel"), ("bodyBattery", "maxValue"))))
    ]
    # Con più sorgenti per lo stesso giorno vale quella di Garmin, che va salvata per ultima.
    righe.sort(key=lambda r: str(r.get("source") or "garmin").lower() == "garmin")
    return [(r.get("calendarDate"), r) for r in righe]


def _sonni(risposta: object) -> list[tuple[str, dict]]:
    return [(r.get("calendarDate"), r) for r in _lista(risposta) if r.get("sleepTimeSeconds")]


def _variabilita(risposta: object) -> list[tuple[str, dict]]:
    return [
        (r.get("calendarDate"), r) for r in _lista(risposta, "hrvSummaries")
        if r.get("lastNightAvg") is not None or r.get("weeklyAvg") is not None
    ]


def _batterie(risposta: object) -> list[tuple[str, dict]]:
    return [
        (r.get("date"), r) for r in _lista(risposta)
        if r.get("charged") or r.get("drained") or _ha_letture(r.get("bodyBatteryValuesArray"))
    ]


def _ha_letture(righe: object) -> bool:
    # Per i giorni senza misure Garmin manda comunque gli orari, ma senza livelli.
    return any(
        isinstance(valore, (int, float)) and valore > 0
        for riga in righe or [] if isinstance(riga, list) for valore in riga[1:]
    )


def _stress(risposta: object) -> list[tuple[str, dict]]:
    # Un livello negativo significa «dati insufficienti».
    return [
        (r.get("calendarDate"), r) for r in _lista(risposta)
        if isinstance(livello := _campo(r, "values", "overallStressLevel"), (int, float)) and livello >= 0
    ]


def _vo2max(risposta: object) -> list[tuple[str, dict]]:
    trovati = []
    for r in _lista(risposta):
        misure = [m for m in (r.get("generic"), r.get("cycling"), r.get("rowing"))
                  if _campo(m, "vo2MaxValue") is not None or _campo(m, "vo2MaxPreciseValue") is not None]
        if misure:
            trovati.append((misure[0].get("calendarDate"), r))
    return trovati


def _pesi(risposta: object) -> list[tuple[str, dict]]:
    """Per ogni giorno, l'ultima pesata."""
    trovati = []
    for r in _lista(risposta, "dailyWeightSummaries"):
        pesata = r.get("latestWeight")
        if _campo(pesata, "weight") is not None:
            giorno = r.get("summaryDate") or pesata.get("calendarDate")
            trovati.append((giorno, {**pesata, "calendarDate": giorno}))
    return trovati


FONTI = (
    Fonte("giornaliero", "Riepilogo del giorno", "get_daily_summaries", _giornalieri),
    Fonte("sonno", "Sonno", "get_daily_sleep_summaries", _sonni),
    Fonte("hrv", "Variabilità cardiaca", "get_daily_hrv_summaries", _variabilita),
    Fonte("body_battery", "Body Battery", "get_daily_body_battery", _batterie),
    Fonte("stress", "Stress", "get_daily_stress", _stress),
    Fonte("vo2max", "VO2max", "get_daily_vo2_max", _vo2max),
    Fonte("peso", "Peso", "get_weight_measurements", _pesi),
)


def _avvisa_rifiuto(etichetta: str, rifiuto: Rifiuto) -> None:
    motivo = {
        401: tr("Garmin non dà il permesso"), 403: tr("Garmin non dà il permesso"), 404: tr("Garmin non li rende disponibili"),
        400: tr("Garmin non accetta la richiesta"), None: tr("risposta inattesa"),
    }.get(rifiuto.codice, tr("problema di Garmin"))
    codice = tr(" (codice {})", rifiuto.codice) if rifiuto.codice else ""
    _avvisa(tr("{}: dati non scaricati, {}{}.", etichetta, motivo, codice))


def _scarica_profilo(garmin: Garmin) -> None:
    _aggiorna(fase=tr("Profilo"), fatto=0, totale=0)
    for chiave, etichetta, metodo, tipo in (
        ("zone_fc", tr("Zone cardiache"), "get_heart_rate_zones", list),
        ("impostazioni", tr("Impostazioni del profilo"), "get_user_profile_settings", dict),
    ):
        try:
            dati = garmin.chiedi(metodo)
            if dati and not isinstance(dati, tipo):
                raise Rifiuto(None)
        except Rifiuto as rifiuto:
            _avvisa_rifiuto(etichetta, rifiuto)
            continue
        if dati:
            archivio.salva_profilo(chiave, dati)
        else:
            _avvisa(tr("{}: Garmin non ha dati.", etichetta))


def _segna_fonte(fonte: Fonte, **campi) -> dict:
    salute = _memoria().get("salute") or {}
    salute[fonte.nome] = {**salute.get(fonte.nome, {}), **campi}
    _ricorda(salute=salute)
    return salute[fonte.nome]


def _scarica_blocco(garmin: Garmin, fonte: Fonte, inizio: date, fine: date) -> int:
    righe = fonte.estrai(garmin.chiedi(fonte.metodo, inizio, fine))
    ora = archivio.adesso()
    # Fuori intervallo non si salva nulla: falserebbe la ricerca dell'inizio dello storico.
    righe = [
        (giorno[:10], fonte.nome, json.dumps(dati, ensure_ascii=False), ora)
        for giorno, dati in righe
        if isinstance(giorno, str) and inizio.isoformat() <= giorno[:10] <= fine.isoformat()
    ]
    with archivio.database() as db:
        db.executemany(
            """INSERT INTO salute (giorno, fonte, dati_garmin, scaricata_il) VALUES (?, ?, ?, ?)
               ON CONFLICT(giorno, fonte) DO UPDATE SET dati_garmin = excluded.dati_garmin,
               scaricata_il = excluded.scaricata_il""",
            righe,
        )
    return len(righe)


def _scarica_salute_recente(garmin: Garmin) -> set[str]:
    """Restituisce i nomi delle fonti che Garmin ha negato."""
    oggi, un_giorno = date.today(), timedelta(days=1)
    memoria = _memoria().get("salute") or {}
    lavori = []
    for fonte in FONTI:
        nota = memoria.get(fonte.nome, {})
        if "recente" in nota:
            # Si copre anche il periodo passato dall'ultimo scaricamento.
            da = min(oggi, date.fromisoformat(nota["recente"])) - timedelta(days=GIORNI_SALUTE_RECENTI - 1)
        else:
            da = oggi - timedelta(days=GIORNI_SALUTE_INIZIALI - 1)
        blocchi, fine = [], oggi
        while fine >= da:
            blocchi.append((max(da, fine - timedelta(days=BLOCCO - 1)), fine))
            fine = blocchi[-1][0] - un_giorno
        lavori.append((fonte, da, blocchi, "recente" not in nota))

    negate: set[str] = set()
    fatto = 0
    _aggiorna(fase=tr("Salute recente"), fatto=0, totale=sum(len(b) for _, _, b, _ in lavori))
    for fonte, da, blocchi, prima_volta in lavori:
        trovati = 0
        try:
            for posizione, (inizio, fine) in enumerate(blocchi, 1):
                trovati += _scarica_blocco(garmin, fonte, inizio, fine)
                _aggiorna(fatto=fatto + posizione)
        except Rifiuto as rifiuto:
            _avvisa_rifiuto(fonte.etichetta, rifiuto)
            negate.add(fonte.nome)
        else:
            _segna_fonte(fonte, recente=oggi.isoformat(), **({"prossimo": (da - un_giorno).isoformat()} if prima_volta else {}))
            if prima_volta and not trovati:
                _avvisa(tr("{}: nessun dato negli ultimi {} giorni.", fonte.etichetta, GIORNI_SALUTE_INIZIALI))
        fatto += len(blocchi)
        _aggiorna(fatto=fatto)
    return negate


def _limite_storico() -> date:
    """Un anno prima della prima attività."""
    with archivio.database() as db:
        prima = db.execute("SELECT MIN(inizio) FROM attivita WHERE inizio >= ?", (PRIMA_DATA.isoformat(),)).fetchone()[0]
    if not prima:
        return PRIMA_DATA
    return max(PRIMA_DATA, date.fromisoformat(prima[:10]) - timedelta(days=365))


def _periodo_vuoto(da: date) -> bool:
    """Vero se nei sei mesi da `da` in poi, già scaricati, non c'è nessuna misura."""
    a = da + timedelta(days=GIORNI_VUOTI)
    if a > date.today():
        return False
    with archivio.database() as db:
        return db.execute(
            "SELECT 1 FROM salute WHERE giorno > ? AND giorno <= ? LIMIT 1", (da.isoformat(), a.isoformat())
        ).fetchone() is None


def _scarica_salute_storica(garmin: Garmin, negate: set[str]) -> None:
    limite = _limite_storico()
    memoria = _memoria().get("salute") or {}
    prossimi = {
        fonte: date.fromisoformat(memoria[fonte.nome]["prossimo"])
        for fonte in FONTI
        if fonte.nome not in negate and "prossimo" in memoria.get(fonte.nome, {}) and not memoria[fonte.nome].get("fine")
    }
    fatto = 0
    while prossimi:
        _aggiorna(fase=tr("Salute passata"), fatto=fatto,
                  totale=fatto + sum(max(0, (p - limite).days // BLOCCO + 1) for p in prossimi.values()))
        # Prima chi è più indietro nel lavoro: così ciò che segue è completo per tutte le fonti.
        fonte = max(prossimi, key=prossimi.get)
        fine = prossimi[fonte]
        if fine < limite or _periodo_vuoto(fine):
            _segna_fonte(fonte, fine=True)
            del prossimi[fonte]
            continue
        inizio = max(limite, fine - timedelta(days=BLOCCO - 1))
        try:
            _scarica_blocco(garmin, fonte, inizio, fine)
        except Rifiuto as rifiuto:
            _avvisa_rifiuto(tr("{} (storico)", fonte.etichetta), rifiuto)
            del prossimi[fonte]
            continue
        prossimi[fonte] = inizio - timedelta(days=1)
        _segna_fonte(fonte, prossimo=prossimi[fonte].isoformat())
        fatto += 1


# --- Tracce ----------------------------------------------------------------------------------

def _scarica_tracce(garmin: Garmin, riprova: bool) -> None:
    with archivio.database() as db:
        codici = [riga["id"] for riga in db.execute(
            """SELECT a.id FROM attivita a LEFT JOIN tracce t ON t.id = a.id
               WHERE t.id IS NULL OR (? AND t.stato <> 'ok') ORDER BY a.inizio DESC, a.id DESC""",
            (riprova,),
        )]
    _aggiorna(fase=tr("Tracce"), fatto=0, totale=len(codici))
    rovinate = rifiuti = di_fila = 0
    for posizione, codice in enumerate(codici, 1):
        try:
            contenuto = _file_originale(garmin, codice)
            di_fila = 0
            dati = traccia_fit.leggi(contenuto) if contenuto else None
            _salva_traccia(codice, "ok" if dati else "assente", dati)
        except traccia_fit.FileIlleggibile as errore:
            if isinstance(errore, traccia_fit.ZipIlleggibile):
                _percorso(codice).unlink(missing_ok=True)
            rovinate += 1
            _salva_traccia(codice, "errore", None)
        except Rifiuto:
            # Non si segna nulla: si riprova al prossimo aggiornamento.
            rifiuti, di_fila = rifiuti + 1, di_fila + 1
            if di_fila == RIFIUTI_DI_FILA:
                _avvisa(tr("Tracce: Garmin non sta dando i file delle attività. Riproverò al prossimo aggiornamento."))
                return
        _aggiorna(fatto=posizione)
    if rovinate:
        _avvisa(tr("Tracce: file illeggibili: {}. Le altre sono a posto.", rovinate))
    if rifiuti:
        _avvisa(tr("Tracce: file non scaricati: {}. Riproverò al prossimo aggiornamento.", rifiuti))


def _percorso(codice: int) -> Path:
    return archivio.CARTELLA_FIT / f"{codice}.zip"


def _file_originale(garmin: Garmin, codice: int) -> bytes | None:
    """Il file già sul disco o scaricato ora; None se Garmin non lo ha (attività inserite a mano)."""
    percorso = _percorso(codice)
    if percorso.exists():
        return percorso.read_bytes()
    try:
        contenuto = garmin.chiedi("download_activity", codice)
    except Rifiuto as rifiuto:
        if rifiuto.codice in (204, 400, 404, 410):
            return None
        raise
    percorso.parent.mkdir(parents=True, exist_ok=True)
    provvisorio = percorso.with_suffix(".parziale")
    provvisorio.write_bytes(contenuto)
    os.replace(provvisorio, percorso)
    return contenuto


def _salva_traccia(codice: int, esito: str, dati: dict | None) -> None:
    with archivio.database() as db:
        db.execute(
            """INSERT INTO tracce (id, stato, dati, letta_il) VALUES (?, ?, ?, ?)
               ON CONFLICT(id) DO UPDATE SET stato = excluded.stato, dati = excluded.dati, letta_il = excluded.letta_il""",
            (codice, esito, archivio.impacca(dati) if dati else None, archivio.adesso()),
        )
        db.execute("DELETE FROM calcoli WHERE id = ?", (codice,))
