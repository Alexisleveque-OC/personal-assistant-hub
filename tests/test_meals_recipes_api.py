"""Formulaire Recette de la feuille Repas : catalogue, création et modification (faux classeur).

Décisions d'Alexis (20/12) : quantités dans l'onglet « Recettes_Quantites », création à l'écran et à la voix ; comme
les formulaires Budget, chaque enregistrement va au journal → « Dernières actions », annulable depuis cet appareil.
"""
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.connectors.sheets.meals_connector import RECIPE_QUANTITIES_SHEET, MealsShoppingConnector
from app.connectors.sqlite.sport_connector import SqlSportConnector
from app.core.dependencies import set_meals_connector, set_sport_connector
from app.main import app
from tests.meals_fakes import MealsSheetState, build_meals_spreadsheet, recipe_row

client = TestClient(app)
SESSION = "pwa-recette"


@pytest.fixture
def sheet(isolate_sqlite_database):
    sheet = build_meals_spreadsheet(MealsSheetState(today=date(2026, 12, 20)))
    set_meals_connector(MealsShoppingConnector(spreadsheet=sheet))
    set_sport_connector(SqlSportConnector(db_manager=isolate_sqlite_database))  # exigé par le service d'annulation
    yield sheet
    set_meals_connector(None)
    set_sport_connector(None)


def _undo(action_id):
    return client.post(f"/api/v1/home/recent-actions/{action_id}/undo", params={"session_id": SESSION})


def test_catalog_gives_categories_known_ingredients_and_recipes_with_quantities(sheet):
    MealsShoppingConnector(spreadsheet=sheet).set_recipe_quantities("Lasagnes", {"Mozzarella": "2 boules"})

    body = client.get("/api/v1/meals/recipes/catalog").json()

    assert body["categories"] == ["Plat"]
    assert {"Courgette", "Lessive", "Mozzarella"} <= set(body["ingredients"])
    lasagnes = next(r for r in body["recettes"] if r["nom"] == "Lasagnes")
    assert lasagnes["ingredients"] == [
        {"nom": "Pâtes à lasagnes", "quantite": ""}, {"nom": "Sauce tomate", "quantite": ""},
        {"nom": "Mozzarella", "quantite": "2 boules"},
    ]


def test_new_recipe_is_written_logged_and_undoable(sheet):
    res = client.post("/api/v1/meals/recipes", json={
        "session_id": SESSION, "nom": "Tartiflette", "categorie": "Plat", "complet": True,
        "ingredients": [{"nom": "Reblochon", "quantite": "1"}, {"nom": "lardons", "quantite": "200 g"}],
    })

    assert res.status_code == 201, res.text
    assert res.json()["message"] == "Recette créée : Tartiflette"
    assert recipe_row(sheet, "Tartiflette") == ["Reblochon", "Lardons"]
    recent = client.get("/api/v1/home/recent-actions", params={"session_id": SESSION}).json()["items"][0]
    assert recent["label"] == "Recette créée : Tartiflette" and recent["undoable"] is True

    assert _undo(res.json()["action_id"]).status_code == 200
    assert "Tartiflette" not in [row[0] for row in sheet.worksheet("Recettes").rows]


def test_existing_recipe_name_is_a_422_and_nothing_is_written(sheet):
    res = client.post("/api/v1/meals/recipes", json={
        "session_id": SESSION, "nom": "lasagnes", "ingredients": [{"nom": "Pâtes"}],
    })

    assert res.status_code == 422
    assert "Lasagnes" in res.json()["detail"]


def test_recipe_without_ingredient_is_rejected(sheet):
    res = client.post("/api/v1/meals/recipes", json={"session_id": SESSION, "nom": "Soupe", "ingredients": []})

    assert res.status_code == 422


def test_editing_a_recipe_adds_ingredients_and_sets_quantities_in_one_undoable_action(sheet):
    res = client.put("/api/v1/meals/recipes", json={
        "session_id": SESSION, "nom": "Lasagnes", "ingredients": [
            {"nom": "Pâtes à lasagnes", "quantite": "1 paquet"}, {"nom": "Sauce tomate", "quantite": ""},
            {"nom": "Mozzarella", "quantite": "2 boules"}, {"nom": "Basilic", "quantite": "1 bouquet"},
        ],
    })

    assert res.status_code == 200, res.text
    assert res.json()["message"] == "Recette modifiée : Lasagnes"
    assert recipe_row(sheet, "Lasagnes") == ["Pâtes à lasagnes", "Sauce tomate", "Mozzarella", "Basilic"]
    assert sorted(sheet.worksheet(RECIPE_QUANTITIES_SHEET).rows[1:]) == [
        ["Lasagnes", "Basilic", "1 bouquet"], ["Lasagnes", "Mozzarella", "2 boules"],
        ["Lasagnes", "Pâtes à lasagnes", "1 paquet"],
    ]

    assert _undo(res.json()["action_id"]).status_code == 200
    assert recipe_row(sheet, "Lasagnes") == ["Pâtes à lasagnes", "Sauce tomate", "Mozzarella"]
    assert sheet.worksheet(RECIPE_QUANTITIES_SHEET).rows[1:] == []


def test_editing_without_change_writes_nothing(sheet):
    res = client.put("/api/v1/meals/recipes", json={
        "session_id": SESSION, "nom": "Lasagnes", "ingredients": [{"nom": "Mozzarella", "quantite": ""}],
    })

    assert res.status_code == 200
    assert res.json()["action_id"] is None
    assert RECIPE_QUANTITIES_SHEET not in [ws.title for ws in sheet.worksheets()]


def test_editing_an_unknown_recipe_is_a_404(sheet):
    res = client.put("/api/v1/meals/recipes", json={"session_id": SESSION, "nom": "Blanquette", "ingredients": [{"nom": "Veau"}]})

    assert res.status_code == 404


def test_recipes_are_unavailable_without_the_meals_workbook():
    set_meals_connector(None)

    assert client.get("/api/v1/meals/recipes/catalog").status_code == 503
