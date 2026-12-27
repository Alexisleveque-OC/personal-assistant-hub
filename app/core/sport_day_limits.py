"""Jours refusés par l'utilisateur pour le planning de la semaine : règle partagée par le coach et par l'application."""
from datetime import date
from typing import FrozenSet, Iterable, List

from pydantic import BaseModel, ConfigDict

from app.connectors.sheets.sport_models import SportSessionType

WEEKDAYS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")


def _names(days: Iterable[int]) -> str:
    return ", ".join(WEEKDAYS[day] for day in sorted(days))


class DayLimits(BaseModel):
    """Jours en numéro (0 = lundi)."""
    model_config = ConfigDict(frozen=True)

    no_run: FrozenSet[int] = frozenset()  # pas de course ; le renforcement reste possible
    unavailable: FrozenSet[int] = frozenset()  # aucune séance

    @property
    def is_empty(self) -> bool:
        return not (self.no_run or self.unavailable)

    def allow(self, day: date, session_type: SportSessionType) -> bool:
        weekday = day.weekday()
        return weekday not in self.unavailable and (
            session_type == SportSessionType.RENFORCEMENT or weekday not in self.no_run
        )

    def open_day_names(self) -> List[str]:
        """Jours où au moins un type de séance est possible, écrits comme dans la réponse du coach (« Lundi »)."""
        return [name.capitalize() for day, name in enumerate(WEEKDAYS) if day not in self.unavailable]

    def instruction(self) -> str:
        """Consigne au coach, prioritaire sur sa semaine type."""
        parts = []
        if self.no_run:
            parts.append(f"aucune course : {_names(self.no_run)} (renforcement possible)")
        if self.unavailable:
            parts.append(f"aucune séance : {_names(self.unavailable)}")
        return (
            f"JOURS REFUSÉS PAR ALEXIS ({' ; '.join(parts)}). Cette règle passe avant la semaine type : garde le même nombre "
            "de séances, déplace celles de ces jours sur un autre jour, sans mettre le Fractionné et la Sortie Longue "
            "deux jours de suite."
        )
