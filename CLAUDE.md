@AGENTS.md

## Sessions Claude Code dans le cloud (téléphone, navigateur)

Quand `CLAUDE_CODE_REMOTE=true`, la session tourne dans un conteneur Linux neuf et non sur le PC Windows d'Alexis.
Toutes les règles d'AGENTS.md s'appliquent ; en pratique :

* **Commencer par lire `.claude/journal.md`** (§12 d'AGENTS.md).
* **Environnement :** `.venv` est créé au démarrage par `scripts/cloud_session_setup.sh` (hook `SessionStart`
  de `.claude/settings.json`). Tests : `.venv/bin/pytest -q`.
* **Aucun secret disponible :** ni `.env` ni `credentials.json`. Les tests tournent hors-ligne avec les mocks ;
  ne jamais tenter d'appeler les vraies API Google depuis la session.
* **Livraison :** push de la branche puis PR vers `main` via l'API REST (§10). Le workflow `Preview Deployment`
  déploie aussi la PR sur une URL de test Cloud Run, commentée sur la PR : utile mais facultatif, Alexis peut
  merger directement et tester en prod. La preview utilise les mêmes Google Sheets que la prod.
