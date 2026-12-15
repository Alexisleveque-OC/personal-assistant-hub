"""Relance sur les repas (« Et demain ? ») juste après une question sur le menu : comprise sans LLM.

Seule la question sur les repas du tour précédent compte : tout autre tour efface ce contexte, et la relance doit
se réduire à une date (« et demain ? », « et ce midi ? », « et pour jeudi ? »). Le moment demandé au tour
précédent (midi, soir) est repris quand la relance n'en dit pas : « ce soir ? » puis « et demain ? » = demain soir.
"""
import re
from typing import Any, Dict, Optional

from app.core.date_resolver import resolve_date_expression
from app.core.models import IntentType, ParsedIntent

MEAL_FOLLOW_UP_KEY = "meal_follow_up"
_MEAL_MOMENTS = ("midi", "soir")
_FOLLOW_UP = re.compile(r"^(?:et\s+pour|et|pour)\s+(.+?)\s*[?!.]*$", re.IGNORECASE)


def remember_meal_question(session_ctx: Dict[str, Any], parsed: ParsedIntent) -> None:
    """À appeler après chaque tour : garde le moment d'une question sur les repas, oublie tout le reste."""
    if parsed.intent == IntentType.GET_MEAL_PLAN:
        session_ctx[MEAL_FOLLOW_UP_KEY] = {"period": parsed.parameters.get("period")}
    else:
        session_ctx.pop(MEAL_FOLLOW_UP_KEY, None)


def parse_meal_follow_up(query: str, session_ctx: Dict[str, Any]) -> Optional[ParsedIntent]:
    """Intention « menu de ce jour-là » si la phrase est une relance datée d'une question sur les repas ; sinon None."""
    previous = session_ctx.get(MEAL_FOLLOW_UP_KEY)
    match = _FOLLOW_UP.match(query.strip())
    if previous is None or match is None:
        return None
    resolved = resolve_date_expression(match.group(1))
    if resolved.target_date is None or re.sub(r"[\s?!.,]+", "", resolved.cleaned_query):
        return None  # autre chose qu'une date : la relance n'est pas une simple question de menu
    period = resolved.period
    if period not in _MEAL_MOMENTS and previous.get("period") in _MEAL_MOMENTS:
        period = previous["period"]
    params: Dict[str, Any] = {"period": period, "target_date": resolved.date_str, "follow_up": True}
    if resolved.day_name:
        params["day_name"] = resolved.day_name
    return ParsedIntent(intent=IntentType.GET_MEAL_PLAN, confidence=0.9, parameters=params, raw_query=query)
