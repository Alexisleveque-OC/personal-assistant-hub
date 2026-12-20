"""Test E2E du formulaire Recette de la feuille Repas (20/12) dans un vrai Chromium (Playwright) : faux classeur →
MealsShoppingConnector → API. Les requêtes Repas du navigateur sont rejouées sur l'application (TestClient) avec le
faux classeur. Aucune donnée réelle.
"""
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.connectors.sheets.meals_connector import RECIPE_QUANTITIES_SHEET, MealsShoppingConnector
from app.connectors.sqlite.sport_connector import SqlSportConnector
from app.core.dependencies import set_meals_connector, set_sport_connector
from app.main import app
from tests.meals_fakes import MealsSheetState, build_meals_spreadsheet, recipe_row
from tests.test_e2e_budget_screen import _replay
from tests.test_e2e_navigation import base_url, browser, e2e_server, page  # noqa: F401 (fixtures)


@pytest.fixture
def sheet(isolate_sqlite_database):
    sheet = build_meals_spreadsheet(MealsSheetState(today=date.today(), meals={date.today(): ("Lasagnes", "")}))
    set_meals_connector(MealsShoppingConnector(spreadsheet=sheet))
    set_sport_connector(SqlSportConnector(db_manager=isolate_sqlite_database))  # exigé par le service d'annulation
    yield sheet
    set_meals_connector(None)
    set_sport_connector(None)


@pytest.fixture
def replayed(page, sheet):
    calls = []
    handler = _replay(TestClient(app), calls)
    page.route("**/api/v1/meals/**", handler)
    page.route("**/api/v1/home/recent-actions/*/undo*", handler)
    page.click("#btn-open-drawer")
    page.click(".drawer__item[data-section='repas']")
    page.wait_for_selector("#view-meals[aria-hidden='false'] .meal-card")
    return calls


def test_new_recipe_with_suggested_ingredient_and_quantities_then_undo(page, sheet, replayed):
    page.click("#btn-recipe-add")
    page.wait_for_selector("#view-recipe-form[aria-hidden='false']")

    page.click("#view-recipe-form [type='submit']")
    assert "Donne un nom à la recette." in page.text_content("#recipe-form-errors")

    page.fill("#recipe-form-nom", "Tartiflette")
    page.fill("#recipe-row-0-nom", "lard")
    assert page.is_hidden("#recipe-row-0-suggestions")  # « lardons » inconnu du faux classeur : saisie libre
    page.fill("#recipe-row-0-nom", "Lardons")
    page.fill("#recipe-row-0-quantite", "200 g")
    page.click("#btn-recipe-add-row")
    page.fill("#recipe-row-1-nom", "crè")
    page.click("#recipe-row-1-suggestions [role='option']:has-text('Crème fraîche')")
    assert page.input_value("#recipe-row-1-nom") == "Crème fraîche"
    page.fill("#recipe-row-1-quantite", "20 cl")
    page.click("#view-recipe-form [type='submit']")

    toast = page.locator(".notice--success").filter(has_text="Recette créée : Tartiflette")
    toast.wait_for()
    assert recipe_row(sheet, "Tartiflette") == ["Lardons", "Crème fraîche"]
    assert sheet.worksheet(RECIPE_QUANTITIES_SHEET).rows[1:] == [
        ["Tartiflette", "Lardons", "200 g"], ["Tartiflette", "Crème fraîche", "20 cl"],
    ]

    toast.locator(".btn-undo-action").click()
    page.locator(".notice--success").filter(has_text="C'est annulé").wait_for()
    assert "Tartiflette" not in [row[0] for row in sheet.worksheet("Recettes").rows]
    assert not page.script_errors


def test_edit_the_recipe_of_a_planned_dish_and_see_its_quantities(page, sheet, replayed):
    page.click(".meal-row--toggle:has-text('Lasagnes')")
    page.click("button:has-text('Modifier la recette')")
    page.wait_for_selector("#view-recipe-form[aria-hidden='false'] #recipe-row-3-nom")

    assert page.get_attribute("#recipe-form-mode [data-mode='modification']", "aria-pressed") == "true"
    assert page.input_value("#recipe-row-2-nom") == "Mozzarella"
    assert page.evaluate("document.getElementById('recipe-row-2-nom').readOnly") is True
    page.fill("#recipe-row-2-quantite", "2 boules")
    page.fill("#recipe-row-3-nom", "Basilic")
    page.click("#view-recipe-form [type='submit']")

    page.locator(".notice--success").filter(has_text="Recette modifiée : Lasagnes").wait_for()
    assert recipe_row(sheet, "Lasagnes") == ["Pâtes à lasagnes", "Sauce tomate", "Mozzarella", "Basilic"]
    page.click(".meal-row--toggle:has-text('Lasagnes')")
    page.locator(".chip", has_text="Mozzarella · 2 boules").wait_for()
    assert not page.script_errors
