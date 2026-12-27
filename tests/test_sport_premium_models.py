"""Sport en production : meilleurs modèles Gemini d'abord (3.8 → 3.6 → 3.5 Lite), relais au modèle inférieur sur quota,
sauf le conseil chargé avec la page Sport et la lecture de capture (modèle rapide).

Les autres usages (agent, NLU, rayons) restent sur le modèle à gros quota (3.5 Flash Lite, 500 req/j) : un succès du
sport ne doit jamais promouvoir 3.8 (20 req/j) en tête des candidats de toute l'application.
"""
import asyncio
import json
import time
from datetime import date
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from app.core.llm.gemini_client import GeminiClient

DISCOVERED = [
    "gemini-3.5-flash-lite", "gemini-3.6-flash", "gemini-3.8-flash", "gemini-3.7-flash", "gemini-3.1-flash-lite",
]


def _discovered_client() -> GeminiClient:
    client = GeminiClient(api_key="fake-key")
    client._resolved_model = client._select_best_flash_model(
        [{"name": f"models/{m}", "supportedGenerationMethods": ["generateContent"]} for m in DISCOVERED]
    )
    return client


def _response(status_code: int, text: str = "{}") -> MagicMock:
    response = MagicMock(status_code=status_code, text=text)
    response.json.return_value = {"candidates": [{"content": {"parts": [{"text": text}]}}]}
    response.raise_for_status.return_value = None
    return response


def _tried_models(mock_post: AsyncMock) -> list[str]:
    return [call.args[0].split("/models/")[1].split(":")[0] for call in mock_post.await_args_list]


@pytest.mark.asyncio
async def test_premium_candidates_are_ordered_best_first():
    client = _discovered_client()

    assert await client.premium_candidate_models() == [
        "gemini-3.8-flash", "gemini-3.7-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite",
    ]
    assert client.get_candidate_models()[0] == "gemini-3.5-flash-lite"  # le reste de l'appli n'est pas concerné


@pytest.mark.asyncio
async def test_premium_candidates_skip_models_whose_quota_is_exhausted():
    client = _discovered_client()
    client.mark_model_temporarily_unavailable("gemini-3.8-flash")

    assert (await client.premium_candidate_models())[0] == "gemini-3.7-flash"


@pytest.mark.asyncio
async def test_premium_candidates_resolve_the_models_when_not_yet_discovered():
    client = GeminiClient(api_key="fake-key")
    with patch.object(client, "resolve_model", new_callable=AsyncMock) as resolve:
        await client.premium_candidate_models()

    resolve.assert_awaited_once()


async def _read_capture(answers) -> tuple:
    """Lecture d'une capture et modèles interrogés, dans l'ordre. `answers` : réponses successives de Gemini."""
    from app.core.vision.sport_vision_service import SportVisionService

    client = _discovered_client()
    with patch("httpx.AsyncClient.post", new_callable=AsyncMock, side_effect=answers) as mock_post:
        read = await SportVisionService(gemini_client=client).analyze_screenshot(b"img", reference_date=date(2026, 12, 27))
    return read, _tried_models(mock_post), client


_CAPTURE = _response(200, json.dumps({"is_sport_session": True, "date": None, "distance_km": 5.0, "duree_secondes": 1800}))


@pytest.mark.asyncio
async def test_sport_capture_is_read_by_the_fast_model():
    """12 à 101 s par capture en attendant les meilleurs modèles saturés ; les modèles rapides lisent aussi juste (27/12)."""
    read, tried, client = await _read_capture([_CAPTURE])

    assert read["distance_km"] == 5.0
    assert tried == ["gemini-3.5-flash-lite"]
    assert client.get_candidate_models()[0] == "gemini-3.5-flash-lite"


@pytest.mark.asyncio
async def test_sport_capture_falls_back_to_the_other_fast_model_then_to_the_best_ones():
    _, tried, _ = await _read_capture([_response(503), _response(429), _CAPTURE])
    assert tried == ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.8-flash"]


