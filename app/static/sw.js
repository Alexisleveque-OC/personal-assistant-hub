const CACHE_NAME = "pah-pwa-cache-v70";
const ASSETS_TO_CACHE = [
  "/app",
  "/static/styles/hub.css",
  "/static/styles/app.css",
  "/static/app.js",
  "/static/js/app_shell.js",
  "/static/js/back_button.js",
  "/static/js/hands_free.js",
  "/static/js/sw_register.js",
  "/static/js/config.js",
  "/static/js/ui_shell.js",
  "/static/js/sheets.js",
  "/static/js/home_model.js",
  "/static/js/home_cache.js",
  "/static/js/audio_focus.js",
  "/static/js/offline_outbox.js",
  "/static/js/api.js",
  "/static/js/api/http.js",
  "/static/js/api/interact.js",
  "/static/js/api/sport.js",
  "/static/js/api/meals.js",
  "/static/js/api/second_brain.js",
  "/static/js/api/tasks.js",
  "/static/js/api/budget.js",
  "/static/js/api/push.js",
  "/static/js/push_notifications.js",
  "/static/js/toast.js",
  "/static/js/trophy_toast.js",
  "/static/js/tts.js",
  "/static/js/mic_capture.js",
  "/static/js/wake_word.js",
  "/static/js/when_idle.js",
  "/static/js/composer.js",
  "/static/js/undo_bar.js",
  "/static/js/expert_reply.js",
  "/static/js/tts_stop.js",
  "/static/js/voice_diag_log.js",
  "/static/js/wake_word_vosk.js",
  "/static/js/vosk_capture_worklet.js",
  "/static/js/screenshot_import.js",
  "/static/js/views/chat_view.js",
  "/static/js/views/home_view.js",
  "/static/js/views/second_brain_view.js",
  "/static/js/views/shopping_view.js",
  "/static/js/views/tasks_view.js",
  "/static/js/views/budget_view.js",
  "/static/js/views/budget_form_view.js",
  "/static/js/views/budget_combo.js",
  "/static/js/views/budget_swile_view.js",
  "/static/js/views/task_due_picker.js",
  "/static/js/views/meals_view.js",
  "/static/js/views/recipe_form_view.js",
  "/static/js/views/sport_view.js",
  "/static/js/sport_model.js",
  "/static/js/views/sport/dom.js",
  "/static/js/views/sport/sport_sheet.js",
  "/static/js/views/sport/period_view.js",
  "/static/js/views/sport/sessions_list_view.js",
  "/static/js/views/sport/session_detail_view.js",
  "/static/js/views/sport/trophy_detail_view.js",
  "/static/js/views/sport/session_form_view.js",
  "/static/js/trophies_model.js",
  "/static/js/shopping_model.js",
  "/static/js/tasks_model.js",
  "/static/js/budget_model.js",
  "/static/js/budget_form_model.js",
  "/static/js/budget_swile_model.js",
  "/static/js/meals_model.js",
  "/static/js/recipe_form_model.js",
  "/static/js/db_date.js",
  "/static/js/notes_model.js",
  "/static/js/journal_model.js",
  "/static/js/settings_model.js",
  "/static/js/views/settings_view.js",
  "/static/js/views/journal_view.js",
  "/static/js/views/sport/trophies_view.js",
  "/static/manifest.json",
  "/static/icons/icon-192.png",
  "/static/icons/icon-512.png",
  "/static/icons/icon-maskable-192.png",
  "/static/icons/icon-maskable-512.png",
  "/static/icons/apple-touch-icon.png",
  "/static/icons/favicon.svg",
  "/static/icons/favicon-32.png",
  "/static/icons/favicon-16.png",
  "/static/icons/logo-otis.svg"
];

// Installation du Service Worker
self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => {
      // `reload` : jamais une copie périmée du cache HTTP du navigateur dans le précache.
      return cache.addAll(ASSETS_TO_CACHE.map((url) => new Request(url, { cache: "reload" })));
    }).then(() => self.skipWaiting())
  );
});

// Activation et nettoyage des anciens caches
self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) => {
      return Promise.all(
        keys.map((key) => {
          if (key !== CACHE_NAME) {
            return caches.delete(key);
          }
        })
      );
    }).then(() => self.clients.claim())
  );
});

// Interception des requêtes réseau
self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);

  // Pour les appels API dynamiques (/api/v1/*), stratégie Network-Only ou Network-First sans mise en cache statique
  if (url.pathname.startsWith("/api/")) {
    event.respondWith(
      fetch(event.request).catch(() => {
        return new Response(
          JSON.stringify({
            success: false,
            spoken_response: "Vous êtes actuellement hors connexion. Veuillez vérifier votre réseau.",
            data: {}
          }),
          { status: 503, headers: { "Content-Type": "application/json" } }
        );
      })
    );
    return;
  }

  // Modèle Vosk (~42 Mo) : réseau direct, le worker Vosk le conserve déjà dans IndexedDB (pas de double stockage)
  if (url.pathname.startsWith("/vosk/")) {
    return;
  }

  // Coquille de l'app (HTML, CSS, JS, icônes) : Stale-While-Revalidate, JS compris. Servie depuis le cache sans
  // attendre le réseau : pendant un démarrage à froid de Cloud Run, le JS « réseau d'abord » laissait l'app inerte
  // jusqu'au réveil du serveur (mesure du 16/12 : 15,3 s pour 15 s de réveil, ROADMAP.md). La copie en cache est
  // revalidée en arrière-plan ; une nouvelle version complète arrive par le précache du nouveau service worker
  // (bump de CACHE_NAME), suivi d'un rechargement (sw_register.js).
  // `ignoreSearch` : index.html et les raccourcis versionnent leurs URL (?v=, ?action=), inconnues du précache.
  // `ignoreVary` : le serveur répond `Vary: Origin` (CORS) ; le précache est fait sans Origin, les modules JS en
  // envoient un : sans cette option, aucun module précaché n'était retrouvé.
  event.respondWith(
    caches.match(event.request, { ignoreSearch: true, ignoreVary: true }).then((cachedResponse) => {
      const fetchPromise = fetch(event.request, { cache: "no-cache" }).then((networkResponse) => {
        if (networkResponse && networkResponse.status === 200 && event.request.method === "GET") {
          const responseToCache = networkResponse.clone();
          caches.open(CACHE_NAME).then((cache) => {
            cache.put(event.request, responseToCache);
          });
        }
        return networkResponse;
      }).catch(() => cachedResponse);

      return cachedResponse || fetchPromise;
    })
  );
});

// Notifications push (trophée débloqué). Le navigateur exige qu'une notification soit affichée à chaque message reçu.
self.addEventListener("push", (event) => {
  const message = event.data ? event.data.json() : { title: "Otis", body: "Du nouveau dans l'application." };
  event.waitUntil(self.registration.showNotification(message.title, {
    body: message.body,
    icon: "/static/icons/icon-192.png",
    tag: message.tag || undefined,
    data: { url: message.url || "/app" },
  }));
});

// Toucher la notification : l'application déjà ouverte est réutilisée, sinon elle est lancée.
self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const url = event.notification.data.url;
  event.waitUntil(
    self.clients.matchAll({ type: "window" }).then(async (tabs) => {
      const tab = tabs.find((t) => new URL(t.url).pathname === "/app");
      if (!tab) return self.clients.openWindow(url);
      const shown = await tab.navigate(url);
      return (shown || tab).focus();
    })
  );
});
