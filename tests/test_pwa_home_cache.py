"""Accueil depuis le dernier état connu (ROADMAP.md, 16/12) : pendant le réveil du serveur, les bulles et les dernières
actions s'affichent avec les données de la dernière ouverture, puis se mettent à jour à la réponse du serveur.

`home_cache.js` (sans import) est exécuté sous Node avec un stockage simulé."""
from tests.js_helpers import js_source, run_node

STORAGE = """
const memory = new Map();
const storage = {
  getItem: (k) => (memory.has(k) ? memory.get(k) : null),
  setItem: (k, v) => memory.set(k, String(v)),
  removeItem: (k) => memory.delete(k),
};
"""


def _run(snippet: str):
    return run_node(js_source("home_cache.js") + STORAGE + snippet)


def test_last_payload_of_each_home_block_is_kept_and_read_back():
    out = _run("""
writeHomeCache("shopping", { current_week_items: [{ name: "Lait", checked: false }] }, storage);
writeHomeCache("tasks", { taches: [] }, storage);
console.log(JSON.stringify([readHomeCache("shopping", storage), readHomeCache("tasks", storage), readHomeCache("sport", storage)]));
""")
    assert out == [{"current_week_items": [{"name": "Lait", "checked": False}]}, {"taches": []}, None]


def test_blocks_are_stored_under_their_own_prefixed_key():
    out = _run("""
writeHomeCache("meals", { week_plan: [] }, storage);
console.log(JSON.stringify([...memory.keys()]));
""")
    assert out == ["pah_home_cache_meals"]


def test_unreadable_cache_is_dropped_and_reported_as_absent():
    out = _run("""
storage.setItem("pah_home_cache_sport", "{pas du json");
const warnings = [];
console.warn = (...args) => warnings.push(args.join(" "));
console.log(JSON.stringify([readHomeCache("sport", storage), storage.getItem("pah_home_cache_sport"), warnings.length]));
""")
    assert out == [None, None, 1]


def test_full_storage_does_not_break_the_home_screen():
    out = _run("""
const full = { ...storage, setItem: () => { throw new Error("QuotaExceededError"); } };
const warnings = [];
console.warn = (...args) => warnings.push(args.join(" "));
writeHomeCache("shopping", { current_week_items: [] }, full);
console.log(JSON.stringify(warnings.length));
""")
    assert out == 1
