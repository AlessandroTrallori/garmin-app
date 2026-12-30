#!/bin/bash
# Usato dall'icona "I miei allenamenti": app.sh apri | spegni
cd "$(dirname "$0")/.." || exit 1
CARTELLA="$(pwd -P)"
PORTA="${PORTA:-8765}"
INDIRIZZO="http://127.0.0.1:$PORTA"
DATI="${GARMIN_APP_DATI:-$CARTELLA/dati}"
export LANG="${LANG:-it_IT.UTF-8}"

accesa() { curl -fs --noproxy 127.0.0.1 -m 2 "$INDIRIZZO/api/stato" 2>/dev/null | grep -q '"sincronizzazione"'; }

case "$1" in
apri)
  if ! accesa; then
    # Prima installazione o componenti nuovi: ci pensa Avvia.command, che mostra che cosa fa.
    if [ ! -x .venv/bin/python ] || ! cmp -s requirements.txt .venv/installato.txt; then
      exec open Avvia.command
    fi
    mkdir -p "$DATI"
    nohup .venv/bin/python server.py > "$DATI/app.log" 2>&1 < /dev/null &
    PROCESSO=$!
    for _ in $(seq 120); do
      accesa && break
      kill -0 "$PROCESSO" 2>/dev/null || break
      sleep 0.25
    done
    if ! accesa; then
      echo "L'app non si è accesa. I dettagli sono in $DATI/app.log" >&2
      exit 1
    fi
  fi
  [ -n "$SENZA_BROWSER" ] || open "$INDIRIZZO"
  ;;
spegni)
  # Si ferma solo il programma avviato da questa cartella, mai altri sulla stessa porta.
  for p in $(lsof -nP -tiTCP:"$PORTA" -sTCP:LISTEN 2>/dev/null); do
    if [ "$(lsof -a -p "$p" -d cwd -Fn 2>/dev/null | sed -n 's/^n//p')" = "$CARTELLA" ]; then kill "$p"; fi
  done
  exit 0
  ;;
*) echo "Uso: app.sh apri | spegni" >&2; exit 2 ;;
esac
