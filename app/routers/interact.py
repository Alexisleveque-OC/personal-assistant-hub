"""Router FastAPI pour l'analyse NLU et l'interaction conversationnelle universelle."""
import asyncio
import json
import logging
import time
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, BackgroundTasks, File, UploadFile, Form, HTTPException, status, Query

from app.config import settings
from app.core.security import verify_api_key
from app.core.models import (
    InteractionRequest,
    InteractionResponse,
    IntentType,
    ParsedIntent,
)
from app.core.intent_parser import IntentParser
from app.core.llm.nlu_service import get_nlu_service
from app.core.audio.phonetic_normalizer import normalize_phonetics
from app.core.audio.stt_service import STTUnavailableError, get_stt_service
from app.core.dependencies import (
    get_meals_connector,
    get_sport_connector,
    get_sessions_store,
    get_database_manager,
)
from app.core.session_manager import get_session_manager
from app.core.agent.tools.meals_models import ShoppingAddedUndo
from app.core.agent.undo import UndoJournal
from app.core.expert.deepen import is_deepen_request
from app.core.trophy_push import push_new_trophies
from app.core.trophy_watch import TrophyWatch, trophy_announcement
from app.handlers.meals_handler import handle_meals_intent
from app.handlers.sport_handler import handle_sport_intent
from app.handlers.second_brain_handler import handle_second_brain_intent
from app.handlers.teach_handler import handle_teach_intent
from app.handlers.undo_handler import handle_undo_intent
from app.handlers.assistant_handler import handle_assistant_intent
from app.core.agent.action_trace import turn_actions
from app.handlers.agent_handler import handle_agent_turn, handle_agent_undo, routes_to_agent, routes_to_agent_undo
from app.handlers.rayon_question_handler import handle_rayon_reply, resume_rayon_question
from app.handlers.meal_follow_up import parse_meal_follow_up, remember_meal_question
from app.handlers.task_handler import handle_simple_reminder



logger = logging.getLogger(__name__)

EXPERT_FOLLOW_UP_SECONDS = 600  # au-delà, la réponse à une question de l'expert repasse par Gemini (coût)

router = APIRouter(
    prefix="/api/v1",
    dependencies=[Depends(verify_api_key)],
)

intent_parser = IntentParser()


@router.post(
    "/intent/parse",
    response_model=ParsedIntent,
    tags=["NLU"],
)
async def parse_intent(request: InteractionRequest):
    """Analyse la phrase en langage naturel et extrait l'intention et ses paramètres."""
    session_id = request.session_id or request.source or "default"
    sess_mgr = get_session_manager()
    session_ctx = sess_mgr.get_session(session_id)
    if request.context:
        session_ctx.update(request.context)
    return intent_parser.parse(request.query, context=session_ctx)


