#!/usr/bin/env bash
# Prépare l'environnement Python des sessions Claude Code dans le cloud (lancées depuis le téléphone).
# Sur le PC local, le script ne fait rien : le .venv Windows existe déjà.
set -euo pipefail

if [ "${CLAUDE_CODE_REMOTE:-}" != "true" ]; then
  exit 0
fi

cd "${CLAUDE_PROJECT_DIR:-$(dirname "$0")/..}"

if [ ! -x .venv/bin/python ]; then
  python3 -m venv .venv
fi

.venv/bin/pip install --quiet --upgrade pip
.venv/bin/pip install --quiet -r requirements.txt

echo "Environnement prêt : lancer les tests avec .venv/bin/pytest -q"
