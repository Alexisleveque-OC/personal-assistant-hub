"""Compréhension déterministe des phrases de la démo et de leurs variantes vocales plausibles."""
import pytest

from app.core.intent_parser import IntentParser, strip_wake_word
from app.core.models import IntentType
from app.handlers.fast_lane import is_fast_lane

parser = IntentParser()


@pytest.mark.parametrize("spoken, expected", [
    ("Otis, ajoute du lait à la liste de courses.", "ajoute du lait à la liste de courses."),
    ("otis ajoute du lait", "ajoute du lait"),
    ("Dis Otis, qu'est-ce qu'on mange ce soir ?", "qu'est-ce qu'on mange ce soir ?"),
    ("Merci Otis", "Merci Otis"),  # « Otis » en fin de phrase : inchangé
    ("Otis", "Otis"),  # rien après le prénom : rien à retirer
])
def test_leading_wake_word_is_removed(spoken, expected):
    assert strip_wake_word(spoken) == expected


def test_wake_word_does_not_hide_the_command():
    parsed = parser.parse("Otis, ajoute du lait et des œufs à la liste de courses.")
    assert parsed.intent == IntentType.ADD_SHOPPING_ITEM
    assert parsed.parameters["items"] == ["lait", "œufs"]


@pytest.mark.parametrize("phrase", [
    "Ajoute du lait et des œufs à la liste de courses.",
    "Ajoute du lait et des œufs à ma liste de courses.",
    "ajoute du lait et des oeufs dans ma liste de courses",
])
def test_two_items_extracted(phrase):
    parsed = parser.parse(phrase)
    assert parsed.intent == IntentType.ADD_SHOPPING_ITEM
    assert [item.lower() for item in parsed.parameters["items"]] in (["lait", "œufs"], ["lait", "oeufs"])


def test_wake_word_comma_is_not_a_second_action():
    phrase = "Otis, ajoute du lait et des œufs à la liste de courses."
    assert is_fast_lane(parser.parse(phrase), phrase)
