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
- **Dal coach all'orologio:** le sedute diventano allenamenti guidati sul tuo Garmin, senza cavo.
- **Com'è andata:** dopo ogni seduta prevista l'app la confronta con quella fatta, tratto per tratto, e il piano ne tiene conto.
- **La tua soglia:** un test guidato di 30 minuti la misura, al posto di una stima.
- **Copia di sicurezza:** una al giorno, da sola, con il ritorno a una copia precedente.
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

La Personal API di Garmin è in sola lettura, quindi l'app da sola non può mandare niente a Garmin Connect. Passa da [Intervals.icu](https://intervals.icu), un servizio gratuito collegato a Garmin. La prima volta:

1. Crea un account su Intervals.icu.
2. Nelle sue [impostazioni](https://intervals.icu/settings), scheda **Connessioni**, riquadro Garmin, accendi **Carica allenamenti pianificati** e dai il permesso a Garmin. Attività e benessere puoi lasciarli spenti.
3. Sempre nelle impostazioni, ma nella prima scheda in alto, scorri in fondo fino a **Developer Settings** e copia la **API Key**.
4. Nel Coach premi **Manda all'orologio** e incolla la chiave.

Da lì in poi basta **Manda all'orologio**: le sedute vanno nel calendario di Intervals.icu, poi in Garmin Connect e, alla sincronizzazione, sull'orologio. A Garmin arrivano le sedute dei sette giorni seguenti. Se rimandi una seduta si aggiorna, e quelle non più previste vengono tolte. L'app non tocca gli altri eventi del tuo calendario.

La forza passa solo con il cavo. Trovi il cavo nella stessa finestra, in **Preferisci il cavo?**: collega l'orologio, premi **Copia con il cavo**, poi staccalo (se compare come disco, prima espellilo). In alternativa scarica i file e copiali a mano in `GARMIN/NewFiles`.

L'invio senza cavo è stato provato con un Garmin vero: le sedute possono metterci qualche minuto. Il cavo è stato provato solo con un orologio simulato.

## Oltrepasso su iPhone, senza computer

L'app può vivere anche sul telefono: lo stesso codice gira dentro la pagina, si apre dalla schermata Home e funziona pure senza rete. Garmin però non lascia leggere i dati direttamente a una pagina, quindi serve un «postino»: uno spazio GitHub **privato**, tuo, che scarica le novità, le cifra e le consegna. I pacchi li apre solo il tuo telefono.

1. Crea un repository privato chiamato `oltrepasso-dati`, con dentro `.github/workflows/postino.yml` preso da [telefono/postino.yml](telefono/postino.yml). Al posto di `__COMMIT__` metti il numero del commit di questo progetto che vuoi usare.
2. In quel repository, *Settings › Secrets and variables › Actions*, aggiungi `CHIAVE_GARMIN` con la tua chiave.
3. Apri con Safari [la pagina dell'app](https://alessandrotrallori.github.io/garmin-app/), *Condividi › Aggiungi a schermata Home*, e segui i passi che vedi al primo avvio.

Da sapere: la chiave Garmin sta tra i segreti di quel repository, e per qualche minuto i computer di GitHub vedono i dati in chiaro, mentre li scaricano e li cifrano. Diario e piano del telefono non si uniscono a quelli del computer. L'invio degli allenamenti all'orologio si fa solo dal computer.

## Dove stanno i dati

La chiave sta nel file `.env`, gli allenamenti nella cartella `dati/`, entrambi sul tuo computer. Git li ignora: non aggiungerli a mano.

L'app contatta solo:

- **Garmin**, per scaricare i tuoi dati;
- **OpenFreeMap** e **Terrain Tiles su Amazon**, per disegnare le mappe e cercare percorsi. Ricevono, come ogni sito, il tuo indirizzo di rete e quali riquadri di mappa servono, quindi la zona. Non ricevono i tracciati;
- **Intervals.icu**, solo se lo colleghi: riceve giorno, titolo, durate e limiti di battito delle sedute che mandi, con la frequenza di soglia se lì manca.

## Limiti

- Garmin non fornisce tutto ciò che mostra nella sua app, e i dati dipendono dall'orologio.
- Previsioni, carico, muscoli e proposte sono stime. I percorsi proposti non sono stati verificati sul posto: controllali prima di partire.
- È un progetto personale: nessuna garanzia e nessuna promessa di assistenza.

## Provarla senza Garmin

Con dati finti, in una cartella separata, con un solo comando:

```
.venv/bin/python strumenti/prova.py     (Windows: .venv\Scripts\python strumenti\prova.py)
```

## Contribuire

Ogni aiuto è benvenuto, anche senza saper programmare: segnalare un errore, migliorare una traduzione, provare l'app su Windows, Linux o con il proprio orologio.

- **Errori e idee:** [apri una segnalazione](https://github.com/AlessandroTrallori/garmin-app/issues/new/choose), in italiano o in inglese.
- **Da dove cominciare:** i [compiti adatti a chi inizia](https://github.com/AlessandroTrallori/garmin-app/labels/good%20first%20issue).
- **Come si fa:** la guida è in [CONTRIBUTING.it.md](CONTRIBUTING.it.md).

Tutti possono modificare la versione `aperta`: se le prove passano, la modifica entra da sola. La versione `main`, quella da scaricare, resta stabile, e le versioni precedenti sono nei [rami che iniziano con `versione-`](https://github.com/AlessandroTrallori/garmin-app/branches/all?query=versione).

Non serve un orologio Garmin: l'app si prova con dati finti.

## Licenza

© 2026 Prince. Il codice è distribuito con [licenza MIT](LICENSE): si può usare, modificare e ridistribuire conservando l'avviso di copyright. La licenza riguarda il codice, non l'accesso ai dati: per la Personal API valgono i termini di Garmin.

## Materiali di altri

Librerie, carattere, modello del corpo e mappe hanno le loro licenze: vedi [COMPONENTI.md](COMPONENTI.md).
