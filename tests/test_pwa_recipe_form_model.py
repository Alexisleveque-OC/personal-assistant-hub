"""Formulaire Recette de la feuille Repas : logique pure (`recipe_form_model.js`, sans import ni DOM), sous Node.

Décisions d'Alexis (20/12) : créer une recette à l'écran avec ses ingrédients et leurs quantités (onglet
« Recettes_Quantites ») ; compléter ensuite une recette existante (quantités, nouveaux ingrédients).
"""
from tests.js_helpers import js_source, run_node

CATALOG = """{
  categories: ["Fromage", "Plat"],
  ingredients: ["Courgette", "Crème fraîche", "Lardons", "Reblochon"],
  recettes: [
    { nom: "Gratin de courgettes", categorie: "Plat", complet: true, festive: false,
      ingredients: [{ nom: "Courgette", quantite: "3" }, { nom: "Crème fraîche", quantite: "" }] },
    { nom: "Lasagnes", categorie: "Plat", complet: true, festive: false, ingredients: [{ nom: "Mozzarella", quantite: "" }] }
  ]
}"""


def _run(snippet: str):
    return run_node(js_source("recipe_form_model.js") + f"\nconst catalog = {CATALOG};\n" + snippet)


def test_new_form_has_one_empty_ingredient_row():
    out = _run("console.log(JSON.stringify(emptyRecipeForm()));")
    assert out == {"mode": "creation", "nom": "", "categorie": "", "complet": False, "locked": 0,
                   "rows": [{"nom": "", "quantite": ""}]}


def test_creation_payload_skips_blank_rows_and_trims():
    out = _run("""
      const form = { ...emptyRecipeForm(), nom: " Tartiflette ", categorie: "Fromage", complet: true,
        rows: [{ nom: "Reblochon", quantite: " 1 " }, { nom: "", quantite: "" }, { nom: "Lardons", quantite: "" }] };
      console.log(JSON.stringify(recipeFormToPayload(form, "s1", catalog)));
    """)
    assert out == {"errors": [], "payload": {
        "session_id": "s1", "nom": "Tartiflette", "categorie": "Fromage", "complet": True,
        "ingredients": [{"nom": "Reblochon", "quantite": "1"}, {"nom": "Lardons", "quantite": ""}],
    }}


def test_creation_errors_name_ingredients_duplicates_and_existing_recipe():
    out = _run("""
      const blank = recipeFormToPayload(emptyRecipeForm(), "s1", catalog).errors;
      const taken = recipeFormToPayload({ ...emptyRecipeForm(), nom: "lasagnes", rows: [{ nom: "Pâtes", quantite: "" }] }, "s1", catalog).errors;
      const twice = recipeFormToPayload({ ...emptyRecipeForm(), nom: "Soupe",
        rows: [{ nom: "Poireau", quantite: "" }, { nom: "poireau ", quantite: "2" }] }, "s1", catalog).errors;
      const orphan = recipeFormToPayload({ ...emptyRecipeForm(), nom: "Soupe",
        rows: [{ nom: "", quantite: "200 g" }, { nom: "Poireau", quantite: "" }] }, "s1", catalog).errors;
      console.log(JSON.stringify({ blank, taken, twice, orphan }));
    """)
    assert out["blank"] == ["Donne un nom à la recette.", "Ajoute au moins un ingrédient."]
    assert out["taken"] == ["« Lasagnes » existe déjà : choisis « Modifier »."]
    assert out["twice"] == ["« Poireau » est en double."]
    assert out["orphan"] == ["Quantité « 200 g » sans ingrédient."]


def test_editing_a_recipe_locks_its_ingredients_and_keeps_its_quantities():
    out = _run("""
      const form = recipeFormFrom(catalog, "gratin de courgettes");
      const withNew = addRow(form);
      withNew.rows[1].quantite = "20 cl";
      withNew.rows[2].nom = "Gruyère";
      console.log(JSON.stringify({ form, removable: [0, 1, 2].map((i) => canRemoveRow(withNew, i)),
        payload: recipeFormToPayload(withNew, "s1", catalog), missing: recipeFormFrom(catalog, "Blanquette") }));
    """)
    assert out["form"] == {"mode": "modification", "nom": "Gratin de courgettes", "categorie": "Plat", "complet": True,
                           "locked": 2, "rows": [{"nom": "Courgette", "quantite": "3"},
                                                 {"nom": "Crème fraîche", "quantite": ""}]}
    assert out["removable"] == [False, False, True]
    assert out["payload"] == {"errors": [], "payload": {"session_id": "s1", "nom": "Gratin de courgettes", "ingredients": [
        {"nom": "Courgette", "quantite": "3"}, {"nom": "Crème fraîche", "quantite": "20 cl"},
        {"nom": "Gruyère", "quantite": ""}]}}
    assert out["missing"] is None


def test_suggestions_skip_ingredients_already_in_the_form():
    out = _run("""
      const form = { ...emptyRecipeForm(), rows: [{ nom: "lardons", quantite: "" }, { nom: "", quantite: "" }] };
      console.log(JSON.stringify({ ingredients: ingredientChoices(catalog, form, 1),
        recipes: recipeChoices(catalog), categories: categoryChoicesOf(catalog) }));
    """)
    assert out["ingredients"] == [{"group": "connu", "names": ["Courgette", "Crème fraîche", "Reblochon"]}]
    assert out["recipes"] == [{"group": "recette", "names": ["Gratin de courgettes", "Lasagnes"]}]
    assert out["categories"] == [{"group": "catégorie", "names": ["Fromage", "Plat"]}]
