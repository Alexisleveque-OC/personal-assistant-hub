"""E2E du lancement pendant un démarrage à froid du serveur (ROADMAP.md, 16/12), dans un vrai Chromium.

La PWA a déjà été ouverte une fois (service worker installé, accueil mémorisé), puis le serveur « s'endort » :
chaque requête attend COLD_SECONDS (tests/cold_start_app.py), comme Cloud Run qui démarre une instance.
Avant le correctif, l'app restait inerte pendant tout ce temps (JS servi réseau d'abord : 15,3 s pour 15 s de réveil).

Serveur isolé (base SQLite temporaire, aucune clé Google ni Gemini), navigateur limité à localhost. Sans Chromium
utilisable, le test est ignoré ; la CI pose E2E_BROWSER_REQUIRED=1 pour qu'il échoue à la place.
"""
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

try:
    from playwright import sync_api
except ImportError:
    if os.environ.get("E2E_BROWSER_REQUIRED"):
        raise
    pytest.skip("Playwright absent (`pip install -r requirements-dev.txt`)", allow_module_level=True)

ROOT = Path(__file__).resolve().parent.parent
COLD_SECONDS = 10
USABLE_WITHIN_MS = 3000
OTIS_REPLIES = "#view-conversation .msg--otis:not(.msg--thinking)"


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture(scope="module")
def cold_server(tmp_path_factory):
    """(url, fichier de réveil) : écrire un horodatage futur dans le fichier endort le serveur jusqu'à cette heure."""
    port = _free_port()
    workdir = tmp_path_factory.mktemp("cold_start")
    flag = workdir / "wake_up_at"
    flag.write_text("0", encoding="utf-8")
    log_path = workdir / "server.log"
    env = {
        **os.environ,
        "COLD_START_FLAG": str(flag),
        "SQLITE_DB_PATH": str(workdir / "hub.db"),
        "API_KEY": "",
        "GEMINI_API_KEY": "",
        "ANTHROPIC_API_KEY": "",
        "NLU_MODE": "legacy",
        "LITESTREAM_REPLICA_URL": "",
        "GOOGLE_SERVICE_ACCOUNT_FILE": str(ROOT / "absent-credentials.json"),
        "GOOGLE_SERVICE_ACCOUNT_INFO": "",
        "SPREADSHEET_MEALS_SHOPPING_ID": "",
        "SPREADSHEET_BUDGET_ID": "",
        "SPREADSHEET_SPORT_ID": "",
        "GOOGLE_OAUTH_CLIENT_ID": "",
        "GOOGLE_OAUTH_CLIENT_SECRET": "",
        "GOOGLE_OAUTH_REFRESH_TOKEN": "",
    }
    env.pop("PYTEST_CURRENT_TEST", None)
    url = f"http://127.0.0.1:{port}"
    with open(log_path, "w", encoding="utf-8") as log:
        server = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "tests.cold_start_app:app", "--host", "127.0.0.1", "--port", str(port)],
            cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT,
        )
        try:
            deadline = time.monotonic() + 30
            while True:
                try:
                    urllib.request.urlopen(f"{url}/health", timeout=1)
                    break
                except OSError:
                    if server.poll() is not None or time.monotonic() > deadline:
                        output = log_path.read_text(encoding="utf-8")
                        raise RuntimeError(f"Le serveur E2E n'a pas démarré sur {url} :\n{output[-3000:]}")
                    time.sleep(0.2)
            yield url, flag
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as pw:
        try:
            chromium = pw.chromium.launch()
        except Exception as exc:
            message = f"Chromium indisponible (`playwright install --with-deps chromium`) : {exc}"
            if os.environ.get("E2E_BROWSER_REQUIRED"):
                pytest.fail(message)
            pytest.skip(message)
        yield chromium
        chromium.close()


@pytest.fixture
def installed_pwa(browser, cold_server):
    """Contexte où la PWA a été ouverte une fois, serveur chaud : service worker actif, accueil mémorisé."""
    url, flag = cold_server
    context = browser.new_context(
        viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True,
        locale="fr-FR", timezone_id="Europe/Paris",
    )
    context.add_init_script("localStorage.setItem('pah_tts_enabled', 'false');")
    context.route(
        lambda u: not u.startswith(url) and not u.startswith(("data:", "blob:")),
        lambda route: route.abort(),
    )
    first = context.new_page()
    first.goto(f"{url}/app")
    # À la première visite, le service worker prend la main et recharge la page (sw_register.js).
    first.wait_for_function("navigator.serviceWorker.controller !== null", timeout=20000)
    first.wait_for_function("localStorage.getItem('pah_home_cache_sport') !== null", timeout=20000)
    # Le cache est écrit juste avant l'affichage : lire la bulle trop tôt donnait « … ».
    first.wait_for_function("document.querySelector('#bubble-sport .bubble__value').textContent !== '…'", timeout=20000)
    remembered = first.text_content("#bubble-sport .bubble__value")
    first.close()
    try:
        yield context, url, flag, remembered
    finally:
        flag.write_text("0", encoding="utf-8")
        context.close()


def _open_while_server_sleeps(context, url, flag):
    flag.write_text(str(time.time() + COLD_SECONDS), encoding="utf-8")
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    started = time.monotonic()
    page.goto(f"{url}/app", wait_until="commit")
    return page, started, errors


def test_app_is_usable_and_home_filled_while_the_server_wakes_up(installed_pwa):
    context, url, flag, remembered = installed_pwa
    page, started, errors = _open_while_server_sleeps(context, url, flag)

    # JS exécuté (date du jour posée par la coquille) et accueil rempli avec le dernier état connu.
    page.wait_for_function("document.getElementById('topbar-date').textContent !== ''", timeout=USABLE_WITHIN_MS)
    page.wait_for_function(
        "(v) => document.querySelector('#bubble-sport .bubble__value').textContent === v",
        arg=remembered, timeout=USABLE_WITHIN_MS,
    )
    elapsed = time.monotonic() - started
    assert elapsed < COLD_SECONDS / 2, f"accueil utilisable en {elapsed:.1f} s pendant un réveil de {COLD_SECONDS} s"
    assert remembered not in ("…", "—")
    assert not errors, f"Erreurs JavaScript non rattrapées : {errors}"


def test_question_typed_while_the_server_wakes_up_is_shown_then_answered(installed_pwa):
    context, url, flag, _ = installed_pwa
    page, started, errors = _open_while_server_sleeps(context, url, flag)

    page.wait_for_function("document.getElementById('topbar-date').textContent !== ''", timeout=USABLE_WITHIN_MS)
    replies_before = page.locator(OTIS_REPLIES).count()  # message d'accueil du fil
    page.fill("#query-input", "Qu'est-ce que j'ai comme séance de sport aujourd'hui ?")
    page.press("#query-input", "Enter")
    # La question s'affiche tout de suite dans le fil, Otis répond une fois le serveur réveillé.
    page.wait_for_selector("#view-conversation .msg--user", timeout=USABLE_WITHIN_MS)
    assert time.monotonic() - started < COLD_SECONDS / 2
    page.wait_for_function(
        "([selector, before]) => document.querySelectorAll(selector).length > before",
        arg=[OTIS_REPLIES, replies_before], timeout=(COLD_SECONDS + 20) * 1000,
    )
    assert time.monotonic() - started >= COLD_SECONDS - 1  # la réponse vient bien du serveur réveillé
    assert not errors, f"Erreurs JavaScript non rattrapées : {errors}"
