"""Copia piccoli file sugli orologi Garmin che, collegati con il cavo, parlano MTP invece di comparire come dischi.

macOS non apre questi orologi nel Finder. Qui c'è solo il minimo del protocollo: trovare GARMIN/NewFiles e aggiungere
un file. Niente viene letto dagli allenamenti, sostituito o cancellato.
"""

from __future__ import annotations

import struct
import threading
from contextlib import contextmanager

GARMIN = 0x091E
VECCHI_GPS = 0x0003  # i vecchi navigatori con il protocollo USB di Garmin: non sono MTP
COMANDO, DATI, RISPOSTA = 1, 2, 3
OK, GIA_APERTA = 0x2001, 0x201E
APRI, CHIUDI, MEMORIE, ELENCO, INFO, NUOVO, CONTENUTO = 0x1002, 0x1003, 0x1004, 0x1007, 0x1008, 0x100C, 0x100D
CARTELLA, FILE_GENERICO, RADICE = 0x3001, 0x3000, 0xFFFFFFFF
BLOCCO = 16 * 1024
_uno_alla_volta = threading.Lock()


class ErroreMtp(Exception):
    """L'orologio non ha risposto come previsto. `occupato`: un altro programma lo sta usando."""

    def __init__(self, testo: str, occupato: bool = False):
        super().__init__(testo)
        self.occupato = occupato


def _stringa(t: str) -> bytes:
    return struct.pack("<B", len(t) + 1) + (t + "\0").encode("utf-16-le") if t else b"\0"


def _leggi_stringa(dati: bytes, da: int) -> str:
    n = dati[da] if len(dati) > da else 0
    return dati[da + 1:da + 1 + 2 * n].decode("utf-16-le", "replace").rstrip("\0")


