"""Clé de lecture développeur (`DEV_READ_API_KEY`, accord d'Alexis le 17/12).

Elle permet aux sessions de développement de lire en prod, et seulement lire : le journal des conversations
(feuille « Journal & feedback »), les retours laissés sur les échanges et les notes « à dev » / bugs du second cerveau.
Toute autre route, et toute écriture, est refusée (403). La clé principale (`API_KEY`) garde tous ses droits.
"""
import os
import tempfile

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.core.database import DatabaseManager, set_database_manager
from app.main import app

MAIN_KEY = "cle-principale"
READ_KEY = "cle-lecture-dev"
READ = {"X-API-Key": READ_KEY}
MAIN = {"X-API-Key": MAIN_KEY}

client = TestClient(app)


@pytest.fixture
def db(monkeypatch):
    monkeypatch.setattr(settings, "api_key", MAIN_KEY)
    monkeypatch.setattr(settings, "dev_read_api_key", READ_KEY)
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    database = DatabaseManager(db_path=path)
    database.init_db()
    set_database_manager(database)
    yield database
    set_database_manager(None)
    os.remove(path)


def _exchange(db, query="ajoute du lait, des œufs et du pain", reply="J'ai ajouté lait.") -> int:
    return db.log_conversation(
        session_id="s1", raw_query=query, intent="add_shopping_item", parameters={"item": "lait"},
        spoken_response=reply, success=True, latency_ms=12.0, llm_model=None, error_trace=None,
    )


# ---------- Ce que la clé de lecture ouvre ----------

def test_read_key_lists_the_conversation_journal(db):
    _exchange(db)
    res = client.get("/api/v1/system/conversation-logs?limit=10", headers=READ)
    assert res.status_code == 200
    assert [item["raw_query"] for item in res.json()["items"]] == ["ajoute du lait, des œufs et du pain"]


def test_read_key_reads_one_exchange_with_its_feedbacks(db):
    log_id = _exchange(db)
    db.add_feedback(log_id=log_id, feedback_type="correction", user_note="Il manque les œufs et le pain.")
    res = client.get(f"/api/v1/system/conversation-logs/{log_id}", headers=READ)
    assert res.status_code == 200
    assert [fb["user_note"] for fb in res.json()["feedbacks"]] == ["Il manque les œufs et le pain."]


def test_read_key_lists_every_feedback_with_its_exchange_most_recent_first(db):
    first = _exchange(db, query="et demain ?", reply="Demain midi : rien de prévu.")
    second = _exchange(db)
    db.add_feedback(log_id=first, feedback_type="negative", user_note="Je parlais du soir.")
    db.add_feedback(log_id=second, feedback_type="correction", user_note="Il manque les œufs et le pain.")
    res = client.get("/api/v1/system/conversation-feedbacks?limit=10", headers=READ)
    assert res.status_code == 200
    body = res.json()
    assert body["total"] == 2
    assert [(fb["user_note"], fb["log"]["raw_query"], fb["log"]["spoken_response"]) for fb in body["items"]] == [
        ("Il manque les œufs et le pain.", "ajoute du lait, des œufs et du pain", "J'ai ajouté lait."),
        ("Je parlais du soir.", "et demain ?", "Demain midi : rien de prévu."),
    ]
    assert body["items"][0]["feedback_type"] == "correction" and body["items"][0]["created_at"]


@pytest.mark.parametrize("category", ["dev_idea", "bug_report"])
def test_read_key_reads_dev_ideas_and_bug_notes(db, category):
    db.add_note(category=category, content="à dev : afficher la météo sur l'accueil")
    res = client.get(f"/api/v1/second-brain/notes?category={category}", headers=READ)
    assert res.status_code == 200
    assert [note["content"] for note in res.json()["items"]] == ["à dev : afficher la météo sur l'accueil"]


# ---------- Ce qu'elle refuse ----------

@pytest.mark.parametrize("path", [
    "/api/v1/second-brain/notes?category=thought",  # notes personnelles
    "/api/v1/second-brain/notes",  # toutes catégories
    "/api/v1/second-brain/notes?category=dev_idea&category=thought",
    "/api/v1/system/learnings",
    "/api/v1/system/expert-usage",
    "/api/v1/meals/week",
    "/api/v1/budget/overview",
])
def test_read_key_cannot_read_anything_else(db, path):
    res = client.get(path, headers=READ)
    assert res.status_code == 403
    assert "lecture développeur" in res.json()["detail"]


def test_read_key_cannot_write_a_feedback(db):
    log_id = _exchange(db)
    res = client.post(f"/api/v1/system/conversation-logs/{log_id}/feedback",
                      json={"feedback_type": "positive"}, headers=READ)
    assert res.status_code == 403
    assert db.get_feedbacks_for_log(log_id) == []


def test_read_key_cannot_talk_to_otis(db):
    res = client.post("/api/v1/interact", json={"query": "ajoute du lait"}, headers=READ)
    assert res.status_code == 403
    assert client.get("/api/v1/system/conversation-logs", headers=MAIN).json()["total"] == 0


# ---------- Sans clé de lecture configurée, et clé principale ----------

def test_without_a_configured_read_key_its_value_is_just_a_wrong_key(db, monkeypatch):
    monkeypatch.setattr(settings, "dev_read_api_key", "")
    assert client.get("/api/v1/system/conversation-logs", headers=READ).status_code == 401
    assert client.get("/api/v1/system/conversation-logs", headers={"X-API-Key": ""}).status_code == 401


def test_main_key_keeps_every_right(db):
    log_id = _exchange(db)
    assert client.get("/api/v1/second-brain/notes?category=thought", headers=MAIN).status_code == 200
    res = client.post(f"/api/v1/system/conversation-logs/{log_id}/feedback",
                      json={"feedback_type": "positive"}, headers=MAIN)
    assert res.status_code == 201
    assert client.get("/api/v1/system/conversation-feedbacks", headers=MAIN).json()["total"] == 1
