"""Expert Claude en dernier recours (décision d'Alexis du 18/12/2026) : seulement sur « approfondis », jamais à
l'initiative de Gemini ni après un échec de Gemini ; outils de l'expert ; limite d'appels de Gemini ; modèle journalisé."""
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.connectors.sqlite.sport_connector import SqlSportConnector
from app.core.agent.factory import EXPERT_TOOL_NAMES, set_agent_llm, set_expert_llm
from app.core.agent.errors import AgentResponseError
from app.core.agent.tools.escalation_tools import ESCALATION_TOOL_NAME
from app.core.expert.deepen import is_deepen_request
from app.core.dependencies import set_sport_connector
from app.main import app
from tests.agent_fakes import ScriptedLLM, call_turn, text_turn
from tests.test_expert_service import ScriptedExpertLLM, text_turn as expert_text, tool_turn


@pytest.fixture
def agent_db(isolate_sqlite_database, monkeypatch):
    monkeypatch.setattr(settings, "nlu_mode", "agent")
    set_sport_connector(SqlSportConnector(db_manager=isolate_sqlite_database))
    yield isolate_sqlite_database
    set_sport_connector(None)
    set_agent_llm(None)
    set_expert_llm(None)


def _ask(client: TestClient, query: str) -> dict:
    resp = client.post("/api/v1/interact", json={"query": query, "session_id": "handover-test"})
    assert resp.status_code == 200, resp.text
    return resp.json()


def _last_log(db) -> dict:
    with db.get_connection() as conn:
        return dict(conn.execute("SELECT * FROM conversation_logs ORDER BY id DESC LIMIT 1").fetchone())


def test_expert_can_read_and_change_the_training_log_and_read_the_cookbook():
    expected = {
        "find_sport_sessions", "get_sport_session", "update_sport_session", "plan_sport_session", "log_sport_session",
        "list_recipes", "get_recipe",
    }
    assert expected <= EXPERT_TOOL_NAMES


def test_expert_answer_to_its_own_question_changes_the_session_and_is_logged_as_claude(agent_db):
    """Cas du 13/12 : l'expert propose de raccourcir la sortie longue, « oui, mets-la à 7 » lui revient."""
    saturday = (date.today() + timedelta(days=3)).isoformat()
    session_id = agent_db.add_sport_session(
        {"date": saturday, "type_seance": "Sortie longue", "statut": "Prévu", "distance_km": 9.5},
    )
    set_agent_llm(ScriptedLLM([text_turn("Ta semaine tient la route.")]))
    set_expert_llm(ScriptedExpertLLM([
        expert_text("Je ramènerais samedi à 7 km. Tu veux que je modifie la sortie longue ?"),
        tool_turn({"id": "u1", "name": "update_sport_session",
                   "input": {"session_id": session_id, "changes": {"distance_km": 7}}}),
        expert_text("C'est fait : la sortie longue de samedi passe à 7 km."),
    ]))
    client = TestClient(app)

    _ask(client, "Tu en penses quoi de ma semaine de sport ?")
    assert _ask(client, "Appronfondie")["data"]["expert"]["reason"] == "approfondir"
    body = _ask(client, "Oui, mets-la à 7")

    assert body["spoken_response"].startswith("C'est fait")
    assert agent_db.get_sport_session_by_id(session_id)["distance_km"] == 7
    assert _last_log(agent_db)["llm_model"] == "claude-sonnet-5-5"


def test_gemini_answer_is_still_logged_with_the_gemini_model(agent_db):
    gemini = ScriptedLLM([text_turn("Tu n'as rien de prévu.")])
    gemini.last_model = "gemini-3.5-flash-lite"
    set_agent_llm(gemini)
    set_expert_llm(ScriptedExpertLLM([]))

    _ask(TestClient(app), "Qu'est-ce que j'ai aujourd'hui ?")

    assert _last_log(agent_db)["llm_model"] == "gemini-3.5-flash-lite"


