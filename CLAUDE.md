@AGENTS.md

## Sessions Claude Code dans le cloud (téléphone, navigateur)

Quand `CLAUDE_CODE_REMOTE=true`, la session tourne dans un conteneur Linux neuf et non sur le PC Windows d'Alexis.
Toutes les règles d'AGENTS.md s'appliquent ; en pratique :

* **Commencer par lire `.claude/journal.md`** (§12 d'AGENTS.md), et partir de `main` à jour.
* **Environnement :** `.venv` est créé au démarrage par `scripts/cloud_session_setup.sh` (hook `SessionStart`
  de `.claude/settings.json`), avec `requirements-dev.txt`. Tests : `.venv/bin/pytest -q`.
* **Aucun secret disponible :** ni `.env`, ni clés Google/Gemini/Anthropic, ni base de prod. Les tests tournent
  hors-ligne avec les mocks ; ne jamais tenter d'appeler les vraies API depuis la session.
* **Seule exception, la lecture du journal de prod** (accord d'Alexis du 17/12) : avec la clé de lecture
  `DEV_READ_API_KEY` (secret réseau de l'environnement cloud, ajouté par le proxy, valeur jamais visible),
  `scripts/read_dev_journal.py` lit les conversations, les retours de « Journal & feedback » et les notes « à dev » /
  bugs (`OTIS_BASE_URL` = adresse du service). Lecture seule ; la clé ne permet rien d'autre. Ce contenu est personnel :
  ne jamais le recopier dans le dépôt (public), le journal, un commit ou une PR ; y citer des formulations génériques.
* **Livraison :** push de la branche puis PR vers `main` via l'API REST (§10), et vérification de la CI de la PR.
  Alexis merge ; le merge déploie en prod, où il teste.
