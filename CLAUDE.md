@AGENTS.md

## Sessions Claude Code dans le cloud (depuis le téléphone)

Quand `CLAUDE_CODE_REMOTE=true`, la session tourne dans un conteneur Linux et non sur le PC Windows d'Alexis.
Les règles d'AGENTS.md s'appliquent à l'identique ; voici ce qui change en pratique :

* **Environnement :** `.venv` est créé automatiquement au démarrage par `scripts/cloud_session_setup.sh`
  (hook `SessionStart` dans `.claude/settings.json`). Lancer les tests avec `.venv/bin/pytest -q`.
* **Aucun secret disponible :** pas de `.env` ni de `credentials.json`. Les tests doivent passer hors-ligne
  avec les mocks (règle 4). Ne jamais tenter d'appeler les vraies API Google depuis la session.
* **Livraison :** pousser la branche `feat/*` ou `fix/*`, puis ouvrir une Pull Request vers `main`.
  Le workflow `Preview Deployment` déploie la PR sur Cloud Run sans trafic et commente l'URL de test sur la PR.
* **Validation (règle 9) :** Alexis teste sur l'URL de preview depuis son téléphone. Ne JAMAIS fusionner la PR
  soi-même : c'est Alexis qui merge, ce qui déclenche le déploiement en production.
* **Attention :** la preview utilise les mêmes Google Sheets que la production. Toute écriture faite pendant
  un test de preview modifie les vraies données.
