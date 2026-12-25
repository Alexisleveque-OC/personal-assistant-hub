"""« Non, je voulais… » après une tâche mal comprise : la tâche est remplacée, jamais laissée en double (25/12)."""
from datetime import date, datetime, time, timedelta

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.connectors.calendar.calendar_connector import CalendarError
from app.connectors.sqlite.sport_connector import SqlSportConnector
from app.connectors.tasks.models import TaskItem
from app.core.agent.factory import set_agent_llm
from app.core.agent.tools.tasks_models import AddTaskArgs, CorrectTaskArgs
from app.core.agent.tools.tasks_tools import TasksTools
from app.core.agent.tools.tool_error import ToolError
from app.core.clock import APP_TIMEZONE, paris_today
from app.core.dependencies import set_meals_connector, set_sport_connector, set_task_events_connector, set_tasks_connector
from app.core.intent_parser import IntentParser
from app.handlers.agent_handler import routes_to_agent
from app.main import app
from tests.agent_fakes import ScriptedLLM, call_turn, text_turn
from tests.tasks_fakes import FakeTaskEvents, FakeWritableTasks

TODAY = date(2026, 11, 16)
RDV = AddTaskArgs(titre="barrage", echeance=date(2026, 12, 18), heure=time(11), rappel_minutes_avant=60)


class World:
    def __init__(self) -> None:
        self.tasks, self.events = FakeWritableTasks(), FakeTaskEvents()
        self.tools = TasksTools(
            self.tasks, today=lambda: TODAY, events=self.events,
            now=lambda: datetime(2026, 11, 16, 9, tzinfo=APP_TIMEZONE),
        )

    def correct(self, undo, **changes):
        def remove():
            self.tools.check_undo(undo)
            self.tools.apply_undo(undo)
        return self.tools.correct_task(CorrectTaskArgs(**changes), undo, remove)


def test_only_the_wrong_detail_changes():
    w = World()
    result = w.correct(w.tools.add_task(RDV).undos[0], titre="Rdv garage")
    [task] = w.tasks.tasks.values()
    assert (task.titre, task.echeance) == ("Rdv garage", date(2026, 12, 18))
    [event] = w.events.events.values()
    assert (event.task_id, event.debut.hour, event.rappel_minutes_avant) == (task.id, 11, 60)
    assert (result.action, result.remplace, result.tache.heure) == ("corrigee", "barrage", "11:00")
    assert result.undos[0].task_id == task.id  # « annule ça » vise la tâche corrigée


def test_new_day_keeps_the_hour_and_new_hour_keeps_the_day():
    w = World()
    first = w.correct(w.tools.add_task(RDV).undos[0], echeance="2026-12-19")
    w.correct(first.undos[0], heure="15:30")
    [event] = w.events.events.values()
    assert event.debut == datetime(2026, 12, 19, 15, 30, tzinfo=APP_TIMEZONE)
    assert [t.titre for t in w.tasks.tasks.values()] == ["barrage"]


def test_hour_without_day_means_today():
    w = World()
    w.correct(w.tools.add_task(AddTaskArgs(titre="Kiné")).undos[0], heure="15:30")
    assert [t.echeance for t in w.tasks.tasks.values()] == [TODAY]


def test_nothing_recent_to_correct_is_refused():
    with pytest.raises(ToolError, match="Aucune tâche"):
        World().correct(None, titre="Rdv garage")


@pytest.mark.parametrize("change", [{"terminee": True}, {"notes": "apporter l'ordonnance"}])
def test_task_changed_since_is_never_replaced(change):
    w = World()
    undo = w.tools.add_task(AddTaskArgs(titre="barrage")).undos[0]
    w.tasks.tasks[undo.task_id] = w.tasks.tasks[undo.task_id].model_copy(update=change)
    with pytest.raises(ToolError, match="modifiée"):
        w.correct(undo, titre="Rdv garage")
    assert [t.titre for t in w.tasks.tasks.values()] == ["barrage"]


def test_failed_removal_leaves_no_duplicate():
    w = World()
    undo = w.tools.add_task(RDV).undos[0]

    def remove():
        raise ToolError("Agenda en panne")

    with pytest.raises(ToolError, match="Agenda en panne"):
        w.tools.correct_task(CorrectTaskArgs(titre="Rdv garage"), undo, remove)
    assert [t.titre for t in w.tasks.tasks.values()] == ["barrage"]
    assert list(w.events.events) == [undo.task_id]


