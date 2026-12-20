"""Contrats Pydantic stricts des outils Repas & Courses de l'agent (arguments, vues et instantanés d'annulation)."""
from datetime import date as dt_date
from typing import Dict, List, Literal, Optional, Union

from pydantic import BaseModel, Field

from app.connectors.sheets.models import WaitingListItem
from app.core.agent.tools.sport_models import StrictArgs

MealMoment = Literal["midi", "soir"]


# --- Arguments --------------------------------------------------------------------------------------------------

class GetShoppingListArgs(StrictArgs):
    rayon: Optional[str] = Field(None, description="Ne garder que ce rayon (ex. Frais).")
    inclure_coches: bool = Field(False, description="Inclure aussi les articles déjà cochés (achetés).")


class ShoppingArticleArg(StrictArgs):
    nom: str = Field(min_length=1, pattern=r"\S", description="Nom de l'article en français, sans quantité superflue.")
    rayon: Optional[str] = Field(
        None, description="Rayon du magasin, uniquement s'il est dit par l'utilisateur.",
    )


class AddShoppingItemsArgs(StrictArgs):
    articles: List[ShoppingArticleArg] = Field(min_length=1, max_length=30)


class CheckShoppingItemsArgs(StrictArgs):
    noms: List[str] = Field(min_length=1, max_length=30, description="Articles à cocher (ou décocher).")
    coche: bool = Field(True, description="true : marquer acheté ; false : décocher.")


class RemoveShoppingItemsArgs(StrictArgs):
    noms: List[str] = Field(min_length=1, max_length=30, description="Articles à retirer de la liste d'attente.")


class ClearBoughtArgs(StrictArgs):
    """Aucun argument : supprime les articles déjà cochés de la liste d'attente."""


class GetMealPlanArgs(StrictArgs):
    date_debut: dt_date
    date_fin: Optional[dt_date] = Field(None, description="Dernier jour inclus (par défaut : date_debut). 14 jours maximum.")


class SetMealArgs(StrictArgs):
    date: dt_date
    moment: MealMoment
    plat: str = Field(min_length=1, pattern=r"\S", description="Plat prévu, de préférence tel que nommé dans le carnet de recettes.")
    hors_carnet_confirme: bool = Field(
        False, description="true seulement si l'utilisateur a confirmé vouloir un plat absent du carnet de recettes.",
    )
    mode: Literal["remplacer", "ajouter"] = Field(
        "remplacer",
        description="ajouter : complète le plat déjà prévu (« A + B ») ; remplacer : écrase le plat prévu.",
    )


class ClearMealArgs(StrictArgs):
    date: dt_date
    moment: MealMoment


class GetRecipeArgs(StrictArgs):
    nom: str = Field(min_length=1, pattern=r"\S", description="Nom de la recette.")


class AddRecipeIngredientsArgs(StrictArgs):
    recette: str = Field(min_length=1, pattern=r"\S", description="Recette du carnet à compléter.")
    ingredients: List[str] = Field(
        min_length=1, max_length=20, description="Ingrédients à ajouter à la recette, en français, un par élément.",
    )


class RecipeIngredientArg(StrictArgs):
    nom: str = Field(min_length=1, pattern=r"\S", description="Ingrédient en français, sans quantité.")
    quantite: Optional[str] = Field(None, max_length=40, description="Quantité dite par l'utilisateur (« 200 g », « 2 »).")


class CreateRecipeArgs(StrictArgs):
    nom: str = Field(min_length=1, max_length=80, pattern=r"\S", description="Nom de la nouvelle recette.")
    categorie: Optional[str] = Field(None, max_length=40, description="Catégorie, seulement si dite par l'utilisateur.")
    complet: bool = Field(False, description="true si l'utilisateur dit que c'est un repas complet.")
    ingredients: List[RecipeIngredientArg] = Field(min_length=1, max_length=30)


class SetRecipeQuantitiesArgs(StrictArgs):
    recette: str = Field(min_length=1, pattern=r"\S", description="Recette du carnet.")
    quantites: List[RecipeIngredientArg] = Field(
        min_length=1, max_length=30, description="Ingrédients de la recette et leur quantité (vide : quantité effacée).",
    )


class ListRecipesArgs(StrictArgs):
    """Aucun paramètre : tout le carnet de recettes."""


# --- Vues renvoyées au modèle -----------------------------------------------------------------------------------

class ShoppingArticle(BaseModel):
    nom: str
    rayon: Optional[str] = None
    liste: Literal["attente", "semaine"]
    coche: bool


class ShoppingListView(BaseModel):
    articles: List[ShoppingArticle]


