#!/bin/bash
# Doppio clic per aprire l'app. La prima volta installa ciò che serve, solo in questa cartella.
cd "$(dirname "$0")" || exit 1

chiudi() { echo; read -r -p "Premi Invio per chiudere."; exit 1; }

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
    echo "Manca Python 3.12 o più recente."
    echo "Scaricalo da https://www.python.org/downloads/ , installalo e riapri questo file."
    chiudi
  fi
  "$PYTHON" -m venv .venv || chiudi
fi

if ! cmp -s requirements.txt .venv/installato.txt; then
  echo "Preparo l'app: può servire qualche minuto, solo questa volta."
  .venv/bin/python -m pip install --quiet --disable-pip-version-check -r requirements.txt || chiudi
  cp requirements.txt .venv/installato.txt
fi

echo "L'app si apre nel browser. Per spegnerla, chiudi questa finestra."
.venv/bin/python server.py --apri || chiudi
