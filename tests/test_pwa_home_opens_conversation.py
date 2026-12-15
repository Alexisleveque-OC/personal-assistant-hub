"""Démo CV : une question posée depuis l'accueil (voix, mot d'éveil ou texte) ouvre le fil de conversation,
qui montre la question puis la réponse d'Otis. Depuis une autre feuille, rien ne change (toast)."""

from tests.js_helpers import function_body, run_node, static_source


def _sheet_for_query(top_id: str | None):
    source = static_source("js/ui_shell.js")
    return run_node(source + f"\nconsole.log(JSON.stringify(sheetForQuery({'null' if top_id is None else repr(top_id)})));")


def test_query_from_home_opens_conversation_sheet():
    assert _sheet_for_query(None) == "view-conversation"


def test_query_from_another_sheet_keeps_it_open():
    assert _sheet_for_query("view-shopping") is None
    assert _sheet_for_query("view-conversation") is None


def test_text_and_voice_queries_announce_themselves():
    chat = static_source("js/views/chat_view.js")
    for signature in ("export async function sendInteraction(", "export async function sendAudioInteraction("):
        assert "announceQuery()" in function_body(chat, signature), signature
    assert 'new CustomEvent("otis-query")' in chat
    # Le rattrapage hors-ligne au démarrage n'ouvre pas la conversation d'office.
    assert "announceQuery()" not in function_body(chat, "export function handleOfflineSyncedResponse(")


def test_shell_opens_the_sheet_on_query():
    shell = static_source("js/app_shell.js")
    start = shell.index('window.addEventListener("otis-query"')
    listener = shell[start:shell.index("});", start)]
    assert "sheetForQuery(manager.topSheetId())" in listener
    assert "manager.openSection(" in listener and "scrollConversationToEnd()" in listener
