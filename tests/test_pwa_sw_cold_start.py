"""Service worker et démarrage à froid du serveur (ROADMAP.md, 16/12).

Mesure : le JS était servi « réseau d'abord » ; serveur endormi 15 s → app inerte 15,3 s alors que tout était en cache.
Le service worker est exécuté sous Node avec un `fetch` qui ne répond jamais (instance Cloud Run en démarrage) :
tout ce qui est précaché doit être servi depuis le cache, sans attendre le réseau.
"""
import json

import pytest

from tests.js_helpers import run_node, static_source

HARNESS = """
const handlers = {};
globalThis.self = { addEventListener: (type, fn) => { handlers[type] = fn; }, skipWaiting() {}, clients: { claim() {} } };
// URL sans paramètres → réponse, comme le précache (qui ne connaît pas les ?v=). Le serveur répond `Vary: Origin`
// (middleware CORS) et le précache est fait sans en-tête Origin, alors que les modules JS en envoient un :
// sans `ignoreVary`, le Cache API ne les retrouve pas (constaté dans Chromium le 16/12).
const stored = new Map();
const entryFor = (url, options) => {
  if (!(options && options.ignoreVary)) return undefined;
  const u = new URL(url);
  if (stored.has(u.href)) return stored.get(u.href);
  if (options.ignoreSearch) return stored.get(u.origin + u.pathname);
  return undefined;
};
const cache = { put: async (req, res) => { stored.set(new URL(req.url || req).href, res); }, addAll: async () => {} };
globalThis.caches = {
  match: async (req, options) => entryFor(req.url || req, options),
  open: async () => cache,
  keys: async () => [],
  delete: async () => true,
};
globalThis.fetch = () => new Promise(() => {}); // serveur endormi : aucune réponse
globalThis.Request = class { constructor(url) { this.url = url; } };
globalThis.Response = class { constructor(body, init) { this.body = body; this.status = (init && init.status) || 200; } clone() { return this; } };
__SW__
const ORIGIN = "https://otis.example";
for (const path of ["/app", "/static/app.js", "/static/js/config.js", "/static/styles/hub.css"]) {
  stored.set(ORIGIN + path, { cached: path, clone() { return this; } });
}
async function serve(path) {
  let answer = null;
  handlers.fetch({ request: { url: ORIGIN + path, method: "GET", mode: "cors" }, respondWith: (p) => { answer = p; } });
  if (!answer) return "non intercepté";
  const timeout = new Promise((resolve) => setTimeout(() => resolve("attente du réseau"), 300));
  const res = await Promise.race([answer, timeout]);
  return typeof res === "string" ? res : (res.cached || "réseau");
}
const out = {};
for (const path of __PATHS__) out[path] = await serve(path);
console.log(JSON.stringify(out));
"""


def _serve_while_server_sleeps(*paths: str) -> dict:
    source = HARNESS.replace("__SW__", static_source("sw.js")).replace("__PATHS__", json.dumps(list(paths)))
    return run_node(source)


@pytest.mark.parametrize(
    ("path", "cached"),
    [
        ("/app", "/app"),
        ("/app?action=shopping_list", "/app"),  # raccourcis du manifeste
        ("/static/app.js?v=31.0", "/static/app.js"),  # index.html versionne ses scripts et styles
        ("/static/js/config.js", "/static/js/config.js"),
        ("/static/styles/hub.css?v=3", "/static/styles/hub.css"),
    ],
)
def test_precached_shell_is_served_without_waiting_for_a_sleeping_server(path, cached):
    assert _serve_while_server_sleeps(path) == {path: cached}
