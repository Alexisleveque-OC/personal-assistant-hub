#!/usr/bin/env bash
# Prépare l'environnement Python des sessions Claude Code dans le cloud (téléphone, navigateur).
# Sur le PC local, le script ne fait rien : le .venv existe déjà.
set -euo pipefail

if [ "${CLAUDE_CODE_REMOTE:-}" != "true" ]; then
  exit 0
fi

cd "${CLAUDE_PROJECT_DIR:-$(dirname "$0")/..}"

if [ ! -x .venv/bin/python ]; then
  python3 -m venv .venv
fi

.venv/bin/pip install --quiet --upgrade pip
.venv/bin/pip install --quiet -r requirements-dev.txt

# Chromium sert aux tests E2E de navigation (Playwright). Son téléchargement passe par cdn.playwright.dev,
# souvent bloqué par le réseau des sessions cloud : dans ce cas ces tests sont ignorés en local,
# mais la CI GitHub Actions les exécute sur chaque PR.
if ! .venv/bin/playwright install chromium >/dev/null 2>&1; then
  echo "AVERTISSEMENT : Chromium non installé (réseau). Tests E2E navigateur ignorés ici, vérifiés par la CI de la PR."
fi

echo "Environnement prêt : lancer les tests avec .venv/bin/pytest -q"
