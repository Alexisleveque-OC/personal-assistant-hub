"""Relance sur les repas (« Et demain ? ») juste après une question sur le menu : comprise sans LLM."""
from datetime import date, timedelta

import pytest

from app.core.models import IntentType, ParsedIntent
from app.handlers.fast_lane import is_fast_lane
from app.handlers.meal_follow_up import MEAL_FOLLOW_UP_KEY, parse_meal_follow_up, remember_meal_question


def _meal_question(period: str) -> ParsedIntent:
    return ParsedIntent(intent=IntentType.GET_MEAL_PLAN, confidence=0.95, parameters={"period": period}, raw_query="")


def _after(period: str) -> dict:
    ctx: dict = {}
    remember_meal_question(ctx, _meal_question(period))
    return ctx


def test_and_tomorrow_keeps_the_moment_of_the_previous_question():
    parsed = parse_meal_follow_up("Et demain ?", _after("soir"))
    tomorrow = date.today() + timedelta(days=1)
    assert parsed is not None and parsed.intent == IntentType.GET_MEAL_PLAN
    assert parsed.parameters["period"] == "soir"
    assert parsed.parameters["target_date"] == tomorrow.strftime("%d/%m/%Y")
    assert parsed.parameters["follow_up"] is True


@pytest.mark.parametrize("query, period, offset", [
    ("Et ce midi ?", "midi", 0),
    ("et demain midi", "midi", 1),
    ("Et pour demain ?", "soir", 1),
])
def test_moment_said_in_the_follow_up_wins(query, period, offset):
    parsed = parse_meal_follow_up(query, _after("soir"))
    assert parsed is not None
    assert parsed.parameters["period"] == period
    assert parsed.parameters["target_date"] == (date.today() + timedelta(days=offset)).strftime("%d/%m/%Y")


def test_whole_day_question_followed_by_another_day():
    parsed = parse_meal_follow_up("Et jeudi ?", _after("jour"))
    assert parsed is not None and parsed.parameters["day_name"] == "Jeudi"


@pytest.mark.parametrize("query", ["Et demain ?", "Et ce midi ?"])
def test_no_follow_up_without_a_meal_question_just_before(query):
    assert parse_meal_follow_up(query, {}) is None


@pytest.mark.parametrize("query", ["Et ajoute du pain", "Et demain j'ai du sport ?", "Demain", "Et toi ?"])
def test_only_a_bare_date_is_a_follow_up(query):
    assert parse_meal_follow_up(query, _after("soir")) is None


def test_any_other_turn_forgets_the_meal_question():
    ctx = _after("soir")
    remember_meal_question(ctx, ParsedIntent(intent=IntentType.AGENT, confidence=1.0, parameters={}, raw_query=""))
    assert MEAL_FOLLOW_UP_KEY not in ctx
    assert parse_meal_follow_up("Et demain ?", ctx) is None


def test_follow_up_stays_on_the_fast_lane():
    parsed = parse_meal_follow_up("Et demain ?", _after("soir"))
    assert is_fast_lane(parsed, "Et demain ?")
