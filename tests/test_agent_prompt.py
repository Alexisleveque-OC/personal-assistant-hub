"""Tests du prompt système de l'agent."""
from datetime import date

from app.connectors.sheets.sport_models import SportSessionStatus, SportSessionType
from app.core.agent.prompt import build_system_prompt
from app.core.agent.tools.sport_models import SessionView


def _view(session_id: int, day: date, type_seance: SportSessionType) -> SessionView:
    return SessionView(id=session_id, date=day, jour="x", statut=SportSessionStatus.REALISE, type_seance=type_seance)


def test_prompt_contains_paris_date_and_sessions_with_ids():
    prompt = build_system_prompt(date(2026, 10, 26), [_view(7, date(2026, 10, 25), SportSessionType.EF)])
    assert "lundi 26/10/2026" in prompt and "dimanche 25/10/2026" in prompt
    assert "id=7" in prompt


def test_prompt_flags_days_with_several_sessions():
    prompt = build_system_prompt(date(2026, 10, 26), [
        _view(2, date(2026, 10, 25), SportSessionType.EF),
        _view(1, date(2026, 10, 25), SportSessionType.RENFORCEMENT),
        _view(3, date(2026, 10, 24), SportSessionType.EF),
    ])
    assert "dimanche 25/10/2026 : 2 séances (EF, Renforcement)" in prompt
    assert "samedi 24/10/2026 : " not in prompt


def test_prompt_without_ambiguous_day_has_no_warning_section():
    prompt = build_system_prompt(date(2026, 10, 26), [_view(3, date(2026, 10, 24), SportSessionType.EF)])
    assert "plusieurs séances" not in prompt.split("Séances récentes")[1]


def test_prompt_has_shopping_meals_and_note_rules():
    prompt = build_system_prompt(date(2026, 10, 26), [])
    rules = prompt.split("Aujourd'hui :")[0]
    assert "Courses et repas" in rules
    assert "rayon_a_demander" in rules and "hors_carnet_confirme" in rules
    assert "ne les mentionne pas" in rules  # la question de l'application suit : pas de doublon
    assert "get_recipe" in rules and "add_shopping_items" in rules
    assert "toujours en français" in rules


def test_sessions_sharing_a_day_are_flagged_on_their_own_line():
    prompt = build_system_prompt(date(2026, 10, 26), [
        _view(2, date(2026, 10, 25), SportSessionType.EF),
        _view(1, date(2026, 10, 25), SportSessionType.RENFORCEMENT),
        _view(3, date(2026, 10, 24), SportSessionType.EF),
    ])
    lines = {line.split(" | ")[0]: line for line in prompt.splitlines() if line.startswith("- id=")}
    assert "AMBIGU" in lines["- id=2"] and "AMBIGU" in lines["- id=1"]
    assert "AMBIGU" not in lines["- id=3"]


def test_prompt_explains_adding_a_dish_to_a_meal_versus_replacing_it():
    """Retours du 17/11 : « ajoute / avec / en plus » complète, « mets / remplace / change » remplace, doute → question."""
    rules = build_system_prompt(date(2026, 11, 17), [])
    assert 'mode="ajouter"' in rules and "remplace" in rules
    assert "clear_meal" in rules


def test_prompt_plans_a_session_with_a_goal_and_validates_the_planned_one():
    rules = build_system_prompt(date(2026, 12, 15), []).split("Aujourd'hui :")[0]
    # « Prépare-moi un fractionné pour ce soir, objectif 10 km en 50 min » : planifiée tout de suite, programme concret
    assert "objectif" in rules and "programme concret" in rules
    assert "l'objectif n'est pas la distance de la séance" in rules
    # « Prépare-moi une sortie longue de 10 km en 1 h » : distance et durée de la séance elle-même
    assert "« sortie longue de 10 km en 1 h » : distance_km 10 et duree_secondes 3600" in rules
    # « J'ai fini ma séance : RPE 7 » avec une séance prévue ce jour-là : on la passe à Réalisé, sans doublon
    assert "statut Réalisé" in rules and "n'en crée pas une autre" in rules
    assert "« Remarque : … » va telle quelle dans remarques" in rules
    # « J'ai fini ma séance en 59 minutes 30 » : la durée réelle remplace la durée prévue
    assert "« en 59 minutes 30 » = duree_secondes 3570" in rules


def test_prompt_proposes_dishes_from_the_cookbook_and_plans_the_accepted_one():
    rules = build_system_prompt(date(2026, 12, 15), []).split("Aujourd'hui :")[0]
    # « Propose-moi un repas chaud parmi mes recettes, avec du fromage » : choix dans le carnet, sans rien écrire
    assert "list_recipes" in rules and "sans rien planifier" in rules
    # « Ok pour une tartiflette ! » après une proposition pour ce soir : set_meal sur ce repas, sans question
    assert "« Ok pour X »" in rules and "sans question" in rules


def test_prompt_tells_completing_a_recipe_apart_from_shopping():
    rules = build_system_prompt(date(2026, 12, 20), []).split("Aujourd'hui :")[0]
    # « Ajoute des lardons à la recette de la tartiflette » : le carnet, pas la liste de courses
    assert "add_recipe_ingredients" in rules and "à la recette" in rules


def test_prompt_creates_a_recipe_only_when_asked():
    rules = build_system_prompt(date(2026, 12, 20), []).split("Aujourd'hui :")[0]
    assert "create_recipe" in rules and "set_recipe_quantities" in rules
    assert "jamais de recette sans demande" in rules
