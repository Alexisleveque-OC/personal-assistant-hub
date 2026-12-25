"""Planning de la semaine : un jour refusé (« je ne peux pas courir lundi ») est garanti par l'application.

Vrai Gemini, 25/12 : le coach plaçait encore une course le lundi 1 fois sur 5. Sa réponse n'autorisait que lundi, mardi,
jeudi et samedi : il ne pouvait pas proposer un autre jour.
"""
import json
from datetime import date, timedelta
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest

from app.connectors.sheets.sport_models import SportPlannedSessionProposal, SportSessionType, SportWeeklyPlanProposal
from app.connectors.sqlite.sport_connector import SqlSportConnector
from app.core.agent.tool_registry import ToolRegistry
from app.core.agent.tools.sport_planning import WeeklyPlanningTool, weekly_planning_tool_definitions
from app.core.agent.tools.sport_tools import SportTools
from app.core.sport_coach_service import GEMINI_WEEKLY_PLAN_SCHEMA, SportCoachService
from app.core.sport_day_limits import DayLimits

TODAY = date(2026, 12, 25)  # vendredi
MONDAY = date(2026, 12, 28)
USUAL_WEEK = (("Lundi", 0, "Fractionné"), ("Mardi", 1, "Renforcement"), ("Jeudi", 3, "EF"), ("Samedi", 5, "Sortie Longue"))


def _proposal(*sessions) -> SportWeeklyPlanProposal:
    return SportWeeklyPlanProposal(
        semaine=53, annee=2026, analyse_historique="ok", km_effort_total_prevu=18.0, plafond_recommande=19.0,
        conseil_blessure_periostite="Sol souple", spoken_summary="Voilà",
        seances=[SportPlannedSessionProposal(
            jour=name, date_seance=MONDAY + timedelta(days=offset), type_seance=kind, duree_minutes=35, programme=f"P {kind}",
        ) for name, offset, kind in sessions],
    )


class StubbornCoach:
    """Coach qui ignore les jours refusés, comme le vrai de temps en temps."""

    def __init__(self, *sessions) -> None:
        self.proposal, self.limits = _proposal(*sessions), None

    async def plan_weekly_training(self, query="", target_week=None, target_year=None, limits=DayLimits()):
        self.limits = limits
        return self.proposal


@pytest.fixture
def db(isolate_sqlite_database):
    return isolate_sqlite_database


async def _plan(db, coach, today=TODAY, **args):
    tools = SportTools(SqlSportConnector(db_manager=db), today=lambda: today)
    registry = ToolRegistry(weekly_planning_tool_definitions(WeeklyPlanningTool(tools, coach)))
    execution = await registry.execute("plan_weekly_training", {"semaine": "prochaine", **args})
    assert execution.error is None, execution.error
    return execution.response


def _days(response):
    return {s["jour"]: s["type_seance"] for s in response["created"]}


@pytest.mark.asyncio
async def test_run_on_a_refused_day_is_moved_away_from_the_long_run(db):
    coach = StubbornCoach(*USUAL_WEEK)
    response = await _plan(db, coach, jours_sans_course=["lundi"])
    assert _days(response) == {"mercredi": "Fractionné", "mardi": "Renforcement", "jeudi": "EF", "samedi": "Sortie Longue"}
    assert "Fractionné mercredi 30/12" in response["a_annoncer"] and "lundi" not in response["a_annoncer"]
    assert response["skipped"] == []
    assert coach.limits == DayLimits(no_run={0})


@pytest.mark.asyncio
async def test_strength_training_stays_on_a_day_without_running(db):
    response = await _plan(db, StubbornCoach(*USUAL_WEEK), jours_sans_course=["mardi"])
    assert _days(response)["mardi"] == "Renforcement"


@pytest.mark.asyncio
async def test_unavailable_day_receives_no_session_at_all(db):
    response = await _plan(db, StubbornCoach(*USUAL_WEEK), jours_indisponibles=["mardi", "jeudi"])
    assert len(response["created"]) == 4
    assert not {"mardi", "jeudi"} & set(_days(response))


