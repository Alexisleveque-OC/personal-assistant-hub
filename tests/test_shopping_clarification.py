"""Article au rayon inconnu via /interact : question, réponse enregistrée dans Ingredients_Rayons (Phase 6.8).

Même comportement en mode legacy et en mode agent (voie rapide « ajoute X ») : la réponse est traitée par le code,
sans LLM. Classeur simulé en mémoire (données fictives).
"""
from datetime import date
from typing import List, Sequence

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.connectors.sheets.meals_connector import MealsShoppingConnector
from app.connectors.sqlite.sport_connector import SqlSportConnector
from app.core.agent.factory import set_agent_llm
from app.core.dependencies import set_meals_connector, set_sport_connector
from app.core.llm.rayon_suggester import set_rayon_suggester
from app.core.session_manager import get_session_manager
from app.main import app
from tests.agent_fakes import ScriptedLLM, call_turn, text_turn
from tests.meals_fakes import MealsSheetState, build_meals_spreadsheet, waiting_rows


class FakeSuggester:
    def __init__(self, suggestions: Sequence[str] = ("Entretien", "Épicerie")) -> None:
        self.suggestions = list(suggestions)

    async def __call__(self, article: str, rayons: Sequence[str]) -> List[str]:
        return list(self.suggestions)


@pytest.fixture(params=["legacy", "agent"])
def mode(request, monkeypatch, isolate_sqlite_database):
    monkeypatch.setattr(settings, "nlu_mode", request.param)
    set_sport_connector(SqlSportConnector(db_manager=isolate_sqlite_database))
    set_agent_llm(ScriptedLLM([]))  # la voie rapide et la réponse au rayon ne doivent jamais appeler l'agent
    set_rayon_suggester(FakeSuggester())
    yield request.param
    get_session_manager().clear_all()  # question en attente : ne doit pas fuir vers le test suivant
    set_sport_connector(None)
    set_agent_llm(None)


@pytest.fixture
def sheet():
    sheet = build_meals_spreadsheet(MealsSheetState(today=date.today(), waiting=[("Pain", False)]))
    set_meals_connector(MealsShoppingConnector(spreadsheet=sheet))
    return sheet


def _ask(query: str, session_id: str = "rayon-test") -> dict:
    resp = TestClient(app).post("/api/v1/interact", json={"query": query, "session_id": session_id})
    assert resp.status_code == 200, resp.text
    return resp.json()


def _ingredient_rows(sheet):
    return [tuple(row) for row in sheet.worksheet("Ingredients_Rayons").get_all_values()[1:]]


def test_known_article_is_added_without_question(mode, sheet):
    body = _ask("Ajoute du lait")

    assert waiting_rows(sheet)[-1] == ("Lait", False)
    assert "?" not in body["spoken_response"]


def test_unknown_article_triggers_a_question_with_two_rayons_and_nothing_is_added(mode, sheet):
    body = _ask("Ajoute du papier cadeau")

    assert body["spoken_response"] == (
        "Je ne connais pas encore le rayon de « Papier cadeau » : je le range en Entretien ou en Épicerie ?"
    )
    assert body["data"]["rayon_question"]["article"] == "Papier cadeau"
    assert waiting_rows(sheet) == [("Pain", False)]


def test_open_question_when_no_rayon_can_be_suggested(mode, sheet):
    set_rayon_suggester(FakeSuggester([]))

    body = _ask("Ajoute du papier cadeau")

    assert body["spoken_response"].endswith("dans quel rayon je le range ?")


def test_known_articles_are_added_and_the_unknown_one_is_asked(mode, sheet):
    body = _ask("Ajoute du lait et du papier cadeau")

    assert waiting_rows(sheet)[-1] == ("Lait", False)
    assert "Lait" in body["spoken_response"] and "« Papier cadeau »" in body["spoken_response"]


def test_chosen_rayon_is_saved_and_never_asked_again(mode, sheet):
    _ask("Ajoute du papier cadeau")

    body = _ask("En entretien")

    assert body["intent"]["intent"] == "choose_rayon"
    assert "Entretien" in body["spoken_response"]
    assert _ingredient_rows(sheet)[-1] == ("Papier cadeau", "Entretien")
    assert waiting_rows(sheet)[-1] == ("Papier cadeau", False)
    assert len(body["data"]["items"]) == 1  # toast « article(s) ajouté(s) »

    again = _ask("Ajoute du papier cadeau", session_id="rayon-autre-session")
    assert "?" not in again["spoken_response"]


def test_divers_reply_is_saved_as_divers(mode, sheet):
    _ask("Ajoute du papier cadeau")

    _ask("Laisse en divers")

    assert _ingredient_rows(sheet)[-1] == ("Papier cadeau", "Divers")


def test_cancel_reply_adds_and_saves_nothing(mode, sheet):
    rows_before = _ingredient_rows(sheet)
    _ask("Ajoute du papier cadeau")

    body = _ask("Non annule")

    assert body["spoken_response"] == "D'accord, je n'ajoute pas Papier cadeau."
    assert _ingredient_rows(sheet) == rows_before
    assert waiting_rows(sheet) == [("Pain", False)]


REPEATED = "Et « Papier cadeau », je le range en Entretien ou en Épicerie ?"


def test_new_request_is_handled_first_then_the_question_is_asked_again(mode, sheet):
    rows_before = _ingredient_rows(sheet)
    _ask("Ajoute du papier cadeau")

    body = _ask("Donne-moi la liste de courses")

    assert body["intent"]["intent"] == "get_shopping_list"
    assert body["spoken_response"].endswith(REPEATED) and not body["spoken_response"].startswith("Et ")
    assert body["data"]["rayon_question"]["article"] == "Papier cadeau"
    assert waiting_rows(sheet) == [("Pain", False)] and _ingredient_rows(sheet) == rows_before  # rien n'est ajouté

    _ask("En entretien")
    assert _ingredient_rows(sheet)[-1] == ("Papier cadeau", "Entretien")
    assert waiting_rows(sheet)[-1] == ("Papier cadeau", False)


