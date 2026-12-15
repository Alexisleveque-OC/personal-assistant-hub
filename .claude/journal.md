# Journal — personal-assistant-hub

## Contexte
- Otis : assistant vocal perso d'Alexis, PWA (`app/static/`, JS/CSS natifs) servie par un backend FastAPI (Python 3.12+, Pydantic v2).
- Connecteurs Google Sheets (budget, repas/courses) ; utilisé surtout sur téléphone, via le bouton micro.
- Déploiement : merge sur `main` → GitHub Actions (tests + `gcloud run deploy`) → Cloud Run, offre gratuite à conserver.
- Conventions : voir AGENTS.md (TDD, commits `#PAH - <tag> : <type>: …`, `#AGENT : …`, PR ouvertes par l'agent, merge par Alexis).
- Points d'attention : dépôt public (aucun ID de Sheet ni secret) ; les tests ne doivent jamais toucher les vrais Sheets.

## État actuel
- `main` = prod (dernier merge le 26/11 : Phase 10 Budget, import Swile). 1741 tests verts, 65 ignorés (clés réelles absentes ; E2E Chromium ignorés hors CI).
- Base SQLite de prod répliquée par Litestream ; NLU commutable `legacy|agent` (variable GitHub `NLU_MODE`).
- Dev depuis le téléphone en place (PR #2) : sessions cloud, règles agent autonomes, journal versionné.
- Attention : la branche par défaut du dépôt GitHub est `feat/meals-shopping-connector` (ancienne) au lieu de `main`.
- Problèmes signalés par Alexis (14/12, à revérifier sur le code actuel) :
  - Otis met près d'une minute à se lancer (soupçons : module de traitement vocal chargé au démarrage, gros volume de données, démarrage à froid Cloud Run).
  - Compréhension du langage naturel encore peu fiable (ex : plusieurs articles de courses dans une phrase).
- Actions GitHub sur Node 20 (déprécié) : à mettre à jour.

## À faire
- [ ] Passer la branche par défaut du dépôt sur `main` (réglage GitHub, à faire par Alexis).
- [ ] Lenteur au lancement : mesurer la cause avant de corriger (pistes : UI depuis le cache, démarrage serveur allégé, réveil planifié en journée, en restant gratuit).
- [ ] Notifications push, d'abord au déblocage d'un trophée (sport, tâches) ; rendre le système de trophées plus clair.
- [ ] Fiabiliser la compréhension des commandes (vérifier d'abord où en est le mode NLU `agent`).
- [ ] Refonte UX/UI mobile (navigation pénible), sans look « premium IA ».
- [ ] Mettre à jour les actions GitHub (Node 20 déprécié).

## Historique des sessions
### 2026-12-15 09:10 — Mettre en place le dev d'Otis depuis le téléphone
- Fait : `CLAUDE.md` (importe AGENTS.md), hook `SessionStart` + `scripts/cloud_session_setup.sh` ; règles globales d'Alexis fusionnées dans AGENTS.md (§4 à §13), en gardant modularité, README de fin de phase, roadmap par feature et validation LLM réelle.
- Décisions : agent autonome jusqu'à la PR, Alexis valide en mergeant et teste en prod (remplace les décisions des 27-28/10 où l'agent mergeait seul). Arrêt avant de coder seulement pour les choix structurants (dépendance, service externe, schéma SQLite, périmètre). Journal versionné car les sessions cloud repartent d'un clone neuf. Pas de déploiement de preview : une seconde instance écrirait dans la même réplique Litestream que la prod.
- Incident : première version de la PR basée par erreur sur la branche par défaut (ancienne) au lieu de `main` ; reconstruite sur `main`.
- Fichiers touchés : `AGENTS.md`, `CLAUDE.md`, `.claude/settings.json`, `.claude/journal.md`, `scripts/cloud_session_setup.sh`.
- Suite : Alexis passe la branche par défaut sur `main` et merge la PR #2 ; ensuite, première vraie tâche lancée depuis le téléphone.