@pytest.mark.asyncio
async def test_unreadable_capture_answer_hands_over_to_the_next_model():
    read, tried, _ = await _read_capture([_response(200, "{coupé"), _CAPTURE])
    assert read["distance_km"] == 5.0
    assert tried == ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]


@pytest.mark.asyncio
async def test_sport_coach_plan_falls_back_to_lower_models_on_quota():
    from app.connectors.sheets.sport_connector import SportConnector
    from app.core.sport_coach_service import SportCoachService

    client = _discovered_client()
    service = SportCoachService(connector=MagicMock(spec=SportConnector), gemini_client=client)
    with patch("httpx.AsyncClient.post", new_callable=AsyncMock, return_value=_response(429)) as mock_post:
        with pytest.raises(RuntimeError):
            await service._call_gemini_coach("système", "utilisateur")

    tried = _tried_models(mock_post)
    assert [m for m in tried if "lite" not in m] == ["gemini-3.8-flash", "gemini-3.7-flash", "gemini-3.6-flash"]
    assert [m for m in tried if "lite" in m] == ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]


async def _coach_tip(response) -> tuple:
    from app.routers import sport as sport_router

    client = _discovered_client()
    with patch("app.core.llm.gemini_client.get_gemini_client", return_value=client), \
         patch("httpx.AsyncClient.post", new_callable=AsyncMock, return_value=response) as mock_post:
        try:
            return await sport_router._call_gemini_coach_tip({"forme": "bonne"}), _tried_models(mock_post)
        except RuntimeError as exc:
            return exc, _tried_models(mock_post)


@pytest.mark.asyncio
async def test_sport_page_tip_uses_the_fast_model():
    """Conseil chargé avec la page Sport : la vitesse d'abord (Alexis, 25/12) ; les meilleurs modèles vont au planning."""
    tip, tried = await _coach_tip(_response(200, json.dumps({"message": "Bonne sortie !", "niveau": "info"})))
    assert tip.message == "Bonne sortie !"
    assert tried == ["gemini-3.5-flash-lite"]


@pytest.mark.asyncio
async def test_sport_page_never_waits_for_the_best_models():
    """Modèles rapides en panne : la page affiche le conseil calculé localement, sans attendre les modèles saturés."""
    error, tried = await _coach_tip(_response(429))
    assert isinstance(error, RuntimeError)
    assert tried == ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]


# --- Planning de la semaine : 40 à 60 s en prod, chaque modèle saturé étant attendu tour à tour (mesuré le 24/12) ----

def _plan(summary: str) -> str:
    return json.dumps({
        "semaine": 53, "annee": 2026, "est_semaine_repos": False, "analyse_historique": "Stable.",
        "km_effort_total_prevu": 12.0, "plafond_recommande": 13.0, "respecte_regle_10_pct": True,
        "conseil_blessure_periostite": "Chemins souples.", "spoken_summary": summary,
        "seances": [{"jour": "Jeudi", "type_seance": "EF", "duree_minutes": 30, "programme": "Footing"}],
    })


async def _coach_answer(answers, wait: float = 0.2):
    """Plan retenu, durée et modèles interrogés. `answers` : (délai, statut) par modèle, sinon HTTP 503 immédiat."""
    from app.connectors.sheets.sport_connector import SportConnector
    from app.core import sport_coach_service as coach

    tried = []

    async def post(self, url, **kwargs):
        model = url.split("/models/")[1].split(":")[0]
        tried.append(model)
        delay, status = answers.get(model, (0, 503))
        await asyncio.sleep(delay)
        return _response(status, _plan(model))

    service = coach.SportCoachService(connector=MagicMock(spec=SportConnector), gemini_client=_discovered_client())
    start = time.perf_counter()
    with patch("httpx.AsyncClient.post", post), patch.object(coach, "BEST_MODEL_WAIT_SECONDS", wait):
        plan = await service._call_gemini_coach("système", "utilisateur")
    return plan.spoken_summary, time.perf_counter() - start, tried


