# Roadmap - Démo vidéo CV : 3 parcours d'Otis fiables à 100 %

Branche : `feat/demo-cv-scenarios` (depuis `main`). La roadmap précédente (Phase 10, Budget) est dans l'historique git de ce fichier (commit `06fe163`).

## Objectif
Filmer Otis 60-90 s pour un CV (poste orienté IA) : 3 parcours qui marchent 10 fois sur 10, pas tout Otis.
Hors périmètre : temps de chargement au lancement (noté au journal pour après).

Version 2 des scénarios (demandée par Alexis le 15/12) : montrer aussi le sport et ses trophées, finir sur une touche d'humour.

| # | Phrase(s) exacte(s) | Attendu | Chemin |
|---|---|---|---|
| Repas | « Qu'est-ce qu'on mange ce soir ? » → « Il me faut quoi comme ingrédients ? » → « J'ai déjà le beurre et le lait, tu peux ajouter le reste ? » | menu du soir, ingrédients, ajout du reste aux courses (puis onglet Courses avec les cases) | déterministe |
| Sport | « Prépare-moi une séance de fractionné pour ce soir, objectif : 10 km en moins de 50 minutes. » → « J'ai fini ma séance : RPE 7, météo 3. Remarque : séance racontée devant la caméra. » | séance planifiée avec programme, validée, trophée « Star du Tournage 🎬 » annoncé | **Gemini** (vitrine IA), mesuré |
| Entretien | « Planifie un entretien d'embauche avec vous, lundi à 10 h. » | tâche + événement Agenda lundi 10 h, réplique « Je m'occupe du café, tu t'occupes de les convaincre. » | déterministe |

Les phrases sont figées dans `tests/demo_scenarios.py`. Les 3 scénarios de la v1 (lait et œufs, « et demain ? », poubelles) restent en non-régression (`FIRST_SCENARIOS`).

## Audit v1 (code de `main` au 15/12, prod en `NLU_MODE=agent`)
Hypothèse : la prod est en mode agent (variable GitHub `NLU_MODE` illisible depuis la session ; le golden set l'indique).

1. **Courses.** Rayon introuvable pour « œufs »/« oeufs » (ligature, pluriel) → article non ajouté ; « Otis, ajoute… » et « à ma liste » mal compris ; « (s) » lu par la synthèse vocale.
2. **Repas.** « Et demain ? » partait à Gemini, sans garantie.
3. **Tâche.** En mode agent, toujours Gemini ; en legacy, réponse fictive sans écriture.

## Audit v2
- « Il me faut quoi comme ingrédients ? » et « J'ai déjà le beurre et le lait, tu peux ajouter le reste ? » : intention inconnue → Gemini.
- La confirmation d'ajout d'une recette disait « (4 article(s) en attente) » sans citer les articles ; l'ajout par le flux regex n'était pas annulable.
- « Planifie un entretien d'embauche … lundi à 10 h » était classé **repas** (SET_MEAL_PLAN).
- Trophées : calculés à la volée depuis l'historique des séances, rien n'est stocké ; Otis ne signalait aucun déblocage. Détection possible sans schéma : comparer les trophées avant et après le tour (~4 ms pour 300 séances, et seulement si les séances ont changé).
- Aucun choix structurant (dépendance, schéma SQLite, service externe).

## Étapes
- [x] 1. v1 : E2E des 3 scénarios, phrases exactes, hors-ligne, modes agent et legacy, LLM interdit.
- [x] 2. v1 : courses (rayon œ/oe et pluriel, « Otis, », « ma liste », confirmation lisible).
- [x] 3. v1 : relance datée « et demain ? » sans LLM (`app/handlers/meal_follow_up.py`).
- [x] 4. v1 : rappel simple écrit dans Google Tasks sans LLM (`app/handlers/task_handler.py`).
- [x] 5. Script d'évaluation N passages contre le vrai Gemini, connecteurs Google simulés (`scripts/eval_demo_scenarios.py`).
- [x] 6. Workflow manuel `.github/workflows/eval-demo.yml` (secret `GEMINI_API_KEY` seul ; `deploy.yml` inchangé).
- [x] 7. v2 Repas : ingrédients et « ajoute le reste » sur la recette en contexte, sans LLM ; confirmation qui cite les articles ; annulable.
- [x] 8. v2 Entretien : rendez-vous avec jour et heure → tâche + événement Agenda sans LLM ; réplique fixe pour un entretien d'embauche.
- [x] 9. v2 Trophées : « Star du Tournage 🎬 » (secret) ; Otis annonce tout trophée débloqué pendant le tour ; toast PWA « Voir ».
- [x] 10. v2 Sport : règles du prompt (séance avec objectif, validation de la séance prévue) ; carnet de démo ; E2E avec Gemini scripté.
- [ ] 11. Lancer le workflow après merge (10 passages) et noter les taux ici. Si le sport n'est pas à 10/10, rendre ce chemin déterministe.
- [ ] 12. Répétition et tournage sur le téléphone (gestes dans la PR, section « À vérifier en prod »).

## Décisions (agent, à valider dans la PR)
- Repas et entretien déterministes ; sport laissé à Gemini (choix d'Alexis), mesuré par l'évaluation.
- « Ce soir ? » puis « Et demain ? » = **demain soir**. Rappel « demain soir » sans heure : tâche datée, pas d'événement à heure inventée.
- Trophées : annonce orale + toast, rien de stocké ; plusieurs trophées d'un coup : titres seuls. Une annulation qui reverrouille n'annonce rien.
- « Star du Tournage » est un trophée **secret** (🔒 « Silence, ça tourne... » tant qu'il n'est pas débloqué), déclenché par « caméra », « camera » ou « tournage » dans la remarque d'une séance réalisée.
