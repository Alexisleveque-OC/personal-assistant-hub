// Accueil (refonte UX) : « Dernières actions » (+ dernière réponse d'Otis), 4 bulles et compteurs du menu.
// Chaque bloc se charge indépendamment : une source en panne n'empêche pas les autres de s'afficher.
import {
  fetchRecentActions,
  fetchShoppingData,
  fetchWeekMeals,
  fetchSportTodayData,
  fetchTasks,
  fetchSecondBrainStats,
  undoRecentAction,
} from "../api.js";
import { getActiveSessionId, getStoredCheckedItems } from "../config.js";
import { getStoredChatHistory } from "./chat_view.js";
import {
  shoppingSummary, nextTask, tonightMeal, sportOfTheDay, activityStatus, lastAssistantReply,
} from "../home_model.js";
import { showToastError, showToastSuccess } from "../toast.js";
import { openRows } from "../tasks_model.js";
import { readHomeCache, writeHomeCache } from "../home_cache.js";

let loading = null; // un seul chargement à la fois (ouverture, retour à l'accueil, réponse d'Otis)

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function renderBubble(section, { value, foot }, footAccent = false) {
  const bubble = document.getElementById(`bubble-${section}`);
  if (!bubble) return;
  bubble.querySelector(".bubble__value").textContent = value;
  const footEl = bubble.querySelector(".bubble__foot");
  footEl.textContent = foot || "";
  footEl.classList.toggle("bubble__foot--accent", footAccent && !!foot);
}

function renderBubbleError(section, err) {
  console.warn(`[Accueil] Bulle « ${section} » indisponible :`, err);
  renderBubble(section, { value: "—", foot: "Indisponible" });
}

function setDrawerCount(section, count) {
  const badge = document.getElementById(`drawer-count-${section}`);
  if (badge) badge.textContent = count ? String(count) : "";
}

function renderActivity(actions) {
  const list = document.getElementById("home-activity-list");
  if (!list) return;
  list.replaceChildren();

  const reply = lastAssistantReply(getStoredChatHistory());
  if (reply) {
    const row = el("button", "activity__item activity__item--reply");
    row.type = "button";
    row.setAttribute("data-open-conversation", "");
    row.setAttribute("aria-label", `Dernière réponse d'Otis : ${reply}. Ouvrir la conversation`);
    row.append(el("span", "activity__text", reply));
    list.append(row);
  }

  if (!actions.length) {
    list.append(el("div", "activity__item activity__item--empty", "Aucune action récente."));
    return;
  }
  actions.forEach((action) => {
    const status = activityStatus(action);
    const row = el("div", status.kind === "undone" ? "activity__item activity__item--undone" : "activity__item");
    row.append(el("span", "activity__text", action.label));
    if (status.kind === "undo") {
      const undo = el("button", "activity__undo", status.text);
      undo.type = "button";
      undo.setAttribute("aria-label", `Annuler : ${action.label}`);
      undo.addEventListener("click", () => undoAction(action, undo));
      row.append(undo);
    } else {
      row.append(el("span", "activity__meta", status.text));
    }
    list.append(row);
  });
}

// Annulation directe (sans Otis) : le résultat s'affiche en notification, puis l'accueil est rechargé.
async function undoAction(action, button) {
  button.disabled = true;
  try {
    const result = await undoRecentAction(action.id, getActiveSessionId());
    showToastSuccess(result.spoken_response, "Annulé");
    loadHome();
  } catch (err) {
    showToastError(err.message, "Annulation impossible");
    button.disabled = false;
  }
}

// Chaque bloc : affichage à partir des données (du serveur ou du dernier état connu, home_cache.js).
const BLOCKS = {
  activity: (data) => renderActivity(data.items || []),
  shopping: (data) => {
    const summary = shoppingSummary(data, getStoredCheckedItems());
    renderBubble("courses", summary);
    setDrawerCount("courses", summary.count);
  },
  meals: (data) => renderBubble("repas", tonightMeal(data.week_plan)),
  sport: (data) => renderBubble("sport", sportOfTheDay(data)),
  tasks: (data) => {
    const taches = openRows(data.taches); // une tâche parente de sous-tâches est un titre de groupe, pas une tâche
    renderBubble("taches", nextTask(taches), taches.some((t) => t.echeance));
    setDrawerCount("taches", taches.length);
  },
  notes: (stats) => {
    setDrawerCount("second_cerveau", Object.values(stats || {}).reduce((sum, n) => sum + (Number(n) || 0), 0));
  },
};

async function loadBlock(key, fetcher) {
  const data = await fetcher();
  BLOCKS[key](data);
  writeHomeCache(key, data);
}

async function loadActivity() {
  try {
    await loadBlock("activity", () => fetchRecentActions(getActiveSessionId()));
  } catch (err) {
    console.warn("[Accueil] Dernières actions indisponibles :", err);
    renderActivity([]);
    const list = document.getElementById("home-activity-list");
    if (list && list.lastElementChild) list.lastElementChild.textContent = "Dernières actions indisponibles.";
  }
}

async function loadShopping() {
  try {
    await loadBlock("shopping", fetchShoppingData);
  } catch (err) {
    renderBubbleError("courses", err);
  }
}

async function loadMeals() {
  try {
    await loadBlock("meals", fetchWeekMeals);
  } catch (err) {
    renderBubbleError("repas", err);
  }
}

async function loadSport() {
  try {
    await loadBlock("sport", fetchSportTodayData);
  } catch (err) {
    renderBubbleError("sport", err);
  }
}

async function loadTasksBubble() {
  try {
    await loadBlock("tasks", fetchTasks);
  } catch (err) {
    renderBubbleError("taches", err);
  }
}

async function loadNotesCount() {
  try {
    await loadBlock("notes", fetchSecondBrainStats);
  } catch (err) {
    console.warn("[Accueil] Nombre de notes actives indisponible :", err);
  }
}

// Ouverture de l'app : dernier état connu tout de suite (serveur peut-être endormi), sans attendre le réseau.
function renderHomeFromCache() {
  Object.entries(BLOCKS).forEach(([key, render]) => {
    const data = readHomeCache(key);
    if (data === null) return;
    try {
      render(data);
    } catch (err) {
      console.warn(`[Accueil] Dernier état « ${key} » non affichable, en attente du serveur :`, err);
    }
  });
}

export function loadHome() {
  if (loading) return loading;
  loading = Promise.all([loadActivity(), loadShopping(), loadMeals(), loadSport(), loadTasksBubble(), loadNotesCount()])
    .finally(() => { loading = null; });
  return loading;
}

export function initHomeView() {
  renderHomeFromCache();
  loadHome();
}