def test_question_ignored_twice_sets_the_article_aside_instead_of_nagging(mode, sheet):
    _ask("Ajoute du papier cadeau")
    _ask("Donne-moi la liste de courses")

    body = _ask("Donne-moi la liste de courses")

    assert body["spoken_response"].startswith(
        "J'ai ajouté Papier cadeau, son rayon sera à trier plus tard dans votre sheet. "
    )
    assert REPEATED not in body["spoken_response"]
    assert _ingredient_rows(sheet)[-1] == ("Papier cadeau", "")
    assert "rayon_question" not in get_session_manager().get_session("rayon-test")


def test_another_unknown_article_is_asked_first_and_the_old_one_waits(mode, sheet):
    _ask("Ajoute du papier cadeau")

    body = _ask("Ajoute des bougies")

    assert "« Bougies »" in body["spoken_response"] and "Papier cadeau" not in body["spoken_response"]
    assert body["data"]["rayon_question"]["queue"] == ["Papier cadeau"]
    assert "« Papier cadeau »" in _ask("Épicerie")["spoken_response"]
    _ask("Entretien")
    assert waiting_rows(sheet)[-2:] == [("Bougies", False), ("Papier cadeau", False)]


def test_not_knowing_the_rayon_sets_the_article_aside(mode, sheet):
    _ask("Ajoute du papier cadeau")

    body = _ask("Euh je sais pas")

    assert body["spoken_response"] == "J'ai ajouté Papier cadeau, son rayon sera à trier plus tard dans votre sheet."
    assert "rayon_question" not in get_session_manager().get_session("rayon-test")


def test_queued_unknown_articles_are_asked_one_after_the_other(mode, sheet):
    _ask("Ajoute du papier cadeau et des bougies")

    body = _ask("Le premier")

    assert body["spoken_response"].endswith("Je ne connais pas encore le rayon de « Bougies » : je le range en Entretien ou en Épicerie ?")
    _ask("Épicerie")
    assert _ingredient_rows(sheet)[-2:] == [("Papier cadeau", "Entretien"), ("Bougies", "Épicerie")]


def test_undo_after_the_answer_removes_the_article(mode, sheet):
    rows_before = _ingredient_rows(sheet)
    _ask("Ajoute du papier cadeau")
    _ask("En entretien")

    _ask("annule ça")

    assert waiting_rows(sheet) == [("Pain", False)]
    if mode == "agent":  # annulation exacte par le journal : le rayon appris est aussi oublié
        assert _ingredient_rows(sheet) == rows_before


# --- Mode agent : la phrase sans rapport est confiée à Gemini ---------------------------------------------------

@pytest.fixture
def agent(monkeypatch, isolate_sqlite_database):
    monkeypatch.setattr(settings, "nlu_mode", "agent")
    set_sport_connector(SqlSportConnector(db_manager=isolate_sqlite_database))
    set_rayon_suggester(FakeSuggester())
    yield lambda *turns: set_agent_llm(ScriptedLLM(list(turns)))
    get_session_manager().clear_all()
    set_sport_connector(None)
    set_agent_llm(None)


def test_unrelated_sentence_is_answered_then_the_question_comes_back(agent, sheet):
    agent(text_turn("Je n'ai pas la main sur la lumière."))
    _ask("Ajoute du papier cadeau")

    body = _ask("Allume la lumière du salon")

    assert body["spoken_response"] == f"Je n'ai pas la main sur la lumière. {REPEATED}"
    assert waiting_rows(sheet) == [("Pain", False)]


def test_question_waits_while_otis_asks_something_else(agent, sheet):
    """Deux questions à la fois : « non » répondrait à la mauvaise. Celle du rayon revient après."""
    agent(text_turn("Quel jour ?"), text_turn("D'accord, on laisse."))
    _ask("Ajoute du papier cadeau")

    assert _ask("Prévois-moi un footing pour bientôt")["spoken_response"] == "Quel jour ?"
    body = _ask("Non")

    assert body["spoken_response"] == f"D'accord, on laisse. {REPEATED}"
    assert waiting_rows(sheet) == [("Pain", False)]


def test_rayon_said_in_a_full_sentence_closes_the_question(agent, sheet):
    agent(call_turn({"name": "add_shopping_items", "args": {"articles": [{"nom": "Papier cadeau", "rayon": "Hygiène"}]}}))
    _ask("Ajoute du papier cadeau")

    body = _ask("Mon papier cadeau tu peux le mettre avec les trucs d'hygiène")

    assert REPEATED not in body["spoken_response"]
    assert waiting_rows(sheet) == [("Pain", False), ("Papier cadeau", False)]
    assert "rayon_question" not in get_session_manager().get_session("rayon-test")


def test_correcting_the_article_drops_the_misheard_one(agent, sheet):
    """Journal de prod : l'article mal compris était ajouté quand même."""
    agent(call_turn({"name": "add_shopping_items", "args": {"articles": [{"nom": "Lait"}]}}))
    _ask("Ajoute du papier cadeau")

    body = _ask("Non, j'ai dit du lait")

    assert body["spoken_response"] == "D'accord, je n'ajoute pas Papier cadeau. J'ai ajouté Lait à la liste de courses."
    assert waiting_rows(sheet) == [("Pain", False), ("Lait", False)]
