"""E2E des scénarios déterministes de la démo vidéo, avec les phrases exactes, hors-ligne.

Contrat : ces phrases passent par des chemins déterministes, en mode agent (prod) comme en mode legacy. Le LLM de
l'agent est une doublure vide (tout appel fait échouer le test) et le repli NLU Gemini est coupé.
"""
from datetime import date
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.connectors.sqlite.sport_connector import SqlSportConnector
from app.core.agent.factory import set_agent_llm
from app.core.dependencies import set_sport_connector
from app.main import app
from tests.agent_fakes import ScriptedLLM
from tests.demo_scenarios import (
    ADD_GROCERIES,
    ADD_THE_REST,
    DINNER_TONIGHT,
    FIRST_SCENARIOS,
    JOB_INTERVIEW,
    SCENARIOS,
    TRASH_REMINDER,
    WHICH_INGREDIENTS,
    install_world,
    play,
    uninstall_world,
)
from tests.meals_fakes import waiting_rows

DETERMINISTIC = [s for s in (*SCENARIOS, *FIRST_SCENARIOS) if s.id not in ("sport", "repas")]  # Gemini : voir test_e2e_demo_gemini.py
GROCERIES = next(s for s in FIRST_SCENARIOS if s.id == "courses")


@pytest.fixture(params=["agent", "legacy"])
def nlu_mode(request, isolate_sqlite_database, monkeypatch):
    monkeypatch.setattr(settings, "nlu_mode", request.param)
    set_sport_connector(SqlSportConnector(db_manager=isolate_sqlite_database))
    set_agent_llm(ScriptedLLM([]))  # aucun tour scripté : un appel au LLM ferait échouer le test
    with patch("app.main.get_nlu_service", return_value=None), \
         patch("app.routers.interact.get_nlu_service", return_value=None):
        yield request.param
    uninstall_world()
    set_sport_connector(None)
    set_agent_llm(None)


@pytest.mark.parametrize("scenario", DETERMINISTIC, ids=[s.id for s in DETERMINISTIC])
def test_demo_scenario_exact_phrases(scenario, nlu_mode):
    world = install_world(date.today(), dinner_tonight=scenario.dinner_tonight)
    responses = play(TestClient(app), scenario.turns, f"demo-{scenario.id}-{nlu_mode}")
    errors = scenario.check(world, responses)
    assert not errors, f"[{scenario.id} / {nlu_mode}] réponses {responses}\n  - " + "\n  - ".join(errors)


@pytest.mark.parametrize("eggs_in_catalog", ["Oeufs", "Œuf", "oeuf"])
def test_groceries_eggs_spelled_differently_in_catalog(eggs_in_catalog, nlu_mode):
    """« œufs » dicté doit retrouver les œufs du catalogue tapés au clavier (« Oeufs ») ou au singulier."""
    world = install_world(date.today(), eggs_in_catalog=eggs_in_catalog)
    responses = play(TestClient(app), [ADD_GROCERIES], f"demo-oeufs-{nlu_mode}")
    errors = GROCERIES.check(world, responses)
    assert not errors, f"réponses {responses}\n  - " + "\n  - ".join(errors)


@pytest.mark.parametrize("variant", [
    "Otis, ajoute du lait et des œufs à la liste de courses.",
    "ajoute du lait et des oeufs à ma liste de courses",
])
def test_groceries_spoken_variants(variant, nlu_mode):
    """Variantes plausibles de la transcription vocale de la même demande."""
    world = install_world(date.today())
    responses = play(TestClient(app), [variant], f"demo-variante-{nlu_mode}")
    errors = GROCERIES.check(world, responses)
    assert not errors, f"réponses {responses}\n  - " + "\n  - ".join(errors)


def test_reminder_can_be_undone(nlu_mode):
    """« Annule ça » juste après le rappel supprime la tâche créée (journal d'annulation de l'agent)."""
    if nlu_mode != "agent":
        pytest.skip("Annulation des tâches : journal de l'agent, mode agent uniquement.")
    world = install_world(date.today())
    responses = play(TestClient(app), [TRASH_REMINDER, "Annule ça"], "demo-annule-tache")
    assert world.tasks.tasks == {}, responses
    assert "annulé" in responses[-1].lower(), responses


def test_recipe_rest_can_be_undone(nlu_mode):
    """Entre deux prises : « annule ça » retire les ingrédients ajoutés, la liste revient à son état initial."""
    world = install_world(date.today())
    turns = [DINNER_TONIGHT, WHICH_INGREDIENTS, ADD_THE_REST, "Annule ça"]
    responses = play(TestClient(app), turns, f"demo-annule-recette-{nlu_mode}")
    assert waiting_rows(world.sheet) == world.waiting_before, responses
    assert "annulé" in responses[-1].lower(), responses


def test_job_interview_can_be_undone(nlu_mode):
    """Entre deux prises : « annule ça » supprime la tâche et son événement Agenda."""
    if nlu_mode != "agent":
        pytest.skip("Annulation des tâches : journal de l'agent, mode agent uniquement.")
    world = install_world(date.today())
    responses = play(TestClient(app), [JOB_INTERVIEW, "Annule ça"], "demo-annule-entretien")
    assert world.tasks.tasks == {} and world.task_events.events == {}, responses
