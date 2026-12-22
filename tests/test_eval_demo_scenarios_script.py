"""Script d'évaluation de la démo : boucle de passages, rapport et isolation des vraies données (hors-ligne)."""
from unittest.mock import patch

import pytest

from app.config import settings
from app.connectors.sqlite.sport_connector import SqlSportConnector
from app.core.agent.errors import AgentUnavailableError
from app.core.agent.factory import set_agent_llm
from app.core.dependencies import set_sport_connector
from scripts import eval_demo_scenarios as script
from tests.agent_fakes import ScriptedLLM


@pytest.fixture
def offline_app(isolate_sqlite_database, monkeypatch):
    monkeypatch.setattr(settings, "nlu_mode", "agent")
    set_sport_connector(SqlSportConnector(db_manager=isolate_sqlite_database))
    set_agent_llm(ScriptedLLM([]))
    with patch("app.main.get_nlu_service", return_value=None), \
         patch("app.routers.interact.get_nlu_service", return_value=None):
        yield
    set_sport_connector(None)
    set_agent_llm(None)


def test_each_scenario_is_played_n_times_and_reported(offline_app):
    reports = script.run_evaluation(2, ["entretien"], count_llm_calls=lambda: 0)
    assert [(r.id, r.successes, len(r.runs)) for r in reports] == [("entretien", 2, 2)]
    text = script.format_report(reports)
    assert "entretien   2/2    100 %" in text and "Détail des échecs" not in text


def test_failures_are_detailed_with_the_phrase_and_the_answer(offline_app):
    with patch("app.handlers.agent_handler.is_fast_lane", return_value=False):  # LLM scripté vide : l'agent échoue
        [report] = script.run_evaluation(1, ["repas"], count_llm_calls=lambda: 0)
    assert report.successes == 0
    text = script.format_report([report], markdown=True)
    assert "| Repas : rien ce soir, Gemini propose un plat du carnet, ingrédients, ajout du reste aux courses | 0/1 (0 %) |" in text
    assert "« Qu'est-ce qu'on mange ce soir ? » →" in text
    assert "✗" in text


def test_all_scenarios_are_played_by_default(offline_app):
    """Sans --scenario : repas et sport (Gemini, ici absent donc en échec), puis entretien."""
    reports = script.run_evaluation(1, [], count_llm_calls=lambda: 0)
    assert [(r.id, r.successes) for r in reports] == [("repas", 0), ("sport", 0), ("entretien", 1)]


def test_real_data_settings_are_blanked_before_the_app_loads(monkeypatch, tmp_path):
    for name in script._REAL_DATA_SETTINGS + ("GOOGLE_SERVICE_ACCOUNT_FILE", "SQLITE_DB_PATH"):
        monkeypatch.setenv(name, "vraie-valeur")  # restaurées par monkeypatch après le test
    script.isolate_environment(str(tmp_path))
    import os
    assert all(os.environ[name] == "" for name in script._REAL_DATA_SETTINGS)
    assert os.environ["SQLITE_DB_PATH"] == str(tmp_path / "eval.db")
    assert "GEMINI_API_KEY" not in script._REAL_DATA_SETTINGS


def test_missing_gemini_key_stops_with_code_2(monkeypatch, tmp_path, capsys):
    for name in script._REAL_DATA_SETTINGS + ("GOOGLE_SERVICE_ACCOUNT_FILE", "SQLITE_DB_PATH"):
        monkeypatch.setenv(name, "")
    monkeypatch.setattr(settings, "gemini_api_key", "")
    monkeypatch.setattr(script.tempfile, "mkdtemp", lambda prefix: str(tmp_path))
    assert script.main(["--runs", "1"]) == 2
    assert "GEMINI_API_KEY absente" in capsys.readouterr().out


def test_reliability_suite_checks_real_effects(offline_app):
    """Hors ligne : la question du rayon (sans LLM) réussit, les scénarios confiés à Gemini échouent, sans plantage."""
    set_agent_llm(ScriptedLLM([AgentUnavailableError("hors ligne")] * 30))
    reports = script.run_evaluation(1, [], count_llm_calls=lambda: 0, suite="fiabilite")
    results = {r.id: r.successes for r in reports}
    assert results["rayon"] == 1
    assert (results["correction"], results["footing"], results["semaine"], results["recettes"]) == (0, 0, 0, 0)
    assert not [e for r in reports for run in r.runs for e in run.errors if e.startswith("exception")]


def test_unknown_scenario_is_refused(offline_app):
    with pytest.raises(ValueError, match="repas.*fiabilite|fiabilite.*repas"):
        script.run_evaluation(1, ["repas"], count_llm_calls=lambda: 0, suite="fiabilite")
