"""Ce qui a débloqué un trophée, en clair, à partir de la séance qui l'a fait basculer. Fonctions pures, sans état.

Les mots des remarques ne sont pas recopiés du catalogue : chaque mot (ou suite de mots) de la remarque est présenté
seul aux vraies règles, et le premier qui débloque le trophée est le bon. Une règle modifiée reste donc bien expliquée.
"""
from datetime import date as dt_date
from typing import Callable, Dict, List, Optional

from app.connectors.sheets.sport_models import SportBadge, SportSession, SportSessionStatus, format_pace

EvaluateBadges = Callable[[List[SportSession]], List[SportBadge]]

_MONTHS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre",
           "décembre"]
_PUNCTUATION = ".,;:!?…()[]«»\"“”*"
_LONGEST_KEYWORD = 3  # mots : « danseur de pierre », « parti trop vite »
_NEGATION_WORDS = 3  # « pas eu de »
_NEUTRAL_DAY = dt_date(2026, 1, 5)  # lundi ordinaire : ne débloque aucun trophée à lui seul


# ---------- Formats ----------

def _number(value: float, decimals: int = 2) -> str:
    whole, _, fraction = f"{value:,.{decimals}f}".partition(".")
    fraction = fraction.rstrip("0")
    return whole.replace(",", " ") + (f",{fraction}" if fraction else "")


def _pace(seconds: int) -> str:
    return (format_pace(seconds) or "").removeprefix("0")


def _clock(seconds: int) -> str:
    return f"{seconds // 60}:{seconds % 60:02d}"


