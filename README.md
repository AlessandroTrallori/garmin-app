# Oltrepasso

**Italiano** · [English](README.en.md)

*Oltre*, *passo*: andare più in là, il passo di corsa e il passo di montagna.

Un'app personale e gratuita per guardare i propri allenamenti e il proprio recupero, partendo dai dati di Garmin Connect. Gira sul tuo computer, per una persona sola: niente abbonamenti, niente account da creare, niente funzioni social. È in italiano e in inglese.

![Rivivi: il volo sopra un'uscita, con passo, battito e quota che scorrono](immagini/rivivi.webp)

*Rivivi un'uscita in volo sulla mappa 3D. Tutte le immagini di questa pagina usano dati inventati.*

> **Progetto indipendente.** Non è fatto, approvato o sostenuto da Garmin. Garmin e Garmin Connect sono marchi dei rispettivi proprietari.
>
> **Non è un consiglio medico.** Coach e sezione Salute danno indicazioni generali calcolate da regole. Non fanno diagnosi e non sostituiscono un medico o un allenatore. Con dolore, malesseri o dubbi, fermati e chiedi a un medico.

## Che cosa fa

- **Oggi e Coach:** che cosa fare oggi e un piano settimanale che parte da ciò che fai davvero.
- **Dal coach all'orologio:** le sedute diventano allenamenti guidati sul tuo Garmin, con il cavo.
- **Attività:** elenco con filtri, mappa, grafici, parziali e confronto tra due uscite.
- **Progressi:** riepiloghi, record, zone di battito, carico (CTL, ATL, TSB), previsioni di gara, efficienza.
- **Corpo e salute:** sonno, HRV, battito a riposo, abitudini, stima dei muscoli più usati.
- **Mappa:** i luoghi già percorsi, segmenti personali e proposte di percorsi nuovi.

Ogni indice ha nell'app la sua formula, i dati usati e i limiti. Se un dato manca, l'app lo dice e non lo inventa.

## Com'è fatta

| | |
|---|---|
| ![Il corpo 3D con i muscoli più usati](immagini/corpo.gif) | ![La settimana preparata dal coach](immagini/coach.jpg) |
| **Muscoli:** quali lavorano di più, stimati dai tuoi allenamenti | **Coach:** la settimana, seduta per seduta |
| ![La mappa con tutti i percorsi](immagini/mappa.jpg) | ![La scheda di un'attività](immagini/attivita.jpg) |
| **Mappa:** tutte le uscite insieme e i percorsi ripetuti | **Attività:** percorso colorato per passo, battito, quota o potenza |
| ![Base, fatica ed equilibrio nel tempo](immagini/forma.jpg) | ![Gli orari del sonno e degli allenamenti](immagini/salute.jpg) |
| **Forma:** base, fatica ed equilibrio, con formule e limiti | **Salute:** sonno, abitudini e poche azioni alla volta |

## Installazione su Mac

1. Installa [Python 3.12 o più recente](https://www.python.org/downloads/).
2. In questa pagina premi **Code**, poi **Download ZIP**, e apri il file scaricato.
3. Fai doppio clic su `Avvia.command`. Se macOS lo blocca, vai in Impostazioni di Sistema, Privacy e sicurezza, e consenti l'apertura.
4. La prima volta servono alcuni minuti. Poi l'app si apre nel browser, su `http://127.0.0.1:8765`.

### Un'icona per aprirla con un clic

Facoltativa, dopo il primo avvio. Apri il Terminale, scrivi `bash ` con uno spazio in fondo, trascina nella finestra il file `strumenti/crea_app.sh` e premi Invio.

- In Applicazioni, dentro la tua cartella utente, compare **Oltrepasso**. Si apre con un doppio clic, senza la finestra del Terminale, e si può tenere nel Dock.
- Per spegnerla: clic destro sull'icona nel Dock, poi Esci. Chiudere solo la pagina del browser non la spegne.
- Se sposti la cartella dell'app, ripeti il comando.

Al primo avvio l'app segue la lingua del browser: italiano, altrimenti inglese. Si cambia in fondo a ogni pagina.

Su Linux e Windows non è stata provata. Con Python installato, dalla cartella dell'app:

```
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt     (Windows: .venv\Scripts\python)
.venv/bin/python server.py --apri
```

## La tua chiave Garmin

Serve una chiave **tua**, gratuita: si crea nella [pagina della chiave](https://connect.garmin.com/app/settings/personalApiToken) di Garmin Connect e si incolla nell'app al primo avvio.

- È personale. **Non darla a nessuno e non pubblicarla**: i termini di Garmin lo vietano.
- La Personal API è per uso personale e non commerciale. Leggi le [domande frequenti di Garmin](https://developer.garmin.com/gc-developer-program/personal/personal-faq/) e i termini mostrati quando crei la chiave.
- Ognuno deve usare la propria copia dell'app con la propria chiave. Non metterla su un server per altre persone.
- La chiave scade, al massimo dopo un anno: l'app ne chiede una nuova.

## Gli allenamenti sull'orologio

La Personal API di Garmin è in sola lettura, quindi l'app non può mandare niente a Garmin Connect. Usa il cavo:

1. Nel Coach premi **Manda all'orologio** e scegli le sedute.
2. Collega l'orologio al computer e sbloccalo. L'app lo riconosce, anche quando il Mac non lo mostra nel Finder.
3. Premi **Manda**, stacca il cavo (se l'orologio compare come disco, prima espellilo) e cerca la seduta sull'orologio, in Allenamento, Allenamenti.

L'orologio guida riscaldamento, ripetute e recuperi, con i limiti di battito dove servono. L'app aggiunge file e basta: non legge, non sostituisce e non cancella niente. Le sedute non compaiono nel calendario di Garmin Connect. Se l'orologio non viene riconosciuto, i file si possono scaricare e copiare a mano in `GARMIN/NewFiles`.

Il collegamento con gli orologi che il Mac non mostra nel Finder (MTP) è stato provato solo con un orologio simulato.

## Dove stanno i dati

La chiave sta nel file `.env`, gli allenamenti nella cartella `dati/`, entrambi sul tuo computer. Git li ignora: non aggiungerli a mano.

L'app contatta solo:

- **Garmin**, per scaricare i tuoi dati;
- **OpenFreeMap** e **Terrain Tiles su Amazon**, per disegnare le mappe e cercare percorsi. Ricevono, come ogni sito, il tuo indirizzo di rete e quali riquadri di mappa servono, quindi la zona. Non ricevono i tracciati.

## Limiti

- Garmin non fornisce tutto ciò che mostra nella sua app, e i dati dipendono dall'orologio.
- Previsioni, carico, muscoli e proposte sono stime. I percorsi proposti non sono stati verificati sul posto: controllali prima di partire.
- È un progetto personale: nessuna garanzia e nessuna promessa di assistenza.

## Provarla senza Garmin

Con dati finti, in una cartella separata:

```
GARMIN_APP_DATI=/tmp/demo .venv/bin/python strumenti/demo.py
GARMIN_APP_DATI=/tmp/demo .venv/bin/python server.py --apri
```

Per chi vuole modificare il codice: struttura e regole sono in [CONTRATTO.md](CONTRATTO.md). Prove: `python -m pip install pytest`, poi `python -m pytest test`.

## Licenza

© 2026 Prince. Il codice è distribuito con [licenza MIT](LICENSE): si può usare, modificare e ridistribuire conservando l'avviso di copyright. La licenza riguarda il codice, non l'accesso ai dati: per la Personal API valgono i termini di Garmin.

## Materiali di altri

Librerie, carattere, modello del corpo e mappe hanno le loro licenze: vedi [COMPONENTI.md](COMPONENTI.md).
