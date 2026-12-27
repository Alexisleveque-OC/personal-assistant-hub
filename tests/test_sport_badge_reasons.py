"""Détail d'un trophée : séance qui l'a débloqué et raison en clair, tirée de la vraie règle."""
from datetime import date, timedelta
from typing import List

import pytest

from app.connectors.sheets.sport_models import SportBadge, SportSession, SportSessionStatus, SportSessionType
from app.core.sport_gamification_service import SportGamificationService


def _s(day: str = "2026-03-03", sid: int = 1, **kw) -> SportSession:
    d = date.fromisoformat(day)
    kw.setdefault("type_seance", SportSessionType.EF)
    return SportSession(id=sid, date=d, semaine=d.isocalendar()[1], statut=SportSessionStatus.REALISE, **kw)


def _days(count: int, step: int = 1, start: str = "2026-03-02", **kw) -> List[SportSession]:
    first = date.fromisoformat(start)
    return [_s((first + timedelta(days=i * step)).isoformat(), sid=i + 1, **kw) for i in range(count)]


def _badge(sessions: List[SportSession], badge_id: str) -> SportBadge:
    return next(b for b in SportGamificationService().compute_summary(sessions).badges if b.id == badge_id)


def _wrote(word: str) -> str:
    return f"Tu as écrit « {word} » dans les remarques de cette séance."


