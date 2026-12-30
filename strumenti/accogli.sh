#!/bin/bash
# Usato da .github/workflows/accogli.yml: unisce al ramo «aperta» la proposta che ha appena superato le prove.
# REPO = proprietario/nome, COMMIT = l'ultimo commit provato.
set -euo pipefail

numero=$(gh api "repos/$REPO/pulls?state=open&base=aperta&per_page=100" --paginate \
  --jq ".[] | select(.head.sha == \"$COMMIT\" and .draft == false) | .number" | head -n 1)
if [ -z "$numero" ]; then
  echo "Nessuna proposta pronta verso «aperta» con questo commit."
  exit 0
fi

# Chi cambia le prove automatiche potrebbe farle passare sempre: quelle proposte le guarda una persona.
file=$(gh api "repos/$REPO/pulls/$numero/files?per_page=100" --paginate --jq '.[] | .filename, (.previous_filename // empty)')
if [ "$(wc -l <<< "$file")" -ge 300 ] || grep -qE '^\.github/|^strumenti/accogli\.sh$' <<< "$file"; then
  echo "La proposta $numero tocca le prove automatiche o troppi file: aspetta chi cura il progetto."
  exit 0
fi

# Con «sha» si unisce solo ciò che è stato provato: se intanto è arrivato altro, GitHub rifiuta.
gh api -X PUT "repos/$REPO/pulls/$numero/merge" -f sha="$COMMIT" -f merge_method=squash --jq .message
