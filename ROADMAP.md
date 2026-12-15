# Roadmap - Démo vidéo CV : 3 parcours d'Otis fiables à 100 %

Branche : `feat/demo-cv-scenarios` (depuis `main`). La roadmap précédente (Phase 10, Budget) est dans l'historique git de ce fichier (commit `06fe163`).

## Objectif
Filmer Otis 60-90 s pour un CV (poste orienté IA) : 3 parcours qui marchent 10 fois sur 10, pas tout Otis.
Hors périmètre : temps de chargement au lancement (noté au journal pour après).

Version 2 des scénarios (demandée par Alexis le 15/12) : montrer aussi le sport et ses trophées, finir sur une touche d'humour.
Version 3 du repas (même jour) : partir d'une soirée vide et laisser Gemini choisir dans le vrai carnet, pour prouver que l'appli marche sur les vraies données, quel que soit le plat.

| # | Phrase(s) exacte(s) | Attendu | Chemin |
|---|---|---|---|
| Repas | « Qu'est-ce qu'on mange ce soir ? » (rien de prévu) → « Ah… Propose-moi un repas chaud parmi mes recettes, j'aurais bien fait un truc avec beaucoup de fromage ! » → « Ok pour une tartiflette ! » → « Il me faut quoi comme ingrédients ? » → « Ok, j'ai déjà les pommes de terre, ajoute le reste. » | plat proposé **dans le carnet**, prévu ce soir, ingrédients, ajout du reste (puis onglet Courses) | tours 2-3 **Gemini**, le reste déterministe |
| Sport | « Prépare-moi une sortie longue de 10 km en 1 h pour ce soir. » → « J'ai fini ma séance en 59 minutes 30 : RPE 7, météo 3. Remarque : séance racontée devant la caméra. » | séance planifiée avec programme, validée, trophée « Star du Tournage 🎬 » annoncé | **Gemini** (vitrine IA), mesuré |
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
- [x] 10 bis. v3 Repas : outil `list_recipes` pour Gemini, règles « proposer parmi mes recettes » et « ok pour X », plat choisi par Gemini repris sans LLM par les tours suivants.
- [x] 10 ter. Mot d'éveil dans la vidéo : une question posée depuis l'accueil ouvre le fil de conversation (question puis réponse) ; script vidéo : « Otis », bip, première phrase, puis appui micro.
- [x] 10 quater. Sport plus réaliste (demande d'Alexis) : sortie longue de 10 km en 1 h, réussie en 59 min 30 ; le prompt range distance et durée dites dans la séance, la durée réelle remplace la prévue.
- [ ] 11. Lancer le workflow après merge (10 passages) et noter les taux ici. Si repas ou sport ne sont pas à 10/10, renforcer le prompt ou rendre le tour fautif déterministe.
- [ ] 12. Répétition et tournage sur le téléphone (gestes dans la PR, section « À vérifier en prod »).

## Décisions (agent, à valider dans la PR)
- Entretien déterministe ; repas (proposition et choix) et sport laissés à Gemini pour montrer l'IA, mesurés par l'évaluation ; les tours sans ambiguïté (ingrédients, ajout du reste) restent déterministes.
- « Ce soir ? » puis « Et demain ? » = **demain soir**. Rappel « demain soir » sans heure : tâche datée, pas d'événement à heure inventée.
- Trophées : annonce orale + toast, rien de stocké ; plusieurs trophées d'un coup : titres seuls. Une annulation qui reverrouille n'annonce rien.
- « Star du Tournage » est un trophée **secret** (🔒 « Silence, ça tourne... » tant qu'il n'est pas débloqué), déclenché par « caméra », « camera » ou « tournage » dans la remarque d'une séance réalisée.
