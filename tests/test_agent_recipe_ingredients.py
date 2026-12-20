"""Ajout d'ingrédients à une recette du carnet par l'agent : écriture dans l'onglet source, doublons, annulation."""
from datetime import date

import pytest

from app.connectors.sheets.meals_connector import MealsShoppingConnector
from app.connectors.sqlite.sport_connector import SqlSportConnector
from app.core.agent.tool_registry import ToolRegistry
from app.core.agent.tools.meals_models import RecipeIngredientsAddedUndo
from app.core.agent.tools.meals_registry import meals_tool_definitions
from app.core.agent.tools.meals_tools import MealsTools
from app.core.agent.tools.sport_tools import SportTools
from app.core.agent.undo import UndoJournal, UndoService
from tests.meals_fakes import MealsSheetState, build_meals_spreadsheet, recipe_row

TODAY = date(2026, 10, 21)


@pytest.fixture
def sheet():
    return build_meals_spreadsheet(MealsSheetState(today=TODAY))


@pytest.fixture
def connector(sheet):
    return MealsShoppingConnector(spreadsheet=sheet)


@pytest.fixture
def tools(connector):
    return MealsTools(connector)


@pytest.fixture
def registry(tools):
    return ToolRegistry(meals_tool_definitions(tools))


async def _call(registry, name, **args):
    return await registry.execute(name, args)


@pytest.mark.asyncio
async def test_ingredient_is_appended_after_the_last_one_of_the_recipe(registry, sheet, connector):
    connector.get_all_recipes()  # carnet en cache : l'écriture doit l'invalider

    execution = await _call(registry, "add_recipe_ingredients", recette="gratin de courgette", ingredients=["Lardons"])

    assert execution.error is None
    assert execution.response["recette"] == "Gratin de courgettes"
    assert execution.response["ajoutes"] == ["Lardons"]
    assert recipe_row(sheet, "Gratin de courgettes") == ["Courgette", "Crème fraîche", "Gruyère", "Lardons"]
    assert connector.get_recipe_ingredients("Gratin de courgettes").ingredients[-1] == "Lardons"
    assert execution.undos == [RecipeIngredientsAddedUndo(
        recipe="Gratin de courgettes", source_sheet="Recettes", ingredients=["Lardons"],
    )]


@pytest.mark.asyncio
async def test_ingredient_already_in_the_recipe_is_not_duplicated(registry, sheet):
    execution = await _call(registry, "add_recipe_ingredients", recette="Lasagnes", ingredients=["mozzarella", "Basilic"])

    assert execution.response["ajoutes"] == ["Basilic"]
    assert execution.response["deja_presents"] == ["mozzarella"]
    assert recipe_row(sheet, "Lasagnes") == ["Pâtes à lasagnes", "Sauce tomate", "Mozzarella", "Basilic"]


@pytest.mark.asyncio
async def test_unknown_recipe_is_refused_without_writing(registry, sheet):
    before = sheet.worksheet("Recettes").get_all_values()

    execution = await _call(registry, "add_recipe_ingredients", recette="blanquette", ingredients=["Carottes"])

    assert "blanquette" in execution.error and "introuvable" in execution.error
    assert sheet.worksheet("Recettes").get_all_values() == before


@pytest.mark.asyncio
async def test_grid_is_widened_when_the_recipe_fills_the_last_column(sheet, registry):
    ws = sheet.worksheet("Recettes")
    ws.col_count = 7  # A-D + 3 ingrédients : grille pleine pour le gratin

    await _call(registry, "add_recipe_ingredients", recette="Gratin de courgettes", ingredients=["Lardons", "Oignon"])

    assert ws.col_count == 9
    assert recipe_row(sheet, "Gratin de courgettes")[-2:] == ["Lardons", "Oignon"]


@pytest.mark.asyncio
async def test_undo_removes_only_the_added_ingredients(registry, tools, sheet, isolate_sqlite_database):
    db = isolate_sqlite_database
    execution = await _call(registry, "add_recipe_ingredients", recette="Lasagnes", ingredients=["Basilic", "Parmesan"])
    journal = UndoJournal(db)
    journal.record("recipe-undo", execution.undos)
    service = UndoService(SportTools(SqlSportConnector(db_manager=db)), db, journal, meals_tools=tools)

    outcome = service.undo_last("recipe-undo")

    assert recipe_row(sheet, "Lasagnes") == ["Pâtes à lasagnes", "Sauce tomate", "Mozzarella"]
    assert sheet.worksheet("Recettes").get_all_values()[4][7:] == ["", ""]  # cellules vidées, pas laissées en double
    assert any("Lasagnes" in label for label in outcome.restored)


def test_undo_is_refused_when_the_ingredient_was_removed_since(tools):
    undo = RecipeIngredientsAddedUndo(recipe="Lasagnes", source_sheet="Recettes", ingredients=["Basilic"])

    with pytest.raises(Exception, match="Basilic"):
        tools.check_undo(undo)
