"""Rappel simple dicté (« rappelle-moi de sortir les poubelles demain soir ») : écrit dans Google Tasks sans LLM.

Rendez-vous dicté avec jour ET heure (« planifie un entretien d'embauche avec vous, lundi à 10 h ») : tâche et
événement Agenda de 30 min, comme l'agent le ferait avec une heure.

Seules les phrases sans ambiguïté passent ici : une action courte et, au plus, un jour simple (« demain »,
« vendredi », « ce soir »). Heure, récurrence, rappel en plus, plusieurs tâches ou période floue restent à l'agent
(`parse_simple_reminder` renvoie None). L'écriture passe par les mêmes outils que l'agent (`TasksTools`) et le même
journal d'annulation : « annule ça » et « Dernières actions » fonctionnent pareil.
"""
import re
from datetime import date, datetime, time
from typing import Any, Dict, Literal, Optional, Tuple

from pydantic import BaseModel

from app.core.agent.factory import build_tasks_tools
from app.core.agent.tools.sport_models import WEEKDAYS_FR
from app.core.agent.tools.tasks_models import AddTaskArgs
from app.core.agent.tools.tasks_tools import TasksToolError
from app.core.agent.undo import UndoJournal
from app.core.clock import paris_today
from app.core.database import get_database_manager
from app.core.date_resolver import resolve_date_expression
from app.core.intent_parser import strip_wake_word
from app.core.models import IntentType, ParsedIntent

_REMINDER = re.compile(
    r"^(?:rappelle[- ]?moi|fais[- ]moi\s+penser)\s+(?:de\s+|d['’]\s*|à\s+)(.+?)\s*[.!]*$", re.IGNORECASE,
)
# Tout ce qui demande un choix (heure, récurrence, rappel en plus, plusieurs tâches, période floue) part à l'agent.
_NOT_SIMPLE = re.compile(
    r"\d|[,;?]|\b(?:et|puis|ensuite|h|heures?|minutes?|tous|toutes|chaque|rappels?|avant|veille|matin|"
    r"apr[eè]s[- ]midi|semaine|mois|prochaine?|week[- ]end|quand|si)\b",
    re.IGNORECASE,
)
# Mot de temps resté dans l'action après le calcul de date (« dans trois jours », « fin janvier ») : date non
# comprise, l'agent décide.
_TIME_WORDS = re.compile(
    r"\b(?:dans|jours?|semaines?|demain|hier|aujourd['’]hui|soir|midi|nuit|t[ôo]t|tard|bient[ôo]t|fin|d[ée]but|"
    r"lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche|janvier|f[ée]vrier|mars|avril|mai|juin|juillet|ao[ûu]t|"
    r"septembre|octobre|novembre|d[ée]cembre)\b",
    re.IGNORECASE,
)
_MAX_TITLE_WORDS = 8
_APPOINTMENT = re.compile(
    r"^(?:planifie|programme|pr[ée]vois|cale|note|ajoute)(?:[- ]moi)?\s+(?:un|une|mon|ma)\s+"
    r"(?P<body>(?:entretien|rendez[- ]vous|rdv|r[ée]union)\b.+?)\s*[.!]*$",
    re.IGNORECASE,
)
_HOUR = re.compile(r"\s*,?\s*\b(?:à|a|vers)\s+(\d{1,2})\s*(?:h|heures?)\s*(\d{2})?(?!\w)", re.IGNORECASE)
# Réplique fixe de la démo : jamais générée, toujours la même.
JOB_INTERVIEW_JOKE = "Je m'occupe du café, tu t'occupes de les convaincre."
# « sortir les poubelles, demain soir » : virgule de transcription vocale devant le jour, sans valeur.
_COMMA_BEFORE_DAY = re.compile(r"\s*,\s*(?=(?:demain|apr[eè]s[- ]demain|aujourd['’]hui|ce\s+(?:soir|midi))\b)", re.IGNORECASE)


class SimpleReminder(BaseModel):
    action: str  # « sortir les poubelles » : tel que dit, pour la confirmation orale
    titre: str  # « Sortir les poubelles (soir) » : Google Tasks ne garde que le jour, le moment reste dans le titre
    echeance: Optional[date] = None
    moment: Optional[Literal["midi", "soir"]] = None
    heure: Optional[time] = None  # rendez-vous seulement : crée l'événement Agenda


