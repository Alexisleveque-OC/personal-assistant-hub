"""Mesure le temps et l'exactitude de lecture d'une capture (séance de sport ou Swile), modèle par modèle, puis par l'application.

Captures fictives de `tests/fixtures/*_captures` : aucune donnée réelle. Chaque ligne consomme une requête Gemini.
Modèles rapides seulement par défaut : les autres n'ont qu'une vingtaine de requêtes par jour, partagées avec la prod
(`--all-models`, à un seul passage).

Usage : .venv/bin/python scripts/bench_captures.py --suite swile --runs 1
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

_FIXTURES = PROJECT_ROOT / "tests" / "fixtures"
_REFERENCE_DATE = date(2026, 11, 24)
_SPORT: Dict[str, Dict[str, Any]] = {
    "strava": {"date": "2026-11-23", "distance_km": 7.42, "duree_secondes": 2619, "denivele_d_plus": 64, "fc_moyenne": 158},
    "decathlon_coach": {"date": "2026-11-05", "distance_km": 10.36, "duree_secondes": 3767, "denivele_d_plus": 118},
    "cw500": {"date": "2026-11-11", "distance_km": 5.8, "duree_secondes": 2286, "fc_moyenne": 149, "fc_max": 171},
    "garmin": {"date": "2026-11-22", "distance_km": 16.08, "duree_secondes": 6085, "denivele_d_plus": 236,
               "fc_moyenne": 152, "fc_max": 176},
}


# Lignes attendues : (marchand, date affichée, montant signé). La dernière ligne de chaque image, coupée, est à ignorer.
_SWILE: Dict[str, Dict[str, Any]] = {
    "derniers_paiements": {"is_swile": True, "solde": None, "lignes": [
        ("Boulangerie Dupont", "mercredi 25 nov. 2026, 12:41", -7.85),
        ("Supermarche Du Parc", "mardi 24 nov. 2026, 18:06", -13.08),
        ("Le Bistrot Vert", "vendredi 20 nov. 2026, 12:33", -18.6),
        ("Crédit titres-resto", "vendredi 6 nov. 2026, 04:13", 198.0),
        ("Boulangerie Dupont", "jeudi 29 oct. 2026, 12:52", -6.35),
        ("Pizza Lola", "lundi 26 oct. 2026, 19:47", -24.9),
        ("Supermarche Du Parc", "samedi 24 oct. 2026, 10:19", -9.71),
    ]},
    "accueil": {"is_swile": True, "solde": 83.46, "lignes": [
        ("Le Bistrot Vert", "Aujourd'hui, 12:38", -16.2),
        ("Supermarche Du Parc", "Hier, 17:35", -12.81),
        ("Remboursement Pizza Lola", "lundi, 12:52", 4.5),
        ("Sushi Kawa", "samedi, 19:27", -21.0),
        ("Boulangerie Dupont", "14 novembre, 11:10", -5.6),
    ]},
    "pas_swile": {"is_swile": False, "solde": None, "lignes": []},
}


async def _read_sport(name: str, client: Any) -> Dict[str, Any]:
    from app.core.vision.sport_vision_service import SportVisionService

    image = (_FIXTURES / "sport_captures" / f"{name}.jpg").read_bytes()
    return await SportVisionService(client).analyze_screenshot(image, reference_date=_REFERENCE_DATE)


async def _read_swile(name: str, client: Any) -> Dict[str, Any]:
    from app.core.vision.swile_vision_service import SwileVisionService

    path = "sport_captures/cw500.jpg" if name == "pas_swile" else f"swile_captures/{name}.jpg"
    capture = await SwileVisionService(client).analyze_screenshot((_FIXTURES / path).read_bytes())
    lines = [(line.marchand, line.date_texte, line.montant) for line in capture.lignes]
    return {"is_swile": capture.is_swile, "solde": capture.solde, "lignes": lines}


_SUITES = {"sport": (_read_sport, _SPORT), "swile": (_read_swile, _SWILE)}


async def _measure(suite: str, name: str, client: Any, label: str) -> str:
    read, expected = _SUITES[suite]
    start = time.perf_counter()
    try:
        data = await read(name, client)
        wrong = {key: data.get(key) for key, value in expected[name].items() if data.get(key) != value}
        outcome = f"FAUX {wrong}" if wrong else "exact"
    except Exception as exc:  # une panne de modèle est un résultat de la mesure, pas une erreur du script
        outcome = f"{type(exc).__name__} {str(exc)[:160]}"
    line = f"{label:<28} {name:<18} {time.perf_counter() - start:5.1f} s   {outcome}"
    print(line, flush=True)
    return line


async def bench(suite: str, runs: int, all_models: bool) -> List[str]:
    from app.core.llm.gemini_client import GeminiClient
    from app.core.vision import gemini_vision

    names = list(_SUITES[suite][1])
    client = GeminiClient()
    models = await (client.premium_candidate_models() if all_models else client.fast_candidate_models())

    async def measure(model: str) -> List[str]:
        client = GeminiClient()
        client.premium_candidate_models = AsyncMock(return_value=[model])
        return [await _measure(suite, name, client, model) for _ in range(runs) for name in names]

    with patch.object(gemini_vision, "FALLBACK_VISION_MODELS", ()):
        measured = await asyncio.gather(*(measure(model) for model in models))  # chaque modèle a son propre quota
    lines = [line for group in measured for line in group]
    for _ in range(runs):
        for name in names:  # comme en prod : choix et relais des modèles par l'application
            lines.append(await _measure(suite, name, GeminiClient(), "application"))
    return lines


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", choices=sorted(_SUITES), default="sport")
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--all-models", action="store_true", help="mesurer aussi les meilleurs modèles (quota réduit)")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work_dir:
        isolate_environment(work_dir)
        if not os.environ.get("GEMINI_API_KEY"):
            print("GEMINI_API_KEY absente : mesure impossible.")
            return 2
        lines = asyncio.run(bench(args.suite, args.runs, args.all_models))
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        Path(summary).write_text("```\n" + "\n".join(lines) + "\n```\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
