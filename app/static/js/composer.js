// Barre de saisie (retours d'Alexis du 22/12) : le message en cours d'écriture est gardé en mémoire le temps de la
// session (sessionStorage : il survit à un rechargement, pas à la fermeture de l'app), et « Envoyer » prend la
// place du micro dès qu'il y a du texte.
const DRAFT_KEY = "pah_composer_draft";

let listening = false; // écoute en cours : le micro reste affiché pour pouvoir l'arrêter
let querySent = false; // question envoyée depuis l'ouverture : sa réponse est peut-être encore attendue

const input = () => document.getElementById("query-input");

function sync() {
  const text = input().value;
  if (text) sessionStorage.setItem(DRAFT_KEY, text);
  else sessionStorage.removeItem(DRAFT_KEY);
  const canSend = text.trim() !== "" && !listening;
  document.getElementById("mic-wrapper").hidden = canSend; // le conteneur : mic_capture.js remplace le bouton micro
  document.getElementById("btn-composer-send").hidden = !canSend;
}

// Seul point d'écriture du champ par le code : une affectation directe n'émet pas d'événement `input`.
export function setComposerText(text) {
  input().value = text;
  sync();
}

// Message en cours d'écriture ou de dictée, ou question déjà posée : recharger la page ferait perdre quelque chose.
export function isComposerBusy() {
  return listening || querySent || input().value !== "" || document.activeElement === input();
}

export function initComposer() {
  // Texte tapé avant la fin du chargement du JS : il prime sur le brouillon.
  setComposerText(input().value || sessionStorage.getItem(DRAFT_KEY) || "");
  input().addEventListener("input", sync);
  window.addEventListener("mic-listening", (e) => {
    listening = e.detail.listening;
    sync();
  });
  window.addEventListener("otis-query", () => { querySent = true; });
  // Le champ garde le focus : sinon le clavier se ferme sous le doigt, la barre descend et l'appui est manqué.
  document.getElementById("btn-composer-send").addEventListener("pointerdown", (e) => e.preventDefault());
}
