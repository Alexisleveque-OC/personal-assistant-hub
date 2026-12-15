# Roadmap - Démo vidéo CV : 3 parcours d'Otis fiables à 100 %

Branche : `feat/demo-cv-scenarios` (depuis `main`). La roadmap précédente (Phase 10, Budget) est dans l'historique git de ce fichier (commit `06fe163`).

## Objectif
Filmer Otis 60-90 s pour un CV (poste orienté IA) : 3 parcours qui marchent 10 fois sur 10, pas tout Otis.
Hors périmètre : temps de chargement au lancement (noté au journal pour après).

| # | Phrase(s) exacte(s) | Attendu |
|---|---|---|
| 1 | « Ajoute du lait et des œufs à la liste de courses. » | 2 articles distincts ajoutés, confirmation orale qui cite les deux |
| 2 | « Qu'est-ce qu'on mange ce soir ? » puis « Et demain ? » | le 2e tour comprend qu'on parle toujours des repas |
| 3 | « Rappelle-moi de sortir les poubelles demain soir. » | tâche créée avec la bonne date dans Google Tasks |

Les phrases sont figées dans `tests/demo_scenarios.py`.

## Audit (code de `main` au 15/12, prod en `NLU_MODE=agent`)
Hypothèse : la prod est en mode agent (variable GitHub `NLU_MODE` illisible depuis la session ; le golden set l'indique). Les 3 scénarios ont été rendus fiables dans les deux modes.

1. **Courses.** Regex (`intent_parser`, règle 6) → voie rapide → `meals_handler` → `MealsShoppingConnector`. La phrase exacte passait déjà ; les échecs venaient d'à côté :
   - **cause principale** : `_normalize` (NFKD) ne décompose pas la ligature « œ » et la recherche du rayon ignorait le pluriel. « oeufs » tapé contre un catalogue « Œufs » (ou « œufs » dicté contre « Oeufs », « œuf » contre « Œufs ») = article inconnu → question « dans quel rayon ? » → l'article n'est **pas ajouté**. Même effet côté agent (`MealsTools` utilise le même `resolve_rayon`) ;
   - « Otis, ajoute… » était compris comme « lire la liste » (regex ancrée sur le verbe), et la virgule passait pour une 2e action (sortie de la voie rapide) ;
   - « à ma liste de courses » donnait un article « œufs à ma liste de courses » ;
   - la confirmation « 2 article(s) … : Lait, Œufs. » était lue telle quelle par la synthèse vocale.
2. **Repas.** Tour 1 : regex → voie rapide → `meals_handler`. Tour 2 : « Et demain ? » = intention inconnue → **agent Gemini** (avec l'historique) en mode agent, repli NLU Gemini en legacy. Rien de déterministe : dépend du LLM (et « Et demain ? » est ambigu : midi, soir, journée ?).
3. **Tâche.** Regex `ADD_TASK` → en mode agent, **toujours Gemini** (titre, échéance, et tentation de fixer une heure pour « soir » ou de poser une question). En mode legacy : réponse **fictive** « Tâche enregistrée » sans rien écrire.

Aucun scénario ne demandait de choix structurant (dépendance, schéma SQLite, service) : pas de scénario de remplacement.

## Étapes
- [x] 1. Tests E2E des 3 scénarios, phrases exactes, hors-ligne, modes agent et legacy, LLM interdit (`tests/test_e2e_demo_scenarios.py`).
- [x] 2. Courses : rayon retrouvé malgré « œ »/« oe » et singulier/pluriel ; « Otis, » en tête et « à ma liste » compris ; confirmation lisible à voix haute.
- [x] 3. Repas : relance datée (« et demain ? », « et ce midi ? », « et pour jeudi ? ») juste après une question de menu, comprise sans LLM, en reprenant le moment demandé (`app/handlers/meal_follow_up.py`).
- [x] 4. Tâche : rappel simple (action courte + jour simple) écrit dans Google Tasks sans LLM, via les outils de l'agent (même annulation, « Dernières actions ») ; tout le reste reste à l'agent (`app/handlers/task_handler.py`).
- [x] 5. Script d'évaluation N passages contre le vrai Gemini, connecteurs Google simulés (`scripts/eval_demo_scenarios.py`) ; option `--sans-voie-rapide` pour mesurer le LLM seul.
- [x] 6. Workflow manuel `.github/workflows/eval-demo.yml` (secret `GEMINI_API_KEY` seul ; `deploy.yml` inchangé).
- [ ] 7. Lancer le workflow après merge (10 passages) et noter les taux ici ; option `sans_voie_rapide` pour documenter l'instabilité du LLM seul.
- [ ] 8. Répétition et tournage sur le téléphone (gestes dans la PR, section « À vérifier en prod »).

## Décisions (agent, à valider dans la PR)
- Chemins déterministes plutôt que relances du LLM pour les 3 phrases ; Gemini garde tout ce qui sort du cas simple.
- « Ce soir ? » puis « Et demain ? » = **demain soir** (moment repris du tour précédent).
- Rappel « demain soir » sans heure : tâche datée de demain, titre « Sortir les poubelles (soir) » (Google Tasks ne garde que le jour), **pas** d'événement Agenda à une heure inventée.
