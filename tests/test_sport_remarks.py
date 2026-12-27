"""Mots des remarques qui débloquent un trophée : mot entier et non nié (décision d'Alexis du 27/12)."""
from datetime import date

import pytest

from app.connectors.sheets.sport_models import SportSession, SportSessionStatus
from app.core.sport_gamification_service import SportGamificationService


def _badge(badge_id: str, *remarks: str, **fields):
    sessions = [
        SportSession(id=i, date=date(2026, 3, 2 + i), semaine=10, statut=SportSessionStatus.REALISE, remarques=text, **fields)
        for i, text in enumerate(remarks)
    ]
    return next(b for b in SportGamificationService().compute_summary(sessions).badges if b.id == badge_id)


@pytest.mark.parametrize("badge_id, remark", [
    ("meteo_1", "Comme souvent, tranquille"),
    ("pop_lotr_pas_un_orque", "Seulement 5 km"),
    ("pop_roshar_spren_douleur", "Endurance fondamentale"),
    ("pop_roshar_danseur_de_pierre", "Tout proche de la maison"),
    ("pop_otis_lion", "Un million de pas"),
    ("pop_otis_porte_gauche", "Un ami m'apporte de l'eau"),
    ("pop_roshar_marcheur_du_vent", "Survoler le parcours"),
    ("pop_otis_itineris", "Foulée naturelle"),
    ("meteo_1", "Pas de vent, grand soleil"),
    ("meteo_1", "Ni pluie ni froid"),
    ("meteo_1", "J'ai pas eu froid"),
    ("pop_roshar_haute_tempete", "Finalement pas d'orage"),
    ("pop_asterix_idefix", "Sans chien cette fois"),
    ("pop_roshar_spren_douleur", "Pas dur du tout"),
])
def test_part_of_a_word_or_a_negated_word_unlocks_nothing(badge_id, remark):
    assert not _badge(badge_id, remark).is_unlocked


@pytest.mark.parametrize("badge_id, remark", [
    ("meteo_1", "Vent de face"),
    ("meteo_1", "Temps venteux"),
    ("meteo_1", "Pas de pluie mais du vent"),
    ("meteo_1", "Chemin boueux"),
    ("pop_asterix_idefix", "Deux chiens m'ont suivi"),
    ("pop_lotr_pas_un_orque", "Matin brumeux"),
    ("pop_lotr_pas_un_orque", "Je n'étais pas pressé, seul au monde"),
    ("pop_roshar_haute_tempete", "Sous l'orage"),
    ("pop_wow_leeroy", "J'ai explosé au 5e"),
    ("pop_roshar_hoid", "On a rigolé"),
    ("pop_otis_itineris", "Sortie sans musique"),
    ("pop_otis_pierres", "Pas de pierres, pas de construction !"),  # la réplique du film
    ("pop_lotr_vous_ne_passerez_pas", "Vous ne passerez pas !"),
])
def test_whole_words_plurals_and_real_variants_still_unlock(badge_id, remark):
    assert _badge(badge_id, remark).is_unlocked


def test_pain_free_streak_is_not_broken_by_the_absence_of_pain():
    assert _badge("resilience_tibia", "Sans douleur", "Pas mal", "Malgré la chaleur", "Rythme normal", "Aucune douleur").is_unlocked
    assert not _badge("resilience_tibia", "", "", "Douleurs au tibia", "", "").is_unlocked
    assert not _badge("resilience_tibia", "", "", "Alerte périostite", "", "").is_unlocked


def test_reason_ignores_a_negated_word():
    fast = _badge("pop_roshar_marcheur_du_vent", "Pas de rafales", distance_km=12.0, duree_secondes=3600)
    assert fast.unlock_reason == "Vitesse moyenne de 12 km/h (il en fallait 12)."
    assert "« vent »" in _badge("meteo_1", "Pas de pluie mais du vent").unlock_reason
