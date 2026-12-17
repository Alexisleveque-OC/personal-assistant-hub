"""Démarrage différé (ROADMAP.md, 16/12) : `when_idle.js` exécuté sous Node avec une fausse fenêtre.

Le travail lourd du lancement (mot d'éveil Vosk) attend la fin du chargement de la page puis un moment d'inactivité,
pour ne pas concurrencer le premier affichage."""
from tests.js_helpers import js_source, run_node

FAKE_WINDOW = """
const calls = [];
const listeners = {};
const idle = [];
const timeouts = [];
const makeWindow = ({ readyState, withIdle = true }) => ({
  document: { readyState },
  addEventListener: (type, fn, options) => { listeners[type] = { fn, options }; },
  ...(withIdle ? { requestIdleCallback: (fn, options) => idle.push({ fn, options }) } : {}),
  setTimeout: (fn, ms) => timeouts.push({ fn, ms }),
});
const job = () => calls.push("job");
const print = (value) => console.log(JSON.stringify(value));
"""


def _run(snippet: str):
    return run_node(js_source("when_idle.js") + FAKE_WINDOW + snippet)


def test_waits_for_the_page_load_then_for_an_idle_moment():
    out = _run("""
runWhenPageIdle(job, makeWindow({ readyState: "interactive" }));
const beforeLoad = [calls.length, idle.length];
listeners.load.fn();
const afterLoad = [calls.length, idle.length, idle[0].options.timeout];
idle[0].fn();
print({ beforeLoad, afterLoad, once: listeners.load.options.once, calls });
""")
    assert out == {"beforeLoad": [0, 0], "afterLoad": [0, 1, 2000], "once": True, "calls": ["job"]}


def test_already_loaded_page_only_waits_for_idle():
    out = _run("""
runWhenPageIdle(job, makeWindow({ readyState: "complete" }));
const waiting = calls.length;
idle[0].fn();
print({ waiting, listeners: Object.keys(listeners), calls });
""")
    assert out == {"waiting": 0, "listeners": [], "calls": ["job"]}


def test_browsers_without_idle_callback_fall_back_to_a_short_timer():
    out = _run("""
runWhenPageIdle(job, makeWindow({ readyState: "complete", withIdle: false }));
const waiting = calls.length;
timeouts[0].fn();
print({ waiting, ms: timeouts[0].ms, calls });
""")
    assert out == {"waiting": 0, "ms": 500, "calls": ["job"]}
