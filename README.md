# Personal Assistant Hub 🧠⚡

[![Python 3.12+](https://img.shields.io/badge/python-3.12+-blue.svg)](https://www.python.org/downloads/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688.svg?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![Pydantic v2](https://img.shields.io/badge/Pydantic-v2.10+-E92063.svg?logo=pydantic&logoColor=white)](https://docs.pydantic.dev/)
[![Tests Pytest](https://img.shields.io/badge/tests-546%20passed%20%7C%20100%25-brightgreen.svg?logo=pytest&logoColor=white)](https://docs.pytest.org/)
[![Architecture Modulaire](https://img.shields.io/badge/architecture-Domain--First%20%7C%20APIRouters-purple.svg)](https://fastapi.tiangolo.com/tutorial/bigger-applications/)
[![Code Style: TDD Strict](https://img.shields.io/badge/code%20style-TDD%20Strict-success.svg)](https://en.wikipedia.org/wiki/Test-driven_development)

Un **hub d'orchestration personnel intelligent, modulaire et orienté production**, conçu pour piloter son quotidien numérique (planning des repas, courses en magasin, entraînement running & coaching sportif, budget, tâches et domotique) en langage naturel, par la voix ou par écrit.

> *« Développeur backend issu d'une reconversion de la boulangerie, j'ai gardé le goût des choses bien faites, du pétrissage rigoureux et des bases solides. Ce projet n'est pas un énième wrapper d'API généré à la va-vite : c'est un véritable laboratoire d'ingénierie logicielle appliqué à mes besoins réels, développé en TDD strict et pensé pour tourner en conditions réelles 24h/24. »*  
> — **Alexis Lévêque**

---

## 🎯 Pourquoi ce projet ? (Le constat)

Entre les tableurs Google Sheets de repas et de sport, les listes de courses partagées, les séances Strava, les rappels Google Tasks et les objets connectés, nos données du quotidien sont souvent dispersées dans des silos hermétiques.

L'objectif de **Personal Assistant Hub** est d'unifier ces outils derrière une **API centrale unique**, pilotable en langage naturel :
1. **Zéro friction :** Poser une question spontanée (*« Qu'est-ce qu'on mange ce soir ? »*, *« Qu'est-ce que j'ai comme séance aujourd'hui ? »*, *« Il me reste quoi à acheter au rayon Fruits ? »*) et obtenir une réponse instantanée.
2. **Intelligence Hybride Réactive (< 1-2s) :** Un cerveau LLM (Google Gemini Flash) avec auto-découverte et dialogues multi-tours, épaulé par un préchauffage du cache mémoire en RAM au boot et un repli déterministe local en cas de panne réseau.
3. **Mini-Coach Sportif Intégré (Otis) :** Suivi d'entraînement running et renforcement unifié sur base SQLite locale (< 1 ms de latence), calculs physiologiques (allure, km-effort, charge RPE), prévention des blessures (périostite) et gamification dopaminée (badges pop-culture).
4. **Robustesse d'artisan :** 524 tests automatisés à 100% au vert, validation stricte des contrats par Pydantic v2, base relationnelle SQLite locale ultra-rapide (WAL mode) avec réplication continue Cloud (Litestream), architecture modulaire en sous-routeurs et handlers spécialisés.

---

## 🏛️ Architecture & Principes de Conception

Le projet suit les principes de **Clean Architecture** et de découpage **Domain-First** (post-refactoring Phase 5 bis) :

```
personal-assistant-hub/
├── app/
│   ├── main.py                  # Point d'entrée épuré (< 85 lignes) : cycle de vie & inclusion des routeurs
│   ├── config.py                # Configuration typée (pydantic-settings, .env)
│   ├── core/                    # Cœur applicatif universel
│   │   ├── dependencies.py      # Injection de dépendances & singletons (0 import circulaire)
│   │   ├── intent_parser.py     # Moteur NLU déterministe (voie rapide & mode legacy)
│   │   ├── agent/               # Cerveau LLM-First (Phase 6.8) : boucle Gemini à appel de fonctions
│   │   │   ├── agent_service.py # Boucle agent (outils → résultats → réponse), historique de session
│   │   │   ├── prompt.py        # Prompt système : règles, date du jour, séances récentes
│   │   │   ├── undo.py          # Journal d'annulation SQLite « tout ou rien » par session
│   │   │   └── tools/           # Outils typés : sport (par identifiant), repas & courses, agenda, tâches, notes, annulation
│   │   ├── shopping/            # Question « dans quel rayon ? » partagée voie rapide / agent
│   │   ├── date_resolver.py     # Résolveur temporel intelligent (relatif, absolu, midi/soir)
│   │   ├── screenshot_date.py   # Date d'une capture sportive (jamais dans le futur)
│   │   ├── database/            # SQLite WAL : un module par domaine (conversation, notes, apprentissages, sport)
│   │   ├── sport_gamification_service.py # Records, paliers imminents, annonces du jour
│   │   ├── sport_*_badges.py    # Catalogue des trophées (paliers, pop-culture, secrets, fun)
│   │   ├── models.py            # Contrats de données stricts (Pydantic v2)
│   │   ├── session_manager.py   # Mémoire de dialogue multi-tours
│   │   ├── audio/               # Pipeline audio direct & normalisation phonétique
│   │   │   ├── phonetic_normalizer.py
│   │   │   └── stt_service.py
│   │   ├── vision/              # Analyse multimodale d'images & screenshots (Gemini Flash Vision)
│   │   │   └── vision_service.py
│   │   └── llm/                 # Intégration LLM (Gemini Client, Structured Outputs)
│   ├── routers/                 # Contrôleurs HTTP modulaires (APIRouter)
│   │   ├── system.py            # Santé (/health), métriques LLM, logs d'audit & auto-apprentissage
│   │   ├── second_brain.py      # Second Cerveau CRUD & ingestion visuelle (/api/v1/second-brain/*)
│   │   ├── pwa.py               # Routes statiques PWA (/app, manifest.json, sw.js)
│   │   ├── wake_word.py         # Modèle Vosk du mot-clé « Otis » servi en flux (/vosk/model.tar.gz)
│   │   ├── meals.py             # Planning repas & ingrédients (/api/v1/meals/*)
│   │   ├── tasks.py             # Onglet Tâches : lire, ajouter, cocher / rouvrir (/api/v1/tasks/*)
│   │   ├── budget.py            # Écran Budget : suivi & formulaires de saisie (/api/v1/budget/*)
│   │   ├── sport.py             # Séances, synthèses hebdo, dashboard (/api/v1/sport/*)
│   │   ├── strava.py            # Ingestion & webhooks Strava (/api/v1/integrations/strava/*)
│   │   └── mobile.py            # Adaptateur vocal, audio direct & webhooks (/api/v1/interact/*)
│   ├── handlers/                # Aiguillage métier découplé des contrôleurs HTTP
│   │   ├── meals_handler.py     # Traitement des intentions Repas & Courses
│   │   ├── sport_handler.py     # Traitement des intentions Sport & Coaching Otis
│   │   ├── assistant_handler.py # Traitement conversationnel & clarifications
│   │   ├── undo_handler.py      # Commande d'annulation contextuelle immédiate (Undo)
│   │   ├── agent_handler.py     # Tour de conversation en mode agent (NLU_MODE=agent)
│   │   ├── fast_lane.py         # Voie rapide : commandes sans ambiguïté traitées sans LLM
│   │   └── rayon_question_handler.py # Réponse à la question de rayon, traitée sans LLM
│   ├── connectors/              # Connecteurs tiers isolés et interchangeables
│   │   ├── base.py              # Interface commune des connecteurs
│   │   ├── sheets/              # Google Sheets Repas & Courses (Planning, Recettes, Rayons)
│   │   ├── google_oauth.py      # Identifiants OAuth utilisateur (Agenda, Tasks), erreurs explicites
│   │   ├── google_rest.py       # Appels REST Google partagés (pagination, jeton refusé expliqué)
│   │   ├── calendar/            # Google Agenda en lecture (agendas cochés, fuseau Paris, cache 3 min)
│   │   ├── tasks/               # Google Tasks « Mes tâches » (lecture, ajout, cochage, cache 3 min)
│   │   └── sport/               # Suivi running, calculs de charge & Coach Otis
│   └── static/                  # Interface utilisateur Web PWA (ES6 Modules, sans framework)
│       ├── app.js               # Orchestration du démarrage
│       ├── js/                  # Coquille (menu, feuilles), voix (tts, mic_capture, wake_word), API, hors-ligne
│       │   └── views/           # Une vue par feuille (accueil, courses, repas, tâches, sport, second cerveau…)
│       ├── styles/              # Design system : hub.css (jetons, composants), app.css (écrans)
│       └── sw.js                # Service Worker versionné (précache & offline)
├── hub_data.db                  # Base de données SQLite locale unifiée (mode WAL haute performance)
├── tests/                       # Suite de plus de 1 450 tests automatisés (unitaires, mocks, E2E, navigateur)
│   └── nlu_golden/              # Jeu de référence de conversations (legacy hors-ligne, agent contre le vrai Gemini)
├── docs/                        # Guides de déploiement Cloud & documentation technique
├── AGENTS.md                    # Directives d'ingénierie agentique, TDD strict & Git
├── SPEC.md                      # Cahier des charges et backlog d'implémentation
├── requirements.txt             # Dépendances Python verrouillées (image de prod)
└── requirements-dev.txt         # + outils de test (Playwright pour l'E2E navigateur)
```

### Les piliers techniques :
* **TDD Strict (Test-Driven Development) :** Tout développement commence par un test unitaire rouge validant le contrat avant l'écriture du code de production (Red $\rightarrow$ Green $\rightarrow$ Refactor).
* **Pattern Connecteurs :** Chaque service externe dispose d'une abstraction et d'un mock autonome pour s'exécuter hors-ligne sans dépendance réseau lors des tests et démos.
* **Résolution contextuelle & Dialogue multi-tours :** Maintien de l'état de session, clarifications ciblées de rayon, confirmation de recettes et réajustements a posteriori.
* **Cache Mémoire & Asynchronisme :** Préchauffage des catalogues au boot du serveur (`warmup_cache`) et écritures externes en arrière-plan (`BackgroundTasks`). Voie rapide et réponses traitées par le code : < 0,3 s ; modification simple en 1 appel Gemini (confirmation rédigée par l'application) ; autres tours agent en 2 appels ou plus, de 1 à 16 s mesurés selon la charge de Gemini. Latence de chaque appel journalisée dans `conversation_logs`, bulle « Otis réfléchit… » dans la PWA pendant l'attente.
* **Fail-Fast Explicite :** Gestion d'erreurs déterministe avec messages contextualisés et typés en cas d'anomalie.

---

## 🚀 Modules Opérationnels

### 🥗 1. Repas & Courses (Google Sheets & PWA) — [🟢 Opérationnel]
* **Planning annuel dynamique :** Consultation midi et soir avec bascule intelligente selon l'heure de la journée.
* **Carnet de recettes (>1000 recettes) :** Recherche tolérante aux tirets/accents et ajout ciblé dans la liste d'attente avec gestion des exclusions (*« Ajoute la raclette sauf la charcuterie »*).
* **Créer et compléter des recettes :** à la voix (*« Crée la recette tartiflette avec du reblochon et 200 g de lardons »*, *« Ajoute des lardons à la recette du gratin »*) ou avec le formulaire Recette de la feuille Repas (bouton du haut ou « Modifier la recette » sur un plat). Ingrédients proposés parmi ceux déjà connus, une quantité par ingrédient. Les quantités vont dans l'onglet `Recettes_Quantites` (créé au premier besoin) : la ligne de `Recettes` garde un nom par cellule, pour que la liste « Cette semaine » et les rayons du classeur continuent de marcher. Otis cite les quantités (*« il me faut quoi pour… »*), la feuille Repas les affiche ; tout s'annule (`annule ça`, « Dernières actions »). API : `GET /api/v1/meals/recipes/catalog`, `POST` et `PUT /api/v1/meals/recipes`.
* **Rayon demandé puis retenu :** un article inconnu n'est pas rangé au hasard : Otis demande le rayon en proposant 2 rayons de l'onglet « Rayons », enregistre la réponse dans `Ingredients_Rayons` et ne repose plus la question (« Divers » accepté, « non » annule, réponse hors sujet → article ajouté, rayon à trier dans le classeur).
* **Courses en magasin & Batch Sync :** Catégorisation dynamique par rayons, cochage tactile instantané en magasin et synchronisation groupée en lot (*« 🏁 J'ai fini ! »*) préservant les cases à cocher Google Sheets. Réinitialisation explicite le samedi.

### 🏃 2. Sport Running & Mini-Coach Otis — [🟢 Opérationnel]
* **Carnet d'entraînement 360° sous SQLite WAL :** Persistance relationnelle locale unifiée dans `hub_data.db` (latence < 1 ms, zéro appel réseau, quotas Google Sheets éliminés).
* **Calculs physiologiques instantanés :** Allure min/km, vitesse km/h, Km-Effort ($D + D^+/100$), charge RPE ($\text{Durée} \times \text{RPE}$) calculés automatiquement.
* **Résolution temporelle dynamique & Ergonomie vocale :** Interrogation en base de *« ma dernière séance »*, *« mon dernier footing »*, dates orales naturelles (*« de demain »*, *« d'hier »*, *« du dimanche 4 octobre »*), support de l'infinitif (*« modifier ma séance »*) et tolérance lexicale (*« renfort »*, *« muscu »*, *« ppg »*).
* **Synthèse & Alertes de Sécurité :** Dashboard hebdomadaire de charge, règle de sécurité des +10% max et alertes ciblées pour la prévention des périostites tibiales.
* **PWA Sport Interactive :** Vue chronologique des séances, historique des semaines avec accordéons dépliables, jauges SVG et pop-up de ressenti RPE tactile.
* **Gamification Pop-Culture :** Système de badges et de trophées dopaminés (Astérix, Le Seigneur des Anneaux, Brandon Sanderson) célébrant la régularité et les records personnels.
* **Outils de migration & Sauvegarde de secours :** Script de migration one-off (`scripts/migrate_sport_sheets_to_sqlite.py`) et export instantané JSON/CSV (`scripts/export_sport_data.py`).
* **Passerelle Strava :** Ingestion automatique d'activités via webhooks.
* **Import de captures d'écran fiabilisé (Gemini Vision) :** Strava, Decathlon Coach et montre Decathlon Connect CW500 M. Date jamais inventée (sélecteur de date si illisible), confirmation datée, fusion sans doublon (CW500 : FC seule sur une séance réalisée, durée + FC sur une séance prévue), erreurs Gemini explicites (503) au lieu de faux rejets.

### 📱 3. Interface Mobile Vocale PWA & Conteneurisation — [🟢 Opérationnel]
* **Web App PWA installable & Offline Outbox :** Micro réactif, synthèse vocale (TTS), Service Worker versionné avec mise en cache.
* **Interface refondue (menu burger & feuilles) :** accueil à bulles (Ce soir, Sport du jour, À acheter, Prochaine tâche) et « Dernières actions » : chacune des 3 dernières actions faites depuis ce téléphone s'annule d'un tap, sans passer par Otis (`POST /api/v1/home/recent-actions/{id}/undo`), refusée avec la raison si les données ont changé depuis ; une action annulée reste affichée, marquée « Annulée » ; chaque section (Courses, Repas, Tâches, Sport, Trophées, Budget, Second cerveau, Journal, Réglages) s'ouvre en feuille qui monte du bas, empilable (détail de séance, formulaire, trophées) ; une seule barre de saisie suit la feuille ouverte et transmet son contexte à Otis ; thème clair/sombre mémorisé ; raccourcis `?action=` du manifeste.
* **File d'Attente Hors-Ligne & Auto-Retry :** Persistance locale robuste (IndexedDB) pour sauvegarder les messages texte et vocaux en zone blanche ou forêt, avec rejeu automatique et fluide dès le retour de la 4G/WiFi.
* **Audio Focus & Ducking Casque (Mode Running) :** Atténuation du volume casque (musique/podcast) uniquement pendant la prise de parole d'Otis ou lors d'un enregistrement, sans bloquer le son en arrière-plan.
* **Mot-clé « Otis » détecté sur le téléphone (Vosk) :** écoute sur micro brut sans traitements audio, la musique n'est plus coupée pendant l'attente du mot-clé (validé sur Android). « Otis » → bip → dictée.
* **Docker & CI/CD Cloud :** Image de production ultra-légère (`python:3.12-slim`), pipeline GitHub Actions déployant automatiquement sur chaque merge dans `main`.

### 🧠 4. Second Cerveau, Moteur Vocal & Auto-Apprentissage — [🟢 Opérationnel]
* **Socle de persistance SQLite WAL (`hub_data.db`) :** Journal conversationnel d'audit (`conversation_logs`) avec capture de la latence, des tokens, du modèle et endpoints d'audit/feedbacks.
* **Pipeline Vocal & Push-to-Talk Fiabilisé :** Détection tactile stable par Pointer Events, mot-clé de réveil « Otis » détecté localement (Vosk) avec retour sonore Web Audio (carillon) et VAD mains-libres.
* **Routage Sémantique Contextuel & Prise de Note Orale Naturelle :** Désambiguïsation stricte prévenant les faux positifs entre modules (sport, renfo, notes, courses). Support des prises de notes orales naturelles sans ponctuation (*« Ajoute une note juste pour penser à... »*).
* **Auto-apprentissage vocal interactif (`teach_assistant`) :** Correction d'erreurs à la voix (*« Quand je dis renfort je veux dire renforcement »*), table `user_learnings` et injection dynamique des règles dans le prompt système sans toucher au code.
* **Second Cerveau compartimenté & dynamique :** Classification automatique des notes en 5 catégories (`dev_idea`, `bug_report`, `thought`, `preference`, `task`) et découverte de catégories personnalisées (voyage, cuisine, finances...).
* **Ingestion multimodale visuelle (Gemini Flash Vision) :** Capture et envoi d'images/screenshots (`POST /api/v1/second-brain/notes/image`), extraction de résumés structurés et interception native du **coller presse-papier (Ctrl+V)** dans la PWA.
* **Bouton d'annulation immédiate (« Undo ») :** Intention `undo_last_action` et composant flottant `#undo-toast` permettant d'annuler en 1 tap ou à la voix la dernière action (suppression d'une note créée par erreur, ajout de course, etc.).

### 📅 5. Agenda & Tâches Google — [🟢 Opérationnel]
* **OAuth utilisateur unique :** un jeton de rafraîchissement (`scripts/google_oauth_login.py`, à lancer en local) donne accès à Google Agenda (lecture seule) et Google Tasks ; appels REST directs, sans `google-api-python-client`. Jeton révoqué ou expiré → erreur indiquant de relancer le consentement.
* **Agenda à la voix :** *« qu'est-ce que j'ai demain ? »*, *« cette semaine ? »* : tous les agendas cochés dans Google Agenda (partagés compris), événements « journée entière » d'abord, 14 jours maximum par question.
* **Tâches à la voix :** lecture de « Mes tâches » (échéances, retards), ajout (*« rappelle-moi de… »*, *« il faut que je… »*, avec échéance si elle est dite), cochage et *« annule ça »*. Toute tâche dictée va dans Google Tasks ; les notes du Second Cerveau ne gardent que idées, bugs et réflexions.
* **Feuille « Tâches » de la PWA :** tâches par échéance (en retard, cette semaine, plus tard, sans date), sous-tâches groupées, ajout avec date et heure (heure = événement Agenda de 30 min), cochage immédiat avec « Annuler ».
* **Cache 3 min** partagé par la voix et l'onglet, invalidé à chaque écriture (quotas Google, réponses rapides).

### 💰 6. Budget (Google Sheets) — [🟢 Opérationnel, voix & PWA]
* **Classeur existant inchangé :** Otis lit et alimente le classeur budget (`SPREADSHEET_BUDGET_ID`) en écrivant **le même format** que les formulaires de l'Apps Script « Budget » (import bancaire, échéanciers, dépenses multiples), sans passer par son menu.
* **Lecture :** *« combien il reste en course ? »* (reste total, ou du mois si « ce mois-ci »), reste d'un groupe (somme de ses catégories), *« combien j'ai touché en CAF ce mois-ci ? »*, échéanciers actifs ou suivi d'un échéancier.
* **Écriture sans confirmation :** dépense (`Débit`, ou `Swile` si « en Swile / ticket resto »), remboursement (ligne négative), revenu (catégories du groupe Revenus), échéancier (`Échéanciers`, mensualité arrondie au centime), dépense d'avance découpée en parts (`Dépenses Multiples`, « A traiter ») ; intitulé `Otis : <libellé>` repérable à l'import ; *« non, c'était dans la catégorie X »* corrige la ligne.
* **Catégorie jamais inventée :** rapprochement avec `Catégories` (sans accents ni casse) puis les mots-clés de `Tri auto` ; plusieurs choix ou nom de groupe → question.
* **Annulation sûre :** « annule ça » ou « Dernières actions » retrouve la ligne par son contenu (l'import ajoute des lignes entre-temps) et refuse si elle a été modifiée ou déjà rapprochée par l'import.
* **Cache 3 min** par onglet, relecture fraîche avant toute écriture. Outils réservés à Gemini (pas à l'expert Claude).
* **Écran Budget de la PWA (lecture) :** épargné du mois, graphique Dépenses vs Revenus de l'année, groupes de `Gestion` repliables avec leur total ; par catégorie, reste total (rouge si négatif) et « ce mois : dépensé X / budget Y » avec barre (budget = Prévu + Équilibrage) ; catégories terminées masquées, revenus seulement dans le graphique (`GET /api/v1/budget/overview`).
* **Formulaires de saisie (bouton « + ») :** onglets Dépense (Débit / Swile, remboursement), Revenu, Échéancier, Dépense multiple (parts avec « reste à répartir ») ; catégorie en saisie semi-automatique (« cour » → Course, sans accents) ; mêmes écritures que la voix (`POST /api/v1/budget/entries`, `/installments`, `/split-expenses`), toast « Annuler » et entrée dans « Dernières actions ».

---

## 🗺️ Backlog & Feuilles de Route

- [x] **Phase 1 : Socle technique & Bonnes pratiques** (FastAPI, Pytest, Pydantic v2, WSL)
- [x] **Phase 2 : Connecteur Repas & Courses Google Sheets** (Planning, Recettes, Apps Script)
- [x] **Phase 3 : Interface Mobile & Entrées Vocales PWA** (PWA Android, Audio TTS/STT, Service Worker)
- [x] **Phase 3 bis : Conteneurisation & CI/CD Cloud 24h/24** (Docker, GitHub Actions, Cloud Secrets)
- [x] **Phase 4 : Moteur Conversationnel LLM Gemini & Réactivité < 1-2s** (Structured Outputs, Cache RAM)
- [x] **Phase 5 : Module Sport Running & Mini-Coach Otis** (Dashboard, RPE, Périostite, Gamification, Strava)
- [x] **Phase 5 bis : Refactoring Modulaire Architectural** (Clean Architecture, APIRouters, Handlers)
- [x] **Phase 5 ter : Retours d'Expérience UX (Sport & Courses)** (Historique Séances/Semaines, Batch Sync)
- [x] **Phase 6 : Moteur Vocal Haute-Fidélité, Mémoire Long-terme & Second Cerveau**
  - Socle SQLite unifié en mode WAL (`hub_data.db`) & journal d'audit des conversations
  - Second Cerveau compartimenté avec ingestion multimodale d'images (Gemini Vision & Ctrl+V)
  - Auto-apprentissage vocal (`teach_assistant`) avec injection dynamique dans le prompt
  - Commande d'annulation réversible immédiate (*Undo*) et toast tactile interactif
  - Pipeline STT direct (`/api/v1/interact/audio`), normalisation phonétique et VAD tolérant (1.5-2.5s)
  - Interface PWA dédiée (vue Second Cerveau, filtres pills, audit des échanges & correction)
- [x] **Phase 6.5 : Migration Sport vers SQLite Unifié & Résolution Temporelle**
  - Schéma relationnel `sport_sessions` et `sport_weekly_summaries` dans `hub_data.db` (mode WAL)
  - Connecteur `SqlSportConnector` haute performance (< 1 ms) avec parité fonctionnelle stricte
  - Résolution sémantique temporelle de *« ma dernière séance »* et des dates naturelles orales
  - Flexibilité grammaticale (infinitif) et tolérance lexicale (renfort, muscu, ppg)
  - Découplage de Google Sheets (`SPREADSHEET_SPORT_ID` optionnel) & outil d'export/backup JSON/CSV
- [x] **Phase 6.6 : Audio Focus Casque, Pipeline Vocal & Résilience Mobile**
  - Audio Focus & Ducking dynamique casque en mode running (atténuation musique/podcast uniquement si Otis parle)
    - ⚠️ Limite connue sur Android/Chrome : `navigator.audioSession` n'y est pas supporté (ducking sans effet). La musique baissée pendant l'écoute du mot-clé est résolue en Phase 6.9.
  - Pipeline Vocal PWA fiabilisé (Push-to-Talk Pointer Events, wake-word « Otis » calibrable in-app, VAD mains-libres et carillon Web Audio)
  - File d'attente hors-ligne & synchronisation PWA (Offline Outbox IndexedDB + auto-retry dès reconnexion en forêt)
  - Routage sémantique contextuel strict (désambiguïsation Sport/Notes/Courses) et prise de note orale naturelle sans ponctuation
- [x] **Phase 6.7 : Fiabilisation de l'Import de Captures Sportives**
  - Schéma Gemini Vision nullable (date, distance, durée, FC) : plus aucune valeur inventée ni FC à 0 (qui provoquait des erreurs 500)
  - Fin du repli silencieux sur la date du jour : code d'erreur `screenshot_date_missing` + sélecteur de date dans la PWA
  - Règles de fusion Decathlon Connect CW500 M et erreurs Gemini explicites (`VisionServiceUnavailableError` → 503), appel Gemini asynchrone
  - Test E2E du parcours complet sur une même séance (`tests/test_e2e_screenshot_import.py`)
- [x] **Phase 6.8 : Cerveau LLM-First (Compréhension Intelligente des Demandes)** — *terminée sur `feat/llm-first-nlu`, activée par `NLU_MODE=agent` (détail : historique git de `ROADMAP.md`, commit `edd22ee`)*
  - Constat (logs de prod) : 36 échanges sur 46 traités par les seules regex, le LLM n'intervenant qu'en dernier recours → mauvaise séance modifiée, « annule » incompris
  - Gemini en premier avec appel de fonctions typées (séances ciblées par identifiant, repas & courses, notes), contexte injecté (date du jour, séances récentes, historique de conversation)
  - Garde-fous dans le code : jour à plusieurs séances → clarification, plat hors carnet → confirmation, rayon jamais choisi par le modèle
  - Annulation fiable « tout ou rien » (journal SQLite), y compris pour une demande composée (« annule et prends note… »)
  - Notes sur les échanges précédents : résumé précis + extrait exact du dernier échange
  - Voie rapide sans LLM conservée pour les commandes sans ambiguïté ; mode `legacy` disponible en retour arrière
  - Jeu de référence de 33 conversations : 33/33 contre le vrai Gemini (27/10/2026), test E2E agent (`tests/test_e2e_agent_flow.py`)
  - Modèles : 3.5 Flash Lite (500 req/j) pour la conversation ; meilleurs modèles d'abord (3.8 → 3.6 → Lite) pour la vision et le coach sport
- [x] **Phase 6.9 : Mot-clé « Otis » sans couper la musique (Android)** — *branche `feat/wake-word-audio-focus` (détail : `ROADMAP.md`)*
  - Diagnostic sur l'appareil (`/static/audio_diag.html`) : la Web Speech API continue est relancée toutes les ~5 s par Chrome Android et coupe la musique à chaque relance ; un micro brut (`getUserMedia` sans traitements) la laisse intacte
  - Détection locale avec Vosk (`@lichess-org/vosk-browser`, modèle `vosk-model-small-fr-0.22`, Apache 2.0) restreinte à « otis » ; assets téléchargés au build Docker avec empreintes SHA-256 figées (`scripts/fetch_vosk_assets.py`), modèle conservé par le navigateur (IndexedDB)
  - Garde-fous mesurés : « otis » doit être le dernier mot avant la pause et avoir une confiance ≥ 0,95 (« mes hôtes sont partis tôt » écarté)
  - Modèle (42 Mo) servi en flux : Cloud Run refuse les réponses HTTP/1 de taille connue au-delà de 32 Mio
  - Échec de chargement → message explicite et mains-libres désactivé ; calibrage des variantes masqué (code conservé)
  - Test E2E du flux (`tests/test_e2e_wake_word_audio_focus.py`)
  - Suite : musique baissée pendant les réponses d'Otis (`speechSynthesis` ne demande pas le focus audio sur Chrome Android) grâce à un clip `<audio>` quasi silencieux de 1 s joué en boucle puis vidé à la fin de la réponse (une simple pause garde la musique baissée) — branche `feat/otis-reply-ducking`, test E2E `tests/test_e2e_otis_reply_ducking.py`
- [x] **Phase 6.10 : Cerveau en cascade (PWA → Gemini → Claude)** — *branche `feat/llm-cascade` (détail : `ROADMAP.md`)*
  - Niveau 0 sans LLM (voie rapide), niveau 1 agent Gemini (gratuit), niveau 2 expert **Claude Sonnet 5.5** (API payante) pour les questions ouvertes : conseils, explications, bricolage…
  - Passage à l'expert, en dernier recours et seulement à la demande (depuis le 18/12/2026) : « approfondis » (reconnu sans LLM, fautes de frappe tolérées) ou lien « Approfondir » ; Gemini ne passe plus la main de lui-même, même en cas d'échec (Otis propose alors de dire « approfondis ») ; la réponse à une question de l'expert lui revient directement pendant 10 minutes ; l'expert demande de préciser s'il ne sait pas
  - Réponses courtes (2 à 4 phrases à l'oral) ; lien discret « Approfondir » (réponse détaillée en étapes) ; bouton « ⏸ Pause » pour couper la voix d'Otis
  - Coûts : chaque appel est enregistré (`llm_usage`, en $) ; plafond `CLAUDE_MONTHLY_BUDGET_USD` (5 $ par défaut) au-delà duquel Gemini répond seul ; total du mois sur `GET /api/v1/system/expert-usage`. Mesuré : ~1,3 centime par question avec les outils réduits aux suites d'un conseil (tâches, agenda, courses, notes) ; depuis le 17/12/2026, l'expert a aussi les séances (chercher, lire, modifier, planifier, enregistrer) et le carnet de recettes : ~3 000 tokens de plus par appel, ~0,6 centime estimé
  - Sans `ANTHROPIC_API_KEY`, l'application se comporte comme avant (Gemini seul) ; les tests ne peuvent jamais appeler Claude (doublure imposée par `tests/conftest.py`)
  - Tests E2E : `tests/test_interact_expert.py` (cascade de bout en bout dans `/interact`), `tests/test_e2e_expert_reply.py` (Chromium)
- [x] **Refonte UX/UI de la PWA** — *branche `feat/ux-redesign` (détail : `ROADMAP.md`)*
  - Menu burger + accueil à bulles + sections en feuilles empilables, barre de saisie universelle dont seul le placeholder change ; logique métier inchangée
  - Écrans rhabillés un à un et validés sur téléphone : Sport (dictée de séance pré-remplissant le formulaire), Trophées (dates de déblocage rejouées, 122 trophées), Courses, Tâches, Repas, Second cerveau, Journal, Réglages, fil de conversation et notifications
  - Refacto « anti-tokens » sans changement de comportement : ancien `style.css` supprimé, `speech.js`, `database.py`, `app.js` et le catalogue des trophées découpés en modules, code mort retiré
  - Test E2E de la navigation dans un vrai Chromium (Playwright), lancé par la CI (`tests/test_e2e_navigation.py`)
  - Reste : nouveau logo « Sceau du scribe » (kit `icons/`)
- [ ] **Phase 7 : Otis Live Runner (Entraînement Running en Direct, Tracking GPS Local, Guidage Vocal & Périostite)**
  - Tracking GPS temps réel via Foreground Service Capacitor temporaire (préservation batterie au repos, contournement de Strava & Decathlon)
  - Guidage vocal d'intervalles & fractionné avec bips 3-2-1 dans les écouteurs et gestion Spotify Connect (audio ducking)
  - Adaptation dynamique de charge et allègement immédiat en cas d'alerte périostite
  - Checklist interactive de renforcement musculaire (clic & voix)
  - Compatibilité montres sportives (import direct de fichiers `.FIT` Garmin)
- [ ] **Phase 8 : Connecteurs Organisationnels (Google Agenda & Google Tasks)** — *Agenda et Tasks terminés sur `feat/calendar-tasks-connectors` (détail : historique git de `ROADMAP.md`) ; reste le connecteur Gmail*
  - OAuth utilisateur (écran de consentement « In production » non vérifié : pas d'expiration du jeton à 7 jours), secrets `GOOGLE_OAUTH_*` injectés par la CD
  - Outils agent `get_agenda`, `get_tasks`, `add_task`, `complete_task` (+ annulation), intentions regex des tâches routées vers l'agent (leurs réponses étaient fictives)
  - Onglet « Tâches » de la PWA (`/api/v1/tasks`) réutilisant les outils de l'agent
  - Test E2E de la voix à l'onglet sur les vrais connecteurs, seul le réseau Google étant simulé (`tests/test_e2e_calendar_tasks.py`)
  - Reste à faire : connecteur Gmail perso (nouveau consentement `gmail.readonly`)
  - Hors périmètre : tâches par personne, notifications push, création d'événements
- [ ] **Phase 9 : Chronique Matinale Audio (Mini-Podcast Quotidien via Edge-TTS)**
- [x] **Phase 10 : Connecteur Budget (Google Sheets)** — *terminée le 26/11 sur `feat/budget-connector` : voix + écran PWA (détail : `ROADMAP.md`)*
  - Connecteur `app/connectors/sheets/budget_connector.py` (valeurs brutes, écriture `USER_ENTERED`, grille agrandie si l'onglet est plein, formats posés comme l'Apps Script)
  - Outils agent `get_budget_remaining`, `get_income`, `get_installments`, `add_expense`, `add_income`, `correct_budget_category`, `add_installment`, `predeclare_split_expense` (+ annulation)
  - Validé sur une copie du classeur (écritures, formats, annulations) ; E2E de la conversation au classeur (`tests/test_e2e_budget.py`)
  - Apps Script (projet séparé) : catégorisation à l'import et fenêtre « Règles Tri auto »
  - Écran Budget de la PWA : suivi (graphique, groupes, catégories) et formulaires Dépense / Revenu / Échéancier / Dépense multiple, annulables ; E2E Chromium (`tests/test_e2e_budget_screen.py`)
  - Idée à cadrer : import des dépenses Swile depuis des captures d'écran
- [ ] **Phase 11 : Interfaces Vocales & Messageries (Amazon Alexa Skill, Bot Telegram)**
- [ ] **Phase 12 : Connecteurs Professionnels (Mails Pro, Jira, Trello)**
- [ ] **Phase 13 : Domotique (Tuya / Home Assistant)**

---

## 🛠️ Démarrage Rapide

### 1. Prérequis
* Python 3.12+
* Environnement Linux / WSL recommandé

### 2. Installation

```bash
# Cloner le dépôt
git clone https://github.com/Alexisleveque-OC/personal-assistant-hub.git
cd personal-assistant-hub

# Créer et activer l'environnement virtuel
python3 -m venv .venv
source .venv/bin/activate

# Installer les dépendances
pip install -r requirements.txt

# Télécharger le moteur du mot-clé « Otis » (Vosk + modèle français, ~45 Mo, ignorés par git)
python scripts/fetch_vosk_assets.py
```

### 3. Configuration (`.env`)

Dupliquez `.env.example` (ou créez `.env`) :
```ini
APP_ENV=development
LOG_LEVEL=INFO
API_KEY=votre_cle_api_secrete
GOOGLE_SERVICE_ACCOUNT_INFO={"type": "service_account", ...} # ou chemin vers credentials.json
GEMINI_API_KEY=votre_cle_gemini_flash
SPREADSHEET_BUDGET_ID=...       # classeur Budget (facultatif : outils budget indisponibles sans)
ANTHROPIC_API_KEY=...            # facultatif : expert Claude (payant), absent = Gemini seul
CLAUDE_MONTHLY_BUDGET_USD=5      # plafond mensuel de l'expert Claude
NLU_MODE=agent          # agent : Gemini en premier ; legacy : regex puis Gemini en dernier recours
GOOGLE_OAUTH_CLIENT_ID=...       # Agenda & Tasks (OAuth utilisateur)
GOOGLE_OAUTH_CLIENT_SECRET=...
GOOGLE_OAUTH_REFRESH_TOKEN=...   # obtenu en local avec scripts/google_oauth_login.py
```

### 4. Lancer la suite de tests (Boucle de rétroaction TDD)

```bash
pip install -r requirements-dev.txt                 # une fois : Playwright pour l'E2E navigateur
python -m playwright install --with-deps chromium   # une fois (dépendances système : sudo)
.venv/bin/pytest -v
```
> **Plus de 1 450 tests au vert** (le test de navigation `tests/test_e2e_navigation.py` est ignoré si Chromium manque en local ; la CI l'exige avec `E2E_BROWSER_REQUIRED=1` ; aucun appel réel à Gemini : les tests réels sont ignorés sans `RUN_LIVE_GEMINI=1` et les échecs connus du mode legacy sont marqués `xfail`).

Évaluation du jeu de référence contre le vrai Gemini (hors CI, consomme environ 70 requêtes du quota gratuit) :
```bash
RUN_LIVE_GEMINI=1 .venv/bin/pytest tests/nlu_golden/test_golden_agent_live.py -s -rxX
```

### 5. Lancer le serveur de développement

```bash
.venv/bin/uvicorn app.main:app --reload --port 8000
```
* **Application Web PWA :** `http://localhost:8000/app`
* **Documentation OpenAPI (Swagger) :** `http://localhost:8000/docs`

---

## 👨‍💻 À propos de l'Auteur

**Alexis Lévêque** — *Développeur Backend Web (PHP / Symfony & Python)*
* 📍 La Rochelle, France
* 🔗 [LinkedIn](https://www.linkedin.com/in/alexis-l%C3%A9v%C3%AAque-04b38b1b2/) • [GitHub](https://github.com/Alexisleveque-OC)
* 💡 *Engagé pour le code propre, la maintenabilité, l'architecture modulaire et les tests automatisés.*
