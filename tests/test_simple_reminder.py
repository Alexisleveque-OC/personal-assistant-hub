"""Rappel simple (« rappelle-moi de X demain soir ») écrit dans Google Tasks sans LLM ; le reste va à l'agent."""
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.core.clock import paris_today
from app.core.dependencies import set_task_events_connector, set_tasks_connector
from app.core.intent_parser import IntentParser
from app.core.models import IntentType
from app.handlers.fast_lane import is_fast_lane
from app.handlers.task_handler import parse_simple_reminder
from app.main import app
from tests.tasks_fakes import FakeTaskEvents, FakeWritableTasks

TODAY = date(2026, 12, 15)  # mardi


@pytest.mark.parametrize("query, titre, echeance", [
    ("Rappelle-moi de sortir les poubelles demain soir.", "Sortir les poubelles (soir)", TODAY + timedelta(days=1)),
    ("rappelle moi d'appeler le garagiste", "Appeler le garagiste", None),
    ("Rappelle-moi de payer la cantine vendredi", "Payer la cantine", date(2026, 12, 18)),
    ("Otis, rappelle-moi d'arroser les plantes après-demain", "Arroser les plantes", TODAY + timedelta(days=2)),
    ("Fais-moi penser à sortir le chien ce midi", "Sortir le chien (midi)", TODAY),
])
def test_simple_reminders(query, titre, echeance):
    reminder = parse_simple_reminder(query, today=TODAY)
    assert reminder is not None
    assert (reminder.titre, reminder.echeance) == (titre, echeance)


@pytest.mark.parametrize("query", [
    "Rappelle-moi d'appeler le dentiste demain à 14 h",  # heure : événement Agenda, choix de l'agent
    "Rappelle-moi de courir demain matin",  # moment non reconnu par le calcul de date
    "Rappelle-moi de sortir les poubelles et de nourrir le chat demain",  # deux tâches
    "Rappelle-moi de payer le loyer tous les mois",  # récurrence
    "Rappelle-moi de prendre rendez-vous la semaine prochaine",  # période floue
    "Rappelle-moi un jour avant de rendre les livres",  # rappel en plus
    "Rappelle-moi ma dernière séance de renfo",  # pas une tâche
    "Rappelle-moi d'envoyer les documents dans trois jours",  # date non comprise par le calcul de date
    "Rappelle-moi de payer le plombier fin janvier",
])
def test_anything_else_is_left_to_the_agent(query):
    assert parse_simple_reminder(query, today=TODAY) is None


@pytest.mark.parametrize("spoken", [
    "rappelle moi de sortir les poubelles demain soir",
    "Otis, rappelle-moi de sortir les poubelles demain soir.",
    "Rappelle-moi de sortir les poubelles, demain soir.",
])
def test_spoken_variants_of_the_demo_reminder_stay_deterministic(spoken):
    parsed = IntentParser().parse(spoken)
    assert parsed.intent == IntentType.ADD_TASK
    assert is_fast_lane(parsed, spoken)
    reminder = parse_simple_reminder(spoken, today=TODAY)
    assert (reminder.titre, reminder.echeance) == ("Sortir les poubelles (soir)", TODAY + timedelta(days=1))


def test_simple_reminder_is_on_the_fast_lane_and_others_are_not():
    parser = IntentParser()
    simple = "Rappelle-moi de sortir les poubelles demain soir."
    hour = "Rappelle-moi d'appeler le dentiste demain à 14 h"
    assert is_fast_lane(parser.parse(simple), simple)
    assert not is_fast_lane(parser.parse(hour), hour)


@pytest.fixture
def tasks(isolate_sqlite_database, monkeypatch):
    monkeypatch.setattr(settings, "nlu_mode", "agent")
    fake = FakeWritableTasks()
    set_tasks_connector(fake)
    set_task_events_connector(FakeTaskEvents())
    yield fake


def test_reminder_written_journaled_and_listed_in_recent_actions(tasks):
    client = TestClient(app)
    body = client.post(
        "/api/v1/interact", json={"query": "Rappelle-moi de sortir les poubelles demain soir.", "session_id": "rappel"},
    ).json()
    [task] = tasks.tasks.values()
    assert (task.titre, task.echeance) == ("Sortir les poubelles (soir)", paris_today() + timedelta(days=1))
    assert body["success"] is True and body["intent"]["intent"] == "add_task"
    assert body["spoken_response"].startswith("C'est noté dans Google Tasks : sortir les poubelles, demain soir")
    assert isinstance(body["data"]["undo_batch_id"], int)
    labels = [a["label"] for a in client.get("/api/v1/home/recent-actions").json()["items"]]
    assert "Tâche ajoutée : Sortir les poubelles (soir)" in labels


def test_tasks_unavailable_is_said_and_nothing_is_claimed(isolate_sqlite_database, monkeypatch):
    monkeypatch.setattr(settings, "nlu_mode", "agent")
    set_tasks_connector(None, error="jeton Google absent")
    body = TestClient(app).post(
        "/api/v1/interact", json={"query": "Rappelle-moi de sortir les poubelles demain soir.", "session_id": "rappel-ko"},
    ).json()
    assert body["success"] is False
    assert "jeton Google absent" in body["spoken_response"]
    assert "C'est noté" not in body["spoken_response"]
