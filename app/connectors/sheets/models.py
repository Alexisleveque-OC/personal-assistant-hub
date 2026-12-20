"""Modèles Pydantic pour la structure et les données du Google Sheet Repas & Courses."""
from datetime import date, datetime
from typing import Dict, List, Optional
from pydantic import BaseModel, Field, field_validator


class DayMealPlan(BaseModel):
    """Représente le menu d'une journée dans la feuille annuelle (ex: 'repas 2026')."""
    date_str: str = Field(description="Date au format JJ/MM/AAAA telle qu'écrite dans le Sheet")
    day_name: str = Field(description="Nom du jour de la semaine (ex: Lundi, Mardi)")
    lunch: Optional[str] = Field(default=None, description="Plat prévu pour le midi")
    dinner: Optional[str] = Field(default=None, description="Plat prévu pour le soir")
    notes: Optional[str] = Field(default=None, description="Notes ou magasin associé")

    @field_validator("lunch", "dinner", "notes", mode="before")
    @classmethod
    def clean_empty_strings(cls, v):
        if isinstance(v, str) and not v.strip():
            return None
        return v

    def parse_date(self) -> date:
        """Convertit la date_str JJ/MM/AAAA en objet date Python."""
        return datetime.strptime(self.date_str.strip(), "%d/%m/%Y").date()


class Recipe(BaseModel):
    """Représente une recette dans l'onglet 'Recettes' ou 'Recette festive'."""
    name: str = Field(description="Nom du plat / recette")
    category: Optional[str] = Field(default=None, description="Catégorie principale (ex: Féculents, Apéro, Gâteau)")
    category_2: Optional[str] = Field(default=None, description="Catégorie secondaire")
    is_complete: bool = Field(default=False, description="Repas complet ou non")
    is_festive: bool = Field(default=False, description="Indique si la recette provient de 'Recette festive'")
    source_sheet: str = Field(default="Recettes", description="Feuille source ('Recettes' ou 'Recette festive')")
    ingredients: List[str] = Field(default_factory=list, description="Liste des ingrédients requis")
    quantities: Dict[str, str] = Field(
        default_factory=dict, description="Quantité par ingrédient (onglet Recettes_Quantites), pour ceux qui en ont une",
    )


class ShoppingItem(BaseModel):
    """Représente un article dans la liste de courses."""
    name: str = Field(description="Nom de l'article ou ingrédient")
    checked: bool = Field(default=False, description="Case à cocher (fait / acheté)")
    rayon: Optional[str] = Field(default=None, description="Rayon du magasin")
    destination_sheet: str = Field(default="Cette semaine", description="Feuille cible ('Cette semaine' ou 'Courses festives')")


class RayonSetting(BaseModel):
    """Ordre de tri et configuration d'un rayon de magasin."""
    name: str = Field(description="Nom du rayon")
    order: int = Field(description="Ordre d'affichage dans les courses")


class WaitingListItem(BaseModel):
    """Représente un article dans l'onglet Liste_Attente."""
    item: str = Field(description="Nom de l'article")
    is_bought: bool = Field(default=False, description="Coché si déjà acheté")
    added_at: Optional[str] = Field(default=None, description="Date d'ajout JJ/MM/AAAA")
    rayon: Optional[str] = Field(default=None, description="Rayon déduit dynamiquement")


class SheetSchemaSnapshot(BaseModel):
    """Contrat de structure officiel du Google Sheet partagé."""
    planning_headers: List[str] = Field(
        default=["Date", "Jour", "Midi", "Soir", "Notes / Magasin"],
        description="En-têtes obligatoires de la feuille annuelle repas",
    )
    recipes_headers: List[str] = Field(
        default=["Plat", "Catégorie", "Catégorie 2", "Complet", "Ingrédient"],
        description="En-têtes de l'onglet Recettes et Recette festive",
    )
    rayons_headers: List[str] = Field(
        default=["Rayons", "Ordre"],
        description="En-têtes de l'onglet Rayons",
    )
    hors_repas_headers: List[str] = Field(
        default=["Nom", "pré-cocher?", "rayon"],
        description="En-têtes de l'onglet Hors_Repas",
    )
    ingredients_rayons_headers: List[str] = Field(
        default=["Ingrédient", "Rayon"],
        description="En-têtes de l'onglet Ingredients_Rayons",
    )
    liste_attente_headers: List[str] = Field(
        default=["Acheté", "Article", "Date d'ajout"],
        description="En-têtes de l'onglet Liste_Attente",
    )
    required_worksheets: List[str] = Field(
        default=[
            "Cette semaine",
            "Recettes",
            "Recette festive",
            "Courses festives",
            "Rayons",
            "Hors_Repas",
            "Ingredients_Rayons",
            "Liste_Attente",
        ],
        description="Onglets obligatoires permanents (hors feuille annuelle dynamique)",
    )


CalendarDate = date  # alias : le champ `date` de MealWeekDay masquerait le type


class MealWeekDay(BaseModel):
    """Un jour de la feuille Repas (onglet annuel « repas AAAA »), avec les ingrédients des recettes connues."""
    date: CalendarDate = Field(description="Date du jour")
    day_label: str = Field(description="Libellé court, ex. « mar. 17 »")
    lunch: Optional[str] = Field(default=None, description="Plat du midi")
    lunch_ingredients: List[str] = Field(default_factory=list, description="Ingrédients du midi (recettes connues)")
    lunch_quantities: Dict[str, str] = Field(default_factory=dict, description="Quantités connues des ingrédients du midi")
    dinner: Optional[str] = Field(default=None, description="Plat du soir")
    dinner_ingredients: List[str] = Field(default_factory=list, description="Ingrédients du soir (recettes connues)")
    dinner_quantities: Dict[str, str] = Field(default_factory=dict, description="Quantités connues des ingrédients du soir")
    is_today: bool = Field(default=False, description="Vrai pour le jour courant (heure de Paris)")
