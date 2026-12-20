// Formulaire Recette, feuille empilée sur Repas (décisions d'Alexis du 20/12) : « Nouvelle » crée une recette
// (nom, catégorie, repas complet, ingrédients et quantités) ; « Modifier » complète une recette du carnet (quantités,
// nouveaux ingrédients). Ingrédients et catégories en champs texte avec suggestions (budget_combo.js). Chaque
// enregistrement va au journal : toast « Annuler », puis annulable depuis « Dernières actions ».
import { createRecipe, fetchRecipeCatalog, undoRecentAction, updateRecipe } from "../api.js";
import { getActiveSessionId } from "../config.js";
import { showToastError, showToastSuccess } from "../toast.js";
import {
  addRow, canRemoveRow, categoryChoicesOf, emptyRecipeForm, ingredientChoices, recipeChoices, recipeFormFrom,
  recipeFormToPayload, removeRow,
} from "../recipe_form_model.js";
import { bindCombo } from "./budget_combo.js";
import { button, el } from "./sport/dom.js";

export const RECIPE_FORM_SHEET_ID = "view-recipe-form";

let manager = null;
let catalog = null;
let form = emptyRecipeForm();
let saving = false;
let onChanged = () => {};

const $ = (id) => document.getElementById(id);
const scroller = () => document.querySelector(`#${RECIPE_FORM_SHEET_ID} .sheet__body`);

function showErrors(errors) {
  const box = $("recipe-form-errors");
  box.textContent = errors.join(" ");
  box.hidden = errors.length === 0;
}

function renderMode() {
  $("recipe-form-mode").querySelectorAll("button[data-mode]").forEach((b) => {
    b.setAttribute("aria-pressed", String(b.dataset.mode === form.mode));
  });
  $("recipe-form").querySelectorAll("[data-modes]").forEach((node) => {
    node.hidden = !node.dataset.modes.split(" ").includes(form.mode);
  });
  $("recipe-form-nom-label").textContent = form.mode === "creation" ? "Nom de la recette" : "Recette à compléter";
  $("recipe-form-nom").placeholder = form.mode === "creation" ? "ex. Tartiflette" : "Tape « grat », « lasa »…";
}

function ingredientRow(row, index) {
  const box = el("div", "recipe-row");
  const locked = index < form.locked;
  const name = el("input", "input");
  name.type = "text";
  name.id = `recipe-row-${index}-nom`;
  name.placeholder = "Ingrédient";
  name.autocomplete = "off";
  name.setAttribute("aria-label", `Ingrédient ${index + 1}`);
  name.value = row.nom;
  name.readOnly = locked; // déjà dans le carnet : ni renommé ni retiré ici
  const quantity = el("input", "input");
  quantity.type = "text";
  quantity.id = `recipe-row-${index}-quantite`;
  quantity.placeholder = "Quantité";
  quantity.autocomplete = "off";
  quantity.maxLength = 40;
  quantity.setAttribute("aria-label", `Quantité de l'ingrédient ${index + 1}`);
  quantity.value = row.quantite;
  const remove = button("icon-btn", "×", `Retirer l'ingrédient ${index + 1}`);
  remove.disabled = !canRemoveRow(form, index);
  const list = el("ul", "budget-combo__list");
  list.id = `recipe-row-${index}-suggestions`;
  list.hidden = true;

  name.addEventListener("input", () => { form.rows[index].nom = name.value; });
  name.addEventListener("change", () => { form.rows[index].nom = name.value; });
  quantity.addEventListener("input", () => { form.rows[index].quantite = quantity.value; });
  remove.addEventListener("click", () => {
    form = removeRow(form, index);
    renderRows();
  });
  if (!locked) {
    bindCombo({
      input: name, list, anchor: box, form: $("recipe-form"), scroller: scroller(),
      getChoices: () => ingredientChoices(catalog, form, index), onPick: () => quantity.focus(),
    });
  }
  box.append(name, quantity, remove, list);
  return box;
}

function renderRows() {
  $("recipe-form-rows").replaceChildren(...form.rows.map(ingredientRow));
}

function render() {
  $("recipe-form-nom").value = form.nom;
  $("recipe-form-categorie").value = form.categorie;
  $("recipe-form-complet").checked = form.complet;
  renderMode();
  renderRows();
  showErrors([]);
}

