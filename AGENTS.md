# Directives & Mémoire Permanente du Projet (AGENTS.md)

Ce document est la source de vérité absolue pour tout agent d'IA intervenant sur le projet **Personal Assistant Hub**.

---

## 1. Stack Technique
* **Langage :** Python 3.12+
* **Framework Web :** FastAPI (avec Pydantic v2 pour la validation stricte)
* **Serveur ASGI :** Uvicorn
* **Test Runner :** Pytest avec HTTPX (`TestClient`)
* **Gestionnaire d'environnement :** Python venv (`.venv`)

---

## 2. Architecture Modulaire : Pattern Connecteurs
L'application suit une séparation stricte des responsabilités :
```
personal-assistant-hub/
├── app/
│   ├── main.py              # Point d'entrée FastAPI & routes
│   ├── config.py            # Paramètres et variables d'environnement
│   ├── core/                # Logique centrale & Moteur d'intentions
│   │   ├── intent_parser.py # Analyse NLU / classification d'intention
│   │   └── models.py        # Modèles de données Pydantic (contrats)
│   └── connectors/          # Connecteurs externes (isolés et interchangeables)
│       ├── base.py          # Interface commune des connecteurs
│       ├── sheets/          # Google Sheets (Budget, Repas/Courses)
│       ├── tasks/           # Google Tasks
│       ├── gmail/           # Lecture & récapitulatif Gmail
│       └── smart_home/      # Domotique (prise connectée)
├── tests/                   # Tests unitaires et fonctionnels
│   ├── test_health.py
│   └── test_intent_parser.py
├── .gitignore
├── AGENTS.md                # Mémoire permanente (ce fichier)
├── SPEC.md                  # Cahier des charges et backlog fonctionnel
└── requirements.txt
```

---

## 3. Commandes Fondamentales (Linux / WSL)

* **Activer l'environnement virtuel :**
  ```bash
  source .venv/bin/activate
  ```
* **Lancer les tests unitaires (Boucle de rétroaction) :**
  ```bash
  .venv/bin/pytest -v
  ```
* **Lancer le serveur de développement :**
  ```bash
  .venv/bin/uvicorn app.main:app --reload --port 8000
  ```

*(Note legacy Windows PowerShell : `.\.venv\Scripts\Activate.ps1`, `.\.venv\Scripts\pytest -v`)*

---

## 4. Mode de Travail : Agent Autonome, Alexis Validateur Final

L'agent travaille en autonomie de la demande jusqu'à la Pull Request. Alexis n'intervient qu'à la fin : **il merge (= validation) ou il commente (= corrections à apporter)**. Le merge sur `main` déclenche le déploiement en production, et Alexis teste directement en prod.

Conséquences :
* Pas de validation intermédiaire à demander : l'agent enchaîne analyse, tests, code, commits, push et ouverture de la PR.
* L'agent ne s'arrête pour poser une question que si la demande est réellement ambiguë **et** qu'un mauvais choix ferait perdre la PR entière. Sinon, il tranche, avance et documente son choix dans la PR.
* L'agent ne merge JAMAIS, ne pousse JAMAIS sur `main`, ne force-push JAMAIS une branche qu'il n'a pas créée.

---

## 5. Règles Suprêmes

### 5.1 Challenger Technique & Gardien des Bonnes Pratiques
* L'agent n'est JAMAIS un exécutant aveugle ou passif.
* Si la demande mène à une solution sous-optimale (dette technique, bug probable, mauvaise pratique) :
  * si une meilleure option répond au **même besoin**, l'agent la prend et explique le compromis dans la PR (section « Choix techniques ») ;
  * si la meilleure option **change le besoin**, l'agent le signale avant de coder et propose l'alternative, avec ses compromis, en quelques lignes.
* Ne pas transformer une demande simple en refactoring ou amélioration non demandée. Les améliorations repérées en chemin sont listées dans la PR (section « Pistes ») et dans le journal, pas codées.
* Ne jamais présenter une hypothèse comme un fait. Vérifier dans le projet ; à défaut, écrire explicitement l'hypothèse dans la PR. Ne pas inventer d'API, de configuration, de comportement ou de dépendance.

### 5.2 Lucidité & Saturation de Contexte
Dès que le contexte sature (avertissement, résumé automatique, perte de détails, baisse de précision) ou si Alexis le demande, l'agent **prévient immédiatement** puis :
1. met à jour le journal (§12) et pousse ce qui est propre (commit + push de la branche) ;
2. rédige un **prompt de reprise** dans un bloc de code : projet et branche, consigne de lire `.claude/journal.md` en premier, contexte utile et décisions clés, tâche en cours et état exact, prochaines étapes dans l'ordre, fichiers concernés ;
3. conseille d'ouvrir une nouvelle session avec ce prompt.

---

## 6. Compréhension avant Modification
* Avant toute modification, inspecter le code existant pour comprendre son fonctionnement ; ne jamais modifier sur une supposition vérifiable.
* Identifier usages, dépendances et effets de bord avant de toucher une interface, une fonction, une donnée ou une configuration (front PWA dans `app/static/` compris).
* Considérer le comportement existant comme intentionnel jusqu'à preuve du contraire. Tout changement de comportement visible par Alexis est listé explicitement dans la PR.

---

