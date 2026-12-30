#!/bin/bash
# Crea l'icona "I miei allenamenti" in Applicazioni (quella dell'utente). Uso: bash strumenti/crea_app.sh [cartella]
set -e
cd "$(dirname "$0")/.."
CARTELLA="$(pwd -P)"
DOVE="${1:-$HOME/Applications}"
APP="$DOVE/I miei allenamenti.app"
ID="locale.imieiallenamenti"
PB=/usr/libexec/PlistBuddy

if [ -e "$APP" ] && [ "$($PB -c 'Print :CFBundleIdentifier' "$APP/Contents/Info.plist" 2>/dev/null)" != "$ID" ]; then
  echo "Esiste già un'altra app con questo nome: $APP" >&2; exit 1
fi
case "$CARTELLA" in *[\"\\]*) echo "Il percorso della cartella contiene caratteri non ammessi." >&2; exit 1 ;; esac

LAVORO="$(mktemp -d)"
trap 'rm -rf "$LAVORO"' EXIT
NUOVA="$LAVORO/nuova.app"
TESTO="$(cat strumenti/icona.applescript)"
printf '%s\n' "${TESTO/@CARTELLA@/$CARTELLA}" > "$LAVORO/icona.applescript"
osacompile -s -o "$NUOVA" "$LAVORO/icona.applescript"

P="$NUOVA/Contents/Info.plist"
metti() { $PB -c "Delete :$1" "$P" 2>/dev/null || true; $PB -c "Add :$1 $2 $3" "$P"; }
metti CFBundleIdentifier string "$ID"
metti CFBundleName string "I miei allenamenti"
metti CFBundleIconFile string icona
metti NSAppSleepDisabled bool true
# Le versioni recenti di macOS preferirebbero l'icona generica degli script.
$PB -c "Delete :CFBundleIconName" "$P" 2>/dev/null || true
rm -f "$NUOVA/Contents/Resources/Assets.car" "$NUOVA/Contents/Resources/applet.icns"
cp strumenti/icona.icns "$NUOVA/Contents/Resources/icona.icns"
xattr -cr "$NUOVA"
codesign --force --sign - "$NUOVA"

mkdir -p "$DOVE"
rm -rf "$APP"
mv "$NUOVA" "$APP"
touch "$APP"
echo "Creata: $APP"