# Trophées à condition : une séance qui les débloque, et la raison attendue.
CONDITIONS = [
    ("pop_otis_situation", dict(remarques="Belle rencontre en route"), _wrote("rencontre")),
    ("pop_otis_pierres", dict(remarques="Passage par le chantier."), _wrote("chantier")),
    ("pop_otis_lion", dict(remarques="Sous une chaleur écrasante !"), _wrote("chaleur écrasante")),
    ("pop_otis_scribe", dict(remarques="mot " * 27), "Tu as écrit 27 mots dans les remarques de cette séance (il en fallait 25)."),
    ("pop_otis_porte_gauche", dict(distance_km=10.0, duree_secondes=2990), "Allure de 4:59 /km (il fallait descendre sous 5:00)."),
    ("pop_otis_porte_gauche", dict(remarques="Devant la porte"), _wrote("porte")),
    ("pop_otis_itineris", dict(remarques="Footing sans musique, top"), _wrote("sans musique")),
    ("pop_lotr_second_dejeuner", dict(remarques="Un croissant après"), _wrote("croissant")),
    ("pop_lotr_vous_ne_passerez_pas", dict(denivele_d_plus=200), "200 m de D+ en une séance (il en fallait 200)."),
    ("pop_lotr_vous_ne_passerez_pas", dict(remarques="Vous ne passerez pas"), _wrote("passerez pas")),
    ("pop_lotr_anneau_unique", dict(remarques="Un tour du lac tranquille"), _wrote("tour du lac")),
    ("pop_lotr_pas_un_orque", dict(remarques="Dans la brume"), _wrote("brume")),
    ("pop_roshar_pont_quatre", dict(ressenti_rpe=9), "Effort ressenti de 9/10 (il fallait 9 ou 10)."),
    ("pop_roshar_pont_quatre", dict(remarques="Pont Quatre !"), _wrote("Pont Quatre")),
    ("pop_roshar_haute_tempete", dict(remarques="Gros orage"), _wrote("orage")),
    ("pop_roshar_marcheur_du_vent", dict(distance_km=12.0, duree_secondes=3600), "Vitesse moyenne de 12 km/h (il en fallait 12)."),
    ("pop_roshar_marcheur_du_vent", dict(remarques="De belles rafales, ça poussait"), _wrote("rafales")),
    ("pop_roshar_danseur_de_pierre", dict(remarques="Sur un sentier"), _wrote("sentier")),
    ("pop_roshar_ideaux_radieux", dict(remarques="J'ai prêté serment"), _wrote("serment")),
    ("pop_roshar_fulgurance", dict(distance_km=10.0, duree_secondes=3150), "Allure de 5:15 /km (il fallait 5:15 ou mieux)."),
    ("pop_roshar_fulgurance", dict(remarques="Fulgurance"), _wrote("Fulgurance")),
    ("pop_roshar_spren_douleur", dict(remarques="C'était (très) dur."), _wrote("dur")),
    ("pop_asterix_banquet", dict(remarques="Festin ensuite"), _wrote("Festin")),
    ("pop_asterix_idefix", dict(remarques="Un chien m'a suivi"), _wrote("chien")),
    ("pop_asterix_ciel", dict(meteo_note=9), "Météo notée 9/10 en difficulté (il fallait 9)."),
    ("pop_asterix_ciel", dict(remarques="De la grêle"), _wrote("grêle")),
    ("pop_wow_leeroy", dict(ressenti_rpe=10), "Effort ressenti de 10/10, le maximum."),
    ("pop_wow_leeroy", dict(remarques="Je suis parti trop vite"), _wrote("parti trop vite")),
    ("pop_wow_monture", dict(distance_km=6.5, duree_secondes=1800), "6,5 km à 13 km/h de moyenne (il fallait 13 km/h sur 5 km ou plus)."),
    ("pop_lotr_poney", dict(remarques="Une bière !"), _wrote("bière")),
    ("pop_roshar_hoid", dict(remarques="On a bien rigolé"), _wrote("rigolé")),
    ("secret_deneigere", dict(remarques="Sous la neige"), _wrote("neige")),
    ("secret_pi_runner", dict(distance_km=3.12), "Distance de 3,12 km : le nombre Pi (3,14 km, à 30 m près)."),
    ("secret_pi_runner", dict(duree_secondes=1901), "Durée de 31:41 pile."),
    ("secret_chrono_rond", dict(duree_secondes=2700), "Durée de 45:00 : zéro seconde au compteur."),
    ("secret_frontale", dict(remarques="À la frontale"), _wrote("frontale")),
    ("secret_sang_de_nuit", dict(remarques="J'ai pris mon épée"), _wrote("épée")),
    ("secret_nouvel_an", dict(day="2026-01-01"), "Séance du 1er janvier 2026."),
    ("secret_noel", dict(day="2026-12-25"), "Séance du 25 décembre 2026."),
    ("secret_vendredi_13", dict(day="2026-03-13"), "Séance du vendredi 13 mars 2026."),
    ("secret_42", dict(distance_km=4.2), "Distance de 4,2 km."),
    ("secret_42", dict(duree_secondes=2520), "Durée de 42:00 pile."),
    ("secret_palindrome", dict(distance_km=12.21), "Distance de 12,21 km, qui se lit pareil dans les deux sens."),
    ("secret_star_tournage", dict(remarques="Face caméra"), _wrote("caméra")),
    ("secret_29_fevrier", dict(day="2028-02-29"), "Séance du 29 février 2028."),
    ("meteo_1", dict(remarques="Sous la pluie"), _wrote("pluie")),
    ("resilience_guerrier", dict(remarques="Dans la boue"), _wrote("boue")),
]


@pytest.mark.parametrize("badge_id, fields, reason", CONDITIONS)
def test_condition_trophies_say_what_unlocked_them(badge_id, fields, reason):
    badge = _badge([_s(**fields)], badge_id)
    assert badge.is_unlocked
    assert (badge.unlock_reason, badge.unlocked_session_id) == (reason, 1)


def test_every_condition_trophy_of_the_catalogue_is_covered():
    """Un trophée à condition ajouté plus tard sans raison fait échouer ce test."""
    conditions = {b.id for b in SportGamificationService()._badges_for([]) if not b.unit}
    assert conditions - {badge_id for badge_id, _, _ in CONDITIONS} == {"pop_lotr_retour_roi"}


def test_two_causes_are_both_given():
    badge = _badge([_s(distance_km=12.5, duree_secondes=3600, remarques="Un vent de dos")], "pop_roshar_marcheur_du_vent")
    assert badge.unlock_reason == f"Vitesse moyenne de 12,5 km/h (il en fallait 12). {_wrote('vent de dos')}"