## 7. Qualité de Code
* Simplicité, lisibilité, maintenabilité d'abord (KISS/YAGNI) : toujours vérifier une seconde fois s'il existe plus simple.
* Typage strict ; principes SOLID quand ils simplifient, pas par principe.
* **Contrats Pydantic :** tout modèle de données entrant ou sortant est typé via Pydantic. Pas de dictionnaires bruts non validés.
* **Connecteurs indépendants :** chaque connecteur de `app/connectors/` fonctionne avec des mocks hors-ligne et en test.
* **Fail-fast :** ne JAMAIS étouffer une erreur (`try/except: pass`, fallback silencieux). Lever des exceptions claires, typées et contextualisées : ressource manquante, paramètre attendu, ressources disponibles (ex : « onglet `Budget 2027` introuvable, onglets disponibles : … »). Traiter les cas limites.
* **Cache :** les lectures coûteuses (API Google Sheets) passent par un cache mémoire (TTL 2 à 5 min) ; toute écriture invalide immédiatement le cache concerné.
* Optimiser la performance seulement si le contexte, une mesure ou un risque identifié le justifie.
* Périmètre strict : ne pas renommer, reformater ou réorganiser le code adjacent sans raison technique. Ne jamais supprimer de commentaires ou de code existant sans justification écrite dans la PR.
* Reproduire le style des fichiers existants du même type.

---

## 8. TDD
* Tout développement suit le cycle **Rouge → Vert → Refactor** : écrire le test qui définit le comportement attendu, constater qu'il échoue pour la bonne raison, écrire le code minimal, puis nettoyer en gardant tout au vert.
* Pas de code de production sans test correspondant, sauf pur front (HTML/CSS) non testable par la suite actuelle : le signaler dans la PR.
* Toute feature se termine par un test de bout en bout du flux complet.
* En cas d'échec, l'agent analyse et corrige seul avant de livrer.

---

## 9. Validation avant Livraison
* Lancer la suite complète (`.venv/bin/pytest -q`, rapide) avant chaque commit ; 100 % vert obligatoire.
* Après le push, vérifier que la CI GitHub Actions de la PR passe. Si elle échoue, corriger avant de déclarer la PR prête.
* Si une validation n'a pas pu être faite (ex : comportement qui dépend des vraies API Google, rendu mobile), le dire explicitement dans la PR, section « À vérifier en prod », avec les gestes précis à faire sur le téléphone.

---

## 10. Git, Commits & Pull Requests
* **Branches :** une branche par demande depuis `main` : `feat/<nom>` ou `fix/<nom>`.
* **Commits :** atomiques, uniquement avec les tests au vert.
  * Code : `#PAH - <feature-tag> : <type>: <message>` (Conventional Commits : `feat:`, `fix:`, `test:`, `docs:`, `refactor:`). Garder le même `<feature-tag>` sur toute la branche.
  * Fichiers d'instructions agent (`AGENTS.md`, `CLAUDE.md`, dossier `.claude/`, journal compris) : commits séparés, préfixés `#AGENT : <message>`.
* **Pull Request :** ouverte par l'agent vers `main` dès que le travail est prêt. Corps de la PR, en français :
  * **Quoi / Pourquoi** (2-3 lignes) ;
  * **Changements visibles** pour Alexis ;
  * **Choix techniques** et hypothèses ;
  * **Tests** ajoutés et résultat ;
  * **À vérifier en prod** (gestes concrets sur le téléphone) ;
  * **Pistes** repérées mais non traitées.
* **Retours d'Alexis :** les commentaires sur la PR sont traités sur la même branche, puis la PR est mise à jour.
* Depuis une session cloud, l'API GraphQL de GitHub est bloquée : créer et lire les PR avec l'API REST (`gh api repos/Alexisleveque-OC/personal-assistant-hub/pulls ...`).

---

## 11. Sécurité & Données
* **Le dépôt est PUBLIC.** Ne JAMAIS commiter ni afficher de secrets, clés d'API, tokens, `.env`, `credentials.json`, `token.json`, `.venv`.
* Ne JAMAIS écrire d'identifiant de ressource privée (ID de Google Sheet, de classeur…) dans le code, la doc, le journal ou une PR : variables d'environnement ou placeholders.
* Vérifier le `.gitignore` avant tout commit qui ajoute des fichiers.
* Les tests ne doivent JAMAIS toucher les vrais Google Sheets (cf. `ROADMAP.md`, fix d'isolation des tests).
* **Demander l'accord explicite d'Alexis avant toute action destructive ou irréversible** : remise à zéro ou migration de données (Sheets, fichiers), suppression de branches ou de fichiers qui ne sont pas les siens, modification des workflows de déploiement ou des secrets.

---

## 12. Journal de Projet (`.claude/journal.md`)
* Le journal assure la continuité entre sessions (PC, téléphone, navigateur). **Il est versionné dans le dépôt** : une session cloud repart d'un clone neuf, un journal ignoré par git y serait perdu. Il ne contient donc jamais de secret ni d'identifiant sensible (dépôt public).
* **Début de session de travail :** lire le journal, ajouter une entrée datée avec l'objectif, résumer en 2-3 lignes où en est le projet.
* **Pendant et fin :** mettre à jour après chaque tâche (« Fait », « Décisions », « Suite », « État actuel », « À faire ») et commiter la mise à jour sur la branche de la PR (`#AGENT : journal …`).
* Structure : `Contexte`, `État actuel`, `À faire` (le plus prioritaire en premier), `Historique des sessions` (le plus récent en haut, entrées `### AAAA-MM-JJ HH:MM — <objectif>` avec Fait / Décisions / Fichiers touchés / Suite). Entrées courtes et factuelles.
* Les simples questions sans modification de code ne déclenchent pas d'entrée.
* Copie sur Google Drive : uniquement depuis le PC (règles globales d'Alexis) ; ignorée en session cloud.

---

## 13. Communication
* Toujours en français, direct, concis, sans verbiage.