// Recette choisie dans « Modifier » : ses ingrédients et quantités remplacent la saisie.
function pickRecipe(name) {
  const loaded = recipeFormFrom(catalog, name);
  if (!loaded) return false;
  form = addRow(loaded);
  render();
  return true;
}

async function loadCatalog() {
  try {
    catalog = await fetchRecipeCatalog();
  } catch (err) {
    catalog = null;
    showErrors([err.message]);
  }
}

// `dish` : plat de la feuille Repas à compléter (« Modifier la recette ») ; sinon nouvelle recette.
export async function openRecipeForm(trigger, dish = null) {
  form = emptyRecipeForm();
  if (dish) {
    form.mode = "modification";
    form.nom = dish;
  }
  render();
  manager.openSheet(RECIPE_FORM_SHEET_ID, trigger);
  $("recipe-form-status").hidden = false;
  await loadCatalog();
  $("recipe-form-status").hidden = true;
  if (dish && catalog && !pickRecipe(dish)) showErrors([`« ${dish} » n'est pas une recette du carnet : choisis-la dans la liste.`]);
  if (!dish) $("recipe-form-nom").focus();
}

async function undo(actionId) {
  try {
    const res = await undoRecentAction(actionId, getActiveSessionId());
    showToastSuccess(res.spoken_response, "Recette");
  } catch (err) {
    showToastError(err.message, "Recette");
  }
  onChanged();
}

async function save(e) {
  e.preventDefault();
  if (saving) return;
  form.nom = $("recipe-form-nom").value;
  form.categorie = $("recipe-form-categorie").value;
  form.complet = $("recipe-form-complet").checked;
  if (form.mode === "modification" && !form.locked) {
    // Nom tapé sans toucher la suggestion : la recette s'affiche, on la complète puis on valide.
    if (!pickRecipe(form.nom)) showErrors(["Choisis la recette à compléter dans la liste."]);
    return;
  }
  const { errors, payload } = recipeFormToPayload(form, getActiveSessionId(), catalog);
  showErrors(errors);
  if (errors.length) return;
  saving = true;
  document.querySelectorAll(`#${RECIPE_FORM_SHEET_ID} [type="submit"]`).forEach((b) => { b.disabled = true; });
  try {
    const res = await (form.mode === "creation" ? createRecipe(payload) : updateRecipe(payload));
    const action = res.action_id ? { action: { label: "Annuler", onClick: () => undo(res.action_id) } } : {};
    showToastSuccess(res.message, "Recette", action);
    manager.closeTop();
    onChanged();
  } catch (err) {
    showErrors([err.message]);
  } finally {
    saving = false;
    document.querySelectorAll(`#${RECIPE_FORM_SHEET_ID} [type="submit"]`).forEach((b) => { b.disabled = false; });
  }
}

// `changed` : rechargement de la feuille Repas (quantités affichées) après un enregistrement ou son annulation.
export function initRecipeForm(sheetManager, { changed }) {
  manager = sheetManager;
  onChanged = changed;
  if (!$("recipe-form")) return;
  $("recipe-form").addEventListener("submit", save);
  $("btn-recipe-add-row").addEventListener("click", () => {
    form = addRow(form);
    renderRows();
    $(`recipe-row-${form.rows.length - 1}-nom`).focus();
  });
  $("recipe-form-mode").addEventListener("click", (e) => {
    const choice = e.target.closest("button[data-mode]");
    if (!choice || choice.dataset.mode === form.mode) return;
    form = { ...emptyRecipeForm(), mode: choice.dataset.mode };
    render();
    $("recipe-form-nom").focus();
  });
  bindCombo({
    input: $("recipe-form-nom"), list: $("recipe-form-recipes"), anchor: $("recipe-form-nom").closest(".budget-combo"),
    form: $("recipe-form"), scroller: scroller(),
    getChoices: () => (form.mode === "modification" ? recipeChoices(catalog) : [{ group: "", names: [] }]),
    onPick: (name) => pickRecipe(name),
  });
  bindCombo({
    input: $("recipe-form-categorie"), list: $("recipe-form-categories"),
    anchor: $("recipe-form-categorie").closest(".budget-combo"), form: $("recipe-form"), scroller: scroller(),
    getChoices: () => categoryChoicesOf(catalog), onPick: () => $("recipe-row-0-nom").focus(),
  });
  const add = $("btn-recipe-add");
  if (add) add.addEventListener("click", () => openRecipeForm(add));
}
