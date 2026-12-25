// Notifications push : clé publique du serveur, abonnement et désabonnement de ce téléphone.
import { getAuthHeaders } from "./http.js";

async function request(path, options = {}) {
  const res = await fetch(`/api/v1/push/${path}`, { headers: getAuthHeaders(), ...options });
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    throw new Error(body && typeof body.detail === "string" ? body.detail : `Erreur serveur ${res.status}`);
  }
  return await res.json();
}

export async function fetchPushPublicKey() {
  return (await request("public-key")).public_key;
}

// `confirm` : une notification d'essai part aussitôt ; la réponse dit si elle a été acceptée (`delivered`).
export function savePushSubscription(subscription, { confirm }) {
  return request("subscriptions", { method: "POST", body: JSON.stringify({ ...subscription, confirm }) });
}

export function removePushSubscription(endpoint) {
  return request("subscriptions", { method: "DELETE", body: JSON.stringify({ endpoint }) });
}
