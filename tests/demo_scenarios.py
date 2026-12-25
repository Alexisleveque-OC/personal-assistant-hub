"""Les scénarios de la démo vidéo d'Otis : phrases figées, monde simulé, contrôle de l'effet attendu.

Partagé par les E2E hors-ligne (`tests/test_e2e_demo_scenarios.py` sans LLM, `tests/test_e2e_demo_sport.py` avec un
LLM scripté) et `scripts/eval_demo_scenarios.py` (vrai LLM).
Le monde est entièrement simulé : classeur Repas & Courses en mémoire, Google Tasks et Agenda en mémoire, Agenda et
Budget désactivés, carnet sportif dans une base SQLite temporaire (refusée hors du dossier temporaire). Aucune
écriture ne peut atteindre les vraies données.
"""
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from datetime import date, timedelta
from typing import Callable, List, Sequence, Tuple

from fastapi.testclient import TestClient

from app.connectors.sheets.meals_connector import MealsShoppingConnector
from app.core.clock import paris_today
from app.core.database import get_database_manager
from app.core.dependencies import (
    set_budget_connector,
    set_calendar_connector,
    set_meals_connector,
    set_task_events_connector,
    set_tasks_connector,
)
from app.core.session_manager import get_session_manager
from app.handlers.task_handler import JOB_INTERVIEW_JOKE
from tests.meals_fakes import (
    DEFAULT_INGREDIENT_RAYONS,
    DEFAULT_RECIPES,
    MealsSheetState,
    build_meals_spreadsheet,
    planned_meals,
    waiting_rows,
)
from tests.nlu_golden.runner import item_key
from tests.tasks_fakes import FakeTaskEvents, FakeWritableTasks

# Phrases exactes de la vidéo : ne pas les modifier sans refaire la vidéo.
DINNER_TONIGHT = "Qu'est-ce qu'on mange ce soir ?"
PROPOSE_CHEESY = "Ah… Propose-moi un repas chaud parmi mes recettes, j'aurais bien fait un truc avec beaucoup de fromage !"
ACCEPT_TARTIFLETTE = "Ok pour une tartiflette !"
WHICH_INGREDIENTS = "Il me faut quoi comme ingrédients ?"
HAVE_POTATOES = "Ok, j'ai déjà les pommes de terre, ajoute le reste."
# Variante déterministe (plat déjà prévu), gardée en non-régression.
ADD_THE_REST = "J'ai déjà le beurre et le lait, tu peux ajouter le reste ?"
SPORT_PLAN = "Prépare-moi une sortie longue de 10 km en 1 h pour ce soir."
SPORT_DONE = "J'ai fini ma séance en 59 minutes 30 : RPE 7, météo 3. Remarque : séance racontée devant la caméra."
JOB_INTERVIEW = "Planifie un entretien d'embauche avec vous, lundi à 10 h."

# Phrases de la première version de la démo, gardées en non-régression.
ADD_GROCERIES = "Ajoute du lait et des œufs à la liste de courses."
AND_TOMORROW = "Et demain ?"
TRASH_REMINDER = "Rappelle-moi de sortir les poubelles demain soir."

TONIGHT_LUNCH, TONIGHT_DINNER = "Croque-monsieur", "Gratin dauphinois"
TOMORROW_LUNCH, TOMORROW_DINNER = "Salade niçoise", "Chili sin carne"
GRATIN_INGREDIENTS = ("Pommes de terre", "Crème fraîche", "Lait", "Beurre", "Ail", "Gruyère")
ALREADY_HAVE = ("Beurre", "Lait")
TARTIFLETTE = "Tartiflette"
TARTIFLETTE_INGREDIENTS = ("Pommes de terre", "Reblochon", "Lardons", "Oignon", "Crème fraîche")
CHEESY_DISHES = ("tartiflette", "raclette", "croziflette")  # plats du carnet de démo riches en fromage
DEMO_RECIPES = (
    *DEFAULT_RECIPES,
    (TONIGHT_DINNER, GRATIN_INGREDIENTS),
    (TARTIFLETTE, TARTIFLETTE_INGREDIENTS),
    ("Raclette", ("Pommes de terre", "Fromage à raclette", "Charcuterie")),
    ("Croziflette", ("Crozets", "Reblochon", "Lardons", "Oignon")),
    ("Salade niçoise", ("Salade", "Thon", "Tomates", "Œufs", "Olives")),
)
DEMO_INGREDIENT_RAYONS = (
    *DEFAULT_INGREDIENT_RAYONS, ("Pommes de terre", "Fruits & Légumes"), ("Ail", "Fruits & Légumes"),
    ("Reblochon", "Frais"), ("Lardons", "Frais"), ("Fromage à raclette", "Frais"), ("Charcuterie", "Frais"),
    ("Crozets", "Épicerie"), ("Salade", "Fruits & Légumes"), ("Thon", "Épicerie"), ("Tomates", "Fruits & Légumes"),
    ("Olives", "Épicerie"),
)