def _hours(seconds: int) -> str:
    hours, minutes = divmod(seconds // 60, 60)
    if not hours:
        return f"{minutes} min"
    return f"{hours} h {minutes:02d}" if minutes else f"{hours} h"


def _long_date(day: dt_date) -> str:
    return f"{'1er' if day.day == 1 else day.day} {_MONTHS[day.month - 1]} {day.year}"


# ---------- Trophées à condition : mesures de la séance ----------
# Seuils identiques à ceux du catalogue ; les cas limites sont vérifiés dans tests/test_sport_badge_reasons.py.

def _speed(session: SportSession) -> float:
    return session.distance_km / (session.duree_secondes / 3600) if session.distance_km and session.duree_secondes else 0.0


def _session_day(session: SportSession) -> str:
    return f"Séance du {_long_date(session.date)}."


def _pi(s: SportSession) -> Optional[str]:
    if s.distance_km and abs(s.distance_km - 3.14) <= 0.03:
        return f"Distance de {_number(s.distance_km)} km : le nombre Pi (3,14 km, à 30 m près)."
    return "Durée de 31:41 pile." if s.duree_secondes == 1901 else None


def _forty_two(s: SportSession) -> Optional[str]:
    return "Durée de 42:00 pile." if s.duree_secondes == 2520 else f"Distance de {_number(s.distance_km or 0)} km."


def _scribe(s: SportSession) -> str:
    return f"Tu as écrit {len((s.remarques or '').split())} mots dans les remarques de cette séance (il en fallait 25)."


_SESSION_FACTS: Dict[str, Callable[[SportSession], Optional[str]]] = {
    "pop_otis_scribe": _scribe,
    "pop_otis_porte_gauche": lambda s: (
        f"Allure de {_pace(s.allure_secondes)} /km (il fallait descendre sous 5:00)."
        if s.allure_secondes and s.allure_secondes < 300 else None),
    "pop_lotr_vous_ne_passerez_pas": lambda s: (
        f"{_number(s.denivele_d_plus)} m de D+ en une séance (il en fallait 200)." if (s.denivele_d_plus or 0) >= 200 else None),
    "pop_roshar_pont_quatre": lambda s: (
        f"Effort ressenti de {s.ressenti_rpe}/10 (il fallait 9 ou 10)." if (s.ressenti_rpe or 0) >= 9 else None),
    "pop_roshar_marcheur_du_vent": lambda s: (
        f"Vitesse moyenne de {_number(s.vitesse_kmh)} km/h (il en fallait 12)." if (s.vitesse_kmh or 0) >= 12 else None),
    "pop_roshar_fulgurance": lambda s: (
        f"Allure de {_pace(s.allure_secondes)} /km (il fallait 5:15 ou mieux)."
        if s.allure_secondes and s.allure_secondes <= 315 else None),
    "pop_asterix_ciel": lambda s: (
        f"Météo notée {s.meteo_note}/10 en difficulté (il fallait 9)." if (s.meteo_note or 0) >= 9 else None),
    "pop_wow_leeroy": lambda s: "Effort ressenti de 10/10, le maximum." if s.ressenti_rpe == 10 else None,
    "pop_wow_monture": lambda s: (
        f"{_number(s.distance_km or 0)} km à {_number(_speed(s), 1)} km/h de moyenne (il fallait 13 km/h sur 5 km ou plus)."),
    "secret_pi_runner": _pi,
    "secret_chrono_rond": lambda s: f"Durée de {_clock(s.duree_secondes or 0)} : zéro seconde au compteur.",
    "secret_42": _forty_two,
    "secret_palindrome": lambda s: f"Distance de {_number(s.distance_km or 0)} km, qui se lit pareil dans les deux sens.",
    "secret_nouvel_an": _session_day,
    "secret_noel": _session_day,
    "secret_29_fevrier": _session_day,
    "secret_vendredi_13": lambda s: f"Séance du vendredi {_long_date(s.date)}.",
}


# ---------- Trophées à compteur ----------

_COUNTERS: Dict[str, str] = {
    "resilience_tibia": "{n} séances d'affilée sans douleur signalée dans tes remarques.",
    "reg_7_seances_semaine": "{n}e séance de la semaine.",
    "reg_4seances_8semaines": "{n} semaines d'affilée à 4 séances ou plus avec celle-ci.",
    "pop_asterix_marmite": "{n} séances en 7 jours avec celle-ci.",
    "pop_asterix_12_travaux": "{n} semaines d'affilée à 3 séances ou plus avec celle-ci.",
    "pop_asterix_rome": "{n} semaines d'affilée avec au moins une séance.",
    "pop_scadrial_fils_des_brumes": "{n} séances dans le même mois avec celle-ci.",
    "pop_roshar_gloryspren": "Avec {km} km, tu as battu pour la {n}e fois ton record de plus longue sortie.",
}


def _counter_reason(badge: SportBadge, session: SportSession) -> str:
    target = badge.target_value or 0.0
    km = _number(session.distance_km or 0)
    if badge.id.startswith("mono_dist"):
        return f"{km} km d'une seule traite (il en fallait {_number(target)})."
    if badge.id.startswith("mono_duree"):
        # Objectif en heures arrondi à 0,1 dans le badge (1 h 15 → 1,2) : la valeur exacte est dans l'identifiant.
        return f"{_hours(session.duree_secondes or 0)} d'une seule traite (il fallait {_mono_hours(badge.id)})."
    if badge.id == "pop_lotr_trois_chasseurs":
        return (f"Avec les {km} km de cette séance, tu as atteint {_number(badge.current_value)} km sur 3 mois glissants "
                f"(palier : {_number(target)} km).")
    amounts = {"km": f"{km} km", "m": f"{_number(session.denivele_d_plus or 0)} m de D+", "h": _hours(session.duree_secondes or 0)}
    if badge.unit in amounts:
        return (f"Avec les {amounts[badge.unit]} de cette séance, ton total est passé à {_number(badge.current_value)} {badge.unit} "
                f"(palier : {_number(target)} {badge.unit}).")
    count = _number(badge.current_value)
    if badge.id.startswith("meteo_"):
        return f"{count}e séance par météo difficile."
    if badge.id in _COUNTERS:
        return _COUNTERS[badge.id].format(n=count, km=km)
    unit = "séances de renforcement" if badge.id.startswith("renfo_") else badge.unit
    return f"Cette séance porte ton compteur à {count} {unit} (il en fallait {_number(target)})."


def _mono_hours(badge_id: str) -> str:
    hours, _, minutes = badge_id.removeprefix("mono_duree_").partition("h")
    return f"{hours} h {minutes}".strip()


# ---------- Mots des remarques ----------

def trigger_phrase(badge_id: str, session: SportSession, evaluate: EvaluateBadges) -> Optional[str]:
    """Plus courte suite de mots de la remarque qui débloque le trophée à elle seule, telle qu'elle a été écrite."""
    raw = (session.remarques or "").split()

    def unlocks(text: str) -> bool:
        probe = SportSession(date=_NEUTRAL_DAY, semaine=2, statut=SportSessionStatus.REALISE, remarques=text)
        return any(b.id == badge_id and b.is_unlocked for b in evaluate([probe]))

    for size in range(1, _LONGEST_KEYWORD + 1):
        for start in range(len(raw) - size + 1):
            phrase = " ".join(raw[start:start + size]).strip(_PUNCTUATION)
            # Relu avec les mots qui précèdent : dans « pas de vent », « vent » seul tromperait.
            if phrase and unlocks(phrase) and unlocks(" ".join(raw[max(0, start - _NEGATION_WORDS):start + size])):
                return phrase
    return None


# ---------- Point d'entrée ----------

def explain_unlock(
    badge: SportBadge, session: SportSession, history: List[SportSession], evaluate: EvaluateBadges,
) -> str:
    """Raison du déblocage. `badge` et `history` : état juste après `session`, qui a fait basculer le trophée."""
    bad_weather = badge.id.startswith("meteo_") or badge.id == "resilience_guerrier"
    if badge.unit and not bad_weather:
        return _counter_reason(badge, session)

    facts: List[Optional[str]] = []
    if bad_weather and (badge.target_value or 0) > 1:
        facts.append(_counter_reason(badge, session))
    elif badge.id == "pop_lotr_retour_roi":
        previous = max(s.date for s in history if s.date < session.date)
        facts.append(f"Reprise après {(session.date - previous).days} jours sans séance (il en fallait 21).")
    elif badge.id == "pop_roshar_ideaux_radieux" and len(history) >= 15:
        facts.append(f"C'était ta {len(history)}e séance.")
    elif badge.id in _SESSION_FACTS:
        facts.append(_SESSION_FACTS[badge.id](session))

    phrase = trigger_phrase("meteo_1" if bad_weather else badge.id, session, evaluate)
    if phrase:
        facts.append(f"Tu as écrit « {phrase} » dans les remarques de cette séance.")
    return " ".join(f for f in facts if f) or badge.description
