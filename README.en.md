# Oltrepasso

[Italiano](README.md) · **English**

In Italian, *oltre* means beyond and *passo* means both pace and mountain pass.

A free, personal app to explore your own training and recovery, using your Garmin Connect data. It runs on your computer, for one person: no subscription, no account to create, no social features.

The app is available in English and Italian.

![Relive: a flight over an activity, with live pace, heart rate and elevation](immagini/en/rivivi.webp)

*Replay an activity as a flight over a 3D map. Every image on this page uses made-up data.*

> **Independent project.** Not made, endorsed or supported by Garmin. Garmin and Garmin Connect are trademarks of their respective owners.
>
> **Not medical advice.** The coach and the health section give general, rule-based suggestions. They do not diagnose anything and do not replace a doctor or a coach. If you have pain, feel unwell or are in doubt, stop and ask a doctor.

## What it does

- **Today and Coach:** what to do today, and a weekly plan based on what you actually do.
- **From coach to watch:** sessions become guided workouts on your Garmin, no cable needed.
- **How it went:** after each planned session the app compares it with what you did, interval by interval, and the plan takes it into account.
- **Your threshold:** a guided 30-minute test measures it, instead of an estimate.
- **Backup:** one a day, on its own, with a way back to an earlier copy.
- **Activities:** filters, map, charts, splits, and a head-to-head between two activities.
- **Progress:** summaries, records, heart rate zones, training load (CTL, ATL, TSB), race predictions, efficiency.
- **Body and health:** sleep, HRV, resting heart rate, habits, and an estimate of your most used muscles.
- **Map:** everywhere you have been, personal segments, and suggestions for new routes.

Every index comes with its formula, the data it uses and its limits. When a value is missing, the app says so instead of making one up.

| | |
|---|---|
| ![3D body with the most used muscles](immagini/en/corpo.gif) | ![The week prepared by the coach](immagini/en/coach.jpg) |
| **Muscles:** which ones work the most, estimated from your training | **Coach:** your week, session by session |
| ![Map with all routes](immagini/en/mappa.jpg) | ![An activity page](immagini/en/attivita.jpg) |
| **Map:** all your activities together, and repeated routes | **Activity:** route coloured by pace, heart rate, elevation or power |
| ![Fitness, fatigue and balance over time](immagini/en/forma.jpg) | ![Sleep and training times](immagini/en/salute.jpg) |
| **Form:** fitness, fatigue and balance, with formulas and limits | **Health:** sleep, habits, and a few actions at a time |

## Install on a Mac

