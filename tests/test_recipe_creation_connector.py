"""Création de recettes et quantités (onglet séparé « Recettes_Quantites ») dans le classeur Repas & Courses.

Décision d'Alexis (20/12) : la ligne de « Recettes » garde un nom d'ingrédient par cellule (la liste « Cette semaine »
et les rayons du classeur en dépendent) ; les quantités vont dans un onglet à part, créé au premier besoin.
"""
from datetime import date

import pytest

from app.connectors.sheets.meals_connector import (
    RECIPE_QUANTITIES_SHEET,
    MealsShoppingConnector,
    RecipeAlreadyExistsError,
    RecipeNotFoundError,
)
from tests.meals_fakes import MealsSheetState, build_meals_spreadsheet, recipe_row

TODAY = date(2026, 12, 20)


@pytest.fixture
def sheet():
    return build_meals_spreadsheet(MealsSheetState(today=TODAY))


@pytest.fixture
def connector(sheet):
    return MealsShoppingConnector(spreadsheet=sheet)


def test_created_recipe_is_a_new_row_of_the_cookbook(sheet, connector):
    connector.get_all_recipes()  # carnet en cache : la création doit l'invalider

    recipe = connector.create_recipe(
        "Tartiflette", category="Fromage", is_complete=True,
        ingredients=["Reblochon", "Pommes de terre", "Lardons"], quantities={"Reblochon": "1", "Lardons": "200 g"},
    )

    row = sheet.worksheet("Recettes").rows[-1]
    assert row[:4] == ["Tartiflette", "Fromage", "", "TRUE"]
    assert recipe_row(sheet, "Tartiflette") == ["Reblochon", "Pommes de terre", "Lardons"]
    assert sheet.worksheet(RECIPE_QUANTITIES_SHEET).rows == [
        ["Plat", "Ingrédient", "Quantité"], ["Tartiflette", "Reblochon", "1"], ["Tartiflette", "Lardons", "200 g"],
    ]
    assert recipe.quantities == {"Reblochon": "1", "Lardons": "200 g"}
    assert connector.get_recipe_ingredients("tartiflette").quantities == {"Reblochon": "1", "Lardons": "200 g"}


def test_existing_recipe_name_is_refused_without_writing(sheet, connector):
    before = sheet.worksheet("Recettes").get_all_values()

    with pytest.raises(RecipeAlreadyExistsError, match="Lasagnes"):
        connector.create_recipe("lasagne", category="", is_complete=False, ingredients=["Pâtes"], quantities={})

    assert sheet.worksheet("Recettes").get_all_values() == before


def test_recipe_without_ingredient_is_refused(connector):
    with pytest.raises(ValueError, match="ingrédient"):
        connector.create_recipe("Soupe", category="", is_complete=False, ingredients=[], quantities={})


def test_quantities_are_set_changed_and_cleared_and_previous_values_returned(sheet, connector):
    first = connector.set_recipe_quantities("Lasagnes", {"Mozzarella": "2 boules", "Sauce tomate": "50 cl"})
    second = connector.set_recipe_quantities("Lasagnes", {"Mozzarella": "1 boule", "Sauce tomate": ""})

    assert first == {"Mozzarella": None, "Sauce tomate": None}
    assert second == {"Mozzarella": "2 boules", "Sauce tomate": "50 cl"}
    assert sheet.worksheet(RECIPE_QUANTITIES_SHEET).rows[1:] == [["Lasagnes", "Mozzarella", "1 boule"]]
    assert connector.get_recipe_ingredients("Lasagnes").quantities == {"Mozzarella": "1 boule"}


def test_quantity_of_an_ingredient_missing_from_the_recipe_is_refused(connector):
    with pytest.raises(RecipeNotFoundError, match="Basilic"):
        connector.set_recipe_quantities("Lasagnes", {"Basilic": "1 bouquet"})


def test_recipes_without_quantities_tab_have_no_quantities(connector):
    assert connector.get_recipe_ingredients("Lasagnes").quantities == {}


def test_deleted_recipe_loses_its_row_and_its_quantities(sheet, connector):
    connector.create_recipe("Tartiflette", category="", is_complete=False, ingredients=["Reblochon"], quantities={"Reblochon": "1"})
    connector.set_recipe_quantities("Lasagnes", {"Mozzarella": "2 boules"})

    connector.delete_recipe("Tartiflette")

    assert connector.get_recipe_ingredients("Tartiflette") is None
    assert sheet.worksheet(RECIPE_QUANTITIES_SHEET).rows[1:] == [["Lasagnes", "Mozzarella", "2 boules"]]


def test_week_shows_quantities_of_each_meal(connector, sheet):
    connector.set_recipe_quantities("Lasagnes", {"Mozzarella": "2 boules"})
    state_sheet = build_meals_spreadsheet(MealsSheetState(today=TODAY, meals={TODAY: ("Lasagnes", "")}))
    state_sheet._worksheets[RECIPE_QUANTITIES_SHEET] = sheet.worksheet(RECIPE_QUANTITIES_SHEET)

    [day] = [d for d in MealsShoppingConnector(spreadsheet=state_sheet).get_meal_week(TODAY, TODAY)[:1]]

    assert day.lunch_quantities == {"Mozzarella": "2 boules"}


def test_catalog_lists_known_ingredients_and_categories(connector):
    assert {"Courgette", "Lessive", "Mozzarella"} <= set(connector.known_ingredients())
    assert connector.known_ingredients() == sorted(set(connector.known_ingredients()), key=str.casefold)


def test_ingredients_answer_says_known_quantities(sheet, isolate_sqlite_database):
    """« Il me faut quoi pour faire des lasagnes ? » (voie rapide, sans LLM) : quantités dites quand elles existent."""
    from fastapi.testclient import TestClient
    from app.core.dependencies import set_meals_connector
    from app.main import app

    connector = MealsShoppingConnector(spreadsheet=sheet)
    connector.set_recipe_quantities("Lasagnes", {"Mozzarella": "2 boules"})
    set_meals_connector(connector)
    try:
        body = TestClient(app).post(
            "/api/v1/interact", json={"query": "Quels sont les ingrédients des lasagnes ?", "session_id": "qty"},
        ).json()
    finally:
        set_meals_connector(None)

    assert "Sauce tomate, Mozzarella (2 boules)" in body["spoken_response"]