class MealDay(BaseModel):
    date: dt_date
    jour: str
    midi: Optional[str] = None
    soir: Optional[str] = None


class MealPlanView(BaseModel):
    jours: List[MealDay]
    absents: List[dt_date] = Field(default_factory=list, description="Dates absentes du planning.")


class RecipeView(BaseModel):
    nom: str
    ingredients: List[str]
    quantites: Dict[str, str] = Field(default_factory=dict, description="Quantités connues, par ingrédient.")


class CookbookRecipe(BaseModel):
    nom: str
    categorie: Optional[str] = None
    ingredients: List[str]


class Cookbook(BaseModel):
    recettes: List[CookbookRecipe]


# --- Instantanés d'annulation -----------------------------------------------------------------------------------

class ShoppingAddedUndo(BaseModel):
    kind: Literal["shopping_added"] = "shopping_added"
    items: List[str]


class ShoppingCheckedUndo(BaseModel):
    """`checked` : état appliqué par l'agent ; l'annulation rétablit l'état inverse."""
    kind: Literal["shopping_checked"] = "shopping_checked"
    checked: bool
    waiting: List[str] = Field(default_factory=list)
    week: List[str] = Field(default_factory=list)


class ShoppingRemovedUndo(BaseModel):
    kind: Literal["shopping_removed"] = "shopping_removed"
    items: List[WaitingListItem]


class RayonLearnedUndo(BaseModel):
    """Rayon enregistré dans Ingredients_Rayons (vide = à trier) : l'annulation supprime la ligne."""
    kind: Literal["rayon_learned"] = "rayon_learned"
    ingredient: str
    rayon: str


class RecipeIngredientsAddedUndo(BaseModel):
    """Ingrédients écrits à la suite de la recette : l'annulation vide leurs cellules."""
    kind: Literal["recipe_ingredients_added"] = "recipe_ingredients_added"
    recipe: str
    source_sheet: str
    ingredients: List[str]


class RecipeCreatedUndo(BaseModel):
    """Recette créée : l'annulation supprime sa ligne et ses quantités."""
    kind: Literal["recipe_created"] = "recipe_created"
    recipe: str


class RecipeQuantitiesUndo(BaseModel):
    """Quantités écrites : l'annulation remet `before` (None : pas de quantité)."""
    kind: Literal["recipe_quantities"] = "recipe_quantities"
    recipe: str
    before: Dict[str, Optional[str]]
    after: Dict[str, str]


class MealUndo(BaseModel):
    kind: Literal["meal_set"] = "meal_set"
    date: dt_date
    moment: MealMoment
    before: Optional[str] = None
    after: str


# --- Résultats des mutations ------------------------------------------------------------------------------------

class ShoppingAdded(BaseModel):
    ajoutes: List[ShoppingArticle]
    rayon_a_demander: List[str] = Field(
        description="Articles NON ajoutés : rayon inconnu, l'application demandera elle-même le rayon à l'utilisateur.",
    )
    undos: List[Union[RayonLearnedUndo, ShoppingAddedUndo]]


class ShoppingChecked(BaseModel):
    modifies: List[str]
    deja_dans_cet_etat: List[str]
    introuvables: List[str]
    coche: bool
    undos: List[ShoppingCheckedUndo]


class ShoppingRemoved(BaseModel):
    retires: List[str]
    introuvables: List[str] = Field(default_factory=list)
    remarque: Optional[str] = None
    undos: List[ShoppingRemovedUndo]


class MealCleared(BaseModel):
    jour: MealDay
    retire: str = Field(description="Plat retiré du repas.")
    undos: List[MealUndo]


class MealSet(BaseModel):
    jour: MealDay
    precedent: Optional[str] = None
    recette_connue: bool
    undos: List[MealUndo]


class RecipeIngredientsAdded(BaseModel):
    recette: str = Field(description="Nom de la recette dans le carnet.")
    ajoutes: List[str]
    deja_presents: List[str] = Field(description="Ingrédients déjà dans la recette : rien n'a été écrit pour eux.")
    ingredients: List[str] = Field(description="Ingrédients de la recette après l'ajout.")
    undos: List[RecipeIngredientsAddedUndo]


class RecipeCreated(BaseModel):
    recette: str
    ingredients: List[str]
    quantites: Dict[str, str]
    undos: List[RecipeCreatedUndo]


class RecipeQuantitiesSet(BaseModel):
    recette: str
    quantites: Dict[str, str] = Field(description="Quantités de la recette après l'écriture.")
    undos: List[RecipeQuantitiesUndo]
