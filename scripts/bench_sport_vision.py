"""Mesure le temps et l'exactitude de lecture d'une capture de séance, modèle par modèle, puis par l'application.

Captures fictives de `tests/fixtures/sport_captures` : aucune donnée réelle. Chaque ligne consomme une requête Gemini.
Modèles rapides seulement par défaut : les autres n'ont qu'une vingtaine de requêtes par jour, partagées avec la prod
(`--all-models`, à un seul passage).

Usage : .venv/bin/python scripts/bench_sport_vision.py --runs 1
"""
import argparse
import asyncio
import os
import sys
import tempfile
import time
from datetime import date
from pathlib import Path
from typing import Any, Dict, List
from unittest.mock import AsyncMock, patch

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.eval_demo_scenarios import isolate_environment  # noqa: E402 — vide les identifiants avant l'application

_CAPTURES = PROJECT_ROOT / "tests" / "fixtures" / "sport_captures"
_REFERENCE_DATE = date(2026, 11, 24)
_EXPECTED: Dict[str, Dict[str, Any]] = {
    "strava": {"date": "2026-11-23", "distance_km": 7.42, "duree_secondes": 2619, "denivele_d_plus": 64, "fc_moyenne": 158},
    "decathlon_coach": {"date": "2026-11-05", "distance_km": 10.36, "duree_secondes": 3767, "denivele_d_plus": 118},
    "cw500": {"date": "2026-11-11", "distance_km": 5.8, "duree_secondes": 2286, "fc_moyenne": 149, "fc_max": 171},
    "garmin": {"date": "2026-11-22", "distance_km": 16.08, "duree_secondes": 6085, "denivele_d_plus": 236,
               "fc_moyenne": 152, "fc_max": 176},
}


async def _read(name: str, service: Any, label: str) -> str:
    start = time.perf_counter()
    try:
        data = await service.analyze_screenshot((_CAPTURES / f"{name}.jpg").read_bytes(), reference_date=_REFERENCE_DATE)
        wrong = {key: data.get(key) for key, value in _EXPECTED[name].items() if data.get(key) != value}
        outcome = f"FAUX {wrong}" if wrong else "exact"
    except Exception as exc:  # une panne de modèle est un résultat de la mesure, pas une erreur du script
        outcome = f"{type(exc).__name__} {str(exc)[:160]}"
    line = f"{label:<28} {name:<16} {time.perf_counter() - start:5.1f} s   {outcome}"
    print(line, flush=True)
    return line


async def bench(runs: int, all_models: bool) -> List[str]:
    from app.core.llm.gemini_client import GeminiClient
    from app.core.vision import gemini_vision
    from app.core.vision.sport_vision_service import SportVisionService

    client = GeminiClient()
    models = await (client.premium_candidate_models() if all_models else client.fast_candidate_models())

    async def measure(model: str) -> List[str]:
        client = GeminiClient()
        client.premium_candidate_models = AsyncMock(return_value=[model])
        return [await _read(name, SportVisionService(client), model) for _ in range(runs) for name in _EXPECTED]

    with patch.object(gemini_vision, "FALLBACK_VISION_MODELS", ()):
        measured = await asyncio.gather(*(measure(model) for model in models))  # chaque modèle a son propre quota
    lines = [line for group in measured for line in group]
    for _ in range(runs):
        for name in _EXPECTED:  # comme en prod : choix et relais des modèles par l'application
            lines.append(await _read(name, SportVisionService(GeminiClient()), "application"))
    return lines


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--all-models", action="store_true", help="mesurer aussi les meilleurs modèles (quota réduit)")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work_dir:
        isolate_environment(work_dir)
        if not os.environ.get("GEMINI_API_KEY"):
            print("GEMINI_API_KEY absente : mesure impossible.")
            return 2
        lines = asyncio.run(bench(args.runs, args.all_models))
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        Path(summary).write_text("```\n" + "\n".join(lines) + "\n```\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
