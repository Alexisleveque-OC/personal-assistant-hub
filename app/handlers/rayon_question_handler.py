"""Question « dans quel rayon ? » dans /interact : posée par la voie rapide ou l'agent, réponse traitée sans LLM."""
import logging
from typing import Any, Dict, List, Optional, Sequence

from pydantic import BaseModel

from app.config import settings
from app.connectors.sheets.meals_connector import MealsShoppingConnector
from app.core.agent.undo import UndoJournal
from app.core.database import get_database_manager
from app.core.llm.rayon_suggester import get_rayon_suggester
from app.core.models import IntentType, ParsedIntent
from app.core.shopping.rayon_questions import (
    RAYON_QUESTION_KEY, PendingRayonQuestion, RayonAnswer, RayonQuestions, repeated_question_text,
)

logger = logging.getLogger(__name__)


class RayonReplyOutcome(BaseModel):
    parsed: ParsedIntent
    spoken: str
    data: Dict[str, Any]
    consumed: bool
    waiting: Optional[PendingRayonQuestion] = None  # phrase sans rapport : question à reposer après l'avoir traitée


def unknown_articles(connector: Any, items: Sequence[str]) -> List[str]:
    """Articles absents du catalogue des rayons (Ingredients_Rayons, Hors_Repas)."""
    unknown = []
    for item in items:
        resolved = connector.resolve_rayon(connector.clean_item_name(item))
        # Connecteur simulé (MagicMock) sans catalogue : tout article est considéré comme connu.
        if isinstance(resolved, tuple) and len(resolved) == 2 and isinstance(resolved[1], str):
            unknown.append(item)
    return unknown


async def ask_rayon_question(articles: Sequence[str], session_ctx: Dict[str, Any], connector: MealsShoppingConnector) -> str:
    """Mémorise la question en session et retourne son texte : rien n'est ajouté avant la réponse."""
    pending, question = await RayonQuestions(connector, get_rayon_suggester()).ask(articles)
    session_ctx[RAYON_QUESTION_KEY] = pending.model_dump()
    return question


async def handle_rayon_reply(
    query: str, session_id: str, session_ctx: Dict[str, Any], connector: Optional[MealsShoppingConnector],
) -> Optional[RayonReplyOutcome]:
    """Traite la réponse à une question de rayon en attente ; None s'il n'y en a pas."""
    raw = session_ctx.pop(RAYON_QUESTION_KEY, None)
    if raw is None:
        return None
    pending = PendingRayonQuestion.model_validate(raw)
    if connector is None:
        logger.warning(f"Question de rayon pour « {pending.article} » abandonnée : classeur Repas & Courses indisponible.")
        return None

    if pending.en_pause:  # la phrase répond à l'autre question d'Otis, pas à celle du rayon
        return RayonReplyOutcome(
            parsed=ParsedIntent(intent=IntentType.UNKNOWN, confidence=0.0, parameters={}, raw_query=query),
            spoken="", data={}, consumed=False, waiting=pending.model_copy(update={"en_pause": False}),
        )

    answer = await RayonQuestions(connector, get_rayon_suggester()).answer(query, pending)
    data: Dict[str, Any] = {}
    if answer.added:
        data["items"] = [item.model_dump() for item in answer.added]  # toast « article(s) ajouté(s) »
        batch_id = _journalize(session_id, session_ctx, answer)
        if batch_id is not None:
            data["undo_batch_id"] = batch_id  # annulable depuis « Dernières actions »
    if answer.next_question and answer.consumed:
        session_ctx[RAYON_QUESTION_KEY] = data["rayon_question"] = answer.next_question.model_dump()
    rayon = answer.added[0].rayon if answer.added and answer.consumed else None
    return RayonReplyOutcome(
        parsed=ParsedIntent(intent=IntentType.CHOOSE_RAYON, confidence=1.0, parameters={"rayon": rayon}, raw_query=query),
        spoken=answer.spoken,
        data=data,
        consumed=answer.consumed,
        waiting=None if answer.consumed else answer.next_question,
    )


async def resume_rayon_question(
    reply: RayonReplyOutcome, spoken: str, session_ctx: Dict[str, Any], data: Dict[str, Any], connector: Any,
) -> str:
    """Après une phrase sans rapport avec la question de rayon : réponse complète à dire, question reposée comprise."""
    if reply.waiting is not None:
        question = await _question_to_repeat(reply.waiting, spoken, session_ctx, connector)
        if RAYON_QUESTION_KEY in session_ctx:
            data[RAYON_QUESTION_KEY] = session_ctx[RAYON_QUESTION_KEY]
        return f"{spoken} {question}".strip()
    return f"{reply.spoken} {spoken}"


async def _question_to_repeat(
    waiting: PendingRayonQuestion, spoken: str, session_ctx: Dict[str, Any], connector: Any,
) -> str:
    """Remet la question en session et retourne son texte, vide si elle est réglée ou doit attendre."""
    # La phrase a pu donner le rayon elle-même (« mets le papier cadeau en hygiène »).
    articles = unknown_articles(connector, [waiting.article, *waiting.queue])
    if not articles:
        return ""
    newer = session_ctx.get(RAYON_QUESTION_KEY)
    if newer:  # la phrase contenait un autre article inconnu, déjà demandé : l'ancien passe après
        asked = PendingRayonQuestion.model_validate(newer)
        known = {asked.article, *asked.queue}
        queue = asked.queue + [a for a in articles if a not in known]
        session_ctx[RAYON_QUESTION_KEY] = asked.model_copy(update={"queue": queue}).model_dump()
        return ""
    if articles[0] != waiting.article:
        return await ask_rayon_question(articles, session_ctx, connector)
    otis_asks = spoken.rstrip().endswith("?")
    session_ctx[RAYON_QUESTION_KEY] = waiting.model_copy(
        update={"queue": articles[1:], "en_pause": otis_asks},
    ).model_dump()
    return "" if otis_asks else repeated_question_text(waiting)


def _journalize(session_id: str, session_ctx: Dict[str, Any], answer: RayonAnswer) -> Optional[int]:
    """« Annule ça » : annulation exacte par le journal en mode agent (article + rayon appris), legacy sinon."""
    batch_id = UndoJournal(get_database_manager()).record(session_id, list(answer.undos))
    if settings.nlu_mode == "agent":
        session_ctx.pop("last_undoable_action", None)
    else:
        session_ctx["last_undoable_action"] = {"type": "add_shopping_item", "items": [it.item for it in answer.added]}
    return batch_id
