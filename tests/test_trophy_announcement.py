"""Trophée « Star du Tournage » et annonce par Otis de tout trophée débloqué pendant un tour (rien n'est stocké)."""
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.connectors.sheets.sport_models import SportSession, SportSessionStatus, SportSessionType
from app.connectors.sqlite.sport_connector import SqlSportConnector
from app.core.agent.factory import set_agent_llm
from app.core.clock import paris_today
from app.core.dependencies import set_sport_connector
from app.core.session_manager import get_session_manager
from app.core.sport_fun_badges import evaluate_fun_badges
from app.core.trophy_watch import TrophyWatch, trophy_announcement
from app.main import app
from tests.agent_fakes import ScriptedLLM, call_turn, text_turn

STAR = "secret_star_tournage"


def _session(remarques: str, statut=SportSessionStatus.REALISE) -> SportSession:
    return SportSession(
        date=date(2026, 12, 15), semaine=51, jour="Mardi", type_seance=SportSessionType.FRACTIONNE,
        statut=statut, remarques=remarques,
    )


@pytest.mark.parametrize("remarques", ["Séance racontée devant la caméra.", "filmée pour un tournage", "Camera ON"])
def test_star_trophy_unlocks_on_a_realised_session_told_on_camera(remarques):
    [star] = [b for b in evaluate_fun_badges([_session(remarques)]) if b.id == STAR]
    assert star.is_unlocked and star.title == "Star du Tournage 🎬"
    assert star.description == "Raconter sa séance devant une caméra"


def test_star_trophy_stays_secret_otherwise():
    for sessions in ([_session("RAS")], [_session("caméra", statut=SportSessionStatus.PLANIFIE)]):
        [star] = [b for b in evaluate_fun_badges(sessions) if b.id == STAR]
        assert not star.is_unlocked and star.icon == "🔒"


def test_announcement_is_spoken_without_emojis():
    badges = {b.id: b for b in evaluate_fun_badges([_session("caméra, chien, bière")])}
    assert trophy_announcement([badges[STAR]]) == (
        "Trophée débloqué : Star du Tournage ! Raconter sa séance devant une caméra."
    )
    several = [badges["pop_asterix_idefix"], badges["pop_lotr_poney"], badges[STAR]]
    assert trophy_announcement(several) == (
        "Trophées débloqués : Idéfix Approuve, Au Poney Fringant et Star du Tournage !"
    )


@pytest.fixture
def env(isolate_sqlite_database, monkeypatch):
    monkeypatch.setattr(settings, "nlu_mode", "agent")
    set_sport_connector(SqlSportConnector(db_manager=isolate_sqlite_database))
    planned = isolate_sqlite_database.add_sport_session({
        "date": paris_today().isoformat(), "type_seance": "Fractionné", "statut": "Prévu", "distance_km": 10.0,
    })
    yield isolate_sqlite_database, planned
    get_session_manager().clear_all()
    set_sport_connector(None)
    set_agent_llm(None)


def _ask(query: str) -> dict:
    resp = TestClient(app).post("/api/v1/interact", json={"query": query, "session_id": "trophee"})
    assert resp.status_code == 200, resp.text
    return resp.json()


def _validate(planned: int, remarques: str):
    return call_turn({"name": "update_sport_session", "args": {"session_id": planned, "changes": {
        "statut": "Réalisé", "ressenti_rpe": 7, "meteo_note": 3, "remarques": remarques,
    }}})


def test_otis_announces_the_trophy_unlocked_by_the_turn(env):
    _, planned = env
    set_agent_llm(ScriptedLLM([_validate(planned, "Séance racontée devant la caméra."), text_turn("Bravo, séance validée.")]))
    body = _ask("J'ai fini ma séance : RPE 7, météo 3. Remarque : séance racontée devant la caméra.")
    assert "Star du Tournage" in body["spoken_response"]  # avec les premiers trophées de distance : historique vide
    assert STAR in [t["id"] for t in body["data"]["trophees_debloques"]]


def test_no_announcement_when_nothing_new_is_unlocked(env):
    _, planned = env
    set_agent_llm(ScriptedLLM([_validate(planned, "RAS"), text_turn("Bravo, séance validée.")]))
    body = _ask("J'ai fini ma séance : RPE 7, météo 3.")
    assert STAR not in [t["id"] for t in body["data"].get("trophees_debloques", [])]
    assert "Star du Tournage" not in body["spoken_response"]


def test_undo_relocks_without_announcing(env):
    db, planned = env
    set_agent_llm(ScriptedLLM([_validate(planned, "Devant la caméra"), text_turn("Bravo.")]))
    _ask("J'ai fini ma séance, racontée devant la caméra.")
    body = _ask("Annule ça")
    assert "Trophée" not in body["spoken_response"]
    watch = TrophyWatch(SqlSportConnector(db_manager=db))
    assert watch.newly_unlocked() == []


def test_watch_is_inactive_without_sport_connector():
    assert TrophyWatch(None).newly_unlocked() == []
