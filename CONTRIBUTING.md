# Contributing to Oltrepasso

**English** · [Italiano](CONTRIBUTING.it.md)

Thank you for being here. You can write in English or Italian, and you do not need a Garmin watch.

## Without writing code

- **Report a bug or suggest an idea** with the [issue forms](https://github.com/AlessandroTrallori/garmin-app/issues/new/choose).
- **Try it** on Windows, on Linux or with your watch, and tell us what worked.
- **Fix a translation.** English texts are in `static/lingue/en.js` (pages) and `lingue/en.json` (Python). You can edit them directly on GitHub.

> Issues and pull requests are public. Never post your Garmin key, your `.env` file, anything from `dati/`, real tracks or health data.

## Run it on your computer

You need Python 3.12 or later. Fork the repository, clone your fork, then from its folder:

```
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt pytest
.venv/bin/python strumenti/prova.py
```

On Windows use `python` instead of `python3`, and `.venv\Scripts\python` instead of `.venv/bin/python`.

The last command creates a year of made-up workouts in a temporary folder and opens the app at `http://127.0.0.1:8766`. No key needed, and your real data is not touched. Add `poco` to see the app of someone who has just started.

There is nothing to build: after changing a page, reload the browser. After changing Python, stop with Ctrl+C and start again.

## Two versions

| Branch | What it is | Who changes it |
|---|---|---|
| `aperta` (open) | the version everyone can change, with the newest things | anyone: a change goes in by itself when the tests pass |
| `main` | the stable version, the one people download | the maintainer, who brings over what works from `aperta` |

> Nobody has necessarily read the code in `aperta`. Try it with the made-up data, not with your Garmin key.

Nothing is lost: every change can be undone from the [history](https://github.com/AlessandroTrallori/garmin-app/commits/aperta), and the saved versions stay in the [branches named `versione-`](https://github.com/AlessandroTrallori/garmin-app/branches/all?query=versione).

## Make a change

1. Pick a [task for newcomers](https://github.com/AlessandroTrallori/garmin-app/labels/good%20first%20issue) or any [open issue](https://github.com/AlessandroTrallori/garmin-app/issues), and leave a comment so that two people do not do the same work. For a new feature, open an issue first: it avoids wasted effort.
2. Start from the `aperta` branch of your fork and work on a new branch. Keep each pull request to one thing.
3. Run the tests: `.venv/bin/python -m pytest test`. A bug fix should come with a test that failed before it.
4. Open the pull request **towards `aperta`**, not `main`. The tests run by themselves on Linux, macOS and Windows, and if they pass your change is merged automatically. The first time you contribute, they may wait for the maintainer's approval. Changes to `.github/` and very large ones are always checked by a person.

This is a personal project looked after in spare time, so a reply can take a while. Your contribution is released under the project's [MIT license](LICENSE).

## Where things are

The code, comments and names are in Italian. You can write your comments in English.

| Path | What it does |
|---|---|
| `server.py`, `archivio.py` | Flask server, database and settings |
| `sincronizza.py`, `traccia_fit.py` | download from Garmin, FIT reading |
| `analisi.py`, `previsioni.py`, `efficienza.py`, `segmenti.py`, `sfida.py` | calculations: activities, race predictions, efficiency, segments, comparisons |
| `coach.py`, `programma.py`, `sedute.py`, `atleta.py` | training plan |
| `salute.py`, `fonti_salute.py` | health section and its sources |
| `esplora.py`, `strade.py` | new route suggestions |
| `orologio.py`, `senza_fili.py`, `mtp.py` | sending workouts to the watch |
| `api_*.py` | the API that the pages call |
| `static/pagine/` | one `.js` and one `.css` per page, no framework |
| `test/` | tests |

The full rules are in [CONTRATTO.md](CONTRATTO.md), in Italian. The ones that matter most:

- **Never invent a value.** If a number is missing, the app says so. Every index explains its formula, data and limits.
- **Data stays on the computer.** No new outside service, tracking or CDN without discussing it in an issue first.
- **Official Garmin sources only.** No libraries that ask for a Garmin password.
- **Health and coach are cautious.** No diagnoses. Rules about pain, symptoms and rest are not loosened, and every health claim has a source that you have read.
- **Two languages.** Texts are written in Italian inside `tr(...)`, with an English translation. `python strumenti/testi.py` lists the missing ones. If you do not speak Italian, write what you can and say so in the pull request: we will help.
- **Simple first.** The menu stays at six entries, and a new feature goes inside one of them.

## Be kind

Criticise ideas, not people. Beginners' questions are welcome. Insults, harassment and publishing other people's private data are not, and lead to removal.
