"""Trophées débloqués pendant un tour de conversation, pour qu'Otis les annonce.

Rien n'est stocké : les trophées se déduisent de l'historique des séances. On garde les séances d'avant le tour et,
seulement si elles ont changé, on compare les trophées débloqués avant et après. Une annulation qui reverrouille
un trophée n'annonce rien.
"""
import re
from typing import List, Optional

from app.connectors.sheets.sport_models import SportBadge, SportSession
from app.core.sport_gamification_service import SportGamificationService

_service = SportGamificationService()
# Émojis et pictogrammes des titres : la synthèse vocale les lirait (« clap de cinéma »).
_NOT_SPOKEN = re.compile(r"[^\w\s'’!?.,:;()/-]+")


class TrophyWatch:
    def __init__(self, sport_connector) -> None:
        self._connector = sport_connector
        self._before: Optional[List[SportSession]] = sport_connector.get_all_sessions() if sport_connector else None

    def newly_unlocked(self) -> List[SportBadge]:
        if self._before is None:
            return []
        after = self._connector.get_all_sessions()
        if after == self._before:
            return []
        already = {b.id for b in _service.unlocked_badges(self._before)}
        return [b for b in _service.unlocked_badges(after) if b.id not in already]


def _spoken(text: str) -> str:
    return " ".join(_NOT_SPOKEN.sub("", text).split())


def trophy_announcement(badges: List[SportBadge]) -> str:
    if len(badges) == 1:
        badge = badges[0]
        return f"Trophée débloqué : {_spoken(badge.title)} ! {_spoken(badge.description).rstrip('.')}."
    titles = [_spoken(b.title) for b in badges]
    return f"Trophées débloqués : {', '.join(titles[:-1])} et {titles[-1]} !"
