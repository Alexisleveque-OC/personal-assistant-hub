"""Bouton retour d'Android (retour d'Alexis du 17/12) : il ferme le menu ou la feuille du dessus au lieu de quitter l'app.

`sheets.js` et `back_button.js` (sans import) sont exécutés sous Node avec un faux historique de navigateur : le retour
est asynchrone comme dans Chromium, et revenir avant la première entrée quitte l'app (`exited`)."""
from tests.js_helpers import STATIC, run_node
from tests.test_pwa_shell import FAKE_DOM

FAKE_HISTORY = """
const entries = [{ state: null }];
let index = 0;
let exited = false;
const popListeners = [];
const win = {
  history: {
    pushState(state) { entries.splice(index + 1); entries.push({ state }); index += 1; },
    back() {
      setTimeout(() => {
        if (index === 0) { exited = true; return; }
        index -= 1;
        popListeners.forEach((fn) => fn({ state: entries[index].state }));
      }, 0);
    },
  },
  addEventListener: (type, fn) => { if (type === "popstate") popListeners.push(fn); },
};
const settle = () => new Promise((resolve) => setTimeout(resolve, 5));
const pressBack = async () => { win.history.back(); await settle(); };
const snapshot = () => ({ drawer: manager.isDrawerOpen(), top: manager.topSheetId(), depth: index, exited });
bindBackButton(manager, win);
const out = [];
"""


def _run(snippet: str):
    source = "\n".join((STATIC / "js" / name).read_text(encoding="utf-8") for name in ("sheets.js", "back_button.js"))
    return run_node(source + FAKE_DOM + FAKE_HISTORY + snippet + "\nconsole.log(JSON.stringify(out));")


def test_back_closes_the_menu_and_stays_in_the_app():
    out = _run("""
manager.openDrawer(); await settle(); out.push(snapshot());
await pressBack(); out.push(snapshot());
""")
    assert out == [
        {"drawer": True, "top": None, "depth": 1, "exited": False},
        {"drawer": False, "top": None, "depth": 0, "exited": False},
    ]


def test_back_closes_the_open_sheet_then_a_second_back_leaves_the_app_from_home():
    out = _run("""
manager.openSection("view-shopping"); await settle();
await pressBack(); out.push(snapshot());
await pressBack(); out.push(snapshot());
""")
    assert out == [
        {"drawer": False, "top": None, "depth": 0, "exited": False},
        {"drawer": False, "top": None, "depth": 0, "exited": True},
    ]


def test_back_closes_stacked_sheets_one_at_a_time():
    out = _run("""
manager.openSection("view-sport"); manager.openSheet("sheet-session"); await settle(); out.push(snapshot());
await pressBack(); out.push(snapshot());
await pressBack(); out.push(snapshot());
""")
    assert out == [
        {"drawer": False, "top": "sheet-session", "depth": 1, "exited": False},
        {"drawer": False, "top": "view-sport", "depth": 1, "exited": False},
        {"drawer": False, "top": None, "depth": 0, "exited": False},
    ]


def test_menu_entry_opening_a_section_keeps_a_single_back_step():
    out = _run("""
manager.openDrawer(); await settle();
manager.openSection("view-shopping"); await settle(); out.push(snapshot());
await pressBack(); out.push(snapshot());
""")
    assert out == [
        {"drawer": False, "top": "view-shopping", "depth": 1, "exited": False},
        {"drawer": False, "top": None, "depth": 0, "exited": False},
    ]


def test_closing_with_the_cross_removes_the_back_step_without_closing_anything_else():
    out = _run("""
manager.openSection("view-shopping"); await settle();
manager.closeTop(); await settle(); out.push(snapshot());
await pressBack(); out.push(snapshot());  // depuis l'accueil, un seul retour quitte l'app (pas d'entrée fantôme)
""")
    assert out == [
        {"drawer": False, "top": None, "depth": 0, "exited": False},
        {"drawer": False, "top": None, "depth": 0, "exited": True},
    ]


def test_reopening_right_after_a_cross_still_closes_with_back():
    out = _run("""
manager.openSection("view-shopping"); await settle();
manager.closeTop(); manager.openSection("view-sport"); await settle(); out.push(snapshot());
await pressBack(); out.push(snapshot());
""")
    assert out == [
        {"drawer": False, "top": "view-sport", "depth": 1, "exited": False},
        {"drawer": False, "top": None, "depth": 0, "exited": False},
    ]
