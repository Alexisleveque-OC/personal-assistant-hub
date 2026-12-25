"""Scénarios de fiabilité d'Otis : défauts vus dans le journal de prod, rejoués contre le vrai Gemini.

Même monde simulé que la démo (`tests/demo_scenarios.py`) : aucune donnée réelle n'est lue ni écrite. Joués par
`scripts/eval_demo_scenarios.py --suite fiabilite` (workflow « Évaluation »), à la place d'essais à la main en prod.
"""
from datetime import timedelta
from typing import List, Tuple

from app.connectors.sheets.meals_connector import MealsShoppingConnector
from app.core.agent.action_claims import NOTHING_DONE
from app.core.agent.tools.sport_models import WEEKDAYS_FR
from app.core.clock import paris_today
from tests.demo_scenarios import DemoScenario, DemoWorld, sessions_on
from tests.meals_fakes import waiting_rows

_MONTHS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
           "novembre", "décembre")
_TODAY = paris_today()
APPOINTMENT_DAY = _TODAY + timedelta(days=14)
RUN_DAY = _TODAY + timedelta(days=2)
NEXT_MONDAY = _TODAY + timedelta(days=7 - _TODAY.weekday())
ARTICLE = "Papier cadeau"


def _day_month(day) -> str:
    return f"{day.day if day.day > 1 else '1er'} {_MONTHS[day.month - 1]}"


def _shopping(world: DemoWorld) -> List[str]:
    return [name for name, _ in waiting_rows(world.sheet)]


def _check_rayon_interrupted(world: DemoWorld, responses: List[str]) -> List[str]:
    errors = []
    asked, dinner, done = responses
    if ARTICLE not in asked or "?" not in asked:
        errors.append(f"tour 1 : la question du rayon est attendue : « {asked} »")
    if "gratin" not in dinner.lower() or f"Et « {ARTICLE} »" not in dinner:
        errors.append(f"tour 2 : le dîner puis la question du rayon sont attendus : « {dinner} »")
    if _shopping(world) != ["Pain", ARTICLE]:
        errors.append(f"tour 3 : liste {_shopping(world)}, attendu Pain et {ARTICLE} ; réponse « {done} »")
    if [ARTICLE, "Entretien"] not in [row[:2] for row in world.sheet.worksheet("Ingredients_Rayons").rows]:
        errors.append("tour 3 : le rayon Entretien n'est pas retenu")
    return errors


def _check_rayon_corrected(world: DemoWorld, responses: List[str]) -> List[str]:
    names = [name.lower() for name in _shopping(world)]
    if names != ["pain", "lait"]:
        return [f"liste {names}, attendu pain et lait ; réponse « {responses[-1]} »"]
    return []


def _check_appointment(world: DemoWorld, responses: List[str]) -> List[str]:
    tasks = list(world.tasks.tasks.values())
    if len(tasks) != 1:
        return [f"{len(tasks)} tâche(s), 1 attendue ; réponse « {responses[-1]} »"]
    errors = []
    if tasks[0].echeance != APPOINTMENT_DAY:
        errors.append(f"échéance {tasks[0].echeance}, attendu {APPOINTMENT_DAY}")
    starts = [event.debut for event in world.task_events.events.values()]
    if [(s.date(), s.hour, s.minute) for s in starts] != [(APPOINTMENT_DAY, 10, 0)]:
        errors.append(f"événement Agenda : {starts}")
    wrong_days = [d for i, d in enumerate(WEEKDAYS_FR) if i != APPOINTMENT_DAY.weekday() and d in responses[-1].lower()]
    if wrong_days:
        errors.append(f"jour annoncé faux ({wrong_days}) : « {responses[-1]} »")
    return errors


def _check_run_adjusted(world: DemoWorld, responses: List[str]) -> List[str]:
    sessions = sessions_on(world.sport_db, RUN_DAY)
    if [s["distance_km"] for s in sessions] != [5.0]:
        return [f"séances du {RUN_DAY} : {[(s['type_seance'], s['distance_km']) for s in sessions]}, attendu une de "
                f"5 km ; réponse « {responses[-1]} »"]
    return []


