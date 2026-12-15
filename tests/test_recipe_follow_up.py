"""Suite d'une question de menu : ingrédients du plat retenu, puis « j'ai déjà X, ajoute le reste », sans LLM."""
import pytest

from app.core.intent_parser import IntentParser
from app.core.models import IntentType
from app.handlers.fast_lane import is_fast_lane

parser = IntentParser()
CTX = {"last_recipe": "Gratin dauphinois"}


@pytest.mark.parametrize("query", [
    "Il me faut quoi comme ingrédients ?",
    "il nous faut quoi comme ingrédients",
    "Il faut quoi comme ingrédients ?",
    "Quels sont les ingrédients ?",
])
def test_ingredients_of_the_recipe_just_mentioned(query):
    parsed = parser.parse(query, context=dict(CTX))
    assert parsed.intent == IntentType.GET_RECIPE_INGREDIENTS
    assert parsed.parameters["recipe"] == "Gratin dauphinois"
    assert is_fast_lane(parsed, query)


@pytest.mark.parametrize("query, exclude", [
    ("J'ai déjà le beurre et le lait, tu peux ajouter le reste ?", "beurre et le lait"),
    ("j'ai déjà du beurre, ajoute le reste", "beurre"),
    ("J'ai déjà le beurre et le lait. Rajoute le reste à la liste de courses.", "beurre et le lait"),
    ("Ajoute le reste, j'ai déjà le beurre et le lait", "beurre et le lait"),
    ("ok j'ai pomme de terre, ajoute le reste", "pomme de terre"),
    ("Ok, j'ai les pommes de terre, tu peux ajouter le reste ?", "pommes de terre"),
])
def test_add_the_rest_except_what_i_already_have(query, exclude):
    parsed = parser.parse(query, context=dict(CTX))
    assert parsed.intent == IntentType.ADD_RECIPE_INGREDIENTS
    assert parsed.parameters["recipe"] == "Gratin dauphinois"
    assert parsed.parameters["exclude"] == exclude
    assert is_fast_lane(parsed, query)


def test_without_a_recipe_in_context_the_agent_decides():
    query = "J'ai déjà le beurre et le lait, tu peux ajouter le reste ?"
    parsed = parser.parse(query, context={})
    assert not is_fast_lane(parsed, query)


def test_named_recipe_requests_keep_their_current_route():
    """Hors relance contextuelle, les demandes de recettes restent à l'agent en mode agent (comportement inchangé)."""
    query = "Quels sont les ingrédients pour le risotto de quinoa ?"
    parsed = parser.parse(query, context=dict(CTX))
    assert parsed.intent == IntentType.GET_RECIPE_INGREDIENTS
    assert not is_fast_lane(parsed, query)
