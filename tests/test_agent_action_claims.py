"""Otis n'annonce que ce qu'il a fait (journal de prod, 22/12) : contrôle de la réponse, mémoire des actions."""
from datetime import date

import pytest

from app.connectors.sqlite.sport_connector import SqlSportConnector
from app.core.agent.action_claims import NOTHING_DONE, claims_action, is_write_tool
from app.core.agent.action_trace import turn_actions
from app.core.agent.agent_service import AgentService, ConversationTurn
from app.core.agent.tools.sport_registry import build_sport_registry
from app.core.agent.tools.sport_tools import SportTools
from tests.agent_fakes import ScriptedLLM, call_turn, text_turn

TODAY = date(2026, 10, 19)
PLAN = {"name": "plan_sport_session", "args": {"date": "2026-10-24", "type_seance": "EF"}}


@pytest.mark.parametrize("text", [
    "C'est mis à jour : séance de samedi, 5 kilomètres.",
    "C’est noté, Tomates est ajouté au rayon Légumes.",
    "J'ai ajouté le pain à ta liste.",
    "Parfait ! J'ai bien enregistré la dépense. Autre chose ?",
    "Je l'ai supprimée de tes tâches.",
    "La séance de samedi a été modifiée.",
    "C'est noté pour le cake. Tu veux que je le planifie ?",
])
def test_detects_an_announced_action(text):
    assert claims_action(text)


@pytest.mark.parametrize("text", [
    "Oui, c'est bien moi ! Je t'écoute.",
    "C'est noté, je n'ai rien planifié pour demain midi.",
    "Veux-tu que je l'ajoute à ta liste ?",
    "Tu veux dire que j'ai ajouté le mauvais article ?",
    "Je n'ai pas ajouté le pain.",
    "Je n'ai pas d'outil pour ça, donc rien n'est ajouté.",
    "Ce soir, tu as prévu une pizza.",
    "Ton rendez-vous est prévu vendredi à 11 h 30.",
    "Le seul cake enregistré dans ton carnet est le cake aux légumes.",
    "J'ai déjà ajouté le pain tout à l'heure.",
    "J'ai trouvé la recette ! Il te faut des œufs.",
])
def test_ignores_reads_questions_and_past_actions(text):
    assert not claims_action(text)


def test_every_registered_tool_is_classified():
    reads = {"find_sport_sessions", "get_sport_session", "get_tasks", "list_recipes", "demander_expert"}
    writes = {"add_task", "undo_last_action", "set_meal", "plan_weekly_training", "forget_budget_alias", "save_note"}
    assert not any(is_write_tool(name) for name in reads)
    assert all(is_write_tool(name) for name in writes)


@pytest.fixture
def service(isolate_sqlite_database):
    def build(llm, max_llm_calls: int = 4) -> AgentService:
        tools = SportTools(SqlSportConnector(db_manager=isolate_sqlite_database), today=lambda: TODAY)
        return AgentService(llm=llm, registry=build_sport_registry(tools), sport_tools=tools, max_llm_calls=max_llm_calls)
    return build


@pytest.mark.asyncio
async def test_invented_confirmation_is_sent_back_and_the_action_is_really_done(service):
    llm = ScriptedLLM([text_turn("C'est planifié : footing samedi."), call_turn(PLAN)])

    reply = await service(llm).run("Prévois un footing samedi")

    assert [e.name for e in reply.executions] == ["plan_sport_session"] and reply.mutations
    assert reply.text == "C'est planifié : footing le samedi 24/10."
    assert reply.claim_check == "corrigee"
    correction = llm.requests[1]["contents"][-1]
    assert correction["role"] == "user" and "aucune modification" in correction["parts"][0]["text"]


@pytest.mark.asyncio
async def test_persistent_false_confirmation_is_denied_out_loud(service):
    llm = ScriptedLLM([text_turn("C'est planifié."), text_turn("C'est planifié pour samedi.")])

    reply = await service(llm).run("Prévois un footing samedi")

    assert reply.text == f"C'est planifié pour samedi. {NOTHING_DONE}"
    assert reply.claim_check == "signalee"


@pytest.mark.asyncio
async def test_last_allowed_call_is_flagged_instead_of_failing(service):
    reply = await service(ScriptedLLM([text_turn("C'est planifié.")]), max_llm_calls=1).run("Prévois un footing")
    assert reply.text.endswith(NOTHING_DONE)


@pytest.mark.asyncio
async def test_failed_tool_does_not_back_an_announcement(service):
    past = {"name": "plan_sport_session", "args": {"date": "2026-10-01", "type_seance": "EF"}}
    llm = ScriptedLLM([call_turn(past), text_turn("C'est planifié."), text_turn("Cette date est passée. Quel jour ?")])

    reply = await service(llm).run("Prévois un footing le 1er")

    assert reply.text == "Cette date est passée. Quel jour ?" and not reply.mutations


@pytest.mark.asyncio
async def test_real_action_is_never_challenged(service):
    llm = ScriptedLLM([call_turn(PLAN), text_turn("C'est planifié, et bon courage !")])
    reply = await service(llm).run("Prévois un footing samedi et souhaite-moi bon courage")
    assert reply.text == "C'est planifié, et bon courage !" and reply.claim_check is None


def test_turn_actions_from_the_journal():
    calls = [
        {"name": "get_tasks", "args": {}, "error": None},
        {"name": "add_task", "args": {"titre": "ORL"}, "error": None},
        {"name": "set_meal", "args": {"plat": "x"}, "error": "refusé"},
    ]
    assert turn_actions({"tool_calls": calls}) == ['add_task {"titre": "ORL"}', "set_meal : ÉCHEC, rien n'a changé"]
    assert turn_actions({"tool_calls": []}) == []
    assert turn_actions({"undone_action": {}}) == ["dernière action annulée"]
    assert turn_actions({"items": []}) is None  # voie rapide : pas de trace d'outils, donc rien à affirmer


@pytest.mark.asyncio
async def test_prompt_tells_what_was_really_done(service):
    llm = ScriptedLLM([text_turn("Oui.")])
    await service(llm).run("Tu l'as noté ?", history=[
        ConversationTurn(role="user", text="Note ce bug"),
        ConversationTurn(role="assistant", text="C'est noté.", actions=["save_note {}"]),
        ConversationTurn(role="user", text="Prévois samedi"),
        ConversationTurn(role="assistant", text="C'est prévu.", actions=[]),
        ConversationTurn(role="user", text="Ajoute du pain"),
        ConversationTurn(role="assistant", text="J'ai ajouté le pain."),
    ])
    prompt = llm.requests[0]["system_instruction"]
    assert "« Note ce bug » → save_note {}" in prompt
    assert "« Prévois samedi » → aucune modification" in prompt
    assert "« Ajoute du pain »" not in prompt
