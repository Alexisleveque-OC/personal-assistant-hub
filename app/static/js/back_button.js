// Bouton retour d'Android (retour d'Alexis du 17/12) : il ferme le menu, sinon la feuille du dessus, au lieu de
// quitter l'app. Tant qu'une couche est ouverte, une seule entrée d'historique est posée au-dessus de l'accueil :
// le retour la consomme (popstate) et ferme une couche ; fermer la dernière couche autrement (croix, glissé, fond,
// Échap) retire l'entrée, pour qu'un seul retour depuis l'accueil quitte l'app comme avant.
// Sans import : reçoit le gestionnaire de feuilles et la fenêtre (testé sous Node avec un faux historique).
export function bindBackButton(manager, win = window) {
  let guarded = false; // l'entrée « couche ouverte » est en haut de l'historique
  let ignoreNextPop = false; // popstate provoqué par notre propre history.back()
  let scheduled = false;

  const isCovered = () => manager.isDrawerOpen() || manager.topSheetId() !== null;

  // Après la fin du changement en cours (ex. menu fermé puis feuille ouverte) : un état transitoire ne compte pas.
  function sync() {
    scheduled = false;
    const covered = isCovered();
    if (covered && !guarded) {
      win.history.pushState({ otisLayer: true }, "");
      guarded = true;
    } else if (!covered && guarded) {
      guarded = false;
      ignoreNextPop = true;
      win.history.back();
    }
  }

  manager.onLayersChange(() => {
    if (scheduled) return;
    scheduled = true;
    queueMicrotask(sync);
  });

  win.addEventListener("popstate", () => {
    if (ignoreNextPop) {
      ignoreNextPop = false;
      return;
    }
    guarded = false; // le retour vient de consommer l'entrée
    if (isCovered()) manager.handleEscape(); // menu d'abord, sinon feuille du dessus ; resynchronise ensuite
  });
}