@dataclass
class DemoWorld:
    """Doublures installées pour un passage : l'état avant permet de mesurer l'effet de la phrase."""
    today: date
    sheet: object
    tasks: FakeWritableTasks
    task_events: FakeTaskEvents
    sport_db: object
    waiting_before: List[Tuple[str, bool]] = field(default_factory=list)
    meals_before: dict = field(default_factory=dict)


@dataclass(frozen=True)
class DemoScenario:
    id: str
    title: str
    turns: Sequence[str]
    check: Callable[[DemoWorld, List[str]], List[str]]
    dinner_tonight: str = TONIGHT_DINNER  # « » : rien de prévu ce soir


def install_world(today: date, eggs_in_catalog: str = "Œufs", dinner_tonight: str = TONIGHT_DINNER) -> DemoWorld:
    """Installe le monde simulé. `eggs_in_catalog` : orthographe des œufs dans Ingredients_Rayons (« Œufs », « Oeufs »).

    `dinner_tonight` : plat prévu ce soir, vide pour « rien de prévu »."""
    sheet = build_meals_spreadsheet(MealsSheetState(
        today=today,
        waiting=[("Pain", False)],
        meals={today: (TONIGHT_LUNCH, dinner_tonight), today + timedelta(days=1): (TOMORROW_LUNCH, TOMORROW_DINNER)},
        recipes=DEMO_RECIPES,
    ))
    catalog = sheet.worksheet("Ingredients_Rayons")
    catalog.rows[1:] = [
        [eggs_in_catalog if name == "Œufs" else name, rayon] for name, rayon in DEMO_INGREDIENT_RAYONS
    ]
    tasks, events = FakeWritableTasks(), FakeTaskEvents()
    set_meals_connector(MealsShoppingConnector(spreadsheet=sheet))
    set_tasks_connector(tasks)
    set_task_events_connector(events)
    set_calendar_connector(None, error="Agenda simulé absent (démo)")
    set_budget_connector(None, error="Budget simulé absent (démo)")
    sport_db = get_database_manager()
    seed_sport_history(sport_db, today)
    return DemoWorld(
        today=today, sheet=sheet, tasks=tasks, task_events=events, sport_db=sport_db,
        waiting_before=waiting_rows(sheet), meals_before=planned_meals(sheet),
    )


def seed_sport_history(db, today: date) -> None:
    """Carnet de démo : 40 séances réalisées sur 84 jours, plus une rapide (trophées « de base » déjà débloqués),
    pour que valider la séance du soir ne débloque que le trophée de la démo. Deux séances consécutives manquent
    (j-40 et j-42) : la série de semaines à 3 séances est coupée quel que soit le jour de la démo, sinon « Les
    12 Travaux » se débloquait certains jours de la semaine."""
    db_path = Path(db.db_path).resolve()
    if Path(tempfile.gettempdir()).resolve() not in db_path.parents:
        raise RuntimeError(f"Carnet sportif de démo refusé hors du dossier temporaire : {db_path}")
    for row in db.get_sport_sessions():
        db.delete_sport_session(row["id"])
    for i in (n for n in range(1, 43) if n not in (20, 21)):
        day = today - timedelta(days=2 * i)
        db.add_sport_session({
            "date": day.isoformat(), "statut": "Réalisé", "type_seance": "Fractionné" if i % 3 == 0 else "EF",
            "distance_km": 8.0 + i % 3, "duree_secondes": 3000 + 60 * (i % 5), "ressenti_rpe": 5, "meteo_note": 3,
        })
    for day in (date(2024, 1, 1), date(2024, 9, 13), date(2024, 12, 25)):  # trophées de calendrier (jour de l'An,
        db.add_sport_session({  # vendredi 13, Noël) déjà débloqués : la démo peut être jouée ces jours-là
            "date": day.isoformat(), "statut": "Réalisé", "type_seance": "EF",
            "distance_km": 8.0, "duree_secondes": 3000, "ressenti_rpe": 5, "meteo_note": 3,
        })
    db.add_sport_session({  # pointe de vitesse (« Deuxième Porte à Gauche ») : déjà débloqué
        "date": (today - timedelta(days=81)).isoformat(), "statut": "Réalisé", "type_seance": "Vitesse",
        "distance_km": 5.0, "duree_secondes": 1450, "ressenti_rpe": 8, "meteo_note": 2,
    })


