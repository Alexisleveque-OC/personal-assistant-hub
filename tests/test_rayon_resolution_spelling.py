"""Rayon d'un article retrouvé malgré l'orthographe : ligature « œ » / « oe » et singulier / pluriel."""
from datetime import date

import pytest

from app.connectors.sheets.meals_connector import MealsShoppingConnector
from tests.meals_fakes import MealsSheetState, build_meals_spreadsheet


def _connector(catalog_name: str) -> MealsShoppingConnector:
    sheet = build_meals_spreadsheet(MealsSheetState(today=date(2026, 12, 15)))
    sheet.worksheet("Ingredients_Rayons").rows[1:] = [[catalog_name, "Frais"]]
    return MealsShoppingConnector(spreadsheet=sheet)


@pytest.mark.parametrize("catalog_name", ["Œufs", "Oeufs", "oeuf", "Œuf"])
@pytest.mark.parametrize("said", ["œufs", "Œufs", "oeufs", "Oeuf", "œuf"])
def test_eggs_found_whatever_the_spelling(catalog_name, said):
    assert _connector(catalog_name).resolve_rayon(said) == ("Frais", None)


def test_ligature_normalized_like_plain_letters():
    assert MealsShoppingConnector._normalize("Œufs brouillés") == "oeufs brouilles"
    assert MealsShoppingConnector._normalize("ex æquo") == "ex aequo"


def test_unknown_article_still_unknown():
    rayon, warning = _connector("Œufs").resolve_rayon("bougies")
    assert rayon == "Divers" and warning
