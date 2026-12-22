"""Évaluation d'Otis (démo vidéo ou fiabilité) contre le VRAI LLM (Gemini), connecteurs Google simulés.

Chaque scénario est joué N fois (10 par défaut) de bout en bout via `/api/v1/interact`, dans une session neuve et un
monde simulé neuf : classeur Repas & Courses, Google Tasks et Agenda des tâches en mémoire, base SQLite temporaire
(carnet sportif de démo).
Les identifiants Google, Budget, Litestream et Anthropic sont vidés avant le chargement de l'application : aucune
écriture ne peut atteindre les vraies données. Seul Gemini est appelé, avec GEMINI_API_KEY.

Usage :
    .venv/bin/python scripts/eval_demo_scenarios.py                    # 10 passages par scénario, mode agent (prod)
    .venv/bin/python scripts/eval_demo_scenarios.py --runs 3 --scenario repas
    .venv/bin/python scripts/eval_demo_scenarios.py --suite fiabilite  # défauts vus en prod, à rejouer avant livraison
    .venv/bin/python scripts/eval_demo_scenarios.py --sans-voie-rapide # tout confier à l'agent Gemini (mesure du LLM)

Code de sortie : 0 si chaque scénario réussit à 100 %, 1 sinon, 2 si la configuration est incomplète.
"""
import argparse
import os
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, List, Optional, Sequence
from unittest.mock import patch

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# Variables vidées AVANT tout import de l'application : elles priment sur le .env du PC.
_REAL_DATA_SETTINGS = (
    "SPREADSHEET_MEALS_SHOPPING_ID", "SPREADSHEET_BUDGET_ID", "SPREADSHEET_SPORT_ID",
    "GOOGLE_SERVICE_ACCOUNT_INFO", "GOOGLE_OAUTH_CLIENT_ID", "GOOGLE_OAUTH_CLIENT_SECRET",
    "GOOGLE_OAUTH_REFRESH_TOKEN", "LITESTREAM_REPLICA_URL", "ANTHROPIC_API_KEY", "API_KEY",
)
_SECONDS_PER_GEMINI_CALL = 60 / 15  # palier gratuit le plus strict : 15 requêtes par minute


def isolate_environment(work_dir: str) -> None:
    for name in _REAL_DATA_SETTINGS:
        os.environ[name] = ""
    os.environ["GOOGLE_SERVICE_ACCOUNT_FILE"] = os.path.join(work_dir, "absent-credentials.json")
    os.environ["SQLITE_DB_PATH"] = os.path.join(work_dir, "eval.db")


@dataclass
class RunResult:
    index: int
    responses: List[str]
    errors: List[str]
    llm_calls: int
    seconds: float


@dataclass
class ScenarioReport:
    id: str
    title: str
    turns: Sequence[str]
    runs: List[RunResult] = field(default_factory=list)

    @property
    def successes(self) -> int:
        return sum(1 for run in self.runs if not run.errors)


def run_evaluation(
    runs: int, scenario_ids: Sequence[str], count_llm_calls: Callable[[], int], pause_per_call: float = 0.0,
    progress: Callable[[str], None] = lambda _: None, suite: str = "demo",
) -> List[ScenarioReport]:
    """Joue chaque scénario `runs` fois ; l'application et ses doublures doivent déjà être configurées."""
    from fastapi.testclient import TestClient

    from app.main import app
    from app.core.clock import paris_today
    from tests.demo_scenarios import SCENARIOS, install_world, play, uninstall_world

    from tests.reliability_scenarios import RELIABILITY_SCENARIOS

    scenarios = {"demo": SCENARIOS, "fiabilite": RELIABILITY_SCENARIOS}[suite]
    unknown = set(scenario_ids) - {s.id for s in scenarios}
    if unknown:
        raise ValueError(f"Scénario(s) inconnu(s) dans la suite {suite} : {sorted(unknown)} ; disponibles : {[s.id for s in scenarios]}")
    client = TestClient(app)
    reports = []
    for scenario in [s for s in scenarios if not scenario_ids or s.id in scenario_ids]:
        report = ScenarioReport(scenario.id, scenario.title, scenario.turns)
        for index in range(1, runs + 1):
            world = install_world(paris_today(), dinner_tonight=scenario.dinner_tonight)  # jour de Paris, comme l'app
            calls_before, started = count_llm_calls(), time.perf_counter()
            responses: List[str] = []
            try:
                responses = play(client, scenario.turns, f"eval-{scenario.id}-{index}")
                errors = scenario.check(world, responses)
            except Exception as exc:  # un passage en erreur est un échec détaillé, pas l'arrêt de l'évaluation
                errors = [f"exception {type(exc).__name__} : {exc}"]
            finally:
                uninstall_world()
            calls = count_llm_calls() - calls_before
            report.runs.append(RunResult(index, responses, errors, calls, time.perf_counter() - started))
            progress(f"[{scenario.id}] passage {index}/{runs} : {'OK' if not errors else 'ÉCHEC'} ({calls} appel(s) LLM)")
            time.sleep(calls * pause_per_call)
        reports.append(report)
    return reports


