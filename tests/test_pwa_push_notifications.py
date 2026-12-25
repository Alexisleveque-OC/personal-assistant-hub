"""PWA : interrupteur « Trophées débloqués » des Réglages, abonnement du téléphone et affichage par le service worker."""
from tests.js_helpers import js_source, rendered_html, run_node, section, static_source

FAKES = """
const calls = [];
const store = {};
const state = { apiKey: "k" };
const getAuthHeaders = () => ({ "X-API-Key": "k" });
globalThis.localStorage = { getItem: (k) => store[k] ?? null, setItem: (k, v) => { store[k] = v; }, removeItem: (k) => { delete store[k]; } };
globalThis.atob ??= (s) => Buffer.from(s, "base64").toString("binary");
let delivered = true, permission = "default", answer = "granted", current = null, n = 0;
globalThis.fetch = async (url, options = {}) => {
  calls.push([options.method || "GET", url, options.body ? JSON.parse(options.body) : null]);
  return { ok: true, json: async () => (url.endsWith("public-key") ? { public_key: "BAEC" } : { success: true, delivered }) };
};
const makeSub = () => {
  const endpoint = `https://push.example.com/${++n}`;
  return { endpoint, toJSON: () => ({ endpoint, keys: { p256dh: "p", auth: "a" } }), unsubscribe: async () => { calls.push(["unsubscribe", endpoint]); current = null; return true; } };
};
const registration = { pushManager: {
  getSubscription: async () => current,
  subscribe: async (o) => { calls.push(["subscribe", o.userVisibleOnly, [...o.applicationServerKey]]); current = makeSub(); return current; },
} };
Object.defineProperty(globalThis, "navigator", { configurable: true, value: { serviceWorker: { getRegistration: async () => registration } } });
globalThis.window = globalThis;
globalThis.PushManager = class {};
globalThis.Notification = { get permission() { return permission; }, requestPermission: async () => { permission = answer; return answer; } };
"""


def _run(snippet: str):
    source = js_source("api/push.js", "push_notifications.js", strip_imports=True)
    return run_node(FAKES + source + "\n" + snippet)


def test_enable_asks_permission_then_registers_the_phone_and_remembers_it():
    out = _run("""
const before = await pushStatus();
const result = await enablePush();
console.log(JSON.stringify([before, result, await pushStatus(), calls]));
""")
    assert out[0] == {"available": True, "enabled": False, "reason": None}
    assert out[1] == {"delivered": True}
    assert out[2]["enabled"] is True
    assert out[3] == [
        ["GET", "/api/v1/push/public-key", None],
        ["subscribe", True, [4, 1, 2]],
        ["POST", "/api/v1/push/subscriptions",
         {"endpoint": "https://push.example.com/1", "keys": {"p256dh": "p", "auth": "a"}, "confirm": True}],
    ]


def test_refused_permission_registers_nothing_and_explains():
    out = _run("""
answer = "denied";
let message = null;
try { await enablePush(); } catch (err) { message = err.message; }
console.log(JSON.stringify([message, calls, await pushStatus()]));
""")
    assert "bloquées" in out[0]
    assert out[1] == []
    assert out[2]["available"] is False and "bloquées" in out[2]["reason"]


def test_unsupported_browser_is_said():
    out = _run("""
delete globalThis.PushManager;
console.log(JSON.stringify(await pushStatus()));
""")
    assert out["available"] is False and out["enabled"] is False
    assert "écran d'accueil" in out["reason"]


def test_disable_removes_the_phone_on_the_server_and_in_the_browser():
    out = _run("""
await enablePush();
calls.length = 0;
await disablePush();
console.log(JSON.stringify([calls, (await pushStatus()).enabled]));
""")
    assert out == [[["DELETE", "/api/v1/push/subscriptions", {"endpoint": "https://push.example.com/1"}],
                    ["unsubscribe", "https://push.example.com/1"]], False]


def test_startup_resends_the_subscription_only_when_the_browser_changed_it():
    out = _run("""
await syncPush();                       // jamais activé : rien
const never = calls.length;
await enablePush();
calls.length = 0;
await syncPush();                       // inchangé : rien
const same = calls.length;
current = makeSub();                    // renouvelé par le navigateur
await syncPush();
console.log(JSON.stringify([never, same, calls]));
""")
    assert out[:2] == [0, 0]
    assert [c[:2] for c in out[2]] == [["POST", "/api/v1/push/subscriptions"]]
    assert out[2][0][2]["confirm"] is False


SW_FAKES = """
const handlers = {}, shown = [], opened = [];
let tabs = [];
globalThis.self = {
  addEventListener: (type, fn) => { handlers[type] = fn; }, location: { origin: "https://otis.example" },
  registration: { showNotification: async (title, options) => { shown.push([title, options]); } },
  clients: { matchAll: async () => tabs, openWindow: async (url) => { opened.push(url); } },
};
const fire = async (type, event) => { let done; handlers[type]({ ...event, waitUntil: (p) => { done = p; } }); await done; };
"""


def test_service_worker_shows_the_notification_even_without_content():
    out = run_node(SW_FAKES + static_source("sw.js") + """
await fire("push", { data: { json: () => ({ title: "🏆 Trophée débloqué", body: "Lutin", url: "/app?action=sport_gamification", tag: "t" }) } });
await fire("push", { data: null });
console.log(JSON.stringify(shown));
""")
    title, options = out[0]
    assert title == "🏆 Trophée débloqué"
    assert options["body"] == "Lutin" and options["tag"] == "t"
    assert options["data"] == {"url": "/app?action=sport_gamification"}
    assert out[1][0] == "Otis"


def test_touching_the_notification_opens_the_trophies_in_the_running_app_or_a_new_one():
    out = run_node(SW_FAKES + static_source("sw.js") + """
let closed = 0; const seen = [];
const notification = { data: { url: "/app?action=sport_gamification" }, close: () => { closed += 1; } };
await fire("notificationclick", { notification });
tabs = [{ url: "https://otis.example/app", navigate: async (u) => { seen.push(["navigate", u]); return tabs[0]; }, focus: async () => { seen.push(["focus"]); } }];
await fire("notificationclick", { notification });
console.log(JSON.stringify([closed, opened, seen]));
""")
    assert out == [2, ["/app?action=sport_gamification"], [["navigate", "/app?action=sport_gamification"], ["focus"]]]


def test_settings_sheet_has_the_switch_and_modules_are_cached():
    sheet = section(rendered_html(), "view-settings")
    assert 'id="push-toggle"' in sheet and 'id="push-hint"' in sheet and "Trophées débloqués" in sheet
    for module in ("/static/js/push_notifications.js", "/static/js/api/push.js"):
        assert module in static_source("sw.js")
