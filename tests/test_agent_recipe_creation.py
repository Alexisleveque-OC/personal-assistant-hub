"""Outils agent : créer une recette et écrire les quantités de ses ingrédients, annulables."""
from datetime import date

import pytest

from app.connectors.sheets.meals_connector import RECIPE_QUANTITIES_SHEET, MealsShoppingConnector
from app.connectors.sqlite.sport_connector import SqlSportConnector
from app.core.agent.tool_registry import ToolRegistry
from app.core.agent.tools.meals_registry import meals_tool_definitions
from app.core.agent.tools.meals_tools import MealsTools
from app.core.agent.tools.sport_tools import SportTools
from app.core.agent.undo import UndoJournal, UndoService
from tests.meals_fakes import MealsSheetState, build_meals_spreadsheet, recipe_row

TODAY = date(2026, 12, 20)


@pytest.fixture
def sheet():
    return build_meals_spreadsheet(MealsSheetState(today=TODAY))


@pytest.fixture
def tools(sheet):
    return MealsTools(MealsShoppingConnector(spreadsheet=sheet))


@pytest.fixture
def registry(tools):
    return ToolRegistry(meals_tool_definitions(tools))


async def _call(registry, name, **args):
    return await registry.execute(name, args)


def _undo(db, tools, undos):
    journal = UndoJournal(db)
    journal.record("recipe", undos)
    return UndoService(SportTools(SqlSportConnector(db_manager=db)), db, journal, meals_tools=tools).undo_last("recipe")


@pytest.mark.asyncio
async def test_create_recipe_with_cleaned_names_and_quantities_then_undo(registry, tools, sheet, isolate_sqlite_database):
    execution = await _call(registry, "create_recipe", nom="Tartiflette", categorie="Fromage", ingredients=[
        {"nom": "du reblochon", "quantite": "1"}, {"nom": "pommes de terre", "quantite": "1 kg"}, {"nom": "lardons"},
    ])

    assert execution.error is None
    assert execution.response["ingredients"] == ["Reblochon", "Pommes de terre", "Lardons"]
    assert execution.response["quantites"] == {"Reblochon": "1", "Pommes de terre": "1 kg"}
    assert recipe_row(sheet, "Tartiflette") == ["Reblochon", "Pommes de terre", "Lardons"]

    outcome = _undo(isolate_sqlite_database, tools, execution.undos)

    assert "Tartiflette" not in [row[0] for row in sheet.worksheet("Recettes").rows]
    assert sheet.worksheet(RECIPE_QUANTITIES_SHEET).rows[1:] == []
    assert any("Tartiflette" in label for label in outcome.restored)


@pytest.mark.asyncio
async def test_existing_recipe_or_duplicate_ingredient_is_refused(registry, sheet):
    before = sheet.worksheet("Recettes").get_all_values()

    existing = await _call(registry, "create_recipe", nom="lasagne", ingredients=[{"nom": "Pâtes"}])
    duplicate = await _call(registry, "create_recipe", nom="Soupe", ingredients=[{"nom": "Poireau"}, {"nom": "poireaux"}])

    assert "Lasagnes" in existing.error and "déjà" in existing.error
    assert "double" in duplicate.error
    assert sheet.worksheet("Recettes").get_all_values() == before


@pytest.mark.asyncio
async def test_quantities_of_an_existing_recipe_then_undo(registry, tools, sheet, isolate_sqlite_database):
    await _call(registry, "set_recipe_quantities", recette="Lasagnes", quantites=[{"nom": "Mozzarella", "quantite": "1 boule"}])
    execution = await _call(registry, "set_recipe_quantities", recette="lasagnes",
                            quantites=[{"nom": "mozzarella", "quantite": "2 boules"}, {"nom": "sauce tomate", "quantite": "50 cl"}])

    assert execution.response["quantites"] == {"Mozzarella": "2 boules", "Sauce tomate": "50 cl"}
    recipe = await _call(registry, "get_recipe", nom="Lasagnes")
    assert recipe.response["quantites"] == {"Mozzarella": "2 boules", "Sauce tomate": "50 cl"}

    _undo(isolate_sqlite_database, tools, execution.undos)

    assert sheet.worksheet(RECIPE_QUANTITIES_SHEET).rows[1:] == [["Lasagnes", "Mozzarella", "1 boule"]]


@pytest.mark.asyncio
async def test_quantity_for_an_ingredient_missing_from_the_recipe_is_refused(registry):
    execution = await _call(registry, "set_recipe_quantities", recette="Lasagnes", quantites=[{"nom": "Basilic", "quantite": "1"}])

    assert "Basilic" in execution.error and "add_recipe_ingredients" in execution.error


@pytest.mark.asyncio
async def test_undo_of_quantities_is_refused_when_changed_since(registry, tools, sheet):
    execution = await _call(registry, "set_recipe_quantities", recette="Lasagnes", quantites=[{"nom": "Mozzarella", "quantite": "1"}])
    tools.connector.set_recipe_quantities("Lasagnes", {"Mozzarella": "3"})

    with pytest.raises(Exception, match="modifiées depuis"):
        tools.check_undo(execution.undos[0])