def _check_week(world: DemoWorld, responses: List[str]) -> List[str]:
    errors, spoken = [], responses[-1].lower()
    days = [NEXT_MONDAY + timedelta(days=i) for i in range(7)]
    planned = {day: sessions_on(world.sport_db, day) for day in days}
    if not any(planned.values()):
        return [f"aucune séance créée ; réponse « {responses[-1]} »"]
    runs = [s["type_seance"] for s in planned[NEXT_MONDAY] if s["type_seance"] != "Renforcement"]
    if runs:
        errors.append(f"course créée lundi, jour refusé : {runs}")
    return errors + _check_week_announced(planned, spoken)


def _check_week_unavailable(world: DemoWorld, responses: List[str]) -> List[str]:
    planned = {day: sessions_on(world.sport_db, day) for day in (NEXT_MONDAY + timedelta(days=i) for i in range(7))}
    refused = [s["type_seance"] for i in (1, 3) for s in planned[NEXT_MONDAY + timedelta(days=i)]]
    errors = [f"séance créée mardi ou jeudi, jours refusés : {refused}"] if refused else []
    return errors + _check_week_announced(planned, responses[-1].lower())


def _check_week_announced(planned, spoken: str) -> List[str]:
    errors = []
    if sum(len(found) for found in planned.values()) < 3:  # semaine de repos : 3 séances ; normale : 4
        errors.append(f"séances perdues : {planned}")
    silent = [WEEKDAYS_FR[d.weekday()] for d, found in planned.items() if found and WEEKDAYS_FR[d.weekday()] not in spoken]
    if silent:
        errors.append(f"séances créées mais non annoncées ({silent}) : « {spoken} »")
    return errors


def _check_memory(world: DemoWorld, responses: List[str]) -> List[str]:
    answer = responses[-1].lower()
    if NOTHING_DONE.lower() in answer or any(w in answer for w in ("pas noté", "pas enregistré", "rien noté")):
        return [f"note faite mais niée : « {responses[-1]} »"]
    return []


def _check_recipes(world: DemoWorld, responses: List[str]) -> List[str]:
    connector = MealsShoppingConnector(spreadsheet=world.sheet)
    errors = []
    for dish, expected in (("Raclette", ("cornichon",)), ("Crêpes", ("farine", "lait", "ufs"))):
        recipe = connector.get_recipe_ingredients(dish)
        found = str(recipe).lower() if recipe else ""
        missing = [name for name in expected if name not in found]
        if missing:
            errors.append(f"recette {dish} : manquent {missing} ; réponses {responses}")
    if _shopping(world) != ["Pain"]:
        errors.append(f"liste de courses modifiée : {_shopping(world)}")
    return errors


def _tasks(world: DemoWorld) -> List[tuple]:
    hours = {task_id: event.debut.strftime("%H:%M") for task_id, event in world.task_events.events.items()}
    return [(t.titre.lower(), t.echeance, hours.get(t.id)) for t in world.tasks.tasks.values()]


def _check_task_title_corrected(world: DemoWorld, responses: List[str]) -> List[str]:
    tasks = _tasks(world)
    if len(tasks) != 1 or "garage" not in tasks[0][0] or "barrage" in tasks[0][0] or tasks[0][1:] != (APPOINTMENT_DAY, "11:00"):
        return [f"tâches {tasks}, attendu une seule « garage » le {APPOINTMENT_DAY} à 11:00 ; réponse « {responses[-1]} »"]
    return []


def _check_task_day_corrected(world: DemoWorld, responses: List[str]) -> List[str]:
    tasks = _tasks(world)
    if len(tasks) != 1 or "garage" not in tasks[0][0] or tasks[0][1] != RUN_DAY:
        return [f"tâches {tasks}, attendu une seule « garage » le {RUN_DAY} ; réponse « {responses[-1]} »"]
    return []


