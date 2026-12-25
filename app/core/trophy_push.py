"""Notification push des trophées débloqués, quelle que soit la façon d'enregistrer la séance."""
from typing import Iterator, List

from fastapi import Depends

from app.connectors.sheets.sport_models import SportBadge
from app.core.database import get_database_manager
from app.core.push_models import PushMessage
from app.core.push_service import PushService
from app.core.trophy_watch import TrophyWatch

TROPHIES_URL = "/app?action=sport_gamification"


def _message(badges: List[SportBadge]) -> PushMessage:
    tag = "trophees-" + "-".join(b.id for b in badges)
    if len(badges) == 1:
        return PushMessage(title="🏆 Trophée débloqué", body=f"{badges[0].title} : {badges[0].description}",
                           url=TROPHIES_URL, tag=tag)
    return PushMessage(title=f"🏆 {len(badges)} trophées débloqués", body=", ".join(b.title for b in badges),
                       url=TROPHIES_URL, tag=tag)


def push_new_trophies(badges: List[SportBadge]) -> None:
    if badges:
        PushService(get_database_manager()).broadcast(_message(badges))


def trophy_push_dependency(get_connector):
    """Dépendance des routes qui modifient une séance : compare les trophées avant et après, puis notifie.

    La suite du `yield` ne s'exécute que si la route a réussi. Sans téléphone abonné, rien n'est calculé.
    """
    def notify_new_trophies(connector=Depends(get_connector)) -> Iterator[None]:
        if not get_database_manager().list_push_subscriptions():
            yield
            return
        watch = TrophyWatch(connector)
        yield
        push_new_trophies(watch.newly_unlocked())

    return notify_new_trophies
