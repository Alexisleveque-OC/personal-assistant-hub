// Démarrage différé : un travail lourd du lancement (mot d'éveil Vosk : moteur WASM, modèle de 42 Mo, micro) attend
// la fin du chargement de la page puis un moment d'inactivité, pour ne pas ralentir le premier affichage
// (ROADMAP.md, 16/12). Sans requestIdleCallback (Safari), un court délai le remplace.
const IDLE_TIMEOUT_MS = 2000;
const FALLBACK_DELAY_MS = 500;

export function runWhenPageIdle(callback, win = window) {
  const whenIdle = () => {
    if (typeof win.requestIdleCallback === "function") {
      win.requestIdleCallback(() => callback(), { timeout: IDLE_TIMEOUT_MS });
    } else {
      win.setTimeout(() => callback(), FALLBACK_DELAY_MS);
    }
  };
  if (win.document.readyState === "complete") {
    whenIdle();
  } else {
    win.addEventListener("load", whenIdle, { once: true });
  }
}