@pytest.mark.asyncio
async def test_stuck_best_models_are_not_waited_one_after_the_other():
    stuck = {m: (30, 200) for m in ("gemini-3.8-flash", "gemini-3.7-flash", "gemini-3.6-flash")}
    model, seconds, tried = await _coach_answer({**stuck, "gemini-3.5-flash-lite": (0.05, 200)})

    assert model == "gemini-3.5-flash-lite"
    assert seconds < 1
    assert sorted(tried) == ["gemini-3.5-flash-lite", "gemini-3.8-flash"]  # quota des autres modèles épargné


@pytest.mark.asyncio
async def test_best_model_is_kept_when_it_answers_in_time():
    model, _, _ = await _coach_answer({"gemini-3.8-flash": (0.1, 200), "gemini-3.5-flash-lite": (0, 200)}, wait=5)
    assert model == "gemini-3.8-flash"


@pytest.mark.asyncio
async def test_overloaded_best_models_hand_over_without_waiting_the_whole_delay():
    model, seconds, _ = await _coach_answer({"gemini-3.5-flash-lite": (0.05, 200)}, wait=30)
    assert model == "gemini-3.5-flash-lite" and seconds < 1


@pytest.mark.asyncio
async def test_best_model_is_still_awaited_when_the_fast_one_fails():
    model, _, _ = await _coach_answer({"gemini-3.8-flash": (0.5, 200)}, wait=0.1)
    assert model == "gemini-3.8-flash"


@pytest.mark.asyncio
async def test_error_names_every_model_and_its_cause():
    with pytest.raises(RuntimeError, match="gemini-3.8-flash : HTTP 503.*gemini-3.5-flash-lite : HTTP 503"):
        await _coach_answer({})


# --- Aucun écran n'attend les modèles lents (demande d'Alexis du 27/12) ----

@pytest.mark.asyncio
async def test_swile_capture_is_read_by_the_fast_model():
    from app.core.vision.swile_vision_service import SwileVisionService

    reply = _response(200, json.dumps({"is_swile": True, "solde": None, "lignes": []}))
    with patch("httpx.AsyncClient.post", new_callable=AsyncMock, side_effect=[_response(503), reply]) as mock_post:
        capture = await SwileVisionService(gemini_client=_discovered_client()).analyze_screenshot(b"img")

    assert capture.is_swile
    assert _tried_models(mock_post) == ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]


def test_a_slow_model_that_helped_once_does_not_become_the_default():
    """Vu en prod : après un dépannage par un modèle lent, les échanges suivants restaient dessus (jusqu'à 46 s)."""
    client = _discovered_client()
    client.set_active_working_model("gemini-3.6-flash")
    assert client._resolved_model == "gemini-3.5-flash-lite"
    assert client.get_candidate_models()[0] == "gemini-3.5-flash-lite"

    client.set_active_working_model("gemini-3.1-flash-lite")  # entre modèles rapides, celui qui répond reste devant
    assert client.get_candidate_models()[0] == client._resolved_model == "gemini-3.1-flash-lite"


def test_without_any_fast_model_the_working_one_is_promoted():
    client = GeminiClient(api_key="fake-key")
    client._candidate_models = ["gemini-3.6-flash", "gemini-3.5-flash"]
    client.set_active_working_model("gemini-3.5-flash")
    assert client.get_candidate_models()[0] == client._resolved_model == "gemini-3.5-flash"


@pytest.mark.asyncio
async def test_a_frozen_fast_model_is_left_after_ten_seconds():
    """Modèle rapide figé 25 s, 3 fois sur une quarantaine le 27/12 : le suivant répond en 1 à 2 s."""
    from app.core.vision.sport_vision_service import SportVisionService

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock,
               side_effect=[httpx.ReadTimeout(""), _response(503), _CAPTURE]) as mock_post:
        await SportVisionService(gemini_client=_discovered_client()).analyze_screenshot(b"img")

    waits = [call.kwargs["timeout"] for call in mock_post.await_args_list]
    assert waits == [10.0, 10.0, 25.0]  # deux modèles rapides, puis un meilleur modèle, plus lent
