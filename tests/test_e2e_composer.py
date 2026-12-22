"""E2E de la barre de saisie (retours d'Alexis du 22/12), dans un vrai Chromium : le message en cours d'écriture
survit à la mise à jour de l'app et à un rechargement, et « Envoyer » remplace le micro dès qu'il y a du texte."""
from tests.test_e2e_navigation import base_url, browser, e2e_server, page  # noqa: F401 (fixtures)

NEW_VERSION = "navigator.serviceWorker.dispatchEvent(new Event('controllerchange'))"
MARK = "window.__samePage = true"


def _reloaded(page) -> bool:
    page.wait_for_timeout(500)
    page.wait_for_selector("#query-input")
    return page.evaluate("window.__samePage !== true")


def test_new_version_never_interrupts_a_message_being_written(page):
    page.evaluate(MARK)
    page.fill("#query-input", "ajoute du pain")

    page.evaluate(NEW_VERSION)

    assert not _reloaded(page)
    assert page.input_value("#query-input") == "ajoute du pain"


def test_new_version_does_not_drop_the_reply_to_a_message_just_sent(page):
    page.evaluate(MARK)
    page.fill("#query-input", "bonjour")
    page.press("#query-input", "Enter")

    page.evaluate(NEW_VERSION)

    assert not _reloaded(page)


def test_new_version_is_applied_at_once_when_nothing_is_in_progress(page):
    page.evaluate(MARK)

    page.evaluate(NEW_VERSION)

    assert _reloaded(page)


def test_draft_survives_a_reload_and_is_forgotten_once_sent(page):
    page.fill("#query-input", "ajoute du pain")
    page.reload()
    page.wait_for_selector("#btn-composer-send:visible")
    assert page.input_value("#query-input") == "ajoute du pain"

    page.click("#btn-composer-send")
    page.locator(".msg--user", has_text="ajoute du pain").wait_for()
    page.reload()
    page.wait_for_selector("#mic-btn:visible")
    assert page.input_value("#query-input") == ""


def test_send_button_replaces_the_mic_while_there_is_text(page):
    assert page.is_visible("#mic-btn") and page.is_hidden("#btn-composer-send")
    mic = page.locator("#mic-btn").bounding_box()

    page.fill("#query-input", "   ")
    assert page.is_visible("#mic-btn")  # des espaces ne sont pas un message
    page.fill("#query-input", "bonjour")
    assert page.is_hidden("#mic-btn") and page.is_visible("#btn-composer-send")
    assert page.locator("#btn-composer-send").bounding_box() == mic  # même place, même taille

    page.fill("#query-input", "")
    assert page.is_visible("#mic-btn") and page.is_hidden("#btn-composer-send")

    page.fill("#query-input", "bonjour")
    page.click("#btn-composer-send")
    page.locator(".msg--user", has_text="bonjour").wait_for()
    assert page.input_value("#query-input") == ""
    assert page.is_visible("#mic-btn") and page.is_hidden("#btn-composer-send")
    assert not page.script_errors


def test_mic_stays_reachable_while_listening_even_with_text(page):
    """Réveil « Otis » alors qu'un texte est écrit : le micro reste affiché pour pouvoir arrêter l'écoute."""
    page.fill("#query-input", "bonjour")
    listening = "(on) => window.dispatchEvent(new CustomEvent('mic-listening', { detail: { listening: on } }))"

    page.evaluate(listening, True)
    assert page.is_visible("#mic-btn") and page.is_hidden("#btn-composer-send")
    page.evaluate(listening, False)
    assert page.is_visible("#btn-composer-send")
