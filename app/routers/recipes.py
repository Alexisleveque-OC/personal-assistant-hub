"""Router du formulaire Recette de la feuille Repas : catalogue, création et modification d'une recette.

Réutilise les écritures vocales (`MealsTools` : create_recipe, add_recipe_ingredients, set_recipe_quantities) ;
chaque enregistrement est inscrit au journal des conversations, donc visible et annulable dans « Dernières actions ».
"""
from typing import Any, Callable, List, Optional, TypeVar

from fastapi import APIRouter, Depends, HTTPException, status

from app.connectors.sheets.meals_connector import MealsConnectorError, gspread
from app.core.agent.tools.meals_models import (
    AddRecipeIngredientsArgs,
    CreateRecipeArgs,
    SetRecipeQuantitiesArgs,
)
from app.core.agent.tools.meals_tools import MealsToolError, MealsTools
from app.core.agent.undo import UndoJournal
from app.core.database import get_database_manager
from app.core.dependencies import get_meals_connector
from app.core.home.recent_actions import RECIPE_FORM_INTENT, recipe_form_label
from app.core.security import verify_api_key
from app.routers.recipe_form_models import (
    CatalogIngredient,
    CatalogRecipe,
    RecipeCatalog,
    RecipeCreateForm,
    RecipeFormAck,
    RecipeUpdateForm,
)

router = APIRouter(prefix="/api/v1/meals/recipes", tags=["Meals"], dependencies=[Depends(verify_api_key)])

_SHEETS_ERRORS: tuple = (MealsConnectorError,) + ((gspread.exceptions.APIError,) if gspread is not None else ())
T = TypeVar("T")


def _tools() -> MealsTools:
    connector = get_meals_connector()
    if connector is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Carnet de recettes indisponible : connecteur Google Sheets non initialisé (identifiants ou classeur).",
        )
    return MealsTools(connector)


def _write(action: Callable[[], T]) -> T:
    """422 saisie refusée (nom déjà pris, doublon… : rien n'est écrit), 502 classeur ou refus de Google."""
    try:
        return action()
    except MealsToolError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
    except _SHEETS_ERRORS as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc


def _journalize(form: Any, mode: str, name: str, undos: List[Any]) -> RecipeFormAck:
    fields = {"mode": mode, "nom": name}
    message = recipe_form_label(fields)
    if not undos:
        return RecipeFormAck(message="Rien à changer dans la recette.", action_id=None)
    db = get_database_manager()
    batch_id = UndoJournal(db).record(form.session_id, undos)
    action_id = db.log_conversation(
        raw_query=f"Formulaire recette : {name}", intent=RECIPE_FORM_INTENT, spoken_response=message,
        session_id=form.session_id, parameters={"form": fields, "undo_batch_id": batch_id},
    )
    return RecipeFormAck(message=message, action_id=action_id)


@router.get("/catalog", response_model=RecipeCatalog)
def get_catalog() -> RecipeCatalog:
    """Ce que le formulaire propose : catégories, ingrédients connus, recettes existantes avec leurs quantités."""
    connector = _tools().connector
    recipes = connector.get_all_recipes()
    return RecipeCatalog(
        categories=sorted({r.category.strip() for r in recipes if r.category and r.category.strip()}, key=str.casefold),
        ingredients=connector.known_ingredients(),
        recettes=[
            CatalogRecipe(
                nom=r.name, categorie=r.category or "", complet=r.is_complete, festive=r.is_festive,
                ingredients=[CatalogIngredient(nom=i, quantite=r.quantities.get(i, "")) for i in r.ingredients],
            )
            for r in sorted(recipes, key=lambda r: r.name.casefold())
        ],
    )


@router.post("", response_model=RecipeFormAck, status_code=status.HTTP_201_CREATED)
def create_recipe(form: RecipeCreateForm) -> RecipeFormAck:
    tools = _tools()
    created = _write(lambda: tools.create_recipe(CreateRecipeArgs(
        nom=form.nom, categorie=form.categorie or None, complet=form.complet, ingredients=form.ingredients,
    )))
    return _journalize(form, "creation", created.recette, list(created.undos))


@router.put("", response_model=RecipeFormAck)
def update_recipe(form: RecipeUpdateForm) -> RecipeFormAck:
    tools = _tools()
    recipe = next((r for r in tools.connector.get_all_recipes() if r.name == form.nom.strip()), None)
    if recipe is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Recette « {form.nom} » introuvable dans le carnet.")

    def write() -> List[Any]:
        undos: List[Any] = []
        new = [i.nom for i in form.ingredients
               if not any(tools.connector.matches_item_name(i.nom, known) for known in recipe.ingredients)]
        if new:
            added = tools.add_recipe_ingredients(AddRecipeIngredientsArgs(recette=recipe.name, ingredients=new))
            undos += added.undos
        quantities = [i for i in form.ingredients if (i.quantite or "").strip() or
                      any(tools.connector.matches_item_name(i.nom, known) for known in recipe.quantities)]
        if quantities:
            undos += tools.set_recipe_quantities(SetRecipeQuantitiesArgs(recette=recipe.name, quantites=quantities)).undos
        return undos

    return _journalize(form, "modification", recipe.name, _write(write))
