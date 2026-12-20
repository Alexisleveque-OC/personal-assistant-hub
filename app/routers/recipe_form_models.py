"""Contrats du formulaire Recette de la feuille Repas (création et modification, quantités comprises).

`session_id` désigne l'appareil qui peut annuler l'enregistrement depuis « Dernières actions ».
"""
from typing import List, Optional

from pydantic import BaseModel, Field

from app.core.agent.tools.meals_models import RecipeIngredientArg

SessionId = Field(min_length=1, description="Session de l'appareil : lui seul peut annuler l'enregistrement.")


class RecipeCreateForm(BaseModel):
    nom: str = Field(min_length=1, max_length=80, pattern=r"\S")
    categorie: Optional[str] = Field(None, max_length=40)
    complet: bool = False
    ingredients: List[RecipeIngredientArg] = Field(min_length=1, max_length=30)
    session_id: str = SessionId


class RecipeUpdateForm(BaseModel):
    """Recette existante (nom exact du carnet) : ingrédients nouveaux ajoutés à la suite, quantités réécrites
    (vide : effacée). Un ingrédient absent de la liste n'est pas retiré de la recette."""
    nom: str = Field(min_length=1, pattern=r"\S")
    ingredients: List[RecipeIngredientArg] = Field(min_length=1, max_length=30)
    session_id: str = SessionId


class CatalogIngredient(BaseModel):
    nom: str
    quantite: str = ""


class CatalogRecipe(BaseModel):
    nom: str
    categorie: str = ""
    complet: bool
    festive: bool
    ingredients: List[CatalogIngredient]


class RecipeCatalog(BaseModel):
    categories: List[str] = Field(description="Catégories déjà utilisées dans le carnet.")
    ingredients: List[str] = Field(description="Ingrédients connus (rayons et carnet) : suggestions.")
    recettes: List[CatalogRecipe]


class RecipeFormAck(BaseModel):
    message: str
    action_id: Optional[int] = Field(description="Entrée du journal à annuler ; None si rien n'a changé.")
