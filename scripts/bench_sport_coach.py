"""Mesure le temps de réponse des modèles Gemini sur le vrai prompt du coach sportif (planning de la semaine).

Carnet sportif de démo dans une base temporaire : aucune donnée réelle. Chaque ligne consomme une requête Gemini ; les
modèles récents n'en ont qu'une vingtaine par jour, partagées avec la prod : rester à 1 ou 2 passages.

Usage : .venv/bin/python scripts/bench_sport_coach.py --runs 1
"""
import argparse
import asyncio
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence
from unittest.mock import patch

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.eval_demo_scenarios import isolate_environment  # noqa: E402 — vide les identifiants avant l'application

_TIMEOUT_SECONDS = 60.0
_THINKING_LEVELS = ("défaut", "low", "minimal")


async def bench(runs: int, levels: Sequence[str]) -> List[str]:
    import httpx

    from app.connectors.sqlite.sport_connector import SqlSportConnector
    from app.core.clock import paris_today
    from app.core.database import DatabaseManager
    from app.config import settings
    from app.core.llm.gemini_client import GEMINI_API_BASE_URL, GeminiClient
    from app.core.sport_coach_service import GEMINI_WEEKLY_PLAN_SCHEMA, SportCoachService
    from tests.demo_scenarios import seed_sport_history

    db = DatabaseManager(db_path=settings.sqlite_db_path)
    db.init_db()
    seed_sport_history(db, paris_today())
    client = GeminiClient(timeout=20.0)
    coach = SportCoachService(connector=SqlSportConnector(db_manager=db), gemini_client=client)

    prompts: List[str] = []

    async def capture(system_prompt: str, user_prompt: str) -> None:
        prompts.append(f"{system_prompt}\n\n{user_prompt}")
        raise InterruptedError

    with patch.object(coach, "_call_gemini_coach", capture):
        try:
            await coach.plan_weekly_training("Prévois ma semaine, je ne peux pas courir lundi")
        except InterruptedError:
            pass

    async def measure(model: str) -> List[str]:
        lines = []
        for level in levels:
            config: Dict[str, Any] = {
                "temperature": 0.2, "response_mime_type": "application/json", "response_schema": GEMINI_WEEKLY_PLAN_SCHEMA,
            }
            if level != "défaut":
                config["thinkingConfig"] = {"thinkingLevel": level}
            payload = {"contents": [{"role": "user", "parts": [{"text": prompts[0]}]}], "generationConfig": config}
            for _ in range(runs):
                start = time.perf_counter()
                try:
                    async with httpx.AsyncClient(timeout=_TIMEOUT_SECONDS) as http:
                        response = await http.post(
                            f"{GEMINI_API_BASE_URL}/models/{model}:generateContent",
                            headers={"x-goog-api-key": client.api_key}, json=payload,
                        )
                    outcome = _describe(response.status_code, response.json())
                except httpx.HTTPError as exc:
                    outcome = type(exc).__name__
                lines.append(f"{model:<28} {level:<8} {time.perf_counter() - start:5.1f} s   {outcome}")
                print(lines[-1], flush=True)
        return lines

    # En parallèle : chaque modèle a son propre quota.
    measured = await asyncio.gather(*(measure(model) for model in await client.premium_candidate_models()))
    return [line for lines in measured for line in lines]


def _describe(status: int, body: Dict[str, Any]) -> str:
    if status != 200:
        return f"HTTP {status} {str(body.get('error', {}).get('message', ''))[:160]}"
    usage = body.get("usageMetadata", {})
    try:
        plan = json.loads(body["candidates"][0]["content"]["parts"][0]["text"])
        days = ", ".join(f"{s['jour']} {s['type_seance']} {s.get('distance_km', '-')} km" for s in plan["seances"])
    except (KeyError, IndexError, ValueError) as exc:
        days = f"réponse illisible ({type(exc).__name__})"
    return f"réflexion {usage.get('thoughtsTokenCount', 0)} / réponse {usage.get('candidatesTokenCount', 0)} jetons   {days}"


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--runs", type=int, default=1, help="passages par modèle et par niveau (défaut : 1)")
    parser.add_argument("--level", action="append", choices=_THINKING_LEVELS, help="répétable ; défaut : tous")
    args = parser.parse_args(argv)
    isolate_environment(tempfile.mkdtemp(prefix="otis-bench-"))
    if not os.environ.get("GEMINI_API_KEY", "").strip():
        print("GEMINI_API_KEY absente : mesure impossible.")
        return 2
    asyncio.run(bench(args.runs, args.level or _THINKING_LEVELS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