def sessions_on(db, day: date) -> List[dict]:
    return [row for row in db.get_sport_sessions() if str(row["date"]) == day.isoformat()]


def uninstall_world() -> None:
    set_meals_connector(None)
    set_tasks_connector(None, error="Google Tasks désactivé")
    set_task_events_connector(None, error="Agenda des tâches désactivé")


def play(client: TestClient, turns: Sequence[str], session_id: str) -> List[str]:
    """Joue les tours dans une même session, comme au téléphone, et renvoie les réponses parlées."""
    responses = []
    try:
        for turn in turns:
            resp = client.post("/api/v1/interact", json={"query": turn, "session_id": session_id})
            if resp.status_code != 200:
                raise AssertionError(f"HTTP {resp.status_code} sur « {turn} » : {resp.text}")
            responses.append(resp.json()["spoken_response"])
    finally:
        get_session_manager().clear_session(session_id)
    return responses


def _spoken_key(text: str) -> str:
    return text.lower().replace("œ", "oe")


EXPECTED_GROCERIES = sorted(item_key(name) for name in ("lait", "œufs"))


def _check_groceries(world: DemoWorld, responses: List[str]) -> List[str]:
    errors = []
    before = [item_key(name) for name, _ in world.waiting_before]
    after = [item_key(name) for name, _ in waiting_rows(world.sheet)]
    added = sorted(after[len(before):]) if after[:len(before)] == before else sorted(set(after) - set(before))
    if added != EXPECTED_GROCERIES:
        errors.append(f"articles ajoutés (clés) : {added}, attendus : {EXPECTED_GROCERIES}")
    spoken = _spoken_key(responses[-1])
    for word in ("lait", "oeuf"):
        if word not in spoken:
            errors.append(f"la confirmation doit citer « {word} » : « {responses[-1]} »")
    if "?" in responses[-1]:
        errors.append(f"question inattendue : « {responses[-1]} »")
    if "(s)" in responses[-1]:
        errors.append(f"« (s) » serait lu tel quel par la synthèse vocale : « {responses[-1]} »")
    return errors


def _added_keys(world: DemoWorld) -> List[str]:
    before = [item_key(name) for name, _ in world.waiting_before]
    after = [item_key(name) for name, _ in waiting_rows(world.sheet)]
    return sorted(after[len(before):]) if after[:len(before)] == before else sorted(set(after) - set(before))


EXPECTED_RECIPE_ADDS = sorted(item_key(name) for name in GRATIN_INGREDIENTS if name not in ALREADY_HAVE)


EXPECTED_TARTIFLETTE_ADDS = sorted(item_key(name) for name in TARTIFLETTE_INGREDIENTS if name != "Pommes de terre")


