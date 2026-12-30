# Contribuire a Oltrepasso

[English](CONTRIBUTING.md) · **Italiano**

Grazie di essere qui. Puoi scrivere in italiano o in inglese, e non serve un orologio Garmin.

## Senza scrivere codice

- **Segnala un errore o proponi un'idea** con i [moduli](https://github.com/AlessandroTrallori/garmin-app/issues/new/choose).
- **Prova l'app** su Windows, su Linux o con il tuo orologio, e racconta com'è andata.
- **Correggi una traduzione.** I testi inglesi sono in `static/lingue/en.js` (pagine) e `lingue/en.json` (Python). Si possono modificare direttamente su GitHub.

> Segnalazioni e proposte sono pubbliche. Non pubblicare mai la chiave Garmin, il file `.env`, i file in `dati/`, tracciati veri o dati di salute.

## Accenderla sul tuo computer

Serve Python 3.12 o più recente. Crea la tua copia del repository con **Fork**, clonala, poi dalla sua cartella:

```
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt pytest
.venv/bin/python strumenti/prova.py
```

Su Windows usa `python` al posto di `python3` e `.venv\Scripts\python` al posto di `.venv/bin/python`.

L'ultimo comando crea un anno di allenamenti finti in una cartella temporanea e apre l'app su `http://127.0.0.1:8766`. Non serve la chiave e i dati veri non vengono toccati. Aggiungi `poco` per vedere l'app di chi ha appena iniziato.

Non c'è niente da compilare: dopo aver cambiato una pagina basta ricaricare il browser. Dopo aver cambiato Python, ferma con Ctrl+C e riavvia.

## Due versioni

| Ramo | Che cos'è | Chi lo cambia |
|---|---|---|
| `aperta` | la versione che tutti possono modificare, con le ultime novità | chiunque: una modifica entra da sola quando le prove passano |
| `main` | la versione stabile, quella che si scarica | chi cura il progetto, che porta qui ciò che funziona in `aperta` |

> Il codice in `aperta` potrebbe non averlo letto nessuno. Provalo con i dati finti, non con la tua chiave Garmin.

Non si perde niente: ogni modifica si può annullare dalla [cronologia](https://github.com/AlessandroTrallori/garmin-app/commits/aperta), e le versioni salvate restano nei [rami che iniziano con `versione-`](https://github.com/AlessandroTrallori/garmin-app/branches/all?query=versione).

## Fare una modifica

1. Scegli un [compito per chi inizia](https://github.com/AlessandroTrallori/garmin-app/labels/good%20first%20issue) o un'altra [segnalazione aperta](https://github.com/AlessandroTrallori/garmin-app/issues), e lascia un commento, così due persone non fanno lo stesso lavoro. Per una funzione nuova apri prima una segnalazione: evita fatica inutile.
2. Parti dal ramo `aperta` della tua copia e lavora su un ramo nuovo. Una cosa sola per ogni proposta (pull request).
3. Lancia le prove: `.venv/bin/python -m pytest test`. La correzione di un errore porta con sé una prova che prima falliva.
4. Apri la pull request **verso `aperta`**, non verso `main`. Le prove partono da sole su Linux, macOS e Windows e, se passano, la modifica entra da sola. La prima volta possono aspettare il via di chi cura il progetto. Le modifiche a `.github/` e quelle molto grandi le guarda sempre una persona.

È un progetto personale, curato nel tempo libero: una risposta può farsi aspettare. Il tuo contributo viene distribuito con la [licenza MIT](LICENSE) del progetto.

## Dove stanno le cose

| Percorso | Che cosa fa |
|---|---|
| `server.py`, `archivio.py` | server Flask, database e impostazioni |
| `sincronizza.py`, `traccia_fit.py` | scaricamento da Garmin, lettura dei FIT |
| `analisi.py`, `previsioni.py`, `efficienza.py`, `segmenti.py`, `sfida.py` | calcoli: attività, previsioni di gara, efficienza, segmenti, confronti |
| `coach.py`, `programma.py`, `sedute.py`, `atleta.py` | piano di allenamento |
| `salute.py`, `fonti_salute.py` | sezione Salute e le sue fonti |
| `esplora.py`, `strade.py` | proposte di percorsi nuovi |
| `orologio.py`, `senza_fili.py`, `mtp.py` | invio delle sedute all'orologio |
| `api_*.py` | l'API chiamata dalle pagine |
| `static/pagine/` | un `.js` e un `.css` per pagina, senza framework |
| `test/` | prove |

Le regole complete sono in [CONTRATTO.md](CONTRATTO.md). Quelle che contano di più:

- **Mai inventare un valore.** Se un numero manca, l'app lo dice. Ogni indice spiega formula, dati e limiti.
- **I dati restano sul computer.** Nessun nuovo servizio esterno, tracciamento o CDN senza averne prima parlato in una segnalazione.
- **Solo fonti ufficiali Garmin.** Nessuna libreria che chiede la password di Garmin.
- **Salute e coach sono prudenti.** Niente diagnosi. Le regole su dolore, sintomi e riposo non si allentano, e ogni affermazione sulla salute ha una fonte che hai letto.
- **Due lingue.** I testi si scrivono in italiano dentro `tr(...)`, con la traduzione inglese. `python strumenti/testi.py` elenca quelle che mancano.
- **Prima la semplicità.** Il menu resta di sei voci, e una funzione nuova entra in una di queste.

## Gentilezza

Si criticano le idee, non le persone. Le domande di chi inizia sono benvenute. Insulti, molestie e dati privati di altri no, e vengono rimossi.
