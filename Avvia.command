#!/bin/bash
# Doppio clic per aprire l'app / Double-click to open the app. La prima volta installa ciò che serve, solo in questa cartella.
cd "$(dirname "$0")" || exit 1

# I messaggi seguono la lingua del Mac: italiano, altrimenti inglese.
case "$(defaults read -g AppleLocale 2>/dev/null || echo "$LANG")" in it*) IT=1 ;; *) IT="" ;; esac
di() { if [ -n "$IT" ]; then echo "$1"; else echo "$2"; fi; }

chiudi() { echo; read -r -p "$(di "Premi Invio per chiudere." "Press Enter to close.")"; exit 1; }

if [ ! -x .venv/bin/python ]; then
  PYTHON=""
  for p in python3.14 python3.13 python3.12 python3 \
           /opt/homebrew/bin/python3 /usr/local/bin/python3 \
           /Library/Frameworks/Python.framework/Versions/3.1[234]/bin/python3; do
    if "$p" -c 'import sys; sys.exit(sys.version_info < (3, 12))' 2>/dev/null; then
      PYTHON="$p"; break
    fi
  done
  if [ -z "$PYTHON" ]; then
    di "Manca Python 3.12 o più recente." "Python 3.12 or later is missing."
    di "Scaricalo da https://www.python.org/downloads/ , installalo e riapri questo file." \
       "Download it from https://www.python.org/downloads/ , install it and open this file again."
    chiudi
  fi
  "$PYTHON" -m venv .venv || chiudi
fi

if ! cmp -s requirements.txt .venv/installato.txt; then
  di "Preparo l'app: può servire qualche minuto, solo questa volta." "Getting the app ready: it may take a few minutes, only this time."
  .venv/bin/python -m pip install --quiet --disable-pip-version-check -r requirements.txt || chiudi
  cp requirements.txt .venv/installato.txt
fi

di "L'app si apre nel browser. Per spegnerla, chiudi questa finestra." "The app opens in your browser. To turn it off, close this window."
.venv/bin/python server.py --apri || chiudi
