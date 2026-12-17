# Roadmap - Lancement d'Otis en quelques secondes (démarrage à froid)

Branche : `fix/startup-latency` (depuis `main`). La roadmap précédente (démo vidéo CV) est dans l'historique git de ce
fichier (commit `3c44a30`) ; ses étapes 11 (évaluation) et 12 (tournage) restent au journal.

## Objectif
Otis met près d'une minute à répondre quand Alexis l'ouvre sur le téléphone après un moment sans l'utiliser.
But : utilisable en quelques secondes, en restant dans l'offre gratuite de Cloud Run.

## 1. Mesures (16/12, session cloud, mocks, aucune vraie API)

### Serveur (local, 4 vCPU, Python 3.13, sans clé : connecteurs simulés)
| Mesure | Résultat |
|---|---|
| `import app.main` (3 essais, pyc présents) | 1,42 à 1,46 s (1er essai à froid disque : 3,7 s) |
| dont SDK `anthropic` (importé par `app.core.expert.llm` via `routers.interact` → `agent_handler` → `agent.factory` → `expert.budget`) | **0,80 s (55 %)** |
| dont `fastapi` | 0,20 s |
| dont `google.auth.transport.requests` (OAuth Agenda/Tasks) | 0,08 s |
| dont client Gemini (`httpx`), `gspread`, SQLite (`app.core.database`) | 0,03 s, 0,02 s, 0,002 s |
| Traitement vocal serveur (`app.core.audio`) | 0,0001 s ; **Vosk n'existe que côté navigateur** |
| Lancement uvicorn → 1er `/health` | 1,48 à 1,60 s (1,57 à 1,69 s sans pyc de l'app, comme dans l'image Docker) |
| 1er `/api/v1/interact` (« ajoute du lait… », legacy) puis 2e | 0,02 s puis 0,005 s |
| Lifespan | `init_db` synchrone (négligeable) ; préchauffage Sheets/sport en tâches de fond, non bloquant |

Méthode : `python -X importtime -c "import app.main"` ; script qui lance uvicorn, interroge `/health` toutes les 10 ms,
puis poste une interaction.

### PWA (Chromium headless, PWA déjà visitée, service worker actif, serveur « froid » simulé)
Le serveur local est enveloppé pour retenir chaque requête N secondes, comme Cloud Run pendant le démarrage d'une
instance. Temps depuis l'ouverture de `/app` :

| Démarrage à froid simulé | Page affichée (HTML) | JS exécuté (date, menu, micro) | Bulles de l'accueil remplies |
|---|---|---|---|
| 0 s (serveur chaud) | 0,05 s | 0,42 s | 0,47 s |
| 15 s | 0,05 s | **15,3 s** | 15,4 s |
| 40 s | 0,04 s | **40,3 s** | 40,4 s |

Cause trouvée dans `sw.js` : le HTML vient du cache (stale-while-revalidate), mais `app.js` et les ~65 modules de
`/static/js/` sont servis **réseau d'abord** ; le cache ne sert qu'en cas d'*échec* réseau, pas de lenteur. Pendant
tout le démarrage à froid, la page est affichée mais morte : bouton micro inerte, bulles à « … ». La page « répond »
donc exactement quand le serveur se réveille.

Autres points bloquants côté PWA :
- Accueil : 6 appels API (`recent-actions`, courses, repas, sport, tâches, notes) attendus avant d'afficher quoi que ce
  soit ; aucune donnée gardée en local.
- Mot d'éveil : si les mains-libres sont actifs, `initSpeechRecognition` lance Vosk dès le démarrage (import du moteur
  WASM, worker, modèle de 42 Mo relu depuis IndexedDB, micro). Hors du fil principal, mais en concurrence CPU/mémoire avec
  le premier affichage. Les fichiers `/static/vendor/vosk/*` ne sont pas précachés : vidés à chaque nouvelle version du
  service worker, ils attendent eux aussi le serveur. Non chronométré ici : le modèle est hébergé sur alphacephei.com,
  bloqué par le réseau de la session.
- `hub.css` importe la police Manrope depuis fonts.googleapis.com (`@import`, bloquant pour le rendu) : coût réseau
  mobile, indépendant du serveur.

