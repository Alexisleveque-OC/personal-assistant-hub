"""Toast « Trophée débloqué » de la PWA, avec un bouton « Voir » qui ouvre la feuille Trophées."""
from tests.js_helpers import function_body, js_source, run_node, static_source

STAR = {"id": "secret_star_tournage", "title": "Star du Tournage 🎬",
        "description": "Raconter sa séance devant une caméra", "icon": "🎬"}
PONEY = {"id": "pop_lotr_poney", "title": "Au Poney Fringant 🍺", "description": "Une bière", "icon": "🍺"}


def _toast(payload) -> object:
    import json
    return run_node(js_source("trophy_toast.js") + f"\nconsole.log(JSON.stringify(trophyToast({json.dumps(payload)})));")


def test_one_trophy_shows_its_title_and_description():
    assert _toast({"data": {"trophees_debloques": [STAR]}}) == {
        "title": "🏆 Trophée débloqué", "message": "Star du Tournage 🎬 : Raconter sa séance devant une caméra",
    }


def test_several_trophies_are_listed():
    assert _toast({"data": {"trophees_debloques": [STAR, PONEY]}}) == {
        "title": "🏆 2 trophées débloqués", "message": "Star du Tournage 🎬, Au Poney Fringant 🍺",
    }


def test_no_toast_without_new_trophy():
    assert _toast({"data": {}}) is None
    assert _toast({}) is None


def test_every_reply_path_shows_the_trophy_toast_with_a_link_to_the_sheet():
    chat = static_source("js/views/chat_view.js")
    assert chat.count("handleTrophyToast(data);") == chat.count("handleUndoToast(data);") == 3
    body = function_body(chat, "function handleTrophyToast(")
    assert "trophyToast(data)" in body and 'label: "Voir"' in body and "openTrophies()" in body
