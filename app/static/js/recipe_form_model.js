// Formulaire Recette de la feuille Repas (décisions d'Alexis du 20/12) : créer une recette avec ses ingrédients et
// leurs quantités, ou compléter une recette existante (quantités, nouveaux ingrédients ; ceux déjà dans le carnet
// restent : on ne les renomme ni ne les retire ici). Données pures, sans import ni DOM (testées sous Node).
// `catalog` : GET /api/v1/meals/recipes/catalog.

function normalizeName(text) {
  return String(text).normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim().replace(/\s+/g, " ");
}

// Pluriel simple ignoré, comme le classeur (« lasagne » = « Lasagnes »).
const sameName = (a, b) => normalizeName(a).replace(/s\b/g, "") === normalizeName(b).replace(/s\b/g, "");
const emptyRow = () => ({ nom: "", quantite: "" });

export function emptyRecipeForm() {
  return { mode: "creation", nom: "", categorie: "", complet: false, locked: 0, rows: [emptyRow()] };
}

export function findRecipe(catalog, name) {
  return ((catalog && catalog.recettes) || []).find((r) => sameName(r.nom, name)) || null;
}

// Recette existante : ses ingrédients (verrouillés) avec leurs quantités ; null si le nom n'est pas au carnet.
export function recipeFormFrom(catalog, name) {
  const recipe = findRecipe(catalog, name);
  if (!recipe) return null;
  return {
    mode: "modification", nom: recipe.nom, categorie: recipe.categorie || "", complet: Boolean(recipe.complet),
    locked: recipe.ingredients.length, rows: recipe.ingredients.map((i) => ({ nom: i.nom, quantite: i.quantite || "" })),
  };
}

export function addRow(form) {
  return { ...form, rows: [...form.rows.map((r) => ({ ...r })), emptyRow()] };
}

export function canRemoveRow(form, index) {
  return index >= form.locked && form.rows.length > 1;
}

export function removeRow(form, index) {
  if (!canRemoveRow(form, index)) return form;
  return { ...form, rows: form.rows.filter((_, i) => i !== index) };
}

// Suggestions des champs texte (même format que les catégories du Budget : groupes de noms).
export function ingredientChoices(catalog, form, index) {
  const taken = form.rows.filter((r, i) => i !== index && r.nom.trim()).map((r) => r.nom);
  const names = ((catalog && catalog.ingredients) || []).filter((n) => !taken.some((t) => sameName(t, n)));
  return [{ group: "connu", names }];
}

export function recipeChoices(catalog) {
  return [{ group: "recette", names: ((catalog && catalog.recettes) || []).map((r) => r.nom) }];
}

export function categoryChoicesOf(catalog) {
  return [{ group: "catégorie", names: [...((catalog && catalog.categories) || [])] }];
}

// Corps de POST (création) ou PUT (modification) /api/v1/meals/recipes, ou erreurs à afficher (rien n'est envoyé).
export function recipeFormToPayload(form, sessionId, catalog) {
  const errors = [];
  const nom = form.nom.trim();
  const rows = form.rows.map((r) => ({ nom: r.nom.trim(), quantite: r.quantite.trim() }));
  const ingredients = rows.filter((r) => r.nom);
  if (!nom) errors.push("Donne un nom à la recette.");
  if (!ingredients.length) errors.push("Ajoute au moins un ingrédient.");
  if (form.mode === "creation" && nom) {
    const existing = findRecipe(catalog, nom);
    if (existing) errors.push(`« ${existing.nom} » existe déjà : choisis « Modifier ».`);
  }
  rows.filter((r) => !r.nom && r.quantite).forEach((r) => errors.push(`Quantité « ${r.quantite} » sans ingrédient.`));
  ingredients.forEach((r, i) => {
    const first = ingredients.findIndex((o) => sameName(o.nom, r.nom));
    if (first < i) errors.push(`« ${ingredients[first].nom} » est en double.`);
  });
  if (errors.length) return { errors, payload: null };
  if (form.mode === "modification") return { errors, payload: { session_id: sessionId, nom, ingredients } };
  return {
    errors,
    payload: { session_id: sessionId, nom, categorie: form.categorie.trim(), complet: Boolean(form.complet), ingredients },
  };
}
