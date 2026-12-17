"""Passage de Gemini à l'expert Claude : outils de l'expert, limite d'appels de Gemini, règles de passage de main,
modèle journalisé (retours du journal de prod de décembre 2026)."""
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.connectors.sqlite.sport_connector import SqlSportConnector
from app.core.agent.factory import EXPERT_TOOL_NAMES, set_agent_llm, set_expert_llm
from app.core.agent.tools.escalation_tools import ESCALATION_TOOL_NAME, escalation_tool_definitions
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
    set_agent_llm(ScriptedLLM([call_turn({"name": ESCALATION_TOOL_NAME, "args": {"question": "Avis sur ma semaine"}})]))
    set_expert_llm(ScriptedExpertLLM([
        expert_text("Je ramènerais samedi à 7 km. Tu veux que je modifie la sortie longue ?"),
        tool_turn({"id": "u1", "name": "update_sport_session",
                   "input": {"session_id": session_id, "changes": {"distance_km": 7}}}),
        expert_text("C'est fait : la sortie longue de samedi passe à 7 km."),
    ]))
    client = TestClient(app)

    _ask(client, "Tu en penses quoi de ma semaine de sport ?")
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
    trompe d'outil (planifier une date passée), puis enregistre : 5 appels, sans passer la main à l'expert (au-delà de
    4 appels, la limite d'avant)."""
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


def test_handover_rules_keep_meal_ideas_missing_details_and_multi_step_actions_on_gemini():
    rules = escalation_tool_definitions()[0].description
    # 05/12 : « propose-moi des idées de repas » → list_recipes, sauf plat explicitement demandé hors du carnet
    assert "list_recipes" in rules and "hors de son carnet" in rules
    # 28/11 : revenu dit sans montant → Gemini pose lui-même la question
    assert "information manquante" in rules
    # 10/12 : recopier une séance → enchaînement d'outils que Gemini sait faire
    assert "plusieurs outils" in rules