class Sessione:
    """Le operazioni che servono, sopra due funzioni: `scrivi(bytes)` e `leggi(quanti) -> bytes`."""

    def __init__(self, scrivi, leggi, pacchetto: int):
        self._scrivi, self._leggi, self._pacchetto, self._numero = scrivi, leggi, pacchetto, 0

    def _manda(self, tipo: int, codice: int, corpo: bytes) -> None:
        tutto = struct.pack("<IHHI", 12 + len(corpo), tipo, codice, self._numero) + corpo
        for i in range(0, len(tutto), BLOCCO):
            self._scrivi(tutto[i:i + BLOCCO])
        if len(tutto) % self._pacchetto == 0:
            self._scrivi(b"")  # senza un pacchetto vuoto l'orologio aspetterebbe il seguito

    def _ricevi(self) -> tuple[int, int, bytes]:
        dati = b""
        for _ in range(3):  # può arrivare prima il pacchetto vuoto che chiude i dati precedenti
            if dati := self._leggi(BLOCCO):
                break
        if len(dati) < 12:
            raise ErroreMtp("risposta-incompleta")
        lungo, tipo, codice, numero = struct.unpack("<IHHI", dati[:12])
        if not 12 <= lungo <= 4_000_000 or numero != self._numero:
            raise ErroreMtp("risposta-non-valida")
        while len(dati) < lungo:
            altri = self._leggi(BLOCCO)
            if not altri:
                raise ErroreMtp("risposta-interrotta")
            dati += altri
        return tipo, codice, dati[12:lungo]

    def chiedi(self, codice: int, *parametri: int, invia: bytes | None = None, ammessi: tuple = (OK,)) -> tuple[bytes, list[int]]:
        """Un'operazione intera: comando, dati in un verso o nell'altro, risposta."""
        self._numero = 0 if codice == APRI else self._numero + 1
        self._manda(COMANDO, codice, struct.pack(f"<{len(parametri)}I", *parametri))
        if invia is not None:
            self._manda(DATI, codice, invia)
        tipo, esito, corpo = self._ricevi()
        ricevuti = b""
        if tipo == DATI:
            ricevuti = corpo
            tipo, esito, corpo = self._ricevi()
        if tipo != RISPOSTA or esito not in ammessi:
            raise ErroreMtp(f"operazione {codice:#x}: risposta {esito:#x}")
        return ricevuti, list(struct.unpack(f"<{len(corpo) // 4}I", corpo[:len(corpo) // 4 * 4]))

    def _lista(self, codice: int, *parametri: int) -> list[int]:
        dati, _ = self.chiedi(codice, *parametri)
        n = struct.unpack_from("<I", dati)[0] if len(dati) >= 4 else 0
        if len(dati) < 4 + 4 * n:
            raise ErroreMtp("elenco-interrotto")
        return list(struct.unpack_from(f"<{n}I", dati, 4))

    def info(self, oggetto: int) -> dict:
        dati, _ = self.chiedi(INFO, oggetto)
        if len(dati) < 53:
            raise ErroreMtp("descrizione-interrotta")
        return {"formato": struct.unpack_from("<H", dati, 4)[0], "byte": struct.unpack_from("<I", dati, 8)[0], "nome": _leggi_stringa(dati, 52)}

    def cartella(self, memoria: int, dentro: int, nome: str) -> int | None:
        for x in self._lista(ELENCO, memoria, 0, dentro):
            i = self.info(x)
            if i["formato"] == CARTELLA and i["nome"].casefold() == nome.casefold():
                return x
        return None

    def nuovi_file(self) -> tuple[int, int]:
        """Memoria e cartella GARMIN/NewFiles."""
        for memoria in self._lista(MEMORIE):
            garmin = self.cartella(memoria, RADICE, "GARMIN")
            if garmin is not None and (arrivo := self.cartella(memoria, garmin, "NewFiles")) is not None:
                return memoria, arrivo
        raise ErroreMtp("manca-GARMIN/NewFiles")

    def aggiungi(self, memoria: int, dove: int, nome: str, dati: bytes) -> None:
        descrizione = struct.pack("<IHHIHIIIIIIIHII", memoria, FILE_GENERICO, 0, len(dati), 0, 0, 0, 0, 0, 0, 0, dove, 0, 0, 0) + _stringa(nome) + b"\0\0\0"
        _, risposta = self.chiedi(NUOVO, memoria, dove, invia=descrizione)
        if len(risposta) < 3:
            raise ErroreMtp("file-non-creato")
        self.chiedi(CONTENUTO, invia=dati)
        if self.info(risposta[2])["byte"] != len(dati):
            raise ErroreMtp("copia-incompleta")


# --- Il cavo -------------------------------------------------------------------------------------------

def _trova():
    """(dispositivo, interfaccia, uscita, entrata) del primo Garmin che parla MTP, senza aprirlo; None se non c'è."""
    try:
        import libusb_package
        import usb.core
        import usb.util
    except ImportError:
        return None
    motore = libusb_package.get_libusb1_backend()
    if motore is None:
        return None
    try:
        for d in usb.core.find(find_all=True, idVendor=GARMIN, backend=motore):
            if d.idProduct == VECCHI_GPS:
                continue
            for i in d[0]:
                capi = {(usb.util.endpoint_type(e.bmAttributes), usb.util.endpoint_direction(e.bEndpointAddress)): e for e in i}
                uscita, entrata = (capi.get((usb.util.ENDPOINT_TYPE_BULK, v)) for v in (usb.util.ENDPOINT_OUT, usb.util.ENDPOINT_IN))
                # MTP: due canali per i dati e uno per gli avvisi. Un disco USB (classe 8) non ha il terzo.
                if i.bInterfaceClass in (0x06, 0xFF) and uscita is not None and entrata is not None and (usb.util.ENDPOINT_TYPE_INTR, usb.util.ENDPOINT_IN) in capi:
                    return d, i, uscita, entrata
    except (usb.core.USBError, NotImplementedError):
        pass
    return None


_nomi: dict[tuple, str] = {}  # il nome si chiede una volta per ogni collegamento, non a ogni controllo


def _nome(d) -> str:
    import usb.core
    chi = (d.bus, d.address, d.idProduct)
    if chi not in _nomi:
        try:
            _nomi[chi] = (d.product or "").strip()[:60] or "Garmin"
        except (usb.core.USBError, ValueError, NotImplementedError):
            return "Garmin"
    return _nomi[chi]


def collegato() -> str | None:
    """Il nome dell'orologio, oppure None."""
    with _uno_alla_volta:
        trovato = _trova()
        if not trovato:
            return None
        import usb.util
        try:
            return _nome(trovato[0])
        finally:
            usb.util.dispose_resources(trovato[0])


@contextmanager
def _aperta():
    import usb.core
    import usb.util
    trovato = _trova()
    if not trovato:
        raise ErroreMtp("nessun-orologio")
    d, interfaccia, uscita, entrata = trovato
    numero = interfaccia.bInterfaceNumber
    try:
        try:
            if d.is_kernel_driver_active(numero):
                d.detach_kernel_driver(numero)
        except (usb.core.USBError, NotImplementedError):
            pass  # su macOS non serve
        try:
            usb.util.claim_interface(d, numero)
        except usb.core.USBError as e:
            raise ErroreMtp(str(e), occupato=True) from None
        s = Sessione(lambda b: uscita.write(b, 15_000), lambda n: bytes(entrata.read(n, 15_000)), uscita.wMaxPacketSize)
        s.chiedi(APRI, 1, ammessi=(OK, GIA_APERTA))
        try:
            yield s
        finally:
            try:
                s.chiedi(CHIUDI)
            except (ErroreMtp, usb.core.USBError):
                pass
    except usb.core.USBError as e:
        raise ErroreMtp(str(e)) from None
    finally:
        usb.util.dispose_resources(d)


def copia(file: dict[str, bytes], fatto=lambda nome: None) -> None:
    """Aggiunge i file in GARMIN/NewFiles; `fatto` viene chiamata dopo ognuno."""
    with _uno_alla_volta, _aperta() as s:
        memoria, dove = s.nuovi_file()
        for nome, dati in file.items():
            s.aggiungi(memoria, dove, nome, dati)
            fatto(nome)
