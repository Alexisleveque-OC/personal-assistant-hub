"""Script des sessions de développement : lecture du journal de prod avec la clé de lecture (scripts/read_dev_journal.py).

Exécuté de bout en bout contre l'application (TestClient), base SQLite temporaire, clé de lecture configurée :
le rapport Markdown reprend retours, notes « à dev » / bugs et conversations, sans rien écrire."""
import os
import tempfile

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.core.database import DatabaseManager, set_database_manager
from app.main import app
from scripts.read_dev_journal import build_report

READ_KEY = "cle-lecture-dev"


@pytest.fixture
def db(monkeypatch):
    monkeypatch.setattr(settings, "api_key", "cle-principale")
    monkeypatch.setattr(settings, "dev_read_api_key", READ_KEY)
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    database = DatabaseManager(db_path=path)
    database.init_db()
    set_database_manager(database)
    yield database
    set_database_manager(None)
    os.remove(path)


def _client() -> TestClient:
    return TestClient(app, headers={"X-API-Key": READ_KEY})


def _log(db, query, reply, success=True, error=None):
    return db.log_conversation(
        session_id="s1", raw_query=query, intent="add_shopping_item", parameters={}, spoken_response=reply,
        success=success, latency_ms=10.0, llm_model=None, error_trace=error,
    )


def test_report_lists_feedbacks_dev_notes_bugs_and_conversations(db):
    ok = _log(db, "ajoute du lait, des œufs et du pain", "J'ai ajouté lait.")
    _log(db, "et demain ?", "Je n'ai pas compris.", success=False, error="IntentUnknown")
    db.add_feedback(log_id=ok, feedback_type="correction", user_note="Il manque les œufs et le pain.")
    db.add_note(category="dev_idea", content="à dev : météo sur l'accueil")
    db.add_note(category="bug_report", content="bug : le minuteur ne sonne pas")
    db.add_note(category="thought", content="note personnelle")

    report = build_report(_client(), limit=50, failures_only=False)

    assert "## Retours (1)" in report
    assert "Il manque les œufs et le pain." in report and "ajoute du lait, des œufs et du pain" in report
    assert "## Notes « à dev » (1)" in report and "météo sur l'accueil" in report
    assert "## Bugs (1)" in report and "le minuteur ne sonne pas" in report
    assert "## Conversations (2, dont 1 en échec)" in report
    assert "IntentUnknown" in report
    assert "note personnelle" not in report  # hors périmètre de la clé
    assert db.get_feedbacks_for_log(ok)[0]["user_note"] == "Il manque les œufs et le pain."  # rien d'écrit


def test_failures_only_keeps_failed_exchanges(db):
    _log(db, "ajoute du lait", "J'ai ajouté lait.")
    _log(db, "et demain ?", "Je n'ai pas compris.", success=False)
    report = build_report(_client(), limit=50, failures_only=True)
    assert "## Conversations en échec (1)" in report
    assert "et demain ?" in report and "ajoute du lait" not in report


def test_refused_key_stops_with_a_clear_error(db, monkeypatch):
    monkeypatch.setattr(settings, "dev_read_api_key", "")
    with pytest.raises(RuntimeError, match="401"):
        build_report(_client(), limit=10, failures_only=False)