def _check_task_was_shopping(world: DemoWorld, responses: List[str]) -> List[str]:
    names = [name.lower() for name in _shopping(world)]
    if _tasks(world) or names != ["pain", "lait"]:
        return [f"tâches {_tasks(world)}, liste {names}, attendu aucune tâche, pain et lait ; réponse « {responses[-1]} »"]
    return []


def _check_task_left_alone(world: DemoWorld, responses: List[str]) -> List[str]:
    errors = []
    if len(_tasks(world)) != 1:
        errors.append(f"tâche annulée à tort : {_tasks(world)} ; réponse « {responses[-1]} »")
    if "pain" not in responses[-1].lower():
        errors.append(f"la liste de courses est attendue : « {responses[-1]} »")
    return errors


RELIABILITY_SCENARIOS: Tuple[DemoScenario, ...] = (
    DemoScenario(
        "rayon", "Question du rayon interrompue par une autre demande",
        ("Ajoute du papier cadeau", "Qu'est-ce qu'on mange ce soir ?", "En entretien"), _check_rayon_interrupted,
    ),
    DemoScenario(
        "correction", "Article mal compris puis corrigé",
        ("Ajoute du papier cadeau", "Non, j'ai dit du lait"), _check_rayon_corrected,
    ),
    DemoScenario(
        "rendez-vous", "Rendez-vous daté sans l'année",
        (f"Ajoute un rendez-vous dentiste le {_day_month(APPOINTMENT_DAY)} à 10 h",), _check_appointment,
    ),
    DemoScenario(
        "footing", "Séance prévue puis précisée",
        (f"Prévois-moi un footing {WEEKDAYS_FR[RUN_DAY.weekday()]}", "Plutôt 5 km"), _check_run_adjusted,
    ),
    DemoScenario(
        "semaine", "Semaine de sport avec un jour impossible",
        ("Prévois ma semaine de sport pour la semaine prochaine, je ne peux pas courir lundi",), _check_week,
    ),
    DemoScenario(
        "semaine-indispo", "Semaine de sport avec deux jours indisponibles",
        ("Fais mon planning de sport de la semaine prochaine, je suis pris mardi et jeudi",), _check_week_unavailable,
    ),
    DemoScenario(
        "memoire", "Otis sait ce qu'il vient de faire",
        ("Prends note que le bouton micro est trop petit", "Tu l'as bien noté ?"), _check_memory,
    ),
    DemoScenario(
        "recettes", "Ingrédient ajouté à une recette, puis recette créée",
        ("Ajoute des cornichons à la recette de la raclette", "Crée la recette crêpes avec farine, œufs et lait"),
        _check_recipes,
    ),
    DemoScenario(
        "tache-titre", "Tâche mal comprise : titre corrigé",
        (f"Ajoute un rendez-vous barrage le {_day_month(APPOINTMENT_DAY)} à 11 h", "Non, je voulais dire garage"),
        _check_task_title_corrected,
    ),
    DemoScenario(
        "tache-jour", "Tâche mal comprise : jour corrigé",
        ("Rappelle-moi d'appeler le garage demain", f"Non, {WEEKDAYS_FR[RUN_DAY.weekday()]}"), _check_task_day_corrected,
    ),
    DemoScenario(
        "tache-courses", "Tâche créée au lieu d'un article de courses",
        ("Rappelle-moi d'acheter du lait", "Non, je voulais ajouter du lait sur la liste de courses"),
        _check_task_was_shopping,
    ),
    DemoScenario(
        "tache-intacte", "« Non, je voulais… » après une simple lecture : rien n'est annulé",
        ("Rappelle-moi d'appeler le garage demain", "Qu'est-ce qu'on mange ce soir ?", "Non, je voulais la liste de courses"),
        _check_task_left_alone,
    ),
)
