// Notifications push de ce téléphone (sans DOM) : état, activation, désactivation, renouvellement au lancement.
// L'affichage est fait par le service worker (sw.js, événements `push` et `notificationclick`).
import { fetchPushPublicKey, removePushSubscription, savePushSubscription } from "./api/push.js";

const ENDPOINT_KEY = "pah_push_endpoint"; // dernier abonnement connu du serveur
const BLOCKED = "Notifications bloquées pour Otis : autorise-les dans les réglages du navigateur (ou de l'application).";
const UNSUPPORTED = "Non disponible ici : ouvre Otis depuis l'écran d'accueil du téléphone, dans un navigateur à jour.";

const supported = () => "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;

async function pushManager() {
  const registration = await navigator.serviceWorker.getRegistration();
  if (!registration) throw new Error("L'application n'est pas encore prête : ferme-la, rouvre-la, puis réessaie.");
  return registration.pushManager;
}

function keyBytes(base64Url) {
  const base64 = base64Url.replace(/-/g, "+").replace(/_/g, "/").padEnd(Math.ceil(base64Url.length / 4) * 4, "=");
  return Uint8Array.from(atob(base64), (c) => c.charCodeAt(0));
}

export async function pushStatus() {
  if (!supported()) return { available: false, enabled: false, reason: UNSUPPORTED };
  if (Notification.permission === "denied") return { available: false, enabled: false, reason: BLOCKED };
  const registration = await navigator.serviceWorker.getRegistration();
  const subscription = registration ? await registration.pushManager.getSubscription() : null;
  const enabled = Boolean(subscription) && Notification.permission === "granted" && localStorage.getItem(ENDPOINT_KEY) !== null;
  return { available: true, enabled, reason: null };
}

export async function enablePush() {
  const permission = await Notification.requestPermission();
  if (permission === "denied") throw new Error(BLOCKED);
  if (permission !== "granted") throw new Error("Autorisation non donnée : réessaie et accepte les notifications.");
  const manager = await pushManager();
  // Abonnement restant d'une ancienne clé du serveur : le navigateur refuserait le nouveau.
  const previous = await manager.getSubscription();
  if (previous) await previous.unsubscribe();
  const subscription = await manager.subscribe({
    userVisibleOnly: true, applicationServerKey: keyBytes(await fetchPushPublicKey()),
  });
  const { delivered } = await savePushSubscription(subscription.toJSON(), { confirm: true });
  localStorage.setItem(ENDPOINT_KEY, subscription.endpoint);
  return { delivered };
}

export async function disablePush() {
  const subscription = await (await pushManager()).getSubscription();
  const endpoint = subscription ? subscription.endpoint : localStorage.getItem(ENDPOINT_KEY);
  if (endpoint) await removePushSubscription(endpoint);
  if (subscription) await subscription.unsubscribe();
  localStorage.removeItem(ENDPOINT_KEY);
}

// Au lancement : le navigateur peut renouveler l'abonnement de lui-même, le serveur doit alors connaître le nouveau.
export async function syncPush() {
  const known = localStorage.getItem(ENDPOINT_KEY);
  if (!known || !supported() || Notification.permission !== "granted") return;
  const registration = await navigator.serviceWorker.getRegistration();
  const subscription = registration ? await registration.pushManager.getSubscription() : null;
  if (!subscription || subscription.endpoint === known) return;
  await savePushSubscription(subscription.toJSON(), { confirm: false });
  localStorage.setItem(ENDPOINT_KEY, subscription.endpoint);
}
