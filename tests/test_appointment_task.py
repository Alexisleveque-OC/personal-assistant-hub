"""Rendez-vous dicté avec jour et heure (« planifie un entretien d'embauche avec vous, lundi à 10 h ») : tâche Google
Tasks + événement Agenda, sans LLM. Tout ce qui demande un choix reste à l'agent."""
from datetime import date, time
import re

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.core.dependencies import set_task_events_connector, set_tasks_connector
from app.core.intent_parser import IntentParser
from app.core.models import IntentType
from app.handlers.fast_lane import is_fast_lane
from app.handlers.task_handler import parse_simple_reminder
from app.main import app
from tests.tasks_fakes import FakeTaskEvents, FakeWritableTasks

TODAY = date(2026, 12, 15)  # mardi
MONDAY = date(2026, 12, 21)
DEMO = "Planifie un entretien d'embauche avec vous, lundi à 10 h."


@pytest.mark.parametrize("query, titre, echeance, heure", [
    (DEMO, "Entretien d'embauche avec vous", MONDAY, time(10)),
    ("planifie un entretien d'embauche avec vous lundi à 10h", "Entretien d'embauche avec vous", MONDAY, time(10)),
    ("Otis, programme un rendez-vous chez le dentiste demain à 14h30", "Rendez-vous chez le dentiste",
     date(2026, 12, 16), time(14, 30)),
    ("Prévois une réunion avec Paul vendredi à 9 heures", "Réunion avec Paul", date(2026, 12, 18), time(9)),
])
def test_appointments_with_day_and_hour(query, titre, echeance, heure):
    task = parse_simple_reminder(query, today=TODAY)
    assert task is not None
    assert (task.titre, task.echeance, task.heure) == (titre, echeance, heure)


@pytest.mark.parametrize("query", [
    "Planifie un entretien d'embauche lundi",  # pas d'heure : l'agent demande
    "Planifie un entretien d'embauche à 10 h",  # pas de jour
    "Planifie un rendez-vous chez le dentiste lundi à 10 h et rappelle-moi la veille",  # rappel en plus
    "Planifie un rendez-vous tous les lundis à 10 h",  # récurrence
    "Planifie un fractionné lundi à 18 h",  # sport, pas un rendez-vous
])
def test_anything_else_is_left_to_the_agent(query):
    assert parse_simple_reminder(query, today=TODAY) is None


def test_demo_phrase_is_a_task_on_the_fast_lane():
    parsed = IntentParser().parse(DEMO)
    assert parsed.intent == IntentType.ADD_TASK
    assert is_fast_lane(parsed, DEMO)


@pytest.fixture
def tasks(isolate_sqlite_database, monkeypatch):
    monkeypatch.setattr(settings, "nlu_mode", "agent")
    fake, events = FakeWritableTasks(), FakeTaskEvents()
    set_tasks_connector(fake)
    set_task_events_connector(events)
    yield fake, events
    set_tasks_connector(None, error="Google Tasks désactivé")
    set_task_events_connector(None, error="Agenda des tâches désactivé")


def test_job_interview_written_with_its_calendar_event_and_a_joke(tasks):
    fake, events = tasks
    body = TestClient(app).post("/api/v1/interact", json={"query": DEMO, "session_id": "entretien"}).json()
    [task] = fake.tasks.values()
    assert task.titre == "Entretien d'embauche avec vous"
    assert len(events.events) == 1
    spoken = body["spoken_response"]
    # Le dimanche, lundi est dit « demain (lundi 21/12) » : le test ne dépend pas du jour où il tourne.
    assert re.match(r"C'est noté : entretien d'embauche avec vous, (?:demain \()?lundi", spoken), spoken
    assert "à 10 h, dans ton agenda." in spoken
    assert spoken.endswith("Je m'occupe du café, tu t'occupes de les convaincre."), spoken


def test_other_appointments_get_no_joke(tasks):
    body = TestClient(app).post(
        "/api/v1/interact", json={"query": "Programme un rendez-vous chez le dentiste demain à 14h30", "session_id": "rdv"},
    ).json()
    spoken = body["spoken_response"]
    assert spoken.startswith("C'est noté : rendez-vous chez le dentiste, demain"), spoken
    assert "à 14 h 30, dans ton agenda." in spoken
    assert "café" not in spoken