@router.post(
    "/interact",
    response_model=InteractionResponse,
    tags=["Interaction"],
)
async def interact(
    request: InteractionRequest,
    background_tasks: BackgroundTasks = None,
):
    """Point d'entrée universel pour les requêtes vocales ou textuelles.
    
    1. Parse l'intention (local puis LLM fallback)
    2. Route vers le handler spécialisé (Meals, Sport, Assistant)
    3. Formule une réponse parlée / textuelle et mémorise l'historique
    4. Enregistre l'échange et les métriques de latence dans SQLite (conversation_logs)
    """
    start_time = time.perf_counter()
    session_id = request.session_id or request.source or "default"

    normalized_query = normalize_phonetics(request.query.strip())
    if not normalized_query:
        return InteractionResponse(
            success=False,
            spoken_response="Je n'ai rien entendu. Pouvez-vous répéter votre demande ?",
            intent=ParsedIntent(
                intent=IntentType.UNKNOWN,
                confidence=0.0,
                parameters={},
                raw_query="",
            ),
            data={},
        )

    sess_mgr = get_session_manager()
    session_ctx = sess_mgr.get_session(session_id)
    if request.context:
        session_ctx.update(request.context)

    connector = get_meals_connector()
    sport_connector = get_sport_connector()
    import sys
    main_mod = sys.modules.get("app.main")
    nlu_service = main_mod.get_nlu_service() if (main_mod and hasattr(main_mod, "get_nlu_service")) else get_nlu_service()

    # Enrichissement du contexte NLU avec la liste des rayons disponibles
    if connector and hasattr(connector, "get_available_rayons"):
        try:
            cand_rayons = connector.get_available_rayons()
            if isinstance(cand_rayons, list) and all(isinstance(r, str) for r in cand_rayons):
                session_ctx["available_rayons"] = cand_rayons
        except Exception:
            pass

    used_llm_model: Optional[str] = None

    # 0. Réponse à une question « dans quel rayon ? » en attente : traitée par le code, sans LLM
    rayon_reply = await handle_rayon_reply(normalized_query, session_id, session_ctx, connector)

    trophy_watch = TrophyWatch(sport_connector)  # séances avant le tour : trophées débloqués annoncés à la fin

    # 1. Analyse locale déterministe
    parsed = intent_parser.parse(normalized_query, context=session_ctx)
    if parsed.intent == IntentType.UNKNOWN:
        # « Et demain ? » juste après une question sur le menu : relance comprise sans LLM.
        parsed = parse_meal_follow_up(normalized_query, session_ctx) or parsed

    handled = None
    awaiting_agent_reply = session_ctx.pop("agent_awaiting_reply", False)
    # Réponse à une question de l'expert Claude : renvoyée directement à l'expert seulement dans les 10 minutes
    expert_asked_at = session_ctx.pop("expert_awaiting_reply", None)
    expert_follow_up = bool(expert_asked_at) and time.time() - float(expert_asked_at) <= EXPERT_FOLLOW_UP_SECONDS
    # Expert Claude seulement à la demande : lien « Approfondir » de la PWA ou phrase « approfondis » (mode agent)
    expert_detailed = bool(session_ctx.pop("expert_detailed", False)) or (
        settings.nlu_mode == "agent" and is_deepen_request(normalized_query)
    )
    if rayon_reply is not None and rayon_reply.consumed:
        parsed, handled = rayon_reply.parsed, (rayon_reply.spoken, rayon_reply.data)
        rayon_reply = None
    # 2a. Mode agent (NLU_MODE=agent) : hors voie rapide, Gemini raisonne et agit via ses outils
    elif routes_to_agent_undo(parsed, session_ctx):
        outcome = handle_agent_undo(request.query, session_id, sport_connector, connector)
        parsed, handled = outcome.parsed, (outcome.spoken, outcome.data)
    elif expert_detailed or routes_to_agent(parsed, request.query, awaiting_agent_reply):
        outcome = await handle_agent_turn(
            request.query, session_id, session_ctx, sport_connector, connector, expert_follow_up=expert_follow_up,
            expert_detailed=expert_detailed,
        )
        parsed, used_llm_model = outcome.parsed, outcome.llm_model
        handled = (outcome.spoken, outcome.data)

    # 2b. Si le modèle local ne comprend pas (UNKNOWN) : activation du cerveau LLM Gemini
    if handled is None and parsed.intent == IntentType.UNKNOWN and nlu_service:
        llm_parsed = await nlu_service.parse(request.query, context=session_ctx)
        if llm_parsed.intent != IntentType.UNKNOWN or llm_parsed.conversational_reply:
            parsed = llm_parsed
            if hasattr(nlu_service, "gemini_client") and nlu_service.gemini_client:
                used_llm_model = getattr(nlu_service.gemini_client, "_resolved_model", None)

    # 3. Aiguillage modulaire vers les handlers métier
    if handled is None:
        data: Dict[str, Any] = dict(parsed.parameters)
        handled = await handle_meals_intent(
            parsed=parsed,
            raw_query=request.query,
            session_ctx=session_ctx,
            connector=connector,
            data=data,
        )

    if handled is None:
        handled = await handle_sport_intent(
            parsed=parsed,
            raw_query=request.query,
            session_ctx=session_ctx,
            sport_connector=sport_connector,
            data=data,
        )

    if handled is None:
        handled = await handle_second_brain_intent(
            parsed=parsed,
            raw_query=request.query,
            session_ctx=session_ctx,
            data=data,
        )

    if handled is None:
        handled = await handle_teach_intent(
            parsed=parsed,
            raw_query=request.query,
            session_ctx=session_ctx,
            data=data,
            session_id=session_id,
        )

    if handled is None:
        handled = await handle_undo_intent(
            parsed=parsed,
            raw_query=request.query,
            session_ctx=session_ctx,
            data=data,
            connector=connector,
            sport_connector=sport_connector,
        )

    if handled is None:
        handled = await handle_simple_reminder(parsed, request.query, session_ctx, session_id)

    if handled is None:
        handled = await handle_assistant_intent(
            parsed=parsed,
            raw_query=request.query,
            session_ctx=session_ctx,
            data=data,
        )

    # Mémorisation d'action réversible pour les ajouts de courses si l'action a réussi
    if parsed.intent == IntentType.ADD_SHOPPING_ITEM and handled is not None:
        raw_it = parsed.parameters.get("items") or parsed.parameters.get("item")
        if isinstance(raw_it, list):
            items_list = raw_it
        elif isinstance(raw_it, str):
            items_list = [raw_it]
        else:
            items_list = [request.query.strip()]
        session_ctx["last_undoable_action"] = {
            "type": "add_shopping_item",
            "items": items_list,
        }
        # Lot d'annulation exact (articles réellement ajoutés) : annulable depuis « Dernières actions ».
        added_names = [it["item"] for it in (data.get("items") or []) if isinstance(it, dict) and it.get("item")]
        if added_names:
            data["undo_batch_id"] = UndoJournal(get_database_manager()).record(
                session_id, [ShoppingAddedUndo(items=added_names)],
            )

    spoken, data = handled
    remember_meal_question(session_ctx, parsed)
    # Ingrédients d'une recette ajoutés par le flux regex : annulables par « annule ça ».
    added_from_recipe = [it["item"] for it in (data.get("added_items") or []) if isinstance(it, dict) and it.get("item")]
    # Mode agent : journal seul, pour que « annule ça » répété remonte aussi les actions de l'agent d'avant.
    if parsed.intent == IntentType.ADD_RECIPE_INGREDIENTS and added_from_recipe:
        data["undo_batch_id"] = UndoJournal(get_database_manager()).record(
            session_id, [ShoppingAddedUndo(items=added_from_recipe)],
        )
        if settings.nlu_mode == "agent":
            session_ctx.pop("last_undoable_action", None)
        else:
            session_ctx["last_undoable_action"] = {"type": "add_shopping_item", "items": added_from_recipe}

    new_trophies = trophy_watch.newly_unlocked()
    if new_trophies:
        spoken = f"{spoken} {trophy_announcement(new_trophies)}"
        data["trophees_debloques"] = [
            {"id": b.id, "title": b.title, "description": b.description, "icon": b.icon} for b in new_trophies
        ]
        # Notification aussi : l'annonce orale passe inaperçue quand le téléphone n'est pas regardé.
        if background_tasks is not None:
            background_tasks.add_task(push_new_trophies, new_trophies)
        else:
            await asyncio.to_thread(push_new_trophies, new_trophies)

    if rayon_reply is not None:
        # Réponse sans rapport : la nouvelle demande a été traitée, puis la question du rayon est reposée.
        spoken = await resume_rayon_question(rayon_reply, spoken, session_ctx, data, connector)

    # Mémorisation du tour dans l'historique de la session pour la continuité conversationnelle
    sess_mgr.record_turn(
        session_id=session_id,
        user_text=request.query,
        assistant_text=spoken,
        actions=turn_actions(data),
        extra_context=session_ctx,
    )

    is_success = parsed.intent != IntentType.UNKNOWN and "error" not in parsed.parameters
    latency_ms = (time.perf_counter() - start_time) * 1000
    error_trace = str(data.get("error")) if data.get("error") else None

    # 4. Traçabilité dans la base de données unifiée SQLite (conversation_logs)
    try:
        db = get_database_manager()
        log_id = db.log_conversation(
            session_id=session_id,
            raw_query=request.query,
            intent=parsed.intent.value,
            parameters=data,
            spoken_response=spoken,
            success=is_success,
            latency_ms=round(latency_ms, 2),
            llm_model=used_llm_model,
            error_trace=error_trace,
        )
        if isinstance(data, dict):
            data["log_id"] = log_id
    except Exception as log_exc:
        logger.warning(f"Impossible d'enregistrer l'échange dans conversation_logs : {log_exc}")

    return InteractionResponse(
        success=is_success,
        spoken_response=spoken,
        intent=parsed,
        data=data,
    )