### Cloud Run (lecture de `deploy.yml`, `Dockerfile`, `scripts/entrypoint.sh`, rien modifié)
- `--execution-environment gen2`, `--no-cpu-throttling` (facturation à l'instance, nécessaire pour que Litestream
  réplique entre deux requêtes), `--max-instances 1`.
- Ni `--min-instances` (donc 0 : l'instance s'arrête après une période sans requête), ni `--cpu`/`--memory` (valeurs par
  défaut, hypothèse : 1 vCPU / 512 Mio), ni `--cpu-boost` explicite (valeur par défaut non vérifiable depuis la session :
  la doc Google est hors du réseau autorisé).
- **Chaque démarrage à froid restaure la base depuis le bucket** : le disque de l'instance est neuf, `entrypoint.sh`
  lance `litestream restore` (snapshot + WAL), et uvicorn n'écoute le port qu'après. Durée inconnue d'ici (dépend de la
  taille de la base) : à lire dans les logs Cloud Run (voir « À vérifier en prod »).
- Image : python:3.12-slim + dépendances + modèle Vosk (~42 Mo) + binaire Litestream ; le code de l'app n'a pas de pyc
  (`PYTHONDONTWRITEBYTECODE=1`), surcoût mesuré ~0,1 s.

### Cause probable
Le délai d'une minute est la durée d'un démarrage à froid Cloud Run complet (instance gen2 + restauration Litestream +
import Python + premiers appels Google Sheets/Gemini à cache vide), **rendue entièrement visible par la PWA**, qui
n'exécute rien tant que le serveur n'a pas répondu. L'import Python ne pèse que ~1,5 s en local (sans doute 2 à 3 fois
plus sur 1 vCPU Cloud Run, hypothèse), dont plus de la moitié pour le SDK Anthropic, utilisé seulement par l'expert Claude.
La part exacte de Cloud Run et de Litestream ne se mesure qu'en prod.

## 2. Correctifs possibles, classés par gain puis par coût

Tarifs (page officielle cloud.google.com/run/pricing, lue le 16/12, Tier 1 dont europe-west1) : facturation à
l'instance 0,000018 $/vCPU-s et 0,000002 $/Gio-s, gratuits les 240 000 premières vCPU-s et 450 000 Gio-s par mois ;
facturation à la requête : 180 000 vCPU-s, 360 000 Gio-s et 2 M requêtes gratuites, instance minimale au repos
0,0000025 $/vCPU-s. Cloud Scheduler : 3 tâches gratuites par compte de facturation. 1 $ ≈ 0,95 €.

