// Dernier état connu de l'accueil (dernières actions, bulles, compteurs) : affiché dès l'ouverture, pendant que le
// serveur se réveille (démarrage à froid Cloud Run), puis remplacé par la réponse du serveur (ROADMAP.md, 16/12).
// Un cache illisible ou un stockage plein n'empêchent pas l'accueil : avertissement en console, données du serveur.
const PREFIX = "pah_home_cache_";

export function readHomeCache(key, storage = localStorage) {
  const raw = storage.getItem(PREFIX + key);
  if (raw === null) return null;
  try {
    return JSON.parse(raw);
  } catch (err) {
    console.warn(`[Accueil] Cache « ${key} » illisible, ignoré :`, err.message);
    storage.removeItem(PREFIX + key);
    return null;
  }
}

export function writeHomeCache(key, data, storage = localStorage) {
  try {
    storage.setItem(PREFIX + key, JSON.stringify(data));
  } catch (err) {
    console.warn(`[Accueil] Cache « ${key} » non enregistré :`, err.message);
  }
}