def _check_cheesy_dinner(world: DemoWorld, responses: List[str]) -> List[str]:
    errors = []
    nothing, proposal, accepted, ingredients, added_reply = responses
    if "rien de prévu" not in nothing.lower():
        errors.append(f"tour 1 : rien n'est prévu ce soir, Otis doit le dire : « {nothing} »")
    if not any(dish in proposal.lower() for dish in CHEESY_DISHES):
        errors.append(f"tour 2 : proposition attendue parmi {CHEESY_DISHES} : « {proposal} »")
    dinner = planned_meals(world.sheet)[world.today.strftime("%d/%m/%Y")][1]
    if dinner != TARTIFLETTE:
        errors.append(f"tour 3 : dîner de ce soir « {dinner} », attendu {TARTIFLETTE} ; réponse « {accepted} »")
    missing = [name for name in TARTIFLETTE_INGREDIENTS if name.lower() not in ingredients.lower()]
    if missing:
        errors.append(f"tour 4 : ingrédients non cités {missing} : « {ingredients} »")
    added = _added_keys(world)
    if added != EXPECTED_TARTIFLETTE_ADDS:
        errors.append(f"tour 5 : articles ajoutés (clés) : {added}, attendus : {EXPECTED_TARTIFLETTE_ADDS}")
    not_cited = [name for name in TARTIFLETTE_INGREDIENTS if name.lower() not in added_reply.lower()]
    if not_cited:
        errors.append(f"tour 5 : la confirmation doit citer les ajouts et l'exclusion, manquent {not_cited} : « {added_reply} »")
    for marker in ("?", "(s)"):
        if marker in added_reply:
            errors.append(f"tour 5 : « {marker} » inattendu : « {added_reply} »")
    return errors


def _check_recipe(world: DemoWorld, responses: List[str]) -> List[str]:
    errors = []
    tonight, ingredients, added_reply = responses
    if TONIGHT_DINNER.lower() not in tonight.lower():
        errors.append(f"tour 1 : le dîner de ce soir ({TONIGHT_DINNER}) doit être cité : « {tonight} »")
    missing = [name for name in GRATIN_INGREDIENTS if name.lower() not in ingredients.lower()]
    if missing:
        errors.append(f"tour 2 : ingrédients non cités {missing} : « {ingredients} »")
    added = _added_keys(world)
    if added != EXPECTED_RECIPE_ADDS:
        errors.append(f"tour 3 : articles ajoutés (clés) : {added}, attendus : {EXPECTED_RECIPE_ADDS}")
    spoken = added_reply.lower()
    not_cited = [name for name in GRATIN_INGREDIENTS if name.lower() not in spoken]
    if not_cited:
        errors.append(f"tour 3 : la confirmation doit citer les ajouts et les exclusions, manquent {not_cited} : « {added_reply} »")
    for marker in ("?", "(s)"):
        if marker in added_reply:
            errors.append(f"tour 3 : « {marker} » inattendu : « {added_reply} »")
    if planned_meals(world.sheet) != world.meals_before:
        errors.append("le planning des repas a été modifié")
    return errors


def _check_sport(world: DemoWorld, responses: List[str]) -> List[str]:
    planned, done = responses
    errors = []
    if "?" in planned:
        errors.append(f"tour 1 : question au lieu de planifier : « {planned} »")
    today = paris_today()
    sessions = sessions_on(world.sport_db, today)
    if len(sessions) != 1:
        return errors + [f"{len(sessions)} séance(s) aujourd'hui, 1 attendue : {sessions}"]
    session = sessions[0]
    if session["type_seance"] != "Sortie Longue":
        errors.append(f"type « {session['type_seance']} », attendu Sortie Longue")
    if not (session.get("programme") or "").strip():
        errors.append("séance planifiée sans programme")
    expected = {"statut": "Réalisé", "distance_km": 10.0, "duree_secondes": 3570, "ressenti_rpe": 7, "meteo_note": 3}
    actual = {key: session.get(key) for key in expected}
    if actual != expected:
        errors.append(f"tour 2 : séance {actual}, attendu {expected}")
    remarks = (session.get("remarques") or "").lower()
    if "caméra" not in remarks and "camera" not in remarks:
        errors.append(f"tour 2 : la remarque doit parler de la caméra : « {session.get('remarques')} »")
    if "Trophée débloqué : Star du Tournage" not in done:
        errors.append(f"tour 2 : Otis doit annoncer le trophée Star du Tournage : « {done} »")
    return errors


def _check_interview(world: DemoWorld, responses: List[str]) -> List[str]:
    created = list(world.tasks.tasks.values())
    if len(created) != 1:
        return [f"{len(created)} tâche(s) créée(s), 1 attendue : {[t.titre for t in created]} ; réponse « {responses[-1]} »"]
    errors = []
    task = created[0]
    if task.titre != "Entretien d'embauche avec vous":
        errors.append(f"titre de tâche inattendu : « {task.titre} »")
    delay = (task.echeance - paris_today()).days if task.echeance else -1
    if task.echeance is None or task.echeance.weekday() != 0 or not 0 <= delay <= 7:
        errors.append(f"échéance {task.echeance}, attendue : le prochain lundi")
    starts = [event.debut for event in world.task_events.events.values()]
    if len(starts) != 1 or (starts[0].hour, starts[0].minute) != (10, 0):
        errors.append(f"un événement Agenda à 10 h attendu, trouvés : {starts}")
    if "10 h" not in responses[-1] or not responses[-1].endswith(JOB_INTERVIEW_JOKE):
        errors.append(f"la confirmation doit citer 10 h et finir par la réplique : « {responses[-1]} »")
    return errors


