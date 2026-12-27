"""Outil agent de planning hebdomadaire : le coach Gemini propose, les séances sont créées sans rien écraser."""
from datetime import date as dt_date
from datetime import timedelta
import logging
from typing import List, Literal, Optional, Protocol, Tuple

from pydantic import BaseModel, Field

from app.connectors.sheets.sport_models import SportPlannedSessionProposal, SportSessionType, SportWeeklyPlanProposal
from app.core.agent.tool_registry import AgentTool
from app.core.agent.tools.sport_models import (
    WEEKDAYS_FR,
    FindSessionsArgs,
    PlanSessionArgs,
    SessionView,
    UndoSnapshot,
    StrictArgs,
)
from app.core.agent.tools.sport_tools import SportToolError, SportTools
from app.core.sport_day_limits import DayLimits

logger = logging.getLogger(__name__)

Weekday = Literal["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
HARD_RUNS = (SportSessionType.FRACTIONNE, SportSessionType.SORTIE_LONGUE)  # jamais deux jours de suite si possible


class WeeklyCoach(Protocol):
    async def plan_weekly_training(
        self, query: str = "", target_week: Optional[int] = None, target_year: Optional[int] = None,
        limits: DayLimits = DayLimits(),
    ) -> SportWeeklyPlanProposal: ...


class PlanWeekArgs(StrictArgs):
    # Pas de numéro de semaine : Gemini se trompait (« la semaine prochaine » planifiait la semaine en cours).
    semaine: Optional[Literal["en_cours", "prochaine"]] = Field(
        None, description="prochaine : « la semaine prochaine » ; en_cours : « cette semaine » ; vide si rien n'est dit.",
    )
    jour_de_la_semaine: Optional[dt_date] = Field(
        None, description="Seulement pour une semaine plus lointaine (« la semaine du 11 ») : un jour de cette semaine.",
    )
    jours_sans_course: List[Weekday] = Field(
        default_factory=list,
        description="Jours où l'utilisateur ne peut ou ne veut pas courir (« je ne peux pas courir lundi »).",
    )
    jours_indisponibles: List[Weekday] = Field(
        default_factory=list, description="Jours sans aucune séance (« je ne suis pas dispo jeudi », « rien mardi »).",
    )
    consignes: Optional[str] = Field(None, description="Autres souhaits de l'utilisateur pour la semaine, en français.")

    def limits(self) -> DayLimits:
        return DayLimits(
            no_run={WEEKDAYS_FR.index(day) for day in self.jours_sans_course},
            unavailable={WEEKDAYS_FR.index(day) for day in self.jours_indisponibles},
        )


class SkippedDay(BaseModel):
    date: Optional[dt_date] = None
    type_seance: SportSessionType
    raison: str


class WeeklyPlanResult(BaseModel):
    a_annoncer: str = Field(description="Bilan exact à dire : séances créées et jours non créés.")
    created: List[SessionView]
    skipped: List[SkippedDay]
    undos: List[UndoSnapshot]


def _announcement(created: List[SessionView], skipped: List[SkippedDay]) -> str:
    """Bilan de ce qui est créé. Le résumé oral du coach décrit sa proposition, séances non créées comprises : Otis
    annonçait des séances absentes du carnet (journal de prod, 13/12)."""
    def day(value: Optional[dt_date]) -> str:
        return f" {WEEKDAYS_FR[value.weekday()]} {value:%d/%m}" if value else ""

    done = ", ".join(f"{s.type_seance.value}{day(s.date)}" for s in created)
    text = f"Séances créées : {done}." if done else "Aucune séance créée."
    if skipped:
        text += f" Non créées : {', '.join(f'{s.type_seance.value}{day(s.date)} ({s.raison})' for s in skipped)}."
    return text


class WeeklyPlanningTool:
    def __init__(self, sport_tools: SportTools, coach: WeeklyCoach) -> None:
        self.sport_tools = sport_tools
        self.coach = coach

    def _iso_week(self, args: PlanWeekArgs) -> Tuple[Optional[int], Optional[int]]:
        """(semaine, année) ISO visées ; vides : le coach choisit la semaine en cours, ou la suivante le dimanche."""
        if args.semaine is not None:
            day = self.sport_tools.today() + timedelta(weeks=1 if args.semaine == "prochaine" else 0)
        elif args.jour_de_la_semaine is not None:
            day = args.jour_de_la_semaine
        else:
            return None, None
        iso = day.isocalendar()
        return iso.week, iso.year

    def _is_free(self, day: dt_date) -> bool:
        return not self.sport_tools.find_sport_sessions(FindSessionsArgs(date_from=day, date_to=day))

    def _move_refused_sessions(self, seances: List[SportPlannedSessionProposal], limits: DayLimits) -> List[SkippedDay]:
        """Le coach place parfois une séance un jour refusé : elle passe au jour libre le plus proche de la semaine.

        Modifie les dates de `seances` et en retire celles qu'aucun jour ne peut recevoir (renvoyées)."""
        today = self.sport_tools.today()
        refused = [s for s in seances if s.date_seance and s.date_seance >= today and not limits.allow(s.date_seance, s.type_seance)]
        kept = {s.date_seance: s.type_seance for s in seances if s not in refused}
        dropped: List[SkippedDay] = []
        for seance in refused:
            day = seance.date_seance
            monday = day - timedelta(days=day.weekday())
            options = [
                d for d in (monday + timedelta(days=i) for i in range(7))
                if d >= today and d not in kept and limits.allow(d, seance.type_seance) and self._is_free(d)
            ]
            if not options:
                dropped.append(SkippedDay(
                    date=day, type_seance=seance.type_seance, raison="jour refusé, aucun autre jour libre",
                ))
                seances.remove(seance)
                continue

            def cost(option: dt_date) -> Tuple[bool, int, dt_date]:
                neighbours = (kept.get(option - timedelta(days=1)), kept.get(option + timedelta(days=1)))
                strained = seance.type_seance in HARD_RUNS and any(n in HARD_RUNS for n in neighbours)
                return strained, abs((option - day).days), option

            seance.date_seance = min(options, key=cost)
            kept[seance.date_seance] = seance.type_seance
            logger.info(f"Planning : {seance.type_seance.value} déplacé du {day} (jour refusé) au {seance.date_seance}.")
        return dropped

    async def plan_weekly_training(self, args: PlanWeekArgs) -> WeeklyPlanResult:
        week, year = self._iso_week(args)
        limits = args.limits()
        try:
            proposal = await self.coach.plan_weekly_training(
                query=args.consignes or "", target_week=week, target_year=year, limits=limits,
            )
        except Exception as exc:
            logger.error(f"Planning hebdomadaire : échec du coach ({exc})", exc_info=True)
            raise SportToolError(f"Planification hebdomadaire impossible : {exc}") from exc

        today = self.sport_tools.today()
        created: List[SessionView] = []
        seances = list(proposal.seances)
        skipped = self._move_refused_sessions(seances, limits)
        undos: List[UndoSnapshot] = []
        for seance in sorted(seances, key=lambda s: s.date_seance or dt_date.max):
            day = seance.date_seance
            if day is None:
                skipped.append(SkippedDay(type_seance=seance.type_seance, raison="date non calculée par le coach"))
                continue
            if day < today:
                skipped.append(SkippedDay(date=day, type_seance=seance.type_seance, raison="jour passé"))
                continue
            busy = self.sport_tools.find_sport_sessions(FindSessionsArgs(date_from=day, date_to=day))
            if busy:
                occupied = ", ".join(f"{s.type_seance.value} {s.statut.value}" for s in busy)
                skipped.append(SkippedDay(date=day, type_seance=seance.type_seance, raison=f"jour déjà occupé ({occupied})"))
                continue
            result = self.sport_tools.plan_sport_session(PlanSessionArgs(
                date=day,
                type_seance=seance.type_seance,
                distance_km=seance.distance_km,
                duree_secondes=seance.duree_minutes * 60 if seance.duree_minutes else None,
                programme=seance.programme,
                remarques=seance.remarques_coach,
                allure_cible=seance.allure_cible,
                vitesse_cible=seance.vitesse_cible,
            ))
            created.append(result.session)
            undos.append(result.undo)

        return WeeklyPlanResult(a_annoncer=_announcement(created, skipped), created=created, skipped=skipped, undos=undos)


def weekly_planning_tool_definitions(tool: WeeklyPlanningTool) -> List[AgentTool]:
    return [AgentTool(
        name="plan_weekly_training",
        description=(
            "Génère avec le coach le planning d'entraînement de la semaine à partir de l'historique, "
            "puis crée les séances prévues. Tout jour refusé par l'utilisateur va dans jours_sans_course ou "
            "jours_indisponibles, jamais seulement dans consignes. Les jours passés ou déjà occupés sont ignorés et signalés. "
            "Annonce seulement ce que contient a_annoncer."
        ),
        args_model=PlanWeekArgs,
        handler=tool.plan_weekly_training,
    )]
