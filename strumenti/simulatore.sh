#!/bin/bash
# Prepara la versione per telefono e la apre in un iPhone simulato (serve Xcode, con la licenza già accettata).
# bash strumenti/simulatore.sh ["iPhone 18 Pro"]        prepara, accende e apre
# bash strumenti/simulatore.sh --solo-prepara           prepara soltanto
set -euo pipefail
cd "$(dirname "$0")/.."
TELEFONO="${1:-iPhone 18 Pro}" PORTA="${PORTA_TELEFONO:-8767}" LAVORO="$PWD/_telefono"
PYODIDE=314.0.8
[ -x .venv/bin/python ] || "${PYTHON:-python3}" -m venv .venv
PY="$PWD/.venv/bin/python"
mkdir -p "$LAVORO"
if [ ! -f "$LAVORO/$PYODIDE/package/pyodide.asm.wasm" ]; then
  mkdir -p "$LAVORO/$PYODIDE"
  curl -fsSL "https://registry.npmjs.org/pyodide/-/pyodide-$PYODIDE.tgz" | tar xz -C "$LAVORO/$PYODIDE"
fi
if [ ! -d "$LAVORO/pacchetti/flask" ]; then
  "$PY" -m pip install --quiet --disable-pip-version-check --no-deps --target "$LAVORO/pacchetti" \
    flask==3.1.3 werkzeug==3.1.9 jinja2==3.1.6 click==8.5.1 blinker==1.9.0 itsdangerous==2.2.0 markupsafe==3.0.4 garmin-fit-sdk==21.225.0
fi
"$PY" strumenti/telefono.py "$LAVORO/$PYODIDE/package" "$LAVORO/pacchetti" "$LAVORO/uscita"
[ "$TELEFONO" = "--solo-prepara" ] && exit 0
if ! curl -fs "http://127.0.0.1:$PORTA/motore.js" >/dev/null; then
  nohup "$PY" -m http.server "$PORTA" --bind 127.0.0.1 --directory "$LAVORO/uscita" >"$LAVORO/server.log" 2>&1 &
  echo $! > "$LAVORO/server.pid"
  sleep 1
fi
xcrun simctl boot "$TELEFONO" 2>/dev/null || true  # può essere già acceso
xcrun simctl bootstatus "$TELEFONO"
open -a Simulator 2>/dev/null || open -a DeviceHub 2>/dev/null || true  # il nome cambia con la versione di Xcode
xcrun simctl openurl "$TELEFONO" "http://localhost:$PORTA/"
echo "Aperta su $TELEFONO: http://localhost:$PORTA/ (per spegnere il server: kill \$(cat $LAVORO/server.pid))"