def format_report(reports: Sequence[ScenarioReport], markdown: bool = False) -> str:
    lines = ["## Taux de réussite par scénario", ""] if markdown else ["", "=== Taux de réussite ==="]
    if markdown:
        lines += ["| Scénario | Réussite | Appels LLM (moy.) | Durée moy. |", "|---|---|---|---|"]
    for report in reports:
        total = len(report.runs)
        rate = 100 * report.successes / total if total else 0.0
        calls = sum(r.llm_calls for r in report.runs) / total if total else 0.0
        seconds = sum(r.seconds for r in report.runs) / total if total else 0.0
        if markdown:
            lines.append(f"| {report.title} | {report.successes}/{total} ({rate:.0f} %) | {calls:.1f} | {seconds:.1f} s |")
        else:
            lines.append(f"{report.id:<10} {report.successes:>2}/{total:<2} {rate:5.0f} %   appels LLM moy. {calls:.1f}   "
                         f"durée moy. {seconds:.1f} s   — {report.title}")
    failures = [(report, run) for report in reports for run in report.runs if run.errors]
    if failures:
        lines += ["", "### Détail des échecs" if markdown else "=== Détail des échecs ==="]
        for report, run in failures:
            lines.append(f"{'- ' if markdown else ''}[{report.id}] passage {run.index}")
            for turn, response in zip(report.turns, run.responses + [""] * len(report.turns)):
                lines.append(f"    « {turn} » → « {response} »")
            lines += [f"    ✗ {error}" for error in run.errors]
    return "\n".join(lines)


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--runs", type=int, default=10, help="passages par scénario (défaut : 10)")
    parser.add_argument("--scenario", action="append",
                        help="scénario à jouer (répétable) ; défaut : tous ceux de la suite")
    parser.add_argument("--suite", choices=["demo", "fiabilite"], default="demo")
    parser.add_argument("--nlu-mode", choices=["agent", "legacy"], default="agent", help="défaut : agent (prod)")
    parser.add_argument("--sans-voie-rapide", action="store_true",
                        help="confie toutes les phrases à l'agent Gemini (mesure la stabilité du LLM seul)")
    parser.add_argument("--model", default=None, help="modèle Gemini (défaut : GEMINI_MODEL, comme en prod)")
    parser.add_argument("--pause", type=float, default=_SECONDS_PER_GEMINI_CALL,
                        help="pause en secondes par appel Gemini, pour rester sous la limite par minute")
    args = parser.parse_args(argv)
    if args.runs < 1:
        parser.error("--runs doit être au moins 1")
    if args.sans_voie_rapide and args.nlu_mode != "agent":
        parser.error("--sans-voie-rapide n'a de sens qu'en mode agent")

    work_dir = tempfile.mkdtemp(prefix="otis-eval-")
    isolate_environment(work_dir)

    from app.config import settings
    from app.connectors.sqlite.sport_connector import SqlSportConnector
    from app.core.agent.factory import set_agent_llm, set_expert_llm
    from app.core.database import DatabaseManager, set_database_manager
    from app.core.dependencies import set_sport_connector
    from app.core.llm.gemini_client import GeminiClient, set_gemini_client

    if not settings.gemini_api_key.strip():
        print("GEMINI_API_KEY absente (variable d'environnement ou .env) : évaluation contre le vrai LLM impossible.")
        return 2
    settings.nlu_mode = args.nlu_mode
    gemini = GeminiClient(model=args.model, timeout=20.0)
    set_gemini_client(gemini)  # agent, repli NLU et suggestion de rayon partagent ce client (et son compteur)
    set_agent_llm(None)
    set_expert_llm(None)  # expert Claude payant : hors évaluation (clé vidée)
    db = DatabaseManager(db_path=settings.sqlite_db_path)
    db.init_db()
    set_database_manager(db)
    set_sport_connector(SqlSportConnector(db_manager=db))

    print(f"Évaluation : {args.runs} passage(s) par scénario, mode {args.nlu_mode}"
          f"{', sans voie rapide (tout à Gemini)' if args.sans_voie_rapide else ''}, modèle {gemini.configured_model}, "
          f"base temporaire {work_dir}")
    fast_lane = patch("app.handlers.agent_handler.is_fast_lane", return_value=False) if args.sans_voie_rapide else None
    if fast_lane:
        fast_lane.start()
    try:
        reports = run_evaluation(
            args.runs, args.scenario or [], lambda: gemini.get_usage_stats()["total_requests"], args.pause, print,
            suite=args.suite,
        )
    finally:
        if fast_lane:
            fast_lane.stop()

    print(format_report(reports))
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as handle:
            handle.write(format_report(reports, markdown=True) + "\n")
    return 0 if all(r.successes == len(r.runs) for r in reports) else 1


if __name__ == "__main__":
    sys.exit(main())
