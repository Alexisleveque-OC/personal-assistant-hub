# Journal — personal-assistant-hub

## Contexte
- Otis : assistant vocal perso d'Alexis, PWA (`app/static/`, JS/CSS natifs) servie par un backend FastAPI (Python 3.12+, Pydantic v2).
- Connecteurs Google Sheets (budget, repas/courses) ; utilisé surtout sur téléphone, via le bouton micro.
- Déploiement : merge sur `main` → GitHub Actions (tests + `gcloud run deploy`) → Cloud Run, offre gratuite à conserver.
- Conventions : voir AGENTS.md (TDD, commits `#PAH - <tag> : <type>: …`, `#AGENT : …`, PR ouvertes par l'agent, merge par Alexis).
- Points d'attention : dépôt public (aucun ID de Sheet ni secret) ; les tests ne doivent jamais toucher les vrais Sheets.

## État actuel
- 168 tests verts (2 ignorés), suite très rapide.
- Dev depuis le téléphone en place (PR #2) : sessions cloud, preview Cloud Run par PR, règles agent autonomes.
- Problèmes connus, signalés par Alexis :
  - Otis met près d'une minute à se lancer (soupçons : module de traitement vocal chargé au démarrage, gros volume de données, démarrage à froid Cloud Run).
  - Compréhension du langage naturel faible (ex : plusieurs articles de courses dans une phrase non compris, même à l'écrit).
- Actions GitHub sur Node 20 (déprécié) : à mettre à jour.

## À faire
- [ ] Lenteur au lancement : mesurer la cause avant de corriger (piste notée : UI depuis le cache, démarrage serveur allégé, réveil planifié en journée, en restant gratuit).
- [ ] Notifications push, d'abord au déblocage d'un trophée (sport, tâches) ; rendre le système de trophées plus clair.
- [ ] Fiabiliser la compréhension des commandes (piste : agent qui choisit parmi des outils, en commençant par les courses, modèle rapide gratuit type Gemini Flash).
- [ ] Refonte UX/UI mobile (navigation pénible), sans look « premium IA ».
- [ ] Mettre à jour les actions GitHub (Node 20 déprécié).
- [ ] Limiter le stockage Artifact Registry (images de preview) pour rester dans l'offre gratuite.

## Historique des sessions
### 2026-12-15 09:10 — Mettre en place le dev d'Otis depuis le téléphone
- Fait : `CLAUDE.md` (importe AGENTS.md), hook `SessionStart` + `scripts/cloud_session_setup.sh`, workflow `preview.yml` (déploiement Cloud Run sans trafic par PR, URL commentée, tag retiré à la fermeture) ; testé sur la PR #2 : CI et preview vertes, Otis se lance sur l'URL de preview. Règles globales d'Alexis fusionnées dans AGENTS.md (§4 à §13).
- Décisions : agent autonome jusqu'à la PR, Alexis valide en mergeant et teste en prod ; suppression de la roadmap validée étape par étape. Journal versionné (et non ignoré par git) car les sessions cloud repartent d'un clone neuf.
- Fichiers touchés : `AGENTS.md`, `CLAUDE.md`, `.claude/settings.json`, `.claude/journal.md`, `scripts/cloud_session_setup.sh`, `.github/workflows/preview.yml`.
- Suite : Alexis merge la PR #2 ; ensuite, première vraie tâche lancée depuis le téléphone.