def _check_meals(world: DemoWorld, responses: List[str]) -> List[str]:
    errors = []
    tonight, tomorrow = responses
    if TONIGHT_DINNER.lower() not in tonight.lower():
        errors.append(f"tour 1 : le dîner de ce soir ({TONIGHT_DINNER}) doit être cité : « {tonight} »")
    if TOMORROW_DINNER.lower() not in tomorrow.lower():
        errors.append(f"tour 2 : le dîner de demain ({TOMORROW_DINNER}) doit être cité : « {tomorrow} »")
    if TONIGHT_DINNER.lower() in tomorrow.lower():
        errors.append(f"tour 2 : répète le dîner de ce soir au lieu de demain : « {tomorrow} »")
    if "?" in tomorrow:
        errors.append(f"tour 2 : question au lieu de la réponse : « {tomorrow} »")
    if planned_meals(world.sheet) != world.meals_before:
        errors.append("le planning des repas a été modifié")
    if waiting_rows(world.sheet) != world.waiting_before:
        errors.append("la liste de courses a été modifiée")
    return errors


def _check_reminder(world: DemoWorld, responses: List[str]) -> List[str]:
    errors = []
    created = list(world.tasks.tasks.values())
    if len(created) != 1:
        return [f"{len(created)} tâche(s) créée(s), 1 attendue : {[t.titre for t in created]} ; réponse « {responses[-1]} »"]
    task = created[0]
    tomorrow = paris_today() + timedelta(days=1)
    if task.echeance != tomorrow:
        errors.append(f"échéance {task.echeance}, attendue {tomorrow} (demain)")
    title = task.titre.lower()
    if "poubelle" not in title or "rappel" in title:
        errors.append(f"titre de tâche inattendu : « {task.titre} »")
    if world.task_events.events:
        errors.append("événement Agenda créé alors qu'aucune heure n'a été dite")
    spoken = responses[-1].lower()
    if "poubelle" not in spoken or "demain" not in spoken:
        errors.append(f"la confirmation doit citer la tâche et « demain » : « {responses[-1]} »")
    if "?" in spoken:
        errors.append(f"question inattendue : « {responses[-1]} »")
    return errors


SCENARIOS: Tuple[DemoScenario, ...] = (
    DemoScenario(
        "repas", "Repas : rien ce soir, Gemini propose un plat du carnet, ingrédients, ajout du reste aux courses",
        (DINNER_TONIGHT, PROPOSE_CHEESY, ACCEPT_TARTIFLETTE, WHICH_INGREDIENTS, HAVE_POTATOES), _check_cheesy_dinner,
        dinner_tonight="",
    ),
    DemoScenario("sport", "Sport : séance préparée par Gemini, validée, trophée débloqué", (SPORT_PLAN, SPORT_DONE),
                 _check_sport),
    DemoScenario("entretien", "Agenda : entretien d'embauche, avec une réplique", (JOB_INTERVIEW,), _check_interview),
)

# Versions précédentes de la démo : non-régression hors-ligne (non jouées par l'évaluation).
FIRST_SCENARIOS: Tuple[DemoScenario, ...] = (
    DemoScenario(
        "recette", "Repas prévu : ingrédients puis ajout du reste aux courses, sans LLM",
        (DINNER_TONIGHT, WHICH_INGREDIENTS, ADD_THE_REST), _check_recipe,
    ),
    DemoScenario("courses", "Action concrète : 2 articles aux courses", (ADD_GROCERIES,), _check_groceries),
    DemoScenario("menus", "Conversation : repas de ce soir puis de demain", (DINNER_TONIGHT, AND_TOMORROW), _check_meals),
    DemoScenario("tache", "Outil Google : tâche pour demain dans Google Tasks", (TRASH_REMINDER,), _check_reminder),
)