def test_gemini_gets_enough_calls_to_recover_from_a_tool_error_without_the_expert(agent_db):
    """Cas du 10/12 : recopier la séance de renfo de la semaine passée. Gemini cherche deux fois, lit la séance, se
    trompe d'outil (planifier une date passée), puis enregistre : 5 appels (la limite était de 4)."""
    today = date.today()
    last_week = (today - timedelta(days=7)).isoformat()
    yesterday = (today - timedelta(days=1)).isoformat()
    source_id = agent_db.add_sport_session(
        {"date": last_week, "type_seance": "Renforcement", "statut": "Réalisé", "programme": "Presse 4x10"},
    )
    find = {"name": "find_sport_sessions", "args": {"type_seance": "Renforcement"}}
    set_agent_llm(ScriptedLLM([
        call_turn(find),
        call_turn(find),
        call_turn({"name": "get_sport_session", "args": {"session_id": source_id}}),
        call_turn({"name": "plan_sport_session",
                   "args": {"date": yesterday, "type_seance": "Renforcement", "programme": "Presse 4x10"}}),
        call_turn({"name": "log_sport_session",
                   "args": {"date": yesterday, "type_seance": "Renforcement", "programme": "Presse 4x10"}}),
    ]))
    claude = ScriptedExpertLLM([])
    set_expert_llm(claude)

    body = _ask(TestClient(app), "Recopie ma séance de renfo de la semaine dernière à hier")

    assert body["data"]["level"] == "agent"
    assert claude.requests == []
    assert agent_db.get_sport_session_by_date(yesterday)["programme"] == "Presse 4x10"


@pytest.mark.parametrize("query", [
    "Approfondis", "approfondir", "Appronfondie", "Otis, approfondis stp", "Tu peux approfondir ?",
    "Approfondis la question du genou",
])
def test_deepen_request_is_recognized_without_llm(query):
    assert is_deepen_request(query)


@pytest.mark.parametrize("query", ["Ajoute des fonds de tarte", "Note : approfondir le sujet des impôts plus tard"])
def test_other_requests_are_not_deepen_requests(query):
    assert not is_deepen_request(query)


def test_gemini_is_never_offered_the_handover_to_the_expert(agent_db):
    gemini = ScriptedLLM([text_turn("Relève la référence sur la plaque.")])
    set_agent_llm(gemini)
    claude = ScriptedExpertLLM([])
    set_expert_llm(claude)

    body = _ask(TestClient(app), "Comment changer la porte de mon frigo ?")

    assert body["data"]["level"] == "agent"
    assert ESCALATION_TOOL_NAME not in {t["name"] for t in gemini.requests[0]["tools"]}
    assert claude.requests == []


def test_gemini_failure_is_not_handed_to_the_expert_and_suggests_deepening(agent_db):
    set_agent_llm(ScriptedLLM([AgentResponseError("Réponse vide de Gemini (finishReason=STOP).")]))
    claude = ScriptedExpertLLM([])
    set_expert_llm(claude)

    body = _ask(TestClient(app), "Une question difficile")

    assert claude.requests == []
    assert "approfondis" in body["spoken_response"]


def test_deepen_after_a_gemini_answer_goes_to_the_expert_with_the_history(agent_db):
    gemini = ScriptedLLM([text_turn("Change la charnière.")])
    set_agent_llm(gemini)
    claude = ScriptedExpertLLM([expert_text("1. Relève la référence. 2. …")])
    set_expert_llm(claude)
    client = TestClient(app)

    _ask(client, "Comment changer la porte de mon frigo ?")
    body = _ask(client, "Approfondis")

    assert body["data"]["expert"]["reason"] == "approfondir"
    assert len(gemini.requests) == 1
    messages = claude.requests[0]["messages"]
    assert {"role": "user", "content": "Comment changer la porte de mon frigo ?"} in messages
    assert messages[-1]["content"] == "Approfondis"
    assert _last_log(agent_db)["llm_model"] == "claude-sonnet-5-5"


def test_deepen_without_expert_configured_stays_on_gemini(agent_db):
    set_agent_llm(ScriptedLLM([text_turn("Je détaille : …")]))

    body = _ask(TestClient(app), "Approfondis")

    assert body["data"]["level"] == "agent"