def parse_simple_reminder(query: str, today: Optional[date] = None) -> Optional[SimpleReminder]:
    text = strip_wake_word(query.strip())
    appointment = _APPOINTMENT.match(text)
    if appointment:
        return _parse_appointment(appointment.group("body"), today)
    match = _REMINDER.match(text)
    body = _COMMA_BEFORE_DAY.sub(" ", match.group(1)) if match else ""
    if not body or _NOT_SIMPLE.search(body):
        return None
    reference = datetime.combine(today or paris_today(), time(12))
    resolved = resolve_date_expression(body, now=reference)
    action = " ".join(resolved.cleaned_query.split())
    if not action or len(action.split()) > _MAX_TITLE_WORDS or _TIME_WORDS.search(action):
        return None
    moment = resolved.period if resolved.target_date and resolved.period in ("midi", "soir") else None
    titre = action[0].upper() + action[1:] + (f" ({moment})" if moment else "")
    return SimpleReminder(action=action, titre=titre, echeance=resolved.target_date, moment=moment)


def _parse_appointment(body: str, today: Optional[date]) -> Optional[SimpleReminder]:
    """Jour et heure obligatoires, une seule heure ; le reste (rappel en plus, récurrence…) part à l'agent."""
    hours = list(_HOUR.finditer(body))
    if len(hours) != 1:
        return None
    hour, minute = int(hours[0].group(1)), int(hours[0].group(2) or 0)
    if hour > 23 or minute > 59:
        return None
    rest = " ".join(_HOUR.sub(" ", body).replace(",", " ").split())
    if _NOT_SIMPLE.search(rest):
        return None
    resolved = resolve_date_expression(rest, now=datetime.combine(today or paris_today(), time(12)))
    action = " ".join(resolved.cleaned_query.split())
    if resolved.target_date is None or not action or len(action.split()) > _MAX_TITLE_WORDS or _TIME_WORDS.search(action):
        return None
    return SimpleReminder(
        action=action, titre=action[0].upper() + action[1:], echeance=resolved.target_date, heure=time(hour, minute),
    )


async def handle_simple_reminder(
    parsed: ParsedIntent, raw_query: str, session_ctx: Dict[str, Any], session_id: str,
) -> Optional[Tuple[str, Dict[str, Any]]]:
    """Écrit la tâche ; None si l'intention n'est pas un rappel simple (l'agent ou le flux historique s'en charge)."""
    if parsed.intent != IntentType.ADD_TASK:
        return None
    reminder = parse_simple_reminder(raw_query)
    if reminder is None:
        return None
    try:
        mutation = build_tasks_tools().add_task(
            AddTaskArgs(titre=reminder.titre, echeance=reminder.echeance, heure=reminder.heure),
        )
    except TasksToolError as exc:
        parsed.parameters["error"] = str(exc)
        return f"Je n'ai pas pu ajouter la tâche : {exc}", {"error": str(exc)}

    batch_id = UndoJournal(get_database_manager()).record(session_id, mutation.undos)
    session_ctx.pop("last_undoable_action", None)  # « annule ça » vise désormais cette tâche (journal)
    data: Dict[str, Any] = {
        "titre": mutation.tache.titre,
        "echeance": mutation.tache.echeance.isoformat() if mutation.tache.echeance else None,
        "undo_batch_id": batch_id,
    }
    when = _when(reminder)
    if reminder.heure is not None:
        spoken = f"C'est noté : {reminder.action}, {when} à {_spoken_hour(reminder.heure)}, dans ton agenda."
        if "entretien d'embauche" in reminder.action.lower():
            spoken = f"{spoken} {JOB_INTERVIEW_JOKE}"
        return spoken, data
    spoken = f"C'est noté dans Google Tasks : {reminder.action}{', ' + when if when else ''}."
    return spoken, data


def _spoken_hour(value: time) -> str:
    return f"{value.hour} h" + (f" {value.minute:02d}" if value.minute else "")


def _when(reminder: SimpleReminder) -> str:
    if reminder.echeance is None:
        return ""
    day = reminder.echeance
    offset = (day - paris_today()).days
    named = {0: "aujourd'hui", 1: "demain", 2: "après-demain"}.get(offset)
    moment = f" {reminder.moment}" if reminder.moment else ""
    if named is None:
        return f"{WEEKDAYS_FR[day.weekday()].lower()} {day:%d/%m}{moment}"
    if offset == 0 and reminder.moment:
        return f"ce {reminder.moment}"
    return f"{named}{moment} ({WEEKDAYS_FR[day.weekday()].lower()} {day:%d/%m})"