| # | Correctif | Gain attendu | Coût € | Complexité | Statut |
|---|---|---|---|---|---|
| A | Service worker : JS servi depuis le cache (stale-while-revalidate, comme le HTML) | **Page utilisable en < 1 s** même serveur endormi (mesuré : 15,3 s → voir étape 2) | 0 | faible (sw.js) | fait |
| B | Accueil affiché depuis le dernier état connu (localStorage), rafraîchi à la réponse du serveur | Bulles et dernières actions visibles tout de suite | 0 | faible | fait |
| C | Mot d'éveil démarré après le premier affichage (fin du chargement + inactivité) | Moins de concurrence CPU/mémoire au lancement | 0 | faible | fait |
| D | Import paresseux du SDK Anthropic | −0,8 s par démarrage à froid (−55 % d'import) | 0 | faible | fait |
| E | `--cpu-boost` explicite (CPU doublé pendant le démarrage) | Import + restauration plus rapides, ordre de grandeur quelques secondes | ~0 (quelques secondes de vCPU par démarrage, dans le gratuit) | 1 ligne de `deploy.yml` | fait (accord d'Alexis le 17/12) |
| F | `--execution-environment gen1` | Google annonce des démarrages à froid plus rapides en gen1 (à vérifier : doc hors réseau ici) ; Litestream et SQLite doivent y être testés | 0 | 1 ligne, risque de compatibilité | à valider |
| G | Restauration Litestream plus courte (snapshots plus fréquents : `snapshot-interval`, rétention du WAL) | Proportionnel à la taille de la base et du WAL rejoué | 0 | moyenne (config Litestream) | à mesurer d'abord dans les logs |
| H | Réveil planifié (Cloud Scheduler ping `/health`) sur des créneaux courts (ex. 7h-8h30, 18h-20h ≈ 3,5 h/j) | Plus de démarrage à froid aux heures d'usage | ≈ 0 à 3 $/mois : 378 000 vCPU-s/mois s'ajoutent à l'usage actuel, gratuit seulement si le total reste < 240 000 | faible (hors dépôt) | à valider ; usage actuel à lire dans la facturation |
| H' | Même réveil sur toute la journée (7h-23h) | Idem toute la journée | ≈ 27 $/mois (1,73 M vCPU-s en facturation à l'instance) | faible | déconseillé (hors gratuit) |
| I | `--min-instances 1` avec facturation à l'instance | Plus aucun démarrage à froid | ≈ 44 $/mois | 1 ligne | déconseillé |
| I' | `--min-instances 1` + facturation à la requête (retirer `--no-cpu-throttling`) | Idem | ≈ 10 $/mois au tarif « repos » | moyenne | déconseillé : Litestream ne répliquerait plus entre les requêtes (risque de perte de données) |

Recommandation : A + B + C + D (gratuits, faits dans cette branche) règlent le ressenti : l'app s'ouvre et le micro
répond tout de suite, la question part dès que le serveur est réveillé, et la file hors-ligne existe déjà. E ajouté
le 17/12 avec l'accord d'Alexis ; si le réveil reste long, mesurer précisément la part Cloud Run/Litestream, puis
décider G ou H sur créneaux courts.

## 3. Résultats après correctifs (mêmes bancs)

| Mesure | Avant | Après |
|---|---|---|
| `import app.main` | 1,42-1,46 s | 0,67-0,79 s |
| PWA, réveil simulé 15 s : JS exécuté | 15,2-15,4 s | **0,21-0,30 s** |
| PWA, réveil simulé 15 s : bulle remplie (dernier état connu) | 15,3-15,4 s | **0,21-0,26 s** |
| PWA, réveil simulé 15 s : réponse à une question | après le réveil | inchangé : après le réveil (la question s'affiche tout de suite) |

Trouvé en route : le serveur répond `Vary: Origin` (middleware CORS) sur tous les fichiers statiques. Le précache est
fait sans en-tête Origin, les modules JS en envoient un : le Cache API ne les retrouvait donc jamais au premier
lancement (`ignoreVary` corrige ; vérifié dans Chromium). Sous l'ancienne stratégie réseau d'abord, ça ne se voyait pas.

Limites : seule la réponse d'Otis dépend encore du réveil du serveur ; les mesures prod restent à faire (section 2,
correctifs E à I), le banc ne reproduit ni le téléphone ni le réseau mobile.

## 4. Étapes
- [x] 1. Mesures serveur, PWA et lecture de la config Cloud Run (ci-dessus).
- [x] 2. A : service worker, coquille (JS compris) depuis le cache, `ignoreSearch` + `ignoreVary` ; test sous Node avec un serveur qui ne répond jamais.
- [x] 3. B : accueil depuis le dernier état connu (`home_cache.js`) ; tests du cache local.
- [x] 4. C : mot d'éveil démarré après le chargement et un moment d'inactivité (`when_idle.js`) ; tests.
- [x] 5. D : import paresseux d'`anthropic` ; test « l'import de l'app ne charge pas `anthropic` ».
- [x] 6. E2E Chromium (`tests/test_e2e_cold_start.py`) : serveur endormi 10 s, accueil utilisable et rempli en < 3 s, question affichée tout de suite puis répondue au réveil. Échoue avec le service worker de `main`.
- [x] 7. E : `--cpu-boost` dans `deploy.yml` (accord d'Alexis, 17/12) ; test `tests/test_deploy_cloud_run.py`.
- [ ] 8. Mesure en prod sur le téléphone (gestes dans la PR) ; si le réveil reste long, mesures précises puis décision sur F à I.
