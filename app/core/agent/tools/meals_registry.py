"""Déclaration des outils Repas & Courses exposés à l'agent."""
from typing import List

from app.core.agent.tool_registry import AgentTool
from app.core.agent.tools.meals_models import (
    AddRecipeIngredientsArgs,
    AddShoppingItemsArgs,
    CheckShoppingItemsArgs,
    ClearBoughtArgs,
    ClearMealArgs,
    CreateRecipeArgs,
    GetMealPlanArgs,
    GetRecipeArgs,
    ListRecipesArgs,
    GetShoppingListArgs,
    RemoveShoppingItemsArgs,
    SetMealArgs,
    SetRecipeQuantitiesArgs,
)
from app.core.agent.tools.meals_tools import MealsTools


def meals_tool_definitions(tools: MealsTools) -> List[AgentTool]:
    return [
        AgentTool(
            name="get_shopping_list",
            description=(
                "Lit la liste de courses : liste d'attente (articles ajoutés à la demande) et liste de la semaine "
                "(issue du planning des repas), avec rayon et état coché."
            ),
            args_model=GetShoppingListArgs,
            handler=tools.get_shopping_list,
        ),
        AgentTool(
            name="add_shopping_items",
            description=(
                "Ajoute des articles à la liste d'attente des courses. Le rayon est déduit du catalogue. "
                "Les articles au rayon inconnu ne sont PAS ajoutés (rayon_a_demander) : l'application demandera "
                "elle-même le rayon à l'utilisateur juste après ta réponse. Ne choisis pas de rayon, ne rappelle pas "
                "l'outil pour eux et ne pose pas la question toi-même."
            ),
            args_model=AddShoppingItemsArgs,
            handler=tools.add_shopping_items,
        ),
        AgentTool(
            name="check_shopping_items",
            description="Coche (acheté) ou décoche des articles, dans la liste d'attente comme dans celle de la semaine.",
            args_model=CheckShoppingItemsArgs,
            handler=tools.check_shopping_items,
        ),
        AgentTool(
            name="remove_shopping_items",
            description="Retire des articles de la liste d'attente (la liste de la semaine se coche, elle ne se modifie pas).",
            args_model=RemoveShoppingItemsArgs,
            handler=tools.remove_shopping_items,
        ),
        AgentTool(
            name="clear_bought_shopping_items",
            description="Vide la liste de courses : supprime uniquement les articles déjà cochés de la liste d'attente.",
            args_model=ClearBoughtArgs,
            handler=tools.clear_bought_shopping_items,
        ),
        AgentTool(
            name="get_meal_plan",
            description="Lit le planning des repas (midi et soir) sur une période de 14 jours maximum.",
            args_model=GetMealPlanArgs,
            handler=tools.get_meal_plan,
        ),
        AgentTool(
            name="set_meal",
            description=(
                "Planifie le plat d'un repas (midi ou soir) à une date : mode remplacer (défaut) écrase le plat prévu, "
                "mode ajouter le complète (« Quiche lorraine + Coleslaw »). Le nom est aligné sur le carnet "
                "de recettes ; un plat absent du carnet exige la confirmation de l'utilisateur."
            ),
            args_model=SetMealArgs,
            handler=tools.set_meal,
        ),
        AgentTool(
            name="clear_meal",
            description="Retire le plat prévu d'un repas (midi ou soir) à une date ; le repas redevient vide.",
            args_model=ClearMealArgs,
            handler=tools.clear_meal,
        ),
        AgentTool(
            name="get_recipe",
            description=(
                "Lit une recette du carnet et ses ingrédients. Pour ajouter les ingrédients aux courses, "
                "lis la recette puis appelle add_shopping_items avec les ingrédients voulus."
            ),
            args_model=GetRecipeArgs,
            handler=tools.get_recipe,
        ),
        AgentTool(
            name="add_recipe_ingredients",
            description=(
                "Ajoute des ingrédients à une recette existante du carnet (« ajoute des lardons à la recette de la "
                "tartiflette »). Modifie le carnet, pas la liste de courses ; les ingrédients déjà présents sont ignorés."
            ),
            args_model=AddRecipeIngredientsArgs,
            handler=tools.add_recipe_ingredients,
        ),
        AgentTool(
            name="create_recipe",
            description=(
                "Crée une nouvelle recette dans le carnet, seulement sur demande explicite (« crée la recette X avec "
                "A, B, C »). Quantités facultatives, seulement si dites. Refusée si le nom existe déjà."
            ),
            args_model=CreateRecipeArgs,
            handler=tools.create_recipe,
        ),
        AgentTool(
            name="set_recipe_quantities",
            description=(
                "Écrit les quantités d'ingrédients déjà présents dans une recette du carnet (« 200 g de lardons dans "
                "la tartiflette ») ; quantité vide : effacée."
            ),
            args_model=SetRecipeQuantitiesArgs,
            handler=tools.set_recipe_quantities,
        ),
        AgentTool(
            name="list_recipes",
            description=(
                "Lit tout le carnet de recettes (nom, catégorie, ingrédients). Pour proposer un plat « parmi mes "
                "recettes » : choisis seulement des plats de ce carnet."
            ),
            args_model=ListRecipesArgs,
            handler=tools.list_recipes,
        ),
    ]
