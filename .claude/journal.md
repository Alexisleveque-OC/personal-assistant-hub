# Journal — personal-assistant-hub

## Contexte
- Otis : assistant vocal perso d'Alexis, PWA (`app/static/`, JS/CSS natifs) servie par un backend FastAPI (Python 3.12+, Pydantic v2).
- Connecteurs Google Sheets (budget, repas/courses) ; utilisé surtout sur téléphone, via le bouton micro.
- Déploiement : merge sur `main` → GitHub Actions (tests + `gcloud run deploy`) → Cloud Run, offre gratuite à conserver.
- Conventions : voir AGENTS.md (TDD, commits `#PAH - <tag> : <type>: …`, `#AGENT : …`, PR ouvertes par l'agent, merge par Alexis).
- Points d'attention : dépôt public (aucun ID de Sheet ni secret) ; les tests ne doivent jamais toucher les vrais Sheets.

## État actuel
- `main` = prod : PR #6 mergée le 17/12 (clé de lecture développeur), après #5 (lancement rapide, `--cpu-boost`) et #4 (démo CV). Révision Cloud Run 00093, 100 % du trafic. Du 15 au 17/12, le trafic était resté figé sur la révision du 26/11 (révision 00088 taguée `pr-2`, préversion de la PR #2) ; Alexis l'a renvoyé vers « la révision la plus récente » le 17/12 : les déploiements suivants passent seuls en prod.
- Base SQLite de prod répliquée par Litestream ; NLU commutable `legacy|agent` (variable GitHub `NLU_MODE`).
- Dev depuis le téléphone en place (PR #2) : sessions cloud, règles agent autonomes, journal versionné.
- Démo vidéo CV (branche `feat/demo-cv-scenarios`, PR #4) : scénarios v2/v3 = repas (soir vide → Gemini propose un plat fromager du carnet → « ok pour une tartiflette » → ingrédients → « ajoute le reste »), sport (séance préparée puis validée par Gemini, trophée « Star du Tournage » annoncé) et entretien d'embauche avec réplique ; v1 gardée en non-régression. Script + workflow manuel d'évaluation contre le vrai Gemini. Otis annonce désormais les trophées débloqués (voix + toast). Une question posée depuis l'accueil ouvre le fil de conversation (SW v61). Voir `ROADMAP.md`.
- Problèmes signalés par Alexis (14/12, à revérifier sur le code actuel) :
  - Otis met près d'une minute à se lancer : cause mesurée le 16/12 (PWA inerte pendant le démarrage à froid Cloud Run), correctifs en prod depuis le 17/12 (révision 00093), à mesurer sur le téléphone.
  - Compréhension du langage naturel encore peu fiable (ex : plusieurs articles de courses dans une phrase).
- Actions GitHub sur Node 20 (déprécié) : à mettre à jour.

## À faire
- [ ] PR « actions GitHub à jour » : merge, puis vérifier que le déploiement passe (connexion Google Cloud non testable avant). (PR #20 à #22 mergées le 27/12.)
- [ ] En pause, le temps qu'Alexis voie à l'usage (27/12) : photo du second cerveau, « plutôt mercredi », `correct_budget_category` sans limite de 10 minutes, navigation.
- [ ] Planning : un jour souhaité hors semaine type (« plutôt mercredi ») reste impossible pour le coach, limité à lundi, mardi, jeudi et samedi sauf jour refusé.
- [ ] Otis fiable, étape 1 (PR #12 mergée le 22/12) : relire `claim_check` dans le journal de prod après une ou deux semaines.
- [ ] PR #11 « barre de saisie » (mergée le 22/12) : gestes de la PR sur le téléphone.
- [ ] PR « créer une recette » (formulaire + voix + quantités) : merge, gestes de la PR sur le téléphone ; vérifier que l'onglet `Recettes_Quantites` créé ne gêne pas les formules du classeur.
- [ ] Cloud Run : vérifier que le tag `pr-2` (révision 00088) est supprimé (son adresse démarrerait une seconde instance sur la même base Litestream). Proposé à Alexis, pas fait : étape `update-traffic --to-latest` dans `deploy.yml`.
- [ ] PR #8 (expert Claude seulement sur « approfondis », outils sport/recettes de l'expert, courses, carnet de démo) : merge, gestes de la PR ; relancer le workflow « Évaluation démo vidéo ».
- [ ] Démo CV : après merge, lancer le workflow « Évaluation démo vidéo » (10 passages) et reporter les taux dans `ROADMAP.md` ; si repas ou sport (Gemini) ne sont pas à 10/10, corriger le tour fautif ; répéter les gestes de la PR sur le téléphone avant de filmer.
- [ ] Trophées : relire avec Alexis les raisons affichées ; un mot entier à double sens reste possible (« mauvaise nuit », « je porte »).
- [ ] Fiabiliser la compréhension des commandes : (faits le 22/12 : étape 1, actions annoncées à tort ; étape 2, question du rayon et semaine visée par le planning) ; lecture de capture sport : PR #21 ; captures Swile : fait le 27/12.
- [ ] Vérifier que les retours « Journal & feedback » s'enregistrent en prod (aucun lu le 17/12).
- [ ] Refonte UX/UI mobile (navigation pénible), sans look « premium IA ».

## Historique des sessions
### 2026-12-27 16:00 — Actions GitHub à jour
- Fait (accord d'Alexis pour toucher au déploiement) : `checkout` v7, `setup-python` v7, `google-github-actions/auth` et `setup-gcloud` v3 (Node 24) ; aucun réglage ni secret modifié.
- Suite : après le merge, contrôler le déploiement ; puis choisir avec Alexis la prochaine évolution de `SPEC.md`.
### 2026-12-27 14:00 — Captures Swile et derniers modèles lents
- Constat (vrai Gemini, captures fictives) : 49 à 70 s par capture Swile. Journal de prod : l'agent est sain (4 échanges sur 53 au-dessus de 8 s depuis le 1/12) ; en octobre-novembre, un modèle lent restait en tête après un dépannage.
- Fait : captures Swile lues par un modèle rapide d'abord, quitté au bout de 10 s s'il se fige (sport aussi) ; un modèle lent ne peut plus devenir le premier choix de l'application ; `scripts/bench_captures.py` (sport et Swile), suite `mesure-capture-swile`.
- Décision : seul le planning de la semaine attend encore le meilleur modèle, 8 s au plus (choix d'Alexis du 25/12).
- À voir : photo du second cerveau, un seul modèle essayé, `gemini-2.5-flash` (retiré) tant qu'aucun modèle n'est résolu ; le contenu de la photo n'est alors pas lu.
### 2026-12-27 10:00 — Détail d'un trophée : ce qui l'a débloqué, date, séance
- Constat : la moitié des trophées à condition se débloquent par un mot des remarques ou un seuil que la description ne dit pas.
- Fait : `sport_badge_reasons.py` (raison en clair tirée de la vraie règle ; le mot déclencheur est retrouvé en présentant chaque mot de la remarque aux règles) ; historique rejoué séance par séance pour retenir celle qui débloque ; feuille empilée « Trophée » avec « Voir la séance ». Rien n'est stocké en base. SW v70.
- Décision d'Alexis (27/12) : pas de trophée non mérité. `sport_remarks.py` : mot entier (pluriels et variantes gardés) et non nié (« pas de vent ») ; des trophées déjà gagnés peuvent se reverrouiller, rien n'est supprimé en base.
- Décisions (agent) : trophées verrouillés ouvrables aussi (progression ; les secrets gardent leur énigme).
- Capture sport (PR #21, à part) : lue par un modèle rapide d'abord ; mesuré avec le vrai Gemini sur 4 captures fictives : 12 à 101 s avant, 1 à 4,5 s après, lectures toutes exactes. Mesure : `scripts/bench_captures.py`, suite `mesure-capture`.
- Suite : merge des PR #20 et #21, test final d'Alexis (dont une vraie capture).
### 2026-12-25 23:00 — Planning de la semaine : jour refusé garanti
- Constat : le format de réponse du coach n'autorisait que lundi, mardi, jeudi et samedi ; lundi refusé, il ne pouvait proposer aucun autre jour et gardait parfois la course (1 fois sur 5).
- Fait : `sport_day_limits.py` (jours sans course / sans aucune séance) transmis par Gemini en champs dédiés ; le coach peut alors utiliser tous les autres jours ; l'application déplace toute séance restée sur un jour refusé. Vrai Gemini : 60/60 (12 scénarios × 5, dont le nouveau `semaine-indispo`).
- Décisions (agent) : « je ne peux pas courir » laisse le renforcement possible ce jour-là ; déplacement au jour libre le plus proche, en évitant fractionné et sortie longue deux jours de suite ; semaine type inchangée sans jour refusé.
- Suite : test final d'Alexis.
### 2026-12-25 22:00 — Notifications push des trophées ; déploiements en file
- Constat : #15 et #16 mergées à 18 s d'écart, déploiements en parallèle ; le plus ancien a fini en dernier et a écrasé la nouvelle version. Déploiement de `main` relancé, prod vérifiée (cache v68).
- Fait : PR #17, `concurrency` sur tout `deploy.yml`. Notifications (standard Web Push) : interrupteur dans Réglages, notification d'essai à l'activation, envoi à chaque trophée débloqué (formulaire, modification, capture, voix) ; toucher ouvre l'écran Trophées.
- Décisions : (Alexis) table, bibliothèque `pywebpush` et clé d'envoi dans la base ; (agent) deux petites tables `push_subscriptions` et `push_vapid_key`, message gardé 7 jours si le téléphone est éteint, notification même pendant une conversation avec Otis.
- Vigilance : ne jamais supprimer `push_vapid_key` (les téléphones devraient se réabonner).
- Suite : test réel sur le téléphone ; jour refusé dans le planning.
### 2026-12-25 18:00 — « Non, je voulais… » corrige la tâche mal comprise ; derniers trophées
- Fait : outil `correct_last_task` (remplace la tâche tout juste ajoutée, garde ce qui n'est pas corrigé) ; une phrase de correction ne passe plus par la voie rapide (elle lisait la liste de courses sans rien corriger) ; tâche créée au lieu d'un article → annulée puis article ajouté. Vrai Gemini : 20/20 sur les 4 nouveaux scénarios. PR #15 à part : les 5 derniers trophées débloqués en haut de l'écran Trophées.
- Décisions : (agent) seule la toute dernière action, de moins de 10 minutes et non annulée, peut être corrigée ; « annule ça » après une correction supprime la tâche corrigée sans remettre l'ancienne.
- Vigilance : exemples de tests et de PR toujours inventés, jamais repris du journal de prod (dépôt public).
- Suite : notifications push ; jour refusé dans le planning.
### 2026-12-24 13:00 — Planning de la semaine de sport : 54 s → 10 s
- Fait : mesure par modèle (`scripts/bench_sport_coach.py`, workflow « Évaluation », suite `mesure-coach`) : les modèles récents sont saturés (HTTP 503 ou aucune réponse en 60 s), Lite répond en 2 à 3 s. Le coach interroge maintenant le meilleur modèle et Lite en même temps : meilleur modèle gardé s'il répond en 8 s, sinon Lite. Vrai Gemini : 21/21, planning à 9,8 s en moyenne (54,3 s le 22/12).
- Décisions : (agent) garder la priorité au meilleur modèle (choix d'Alexis pour le sport) plutôt que Lite seul (≈ 5 s).
- Fichiers touchés : `app/core/sport_coach_service.py`, `tests/test_sport_premium_models.py`.
- Ajout du 25/12 (décision d'Alexis) : modèle rapide pour le conseil chargé avec la page Sport, meilleur modèle d'abord pour planifier.
- Trouvé le 25/12 : le test de la démo échouait les jours à trophée (Noël, 1er janvier, vendredi 13) ; carnet de démo corrigé.
- Suite : même correctif pour la capture ; annulation d'une tâche mal comprise.
### 2026-12-22 20:00 — Fiabilité d'Otis, étape 2 : question du rayon ; évaluation contre le vrai Gemini
- Fait : une phrase sans rapport est traitée, puis la question du rayon est reposée une fois (2e fois ignorée : article ajouté sans rayon, comme avant) ; correction (« non, j'ai dit… ») → l'article mal compris n'est plus ajouté ; la question attend si Otis en pose une autre. Suite `fiabilite` (7 scénarios, `tests/reliability_scenarios.py`) jouée par le workflow « Évaluation », lançable depuis une session cloud.
- Trouvé par cette suite : « la semaine prochaine » planifiait la semaine en cours (numéro de semaine laissé à Gemini) → calculée par l'application. Résultat après correctif : 21 passages réussis sur 21 (3 par scénario).
- Décisions : (Alexis) l'agent teste lui-même, Alexis fait seulement un test final ; (agent) par le vrai Gemini sur données simulées, sans accès en écriture à la prod.
- Suite : lenteur du planning hebdo ; annulation d'une tâche mal comprise.
### 2026-12-22 17:30 — Fiabilité d'Otis, étape 1 : actions annoncées sans être faites
- Constat (137 tours d'agent du journal de prod) : confirmations imitées du tour précédent sans appel d'outil ; action faite puis niée ; tâche datée d'un an trop tôt et annoncée comme réussie ; plan de la semaine annoncé d'après la proposition du coach, pas d'après les séances créées.
- Fait : `action_claims.py` (annonce sans modification réussie → Gemini reprend une fois, sinon démenti à l'oral ; `claim_check` journalisé) ; `action_trace.py` (actions réelles des 5 derniers échanges dans la consigne, restaurées après redémarrage) ; `add_task` de l'agent refuse une échéance passée ; confirmation d'une tâche rédigée par l'application (bon jour) ; `plan_weekly_training` renvoie `a_annoncer` (séances créées / non créées). Test E2E « démarrage à froid » stabilisé (lisait la bulle avant l'affichage).
- Décisions (agent) : contrôle limité à Gemini, pas à l'expert Claude (payant, aucune fausse annonce relevée) ; formulaire Tâches inchangé (échéance passée acceptée).
- Suite : question de rayon en attente qui capte une phrase sans rapport ; jour impossible dans le planning hebdo ; correction d'une tâche ratée (« non, je voulais… ») qui laisse la tâche.
### 2026-12-22 — Barre de saisie : message gardé et bouton « Envoyer »
- Constat : le champ s'effaçait parce que `sw_register.js` rechargeait la page dès qu'une nouvelle version s'installait, quelques secondes après l'ouverture. Lancement jugé plus rapide par Alexis (point clos) ; branche par défaut = `main` (fait).
- Fait : `composer.js` : pas de rechargement si un message est en cours d'écriture ou de dictée, ou déjà envoyé (nouvelle version au prochain lancement) ; brouillon en `sessionStorage` ; « Envoyer » remplace le micro dès qu'il y a du texte (sauf écoute en cours). SW v67. E2E `tests/test_e2e_composer.py`.
- Décisions (agent) : brouillon oublié à la fermeture de l'app ; pour dicter, vider le champ.
- Suite : merge, gestes de la PR ; puis fiabilité d'Otis (proposée à Alexis).
### 2026-12-20 16:00 — Créer une recette, avec ingrédients et quantités (PR #9 « ajouter un ingrédient » mergée)
- Fait : connecteur `create_recipe`, `set_recipe_quantities`, `delete_recipe`, `known_ingredients` ; quantités dans le nouvel onglet `Recettes_Quantites` (Plat, Ingrédient, Quantité), créé au premier besoin. Outils agent `create_recipe`, `set_recipe_quantities` (annulables), `get_recipe` renvoie les quantités ; prompt. API `GET /api/v1/meals/recipes/catalog`, `POST`/`PUT /api/v1/meals/recipes` (journal → « Dernières actions »). PWA : feuille empilée « Recette » (Nouvelle / Modifier, suggestions d'ingrédients et de catégories, quantité par ligne), bouton dans l'en-tête Repas et « Modifier la recette » sur un plat ; quantités sur les pastilles d'ingrédients ; Otis cite les quantités. SW v66.
- Décisions (Alexis) : quantités dans un onglet séparé ; quantités pour la recette seulement (pas dans les courses) ; création à la voix et à l'écran. (Agent) modification = compléter (ni renommer ni retirer un ingrédient) ; nouvelle recette toujours dans `Recettes` (pas `Recette festive`), sans catégorie 2.
- Fichiers touchés : `app/connectors/sheets/{meals_connector,models}.py`, `app/core/agent/tools/meals_*`, `app/core/agent/{undo,prompt}.py`, `app/core/home/recent_actions.py`, `app/handlers/meals_handler.py`, `app/routers/{recipes,recipe_form_models}.py`, `app/main.py`, `app/static/{index.html,sw.js,styles/app.css}`, `app/static/js/{recipe_form_model,meals_model}.js`, `app/static/js/views/{recipe_form_view,meals_view}.js`, `app/static/js/api/meals.js`, `README.md`, tests.
- Suite : merge, gestes de la PR.
### 2026-12-20 14:00 — Ajouter un ingrédient à une recette du carnet
- Fait : outil agent `add_recipe_ingredients` (recette du carnet retrouvée avec tolérance, ingrédients écrits à la suite du dernier dans l'onglet source, grille élargie si besoin, doublons ignorés, cache recettes invalidé) ; annulation (`RecipeIngredientsAddedUndo`, vide les cellules écrites) ; libellé « Dernières actions » ; règle du prompt (« à la recette » = carnet, pas courses). Test d'entretien d'embauche rendu indépendant du jour (échouait le dimanche sur `main`).
- Décisions (agent) : recette absente du carnet → refus, pas de création ; nom nettoyé comme un article de courses (« des lardons » → « Lardons ») ; outil non donné à l'expert Claude (tokens). Prod vérifiée en mode agent (journal).
- Fichiers touchés : `app/connectors/sheets/meals_connector.py`, `app/core/agent/tools/meals_{models,tools,registry}.py`, `app/core/agent/{undo,prompt}.py`, `app/core/home/recent_actions.py`, tests.
- Suite : merge, gestes de la PR.
### 2026-12-18 09:00 — Expert Claude en dernier recours (retours d'Alexis sur la PR #8)
- Fait : Gemini n'a plus `demander_expert` et un échec de Gemini ne passe plus à Claude ; « approfondis » reconnu sans LLM (`app/core/expert/deepen.py`) ; limite Gemini à 5 appels (au lieu de 6 proposés). Carnet de démo : série de 12 semaines coupée (le test de la démo échouait sur `main` le vendredi 18/12, « Les 12 Travaux » en plus de « Star du Tournage »).
- Décisions (Alexis) : Claude seulement quand on le demande (« approfondis » ou lien), jamais à l'initiative de Gemini ; copier une séance etc. = Gemini. Attention au quota de 15 requêtes/min de Gemini 3.5 Flash Lite (pic mesuré : 4/15). (Agent) la réponse à une question de l'expert lui revient encore 10 min ; outils de l'expert gardés (sport, recettes).
- Constat prod : 1-2 appels Gemini par demande en général, 4 au plus ; aucune erreur 429 depuis le 28/10 ; l'échec du 10/12 venait de la limite d'appels, pas du quota.
- Fichiers touchés : `app/core/expert/{deepen,cascade}.py`, `app/core/agent/{factory,agent_service}.py`, `app/handlers/agent_handler.py`, `app/routers/interact.py`, `tests/demo_scenarios.py`, `README.md`, tests.
- Suite : merge de la PR #8, gestes « À vérifier en prod », évaluation démo.
### 2026-12-17 18:00 — Point sur le journal de prod, expert Claude et courses
- Fait : lecture du journal de prod opérationnelle (`read_dev_journal.py`, ~20 s au réveil). Le niveau de réponse est dans `parameters.level` du journal. Courses : articles séparés aussi par « . » dicté et « ; » (« 1.5 kg » reste entier). Expert Claude : outils séances (chercher, lire, modifier, planifier, enregistrer) et carnet de recettes. Gemini : 6 appels au lieu de 4 (un échec sur limite d'appels passait à Claude). Description de `demander_expert` : idées de repas via `list_recipes` (sauf plat hors carnet demandé), information manquante demandée par Gemini, actions en plusieurs outils gardées. `llm_model` du journal = modèle de l'expert quand il répond.
- Décisions (Alexis) : option A, outils sport et recettes à l'expert (~3 000 tokens de plus par appel, ~0,6 centime) ; ne pas casser la démo vidéo. Budget toujours exclu de l'expert.
- Constat : 11 réponses de l'expert en prod depuis le 23/11 (~0,25 $), dont 8 passages de main que Gemini pouvait traiter.
- Fichiers touchés : `app/core/intent_parser.py`, `app/core/agent/{factory,agent_service}.py`, `app/core/agent/tools/escalation_tools.py`, `app/handlers/agent_handler.py`, `README.md`, tests.
- Suite : merge, gestes de la PR, évaluation démo.
### 2026-12-17 15:00 — Bouton retour d'Android
- Fait : `back_button.js` : une entrée d'historique tant qu'un menu ou une feuille est ouvert ; le retour ferme le menu, sinon la feuille du dessus ; la croix, le glissé ou Échap retirent l'entrée (un seul retour depuis l'accueil quitte l'app). `sheets.js` signale les ouvertures/fermertures (`onLayersChange`). SW v65. Tests Node (faux historique) + E2E Chromium (`page.go_back()`), qui échouent sans le correctif.
- Décisions : depuis l'accueil, le retour quitte toujours l'app (comportement Android habituel).
- Fichiers touchés : `app/static/js/{back_button,sheets,app_shell}.js`, `app/static/sw.js`, tests.
- Suite : visible seulement quand le trafic Cloud Run sera revenu sur la dernière révision (voir À faire).
### 2026-12-17 10:00 — Accès en lecture au journal de prod pour les sessions de dev
- Fait : clé `DEV_READ_API_KEY` en lecture seule (`app/core/dev_read_access.py`, `verify_api_key`) : journal des conversations, détail d'un échange, nouvelle liste des retours (`GET /api/v1/system/conversation-feedbacks`), notes `dev_idea` et `bug_report` ; tout le reste → 403. Secret transmis par `deploy.yml` s'il existe. `scripts/read_dev_journal.py` : rapport Markdown (retours, notes à dev, bugs, conversations, `--failures-only`). Règle ajoutée à `CLAUDE.md`.
- Décisions (Alexis) : lecture des conversations, des retours et des notes à dev depuis les sessions plutôt qu'une restauration Litestream (clé du compte de service trop large). (Agent) notes personnelles (`thought`, `preference`, `task`) hors périmètre ; contenu jamais recopié dans le dépôt.
- Fichiers touchés : `app/core/{security,dev_read_access,models}.py`, `app/core/database/conversation.py`, `app/routers/system.py`, `app/config.py`, `.github/workflows/deploy.yml`, `.env.example`, `scripts/read_dev_journal.py`, `CLAUDE.md`, tests.
- 17/12 (suite) : `llm/stats` et `cache/warmup` exigent la clé API (ouvertes jusque-là). Découvert : déploiements à 0 % du trafic depuis le 15/12 (voir État actuel).
- Suite : Alexis crée le secret GitHub `DEV_READ_API_KEY` et merge ; à la session suivante, l'agent demande la clé par le formulaire sécurisé (hôte du service Cloud Run, en-tête `X-API-Key`) et l'adresse du service.
### 2026-12-16 07:00 — Lenteur au lancement : mesurer puis corriger (gratuit)
- Mesures (détail et coûts dans `ROADMAP.md`) : serveur prêt en ~1,5 s en local (dont 0,8 s pour le SDK `anthropic`) ; dans la PWA, le JS était servi « réseau d'abord » par le service worker, donc l'app restait inerte pendant tout le démarrage à froid (15 s simulées → JS à 15,3 s). Chaque démarrage à froid Cloud Run restaure aussi la base par Litestream avant d'ouvrir le port (durée à lire dans les logs prod).
- Fait : coquille PWA (JS compris) servie depuis le cache avec `ignoreSearch` + `ignoreVary` (le `Vary: Origin` du CORS empêchait de retrouver les modules précachés) ; accueil affiché depuis le dernier état connu (`home_cache.js`) ; mot d'éveil Vosk lancé après le chargement (`when_idle.js`) ; import paresseux d'`anthropic`. SW v64. Résultat au banc : app utilisable et accueil rempli en 0,2-0,3 s pendant un réveil de 15 s. E2E `tests/test_e2e_cold_start.py` (serveur endormi 10 s).
- Décisions : en cas d'erreur serveur, l'accueil affiche « Indisponible » comme avant (le dernier état ne sert que pendant l'attente). `deploy.yml` et Cloud Run non modifiés : `--cpu-boost`, gen1, réveil planifié sur créneaux courts et min-instances proposés à Alexis avec leur coût.
- Astuce session cloud : E2E Chromium en local avec `PLAYWRIGHT_BROWSERS_PATH` pointant sur des liens `chromium*-1255` → `/opt/pw-browsers/chromium*-1243`.
- Fichiers touchés : `app/static/sw.js`, `app/static/js/{home_cache,when_idle,mic_capture}.js`, `app/static/js/views/home_view.js`, `app/core/expert/llm.py`, `ROADMAP.md`, tests.
- 17/12 : `--cpu-boost` ajouté à `deploy.yml` dans la même PR (accord d'Alexis : pas de mesure séparée ; mesures précises seulement si c'est encore long). Test `tests/test_deploy_cloud_run.py`.
- Suite : Alexis merge et mesure l'ouverture sur le téléphone (gestes de la PR).
### 2026-12-15 15:00 — Démo vidéo CV : mot d'éveil et fil ouvert depuis l'accueil
- Fait : `sheetForQuery` (`ui_shell.js`) + événement `otis-query` envoyé par `sendInteraction`/`sendAudioInteraction` → la coquille ouvre la feuille Conversation si l'on est sur l'accueil ; rattrapage hors-ligne exclu ; SW v61. E2E navigateur ajouté ; E2E « Approfondir » adapté (réponse simulée, aucun appel Claude). Script vidéo (Claude Doc) : intro Otis fermé, « Otis » + bip pour la 1re phrase, puis appui micro.
- Décisions : le fil s'ouvre dès l'envoi (on voit la question et l'attente), pour toute question posée depuis l'accueil.
- Fichiers touchés : `app/static/js/{ui_shell,app_shell}.js`, `app/static/js/views/chat_view.js`, `app/static/sw.js`, tests.
- Sport rendu plus réaliste (demande d'Alexis) : « sortie longue de 10 km en 1 h », validée « en 59 minutes 30 » ; règle du prompt pour distance/durée dites et durée réelle ; seul « Star du Tournage » se débloque sur le carnet de démo.
- Suite : merge, évaluation (10 passages), répétition avec le mot d'éveil, tournage.
### 2026-12-15 13:00 — Démo vidéo CV v3 : repas choisi par Gemini dans le vrai carnet
- Fait : outil agent `list_recipes` ; règles du prompt « proposer parmi mes recettes » et « ok pour X » ; plat lu ou prévu par l'agent retenu comme plat en contexte (ingrédients et « ajoute le reste » sans LLM) ; « j'ai X, ajoute le reste » sans « déjà » ; repas vide dit « rien de prévu pour l'instant » ; en mode agent, l'ajout d'ingrédients passe par le journal seul (deux « annule ça » remettent la prise à zéro).
- Décisions : Gemini pour les tours 2-3 du repas (demande d'Alexis : prouver que l'appli marche sur ses vraies recettes) ; expert Claude non montré dans la vidéo (recommandation, voir PR).
- Fichiers touchés : `app/core/agent/tools/meals_{models,tools,registry}.py`, `app/connectors/sheets/meals_connector.py`, `app/core/agent/prompt.py`, `app/handlers/{agent_handler,meals_handler}.py`, `app/core/intent_parser.py`, `app/routers/interact.py`, tests.
- Suite : merge, évaluation (10 passages), répétition, tournage.
### 2026-12-15 11:00 — Démo vidéo CV v2 : sport, trophées, entretien
- Fait : scénarios remplacés à la demande d'Alexis. Repas : « il me faut quoi comme ingrédients ? » et « j'ai déjà X, ajoute le reste » sur la recette en contexte, sans LLM, confirmation qui cite les articles, annulable. Entretien : rendez-vous avec jour et heure → tâche + événement Agenda sans LLM (était classé repas), réplique fixe. Trophée secret « Star du Tournage 🎬 » ; Otis annonce les trophées débloqués pendant le tour (diff avant/après, rien de stocké) + toast PWA « Voir » (SW v60). Sport : règles du prompt (séance avec objectif, validation de la séance prévue), carnet de démo en base temporaire, E2E avec Gemini scripté.
- Décisions (Alexis) : nouveau trophée de démo, sport laissé à Gemini et mesuré, réplique fixe, script repas proposé. (Agent) plusieurs trophées d'un coup = titres seuls ; « Voir » empile la feuille Trophées sur la feuille ouverte.
- Fichiers touchés : `app/core/{intent_parser,trophy_watch,sport_fun_badges,sport_gamification_service}.py`, `app/core/agent/prompt.py`, `app/handlers/{fast_lane,meals_handler,task_handler}.py`, `app/routers/interact.py`, `app/static/js/{trophy_toast.js,views/chat_view.js}`, `app/static/sw.js`, `scripts/eval_demo_scenarios.py`, tests.
- Suite : Alexis merge, lance l'évaluation (10 passages), répète puis filme.
### 2026-12-15 09:30 — Démo vidéo CV : 3 parcours fiables à 100 %
- Fait : audit des 3 scénarios ; cause principale des ajouts multiples ratés = « œ »/« oe » et singulier/pluriel non reconnus dans le catalogue des rayons (article posé en question, pas ajouté) ; « Otis, » et « à ma liste » compris ; relance « Et demain ? » et rappel simple rendus déterministes (sans LLM) ; E2E phrases exactes (modes agent et legacy) ; `scripts/eval_demo_scenarios.py` + workflow manuel `eval-demo.yml`.
- Décisions : chemins déterministes plutôt que relances du LLM ; « ce soir » puis « et demain » = demain soir ; rappel « demain soir » = tâche datée, titre « … (soir) », sans heure inventée. `deploy.yml` non modifié.
- Constat : `item_key` du golden set transforme « Lait » en « it » (article « la » retiré sans espace) ; sans effet sur les verdicts, non corrigé. Le flux legacy répond encore « Tâche enregistrée » sans écrire pour les rappels non simples.
- Fichiers touchés : `app/connectors/sheets/meals_connector.py`, `app/core/intent_parser.py`, `app/handlers/{fast_lane,meal_follow_up,task_handler,meals_handler}.py`, `app/routers/interact.py`, `app/core/agent/factory.py`, `scripts/eval_demo_scenarios.py`, `.github/workflows/eval-demo.yml`, `ROADMAP.md`, tests.
- Suite : Alexis merge, lance le workflow d'évaluation, répète puis filme.
### 2026-12-15 09:10 — Mettre en place le dev d'Otis depuis le téléphone
- Fait : `CLAUDE.md` (importe AGENTS.md), hook `SessionStart` + `scripts/cloud_session_setup.sh` ; règles globales d'Alexis fusionnées dans AGENTS.md (§4 à §13), en gardant modularité, README de fin de phase, roadmap par feature et validation LLM réelle.
- Décisions : agent autonome jusqu'à la PR, Alexis valide en mergeant et teste en prod (remplace les décisions des 27-28/10 où l'agent mergeait seul). Arrêt avant de coder seulement pour les choix structurants (dépendance, service externe, schéma SQLite, périmètre). Journal versionné car les sessions cloud repartent d'un clone neuf. Pas de déploiement de preview : une seconde instance écrirait dans la même réplique Litestream que la prod.
- Incident : première version de la PR basée par erreur sur la branche par défaut (ancienne) au lieu de `main` ; reconstruite sur `main`.
- Fichiers touchés : `AGENTS.md`, `CLAUDE.md`, `.claude/settings.json`, `.claude/journal.md`, `scripts/cloud_session_setup.sh`.
- Suite : Alexis passe la branche par défaut sur `main` et merge la PR #2 ; ensuite, première vraie tâche lancée depuis le téléphone.