def test_failed_creation_keeps_the_original_task():
    w = World()
    undo = w.tools.add_task(RDV).undos[0]
    w.events.fail_create = "quota"
    with pytest.raises(ToolError, match="quota"):
        w.correct(undo, titre="Rdv garage")
    assert [t.titre for t in w.tasks.tasks.values()] == ["barrage"]


def test_correction_without_any_change_is_refused():
    with pytest.raises(ValueError):
        CorrectTaskArgs()


# --- Aiguillage ------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("query", [
    "Non, je voulais ajouter du pain sur la liste de courses",
    "Non, je voulais l'ajouter à la liste de courses",
    "J'ai dit du pain dans la liste de courses",
    "C'est pas ça, mets-le sur la liste de courses",
])
def test_a_correction_never_takes_the_fast_lane(monkeypatch, query):
    """La voie rapide lisait la liste de courses, sans rien corriger."""
    monkeypatch.setattr(settings, "nlu_mode", "agent")
    assert routes_to_agent(IntentParser().parse(query), query)


# --- De bout en bout (Gemini scripté) --------------------------------------------------------------------------------

@pytest.fixture
def otis(isolate_sqlite_database, monkeypatch):
    monkeypatch.setattr(settings, "nlu_mode", "agent")
    set_sport_connector(SqlSportConnector(db_manager=isolate_sqlite_database))
    tasks = FakeWritableTasks([TaskItem(id="vieille", titre="Payer la cantine")])
    set_tasks_connector(tasks)
    set_task_events_connector(FakeTaskEvents())
    client = TestClient(app)

    def ask(query, *turns):
        llm = ScriptedLLM(list(turns))
        set_agent_llm(llm)
        body = client.post("/api/v1/interact", json={"query": query, "session_id": "correction"}).json()
        return body["spoken_response"], llm

    ask.titles = lambda: [t.titre for t in tasks.tasks.values()]
    ask.db = isolate_sqlite_database
    yield ask
    set_sport_connector(None)
    set_agent_llm(None)
    set_tasks_connector(None, error="test")
    set_task_events_connector(None, error="test")


DAY = paris_today() + timedelta(days=20)
CORRECT = call_turn({"name": "correct_last_task", "args": {"titre": "Rdv garage"}})


def _add(title):
    return call_turn({"name": "add_task", "args": {"titre": title, "echeance": DAY.isoformat(), "heure": "11:00"}})


def test_no_i_meant_replaces_the_task_then_undo_removes_it(otis):
    otis("Ajoute un rendez-vous barrage dans vingt jours à 11h", _add("barrage"))

    spoken, llm = otis("Non, je voulais dire garage", CORRECT)

    assert otis.titles() == ["Payer la cantine", "Rdv garage"]
    assert spoken.startswith("C'est corrigé : « barrage » est remplacé par « Rdv garage », le ") and "11 h" in spoken
    assert len(llm.requests) == 1  # réponse directe, sans second appel Gemini
    otis("Annule ça")
    assert otis.titles() == ["Payer la cantine"]


def test_a_reminder_from_the_fast_lane_can_be_corrected(otis):
    otis("Rappelle-moi d'appeler le barrage demain")
    otis("Non, je voulais dire garage", CORRECT)
    assert otis.titles() == ["Payer la cantine", "Rdv garage"]


def test_after_an_undo_an_older_task_is_never_replaced(otis):
    otis("Ajoute une tâche : acheter le cadeau, urgent", _add("Acheter le cadeau"))
    otis("Ajoute un rendez-vous barrage dans vingt jours à 11h", _add("barrage"))
    otis("Annule ça")

    otis("Je voulais dire garage", CORRECT, text_turn("Rien à corriger."))

    assert otis.titles() == ["Payer la cantine", "Acheter le cadeau"]


def test_an_old_task_is_never_replaced(otis):
    otis("Ajoute un rendez-vous barrage dans vingt jours à 11h", _add("barrage"))
    with otis.db.get_connection() as conn:
        conn.execute("UPDATE agent_undo_batches SET created_at = datetime('now', '-11 minutes')")

    otis("Je voulais dire garage", CORRECT, text_turn("Rien à corriger."))

    assert otis.titles() == ["Payer la cantine", "barrage"]