def _parse_form_context(raw: Optional[str]) -> Dict[str, Any]:
    """Le formulaire multipart transporte le contexte en JSON : il doit décrire un objet."""
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Champ « context » invalide : JSON attendu (ex. {{\"ui_context\": \"courses\"}}), reçu {raw!r} ({exc.msg}).",
        )
    if not isinstance(parsed, dict):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Champ « context » invalide : objet JSON attendu, reçu {type(parsed).__name__}.",
        )
    return parsed


@router.post(
    "/interact/audio",
    response_model=InteractionResponse,
    tags=["Interaction"],
    summary="Point d'entrée multimodal direct pour flux audio (WebM, WAV, OGG, MP3)",
)
async def interact_audio(
    audio_file: UploadFile = File(..., description="Fichier audio brut capté par le client"),
    session_id: Optional[str] = Form(None),
    context: Optional[str] = Form(None, description='Contexte JSON de l\'écran, ex. {"ui_context": "courses"}'),
    background_tasks: BackgroundTasks = None,
):
    """Reçoit un fichier audio, effectue la transcription STT multimodale avec Gemini,
    applique la normalisation phonétique et exécute l'intention associée."""
    request_context = _parse_form_context(context)
    raw_content_type = audio_file.content_type or ""
    content_type = raw_content_type.split(";")[0].strip().lower()
    allowed_prefixes = ("audio/", "video/webm", "video/ogg", "video/mp4")
    if not (content_type.startswith("audio/") or content_type in allowed_prefixes):
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Format de fichier non supporté ({content_type}). Veuillez fournir un fichier audio (WebM, WAV, OGG, MP3, MP4).",
        )

    audio_bytes = await audio_file.read()
    if not audio_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Le flux audio envoyé est vide.",
        )

    stt_service = get_stt_service()
    try:
        transcribed_text = await stt_service.transcribe(
            audio_bytes=audio_bytes, mime_type=content_type, context={"session_id": session_id},
        )
    except STTUnavailableError as exc:
        # Détail modèle par modèle dans les logs ; le téléphone reçoit un message lisible, sans détail technique.
        logger.error(f"Transcription audio impossible : {exc}")
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=exc.user_message)
    except Exception as exc:
        logger.exception(f"Erreur inattendue lors du traitement STT audio : {type(exc).__name__}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Je n'ai pas pu transcrire ton message à cause d'une erreur interne. Réessaie ou tape-le.",
        )

    req = InteractionRequest(
        query=transcribed_text,
        session_id=session_id,
        source="audio_direct",
        context=request_context,
    )
    resp = await interact(request=req, background_tasks=background_tasks)
    resp.transcribed_text = transcribed_text
    return resp


@router.get(
    "/session/history",
    tags=["Interaction"],
    summary="Récupère l'historique conversationnel de la session active (jusqu'à 20 messages)",
)
async def get_session_history(
    session_id: Optional[str] = Query(None, description="Identifiant unique de la session client"),
):
    """Retourne la liste chronologique des messages de la session active."""
    sess_mgr = get_session_manager()
    sid = session_id or "default"
    ctx = sess_mgr.get_session(sid)
    history = ctx.get("history", [])
    return {"session_id": sid, "history": history}


@router.post(
    "/session/reset",
    tags=["Interaction"],
    summary="Réinitialise le contexte et l'historique d'une session conversationnelle",
)
async def reset_session(
    session_id: Optional[str] = Query(None, description="Identifiant unique de la session client à purger"),
):
    """Purge le contexte mémoire d'une session spécifique."""
    sess_mgr = get_session_manager()
    sid = session_id or "default"
    sess_mgr.clear_session(sid)
    return {"status": "cleared", "session_id": sid}



