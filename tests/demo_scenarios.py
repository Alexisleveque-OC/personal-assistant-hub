"""Les scénarios de la démo vidéo d'Otis : phrases figées, monde simulé, contrôle de l'effet attendu.

Partagé par `tests/test_e2e_demo_scenarios.py` (hors-ligne, sans LLM) et `scripts/eval_demo_scenarios.py` (vrai LLM).
Le monde est entièrement simulé : classeur Repas & Courses en mémoire, Google Tasks et Agenda en mémoire, Agenda et
Budget désactivés. Aucune écriture ne peut atteindre les vraies données.
"""
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Callable, List, Sequence, Tuple

from fastapi.testclient import TestClient

from app.connectors.sheets.meals_connector import MealsShoppingConnector
from app.core.clock import paris_today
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
WHICH_INGREDIENTS = "Il me faut quoi comme ingrédients ?"
ADD_THE_REST = "J'ai déjà le beurre et le lait, tu peux ajouter le reste ?"
JOB_INTERVIEW = "Planifie un entretien d'embauche avec vous, lundi à 10 h."

# Phrases de la première version de la démo, gardées en non-régression.
ADD_GROCERIES = "Ajoute du lait et des œufs à la liste de courses."
AND_TOMORROW = "Et demain ?"
TRASH_REMINDER = "Rappelle-moi de sortir les poubelles demain soir."

TONIGHT_LUNCH, TONIGHT_DINNER = "Croque-monsieur", "Gratin dauphinois"
TOMORROW_LUNCH, TOMORROW_DINNER = "Salade niçoise", "Chili sin carne"
GRATIN_INGREDIENTS = ("Pommes de terre", "Crème fraîche", "Lait", "Beurre", "Ail", "Gruyère")
ALREADY_HAVE = ("Beurre", "Lait")
DEMO_RECIPES = (*DEFAULT_RECIPES, (TONIGHT_DINNER, GRATIN_INGREDIENTS))
DEMO_INGREDIENT_RAYONS = (*DEFAULT_INGREDIENT_RAYONS, ("Pommes de terre", "Fruits & Légumes"), ("Ail", "Fruits & Légumes"))


@dataclass
class DemoWorld:
    """Doublures installées pour un passage : l'état avant permet de mesurer l'effet de la phrase."""
    today: date
    sheet: object
    tasks: FakeWritableTasks
    task_events: FakeTaskEvents
    waiting_before: List[Tuple[str, bool]] = field(default_factory=list)
    meals_before: dict = field(default_factory=dict)


@dataclass(frozen=True)
class DemoScenario:
    id: str
    title: str
    turns: Sequence[str]
    check: Callable[[DemoWorld, List[str]], List[str]]


def install_world(today: date, eggs_in_catalog: str = "Œufs") -> DemoWorld:
    """Installe le monde simulé. `eggs_in_catalog` : orthographe des œufs dans Ingredients_Rayons (« Œufs », « Oeufs »)."""
    sheet = build_meals_spreadsheet(MealsSheetState(
        today=today,
        waiting=[("Pain", False)],
        meals={today: (TONIGHT_LUNCH, TONIGHT_DINNER), today + timedelta(days=1): (TOMORROW_LUNCH, TOMORROW_DINNER)},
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
    return DemoWorld(
        today=today, sheet=sheet, tasks=tasks, task_events=events,
        waiting_before=waiting_rows(sheet), meals_before=planned_meals(sheet),
    )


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
        "repas", "Repas : menu du soir, ingrédients, ajout du reste aux courses",
        (DINNER_TONIGHT, WHICH_INGREDIENTS, ADD_THE_REST), _check_recipe,
    ),
    DemoScenario("entretien", "Agenda : entretien d'embauche, avec une réplique", (JOB_INTERVIEW,), _check_interview),
)

# Première version de la démo : non-régression hors-ligne (non jouée par l'évaluation).
FIRST_SCENARIOS: Tuple[DemoScenario, ...] = (
    DemoScenario("courses", "Action concrète : 2 articles aux courses", (ADD_GROCERIES,), _check_groceries),
    DemoScenario("menus", "Conversation : repas de ce soir puis de demain", (DINNER_TONIGHT, AND_TOMORROW), _check_meals),
    DemoScenario("tache", "Outil Google : tâche pour demain dans Google Tasks", (TRASH_REMINDER,), _check_reminder),
)
