"""E2E du scénario sport de la démo en mode agent : Gemini remplacé par un LLM scripté qui joue ce qu'on attend de lui.

Couvre tout sauf le choix des outils par Gemini (mesuré par l'évaluation réelle) : vrais outils sport, base SQLite
temporaire, carnet de démo, détection et annonce du trophée, annulation entre deux prises.
"""
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.connectors.sqlite.sport_connector import SqlSportConnector
from app.core.agent.factory import set_agent_llm
from app.core.clock import paris_today
from app.core.dependencies import set_sport_connector
from app.main import app
from tests.agent_fakes import call_turn, text_turn
from tests.demo_scenarios import SCENARIOS, SPORT_DONE, SPORT_PLAN, install_world, play, sessions_on, uninstall_world

SPORT = next(s for s in SCENARIOS if s.id == "sport")
PROGRAMME = "20 min d'échauffement, 6 × 1 000 m à 4:50/km (récup 2 min), 10 min de retour au calme"


class DemoLLM:
    """Gemini scripté : planifie la séance du soir, puis valide celle du jour (son id est lu au moment voulu).

    Après le résultat d'un outil, il répond par un texte (souvent inutile : Otis confirme lui-même les actions simples).
    """

    def __init__(self, db) -> None:
        self.db = db
        self.turns = [self._plan, self._validate]

    def _plan(self):
        return call_turn({"name": "plan_sport_session", "args": {
            "date": paris_today().isoformat(), "type_seance": "Fractionné", "programme": PROGRAMME,
        }})

    def _validate(self):
        [planned] = sessions_on(self.db, paris_today())
        return call_turn({"name": "update_sport_session", "args": {"session_id": planned["id"], "changes": {
            "statut": "Réalisé", "ressenti_rpe": 7, "meteo_note": 3, "remarques": "Séance racontée devant la caméra.",
        }}})

    async def generate(self, *, system_instruction, contents, tools):
        if any("functionResponse" in part for part in contents[-1].get("parts", [])):
            return text_turn("C'est fait.")
        if not self.turns:
            raise AssertionError("DemoLLM : plus aucun tour scripté.")
        return self.turns.pop(0)()


@pytest.fixture
def world(isolate_sqlite_database, monkeypatch):
    monkeypatch.setattr(settings, "nlu_mode", "agent")
    set_sport_connector(SqlSportConnector(db_manager=isolate_sqlite_database))
    world = install_world(paris_today())
    set_agent_llm(DemoLLM(isolate_sqlite_database))
    with patch("app.routers.interact.get_nlu_service", return_value=None):
        yield world
    uninstall_world()
    set_sport_connector(None)
    set_agent_llm(None)


def test_sport_scenario_announces_only_the_demo_trophy(world):
    responses = play(TestClient(app), SPORT.turns, "demo-sport")
    errors = SPORT.check(world, responses)
    assert not errors, f"réponses {responses}\n  - " + "\n  - ".join(errors)
    assert responses[-1].endswith("Trophée débloqué : Star du Tournage ! Raconter sa séance devant une caméra.")


def test_undo_between_takes_relocks_the_trophy(world):
    client = TestClient(app)
    play(client, [SPORT_PLAN, SPORT_DONE], "demo-sport-prise")
    play(client, ["Annule ça"], "demo-sport-prise")  # annule la validation : séance de nouveau prévue
    [session] = sessions_on(world.sport_db, paris_today())
    assert session["statut"] == "Prévu"
    trophies = client.get("/api/v1/sport/gamification").json()["badges"]
    assert not next(b for b in trophies if b["id"] == "secret_star_tournage")["is_unlocked"]


def test_demo_sport_history_is_refused_outside_the_temp_dir(monkeypatch):
    from tests.demo_scenarios import seed_sport_history

    class FakeDb:
        db_path = "/srv/otis/hub_data.db"

    with pytest.raises(RuntimeError, match="hors du dossier temporaire"):
        seed_sport_history(FakeDb(), paris_today())


def test_two_undos_reset_the_take(world):
    """Entre deux prises : deux « annule ça » retirent la validation puis la séance planifiée."""
    client = TestClient(app)
    play(client, [SPORT_PLAN, SPORT_DONE, "Annule ça", "Annule ça"], "demo-sport-reprise")
    assert sessions_on(world.sport_db, paris_today()) == []