@pytest.mark.parametrize("sessions, badge_id, session_id, reason", [
    (_days(3, distance_km=4.0), "dist_10k", 3, "Avec les 4 km de cette séance, ton total est passé à 12 km (palier : 10 km)."),
    (_days(3, denivele_d_plus=120), "dplus_300m", 3, "Avec les 120 m de D+ de cette séance, ton total est passé à 360 m (palier : 300 m)."),
    (_days(10, duree_secondes=3600), "time_10h", 10, "Avec les 1 h de cette séance, ton total est passé à 10 h (palier : 10 h)."),
    (_days(12, duree_secondes=3060), "time_10h", 12, "Avec les 51 min de cette séance, ton total est passé à 10,2 h (palier : 10 h)."),
    (_days(22, step=4, distance_km=10.0), "pop_lotr_trois_chasseurs", 22,
     "Avec les 10 km de cette séance, tu as atteint 220 km sur 3 mois glissants (palier : 217 km)."),
    ([_s(distance_km=10.4)], "mono_dist_10k", 1, "10,4 km d'une seule traite (il en fallait 10)."),
    ([_s(duree_secondes=3725)], "mono_duree_1h", 1, "1 h 02 d'une seule traite (il fallait 1 h)."),
    ([_s(duree_secondes=4500)], "mono_duree_1h15", 1, "1 h 15 d'une seule traite (il fallait 1 h 15)."),
    (_days(3, type_seance=SportSessionType.RENFORCEMENT), "renfo_complet", 3, "Cette séance porte ton compteur à 3 séances de renforcement (il en fallait 3)."),
    (_days(5, remarques="pluie"), "meteo_5", 5, f"5e séance par météo difficile. {_wrote('pluie')}"),
    (_days(5), "resilience_tibia", 5, "5 séances d'affilée sans douleur signalée dans tes remarques."),
    (_days(7), "reg_7_seances_semaine", 7, "7e séance de la semaine."),
    (_days(7), "pop_asterix_marmite", 7, "7 séances en 7 jours avec celle-ci."),
    (_days(56), "reg_4seances_8semaines", 53, "8 semaines d'affilée à 4 séances ou plus avec celle-ci."),
    (_days(42, step=2, start="2026-01-05"), "pop_asterix_12_travaux", 42, "12 semaines d'affilée à 3 séances ou plus avec celle-ci."),
    (_days(38, type_seance=SportSessionType.FRACTIONNE), "pop_asterix_a38", 38, "Cette séance porte ton compteur à 38 fractionnés (il en fallait 38)."),
    (_days(25, start="2026-03-01"), "pop_scadrial_fils_des_brumes", 25, "25 séances dans le même mois avec celle-ci."),
    (_days(50), "pop_nalthis_souffles_50", 50, "Cette séance porte ton compteur à 50 séances (il en fallait 50)."),
    (_days(15), "pop_roshar_ideaux_radieux", 15, "C'était ta 15e séance."),
    ([_s("2026-03-02", 1), _s("2026-03-25", 2)], "pop_lotr_retour_roi", 2, "Reprise après 23 jours sans séance (il en fallait 21)."),
    ([_s(f"2026-01-{i + 1:02d}", i, distance_km=5.0 + i) for i in range(16)], "pop_roshar_gloryspren", 15,
     "Avec 20 km, tu as battu pour la 15e fois ton record de plus longue sortie."),
])
def test_counted_trophies_give_the_step_reached(sessions, badge_id, session_id, reason):
    badge = _badge(sessions, badge_id)
    assert (badge.unlocked_session_id, badge.unlock_reason) == (session_id, reason)


def test_two_sessions_the_same_day_point_to_the_right_one():
    sessions = [_s(sid=1, distance_km=5.0), _s(sid=2, remarques="neige"), _s(sid=3, distance_km=5.0)]
    assert _badge(sessions, "secret_deneigere").unlocked_session_id == 2


def test_locked_trophies_have_no_reason():
    badges = [b for b in SportGamificationService().compute_summary([_s()]).badges if not b.is_unlocked]
    assert badges and all(b.unlock_reason is None and b.unlocked_session_id is None for b in badges)