@pytest.mark.asyncio
async def test_moved_session_never_lands_on_a_busy_day(db):
    busy = db.add_sport_session({"date": "2026-12-30", "type_seance": "EF", "statut": "Prévu"})
    response = await _plan(db, StubbornCoach(*USUAL_WEEK), jours_sans_course=["lundi"])
    assert "mercredi" not in _days(response) and len(response["created"]) == 4
    assert db.get_sport_session_by_id(busy)["type_seance"] == "EF"


@pytest.mark.asyncio
async def test_without_any_free_day_the_session_is_dropped_and_said(db):
    others = ["mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
    response = await _plan(db, StubbornCoach(("Lundi", 0, "EF")), jours_sans_course=["lundi", *others])
    assert response["created"] == []
    assert "EF lundi 28/12 (jour refusé, aucun autre jour libre)" in response["a_annoncer"]


@pytest.mark.asyncio
async def test_current_week_never_moves_a_session_to_the_past(db):
    coach = StubbornCoach(("Samedi", 5, "Sortie Longue"))
    response = await _plan(db, coach, today=MONDAY + timedelta(days=4), semaine="en_cours", jours_sans_course=["samedi"])
    assert set(_days(response)) <= {"vendredi", "dimanche"} and len(response["created"]) == 1


@pytest.mark.asyncio
async def test_unknown_day_is_refused(db):
    tools = SportTools(SqlSportConnector(db_manager=db), today=lambda: TODAY)
    registry = ToolRegistry(weekly_planning_tool_definitions(WeeklyPlanningTool(tools, StubbornCoach())))
    assert (await registry.execute("plan_weekly_training", {"jours_sans_course": ["lundredi"]})).error


# --- Ce que reçoit le coach ---------------------------------------------------------------------------------------

async def _coach_payload(monkeypatch, limits) -> dict:
    sent = {}

    async def post(self, url, headers=None, json=None):
        sent.update(json)
        return httpx.Response(200, request=httpx.Request("POST", url), json={
            "candidates": [{"content": {"parts": [{"text": _proposal(*USUAL_WEEK).model_dump_json()}]}}]})

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    connector = MagicMock()
    connector.get_weekly_summary.return_value = None
    connector.get_week_sessions.return_value = []
    client = MagicMock(is_configured=True, timeout=5, api_key="x", premium_candidate_models=AsyncMock(return_value=["m"]))
    await SportCoachService(connector, client).plan_weekly_training(target_week=53, target_year=2026, limits=limits)
    return sent


def _allowed(payload):
    schema = payload["generationConfig"]["response_schema"]
    return schema["properties"]["seances"]["items"]["properties"]["jour"]["enum"]


@pytest.mark.asyncio
async def test_coach_is_told_the_refused_days_and_may_use_the_others(monkeypatch):
    payload = await _coach_payload(monkeypatch, DayLimits(no_run={0}, unavailable={3}))
    assert _allowed(payload) == ["Lundi", "Mardi", "Mercredi", "Vendredi", "Samedi", "Dimanche"]
    text = json.dumps(payload["contents"], ensure_ascii=False)
    assert "aucune course : lundi" in text and "aucune séance : jeudi" in text


@pytest.mark.asyncio
async def test_usual_week_is_unchanged_without_refusal(monkeypatch):
    payload = await _coach_payload(monkeypatch, DayLimits())
    assert _allowed(payload) == ["Lundi", "Mardi", "Jeudi", "Samedi"]
    assert "JOURS REFUSÉS" not in json.dumps(payload["contents"], ensure_ascii=False)
    assert payload["generationConfig"]["response_schema"] == GEMINI_WEEKLY_PLAN_SCHEMA


def test_limits():
    limits = DayLimits(no_run={0}, unavailable={3})
    assert not limits.allow(MONDAY, SportSessionType.EF) and limits.allow(MONDAY, SportSessionType.RENFORCEMENT)
    assert not limits.allow(MONDAY + timedelta(days=3), SportSessionType.RENFORCEMENT)
    assert limits.allow(MONDAY + timedelta(days=1), SportSessionType.EF)