1. Install [Python 3.12 or newer](https://www.python.org/downloads/).
2. On the [project page](https://github.com/AlessandroTrallori/garmin-app) press **Code**, then **Download ZIP**, and open the downloaded file.
3. Double-click `Avvia.command`. If macOS blocks it, open System Settings, Privacy & Security, and allow it.
4. The first start takes a few minutes. The app then opens in your browser at `http://127.0.0.1:8765`.

### An icon to open it with one click

Optional, after the first start. Open Terminal, type `bash ` with a space at the end, drag the file `strumenti/crea_app.sh` into the window and press Enter.

- **Oltrepasso** appears in the Applications folder inside your home folder. Double-click it to open the app without a Terminal window. You can keep it in the Dock.
- To turn it off, right-click its Dock icon and choose Quit. Closing the browser page alone does not turn it off.
- If you move the app folder, run the command again.

On first start the app follows your browser language: Italian if that is your browser language, English otherwise. You can switch at the bottom of any page.

It has not been tested on Linux or Windows. With Python installed, from the app folder:

```
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt     (Windows: .venv\Scripts\python)
.venv/bin/python server.py --apri
```

## Your Garmin key

You need **your own** free key: create it on Garmin Connect's [key page](https://connect.garmin.com/app/settings/personalApiToken) and paste it into the app on first start.

- It is personal. **Do not share or publish it**: Garmin's terms forbid it.
- The Personal API is for personal, non-commercial use. Read [Garmin's FAQ](https://developer.garmin.com/gc-developer-program/personal/personal-faq/) and the terms shown when you create the key.
- Everyone must run their own copy with their own key. Do not host it on a server for other people.
- The key expires after one year at most, and the app will then ask for a new one.

## Workouts on your watch

Garmin's Personal API is read-only, so the app alone cannot send anything to Garmin Connect. It goes through [Intervals.icu](https://intervals.icu), a free service connected to Garmin. The first time:

1. Create an Intervals.icu account.
2. In its [settings](https://intervals.icu/settings), **Connections** tab, Garmin box, turn on **Upload planned workouts** and give Garmin permission. You can leave activities and wellness off.
3. Still in the settings, but in the first tab at the top, scroll down to **Developer Settings** and copy the **API Key**.
4. In Coach, press **Send to the watch** and paste the key.

From then on, **Send to the watch** is all you need: sessions go to your Intervals.icu calendar, then to Garmin Connect and, at the next sync, to the watch. Garmin receives the sessions of the next seven days. Sending a session again updates it, and those no longer planned are removed. The app does not touch the other events in your calendar.

Strength only goes over the cable. You will find the cable in the same window, under **Prefer the cable?**: connect the watch, press **Copy with the cable**, then unplug it (if it appears as a disk, eject it first). Or download the files and copy them by hand into `GARMIN/NewFiles`.

Sending without a cable has been tested with a real Garmin: sessions can take a few minutes to arrive. The cable has only been tested with a simulated watch.

## Oltrepasso on iPhone, no computer needed

The app can also live on your phone: the same code runs inside the page, opens from the Home Screen and works offline. Garmin does not let a web page read your data directly, so you need a “courier”: your own **private** GitHub repository that downloads what's new, encrypts it and hands it over. Only your phone can open the parcels.

1. Create a private repository called `oltrepasso-dati` containing `.github/workflows/postino.yml`, copied from [telefono/postino.yml](telefono/postino.yml). Replace `__COMMIT__` with the commit of this project you want to use.
2. In that repository, under *Settings › Secrets and variables › Actions*, add `CHIAVE_GARMIN` with your key.
3. Open [the app page](https://alessandrotrallori.github.io/garmin-app/) in Safari, *Share › Add to Home Screen*, and follow the steps shown on first launch.

Good to know: your Garmin key is stored among that repository's secrets, and for a few minutes GitHub's computers see your data unencrypted while they download and encrypt it. The diary and plan on the phone are not merged with those on the computer. Sending workouts to the watch works from the computer only.

## Where your data stays

The key is stored in `.env` and your workouts in the `dati/` folder, both on your computer. Git ignores them: do not add them by hand.

The app only contacts:

- **Garmin**, to download your data;
- **OpenFreeMap** and **Terrain Tiles on Amazon**, to draw maps and look for routes. Like any website, they receive your network address and which map tiles are needed, so they can tell the area. They do not receive your tracks.
- **Intervals.icu**, only if you connect it: it receives the day, title, durations and heart rate limits of the sessions you send, plus your threshold heart rate if it is missing there.

## Limits

- Garmin does not provide everything it shows in its own app, and the data depends on your watch.
- Predictions, load, muscles and route suggestions are estimates. Suggested routes have not been checked on the ground: review them before you go.
- This is a personal project, with no warranty and no promise of support.

## Try it without Garmin

With made-up data, in a separate folder, with one command:

```
.venv/bin/python strumenti/prova.py     (Windows: .venv\Scripts\python strumenti\prova.py)
```

## Contributing

All help is welcome, even if you do not write code: report a bug, improve a translation, try the app on Windows, on Linux or with your own watch.

- **Bugs and ideas:** [open an issue](https://github.com/AlessandroTrallori/garmin-app/issues/new/choose), in English or Italian.
- **Where to start:** the [tasks suited to newcomers](https://github.com/AlessandroTrallori/garmin-app/labels/good%20first%20issue).
- **How it works:** see [CONTRIBUTING.md](CONTRIBUTING.md).

Anyone can change the `aperta` (open) version: if the tests pass, the change goes in by itself. The `main` version, the one to download, stays stable, and earlier versions are in the [branches named `versione-`](https://github.com/AlessandroTrallori/garmin-app/branches/all?query=versione).

You do not need a Garmin watch: the app can be tried with made-up data.

## License

© 2026 Prince. The code is released under the [MIT license](LICENSE): you may use, change and redistribute it as long as you keep the copyright notice. The license covers the code, not access to data: the Personal API is subject to Garmin's terms.

Libraries, font, body model and maps have their own licenses: see [COMPONENTI.md](COMPONENTI.md). Maps in the images: © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors, OpenMapTiles, OpenFreeMap; elevation from [Terrain Tiles](https://github.com/tilezen/joerd/blob/master/docs/attribution.md).
