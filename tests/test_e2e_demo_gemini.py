"""E2E des scénarios de la démo qui passent par Gemini (repas, sport), en mode agent : Gemini est remplacé par un LLM
scripté qui joue ce qu'on attend de lui.

Couvre tout sauf le choix des outils par Gemini (mesuré par l'évaluation réelle) : vrais outils, classeur en mémoire,
base SQLite temporaire, carnet de démo, enchaînement avec les tours sans LLM, trophée, annulation entre deux prises.
"""
from datetime import date, timedelta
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
from tests.demo_scenarios import (
    SCENARIOS,
    SPORT_DONE,
    SPORT_PLAN,
    TARTIFLETTE,
    install_world,
    play,
    sessions_on,
    uninstall_world,
)
from tests.meals_fakes import planned_meals, waiting_rows

SPORT = next(s for s in SCENARIOS if s.id == "sport")
MEAL = next(s for s in SCENARIOS if s.id == "repas")
PROGRAMME = "10 min d'échauffement, 10 km en aisance à 6:00/km, 5 min de retour au calme"


class DemoLLM:
    """Gemini scripté : à chaque demande qui lui revient, il joue l'action suivante (lue au moment voulu), puis
    répond par le texte associé après le résultat de l'outil (Otis confirme souvent lui-même les actions simples)."""

    def __init__(self, db) -> None:
        self.db = db
        self.actions = []

    def script(self, *actions):
        self.actions = list(actions)

    def plan(self):
        return call_turn({"name": "plan_sport_session", "args": {
            "date": paris_today().isoformat(), "type_seance": "Sortie Longue", "distance_km": 10, "duree_secondes": 3600,
            "programme": PROGRAMME,
        }}), "C'est prêt."

    def validate(self):
        [planned] = sessions_on(self.db, paris_today())
        return call_turn({"name": "update_sport_session", "args": {"session_id": planned["id"], "changes": {
            "statut": "Réalisé", "duree_secondes": 3570, "ressenti_rpe": 7, "meteo_note": 3, "remarques": "Séance racontée devant la caméra.",
        }}}), "C'est fait."

    @staticmethod
    def propose():
        return call_turn({"name": "list_recipes", "args": {}}), (
            "Dans ton carnet, pour beaucoup de fromage : une tartiflette, une raclette ou une croziflette."
        )

    @staticmethod
    def accept():
        return call_turn({"name": "set_meal", "args": {
            "date": paris_today().isoformat(), "moment": "soir", "plat": "tartiflette",
        }}), "C'est noté, tartiflette ce soir."

    async def generate(self, *, system_instruction, contents, tools):
        if any("functionResponse" in part for part in contents[-1].get("parts", [])):
            return text_turn(self.pending_text)
        if not self.actions:
            raise AssertionError("DemoLLM : plus aucun tour scripté.")
        turn, self.pending_text = self.actions.pop(0)()
        return turn


@pytest.fixture
def world(isolate_sqlite_database, monkeypatch):
    monkeypatch.setattr(settings, "nlu_mode", "agent")
    set_sport_connector(SqlSportConnector(db_manager=isolate_sqlite_database))
    world = install_world(paris_today(), dinner_tonight="")
    world.llm = DemoLLM(isolate_sqlite_database)
    world.llm.script(world.llm.plan, world.llm.validate)
    set_agent_llm(world.llm)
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


@pytest.mark.parametrize("today", [date(2026, 12, 25), date(2027, 1, 1), date(2027, 8, 13), date(2027, 3, 10)])
def test_demo_history_already_holds_the_calendar_trophies(isolate_sqlite_database, today):
    """Vu en CI le 25/12 : courir à Noël débloquait un second trophée pendant la démo."""
    from app.core.sport_gamification_service import SportGamificationService
    from tests.demo_scenarios import seed_sport_history

    connector = SqlSportConnector(db_manager=isolate_sqlite_database)

    def unlocked():
        summary = SportGamificationService().compute_summary(connector.get_all_sessions(), reference_date=today)
        return {b.id for b in summary.badges if b.is_unlocked}

    seed_sport_history(isolate_sqlite_database, today)
    before = unlocked()
    isolate_sqlite_database.add_sport_session({
        "date": today.isoformat(), "statut": "Réalisé", "type_seance": "Sortie Longue", "distance_km": 10.0,
        "duree_secondes": 3570, "ressenti_rpe": 7, "meteo_note": 3, "remarques": "Courir devant la caméra",
    })
    assert unlocked() - before == {"secret_star_tournage"}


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


def test_meal_scenario_from_an_empty_evening_to_the_shopping_list(world):
    """Gemini choisit dans le carnet et planifie ; les ingrédients et l'ajout du reste suivent sans LLM."""
    world.llm.script(DemoLLM.propose, DemoLLM.accept)
    responses = play(TestClient(app), MEAL.turns, "demo-repas")
    errors = MEAL.check(world, responses)
    assert not errors, f"réponses {responses}\n  - " + "\n  - ".join(errors)
    assert world.llm.actions == []  # exactement 2 tours confiés à Gemini


def test_meal_take_is_reset_by_two_undos(world):
    """Entre deux prises : « annule ça » retire les ingrédients, puis le plat prévu ce soir."""
    world.llm.script(DemoLLM.propose, DemoLLM.accept)
    play(TestClient(app), [*MEAL.turns, "Annule ça", "Annule ça"], "demo-repas-reprise")
    assert waiting_rows(world.sheet) == world.waiting_before
    assert TARTIFLETTE not in str(world.meals_before)
    assert planned_meals(world.sheet) == world.meals_before


@pytest.mark.parametrize("offset", range(7))
def test_demo_sport_history_never_completes_12_weeks_whatever_the_weekday(isolate_sqlite_database, offset):
    """La séance du soir ne doit jamais débloquer « Les 12 Travaux » (12 semaines d'affilée à 3 séances) en plus du
    trophée de la démo : le 18/12/2026 (vendredi), le carnet tous les 2 jours y suffisait."""
    from types import SimpleNamespace

    from app.core.sport_fun_badges import _best_week_streak
    from tests.demo_scenarios import seed_sport_history

    today = date(2026, 12, 14) + timedelta(days=offset)
    seed_sport_history(isolate_sqlite_database, today)
    rows = isolate_sqlite_database.get_sport_sessions()
    days = [SimpleNamespace(date=date.fromisoformat(str(r["date"]))) for r in rows] + [SimpleNamespace(date=today)]

    assert len(rows) == 44  # 40 séances régulières + la pointe de vitesse
    assert _best_week_streak(days, 3) < 12
