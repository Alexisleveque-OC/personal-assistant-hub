// Détail d'un trophée en feuille empilée sur Trophées : description, ce qui l'a débloqué, date exacte, lien vers la séance.
import { trophyDetail } from "../../trophies_model.js";
import { el, button, progressBar } from "./dom.js";
import { openSessionById } from "./session_detail_view.js";

const TROPHY_SHEET_ID = "view-sport-trophy";

let manager = null;
let openId = null; // trophée affiché

function infoCard(label, ...children) {
  const card = el("div", "card");
  card.append(el("span", "stat__label", label), ...children);
  return card;
}

function render(badge) {
  const t = trophyDetail(badge);
  const hero = el("div", `card trophy trophy-detail__hero ${t.unlocked ? "is-unlocked" : "is-locked"}`);
  hero.dataset.tier = t.tier;
  const emoji = el("span", "emoji trophy__emoji trophy-detail__emoji", t.emoji);
  emoji.setAttribute("aria-hidden", "true");
  hero.append(emoji, el("strong", "trophy-detail__name", t.name), el("span", "trophy__tier", t.tierLabel),
    el("p", "trophy-detail__desc", t.desc));

  const blocks = [hero];
  if (t.reason) blocks.push(infoCard("Ce qui l'a débloqué", el("p", "trophy-detail__text", t.reason)));
  if (t.date) blocks.push(infoCard("Débloqué le", el("p", "trophy-detail__text", t.date)));
  if (t.session) {
    const link = button("btn btn--primary", "Voir la séance");
    link.addEventListener("click", () => openSessionById(t.session, link));
    blocks.push(link);
  }
  if (!t.unlocked) {
    const status = infoCard("Pas encore débloqué");
    if (t.progressPct !== null) status.append(progressBar(t.progressPct), el("span", "trophy__progress", t.progressLabel));
    blocks.push(status);
  }
  document.getElementById("trophy-body").replaceChildren(...blocks);
}

export function openTrophyDetail(badge, trigger) {
  openId = badge.id;
  render(badge);
  manager.openSheet(TROPHY_SHEET_ID, trigger);
}

// Trophées relus (séance corrigée ou supprimée) : le détail ouvert suit.
export function refreshOpenTrophy(badges) {
  if (!document.getElementById(TROPHY_SHEET_ID).classList.contains("is-open")) return;
  const badge = badges.find((b) => b.id === openId);
  if (badge) render(badge);
}

export function initTrophyDetail(sheetManager) {
  manager = sheetManager;
}
