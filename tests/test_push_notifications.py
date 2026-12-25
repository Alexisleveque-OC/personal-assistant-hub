"""Notifications push au déblocage d'un trophée (demande du 25/12 : trophée débloqué sans avoir regardé le téléphone).

Aucun envoi réel : l'expéditeur Web Push est une doublure (les vrais chiffrement et signature sont testés à part, sur une
fausse session HTTP).
"""
import base64
import json
from types import SimpleNamespace

import pytest
import requests
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from pywebpush import WebPushException, webpush

from app.config import settings
from app.core.dependencies import set_sport_connector
from app.core.push_service import PushMessage, PushService, set_push_sender
from app.core.trophy_push import push_new_trophies
from app.main import app

client = TestClient(app)


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _subscription(name: str = "tel") -> dict:
    public = ec.generate_private_key(ec.SECP256R1()).public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return {"endpoint": f"https://push.example.com/{name}", "keys": {"p256dh": _b64(public), "auth": _b64(b"0" * 16)}}


def _failure(status: int) -> WebPushException:
    return WebPushException("refus", response=SimpleNamespace(status_code=status, text="", headers={}))


class FakeSender:
    def __init__(self) -> None:
        self.sent = []
        self.errors = {}  # endpoint → exception

    def __call__(self, **kwargs):
        endpoint = kwargs["subscription_info"]["endpoint"]
        if endpoint in self.errors:
            raise self.errors[endpoint]
        self.sent.append((endpoint, json.loads(kwargs["data"]), kwargs))

    @property
    def messages(self):
        return [payload for _, payload, _ in self.sent]


@pytest.fixture
def sender():
    fake = FakeSender()
    set_push_sender(fake)
    set_sport_connector("UNSET")
    yield fake
    set_push_sender(None)
    set_sport_connector("UNSET")


def _subscribe(name: str = "tel", confirm: bool = False) -> dict:
    subscription = _subscription(name)
    response = client.post("/api/v1/push/subscriptions", json={**subscription, "confirm": confirm})
    assert response.status_code == 201, response.text
    return response.json()


CHRISTMAS = {"date": "2025-12-25", "statut": "Réalisé", "type_seance": "EF", "distance_km": 5.3, "duree_secondes": 1900}


# --- Clé et abonnements -------------------------------------------------------------------------------------------

def test_public_key_is_created_once_and_never_exposes_the_private_key(isolate_sqlite_database):
    first = client.get("/api/v1/push/public-key").json()
    assert first == client.get("/api/v1/push/public-key").json()
    assert list(first) == ["public_key"]
    raw = base64.urlsafe_b64decode(first["public_key"] + "=")
    assert len(raw) == 65 and raw[0] == 4  # point P-256 non compressé, attendu par PushManager.subscribe
    assert isolate_sqlite_database.get_or_create_vapid_key("autre") != "autre"


def test_routes_require_the_api_key(monkeypatch):
    monkeypatch.setattr(settings, "api_key", "secret")
    assert client.get("/api/v1/push/public-key").status_code in (401, 403)
    assert client.post("/api/v1/push/subscriptions", json=_subscription()).status_code in (401, 403)


def test_enabling_sends_a_confirmation_to_this_phone_only(sender):
    _subscribe("ancien")
    assert _subscribe("nouveau", confirm=True) == {"success": True, "delivered": True}
    assert [endpoint for endpoint, _, _ in sender.sent] == ["https://push.example.com/nouveau"]
    assert sender.messages[0]["title"] == "Notifications activées"


def test_silent_renewal_sends_nothing(sender):
    assert _subscribe(confirm=False) == {"success": True, "delivered": None}
    assert sender.sent == []


def test_failed_confirmation_is_reported(sender):
    sender.errors["https://push.example.com/tel"] = _failure(500)
    assert _subscribe(confirm=True) == {"success": True, "delivered": False}


def test_same_phone_is_registered_once_and_can_be_removed(sender, isolate_sqlite_database):
    _subscribe()
    _subscribe()
    assert len(isolate_sqlite_database.list_push_subscriptions()) == 1
    body = {"endpoint": "https://push.example.com/tel"}
    assert client.request("DELETE", "/api/v1/push/subscriptions", json=body).json() == {"success": True, "removed": True}
    assert client.request("DELETE", "/api/v1/push/subscriptions", json=body).json() == {"success": True, "removed": False}
    assert isolate_sqlite_database.list_push_subscriptions() == []


@pytest.mark.parametrize("change", [
    {"endpoint": "http://push.example.com/tel"},
    {"endpoint": "file:///etc/passwd"},
    {"keys": {"p256dh": "abc", "auth": _b64(b"0" * 16)}},
    {"keys": {"p256dh": _subscription()["keys"]["p256dh"], "auth": "é"}},
])
def test_invalid_subscription_is_refused(change, isolate_sqlite_database):
    assert client.post("/api/v1/push/subscriptions", json={**_subscription(), **change}).status_code == 422
    assert isolate_sqlite_database.list_push_subscriptions() == []


# --- Envoi --------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("status", [404, 410])
def test_expired_phone_is_forgotten_and_the_others_still_receive(sender, isolate_sqlite_database, status):
    _subscribe("expire")
    _subscribe("actif")
    sender.errors["https://push.example.com/expire"] = _failure(status)
    assert PushService(isolate_sqlite_database).broadcast(PushMessage(title="T", body="B")) == 1
    assert [s.endpoint for s in isolate_sqlite_database.list_push_subscriptions()] == ["https://push.example.com/actif"]


@pytest.mark.parametrize("error", [_failure(500), requests.ConnectionError("réseau")])
def test_temporary_failure_keeps_the_phone_and_is_logged_without_its_address(sender, isolate_sqlite_database, caplog, error):
    _subscribe("tel-prive")
    sender.errors["https://push.example.com/tel-prive"] = error
    assert PushService(isolate_sqlite_database).broadcast(PushMessage(title="T", body="B")) == 0
    assert len(isolate_sqlite_database.list_push_subscriptions()) == 1
    assert "push.example.com" in caplog.text and "tel-prive" not in caplog.text


def test_message_waits_for_a_phone_that_is_off(sender, isolate_sqlite_database):
    _subscribe()
    PushService(isolate_sqlite_database).broadcast(PushMessage(title="T", body="B"))
    kwargs = sender.sent[0][2]
    assert kwargs["ttl"] >= 86400 and kwargs["timeout"] <= 15


def test_real_encryption_and_signature_hide_the_content(isolate_sqlite_database):
    """Vrai `webpush` avec les vraies clés ; seule la requête HTTP est remplacée."""
    posted = {}

    class Session:
        def post(self, endpoint, data=None, headers=None, **kwargs):
            posted.update(endpoint=endpoint, data=data, headers=headers)
            return SimpleNamespace(status_code=201, reason="Created", text="", headers={})

    set_push_sender(lambda **kwargs: webpush(requests_session=Session(), **kwargs))
    try:
        _subscribe()
        assert PushService(isolate_sqlite_database).broadcast(PushMessage(title="Lutin", body="Noël")) == 1
    finally:
        set_push_sender(None)
    headers = {k.lower(): v for k, v in posted["headers"].items()}
    assert headers["authorization"].startswith("vapid t=") and headers["content-encoding"] == "aes128gcm"
    assert b"Lutin" not in posted["data"]


# --- Déclenchement par un trophée ---------------------------------------------------------------------------------

def test_session_created_from_the_form_notifies_the_trophy_once(sender):
    _subscribe()
    created = client.post("/api/v1/sport/session", json=CHRISTMAS)
    assert created.status_code == 201, created.text
    assert len(sender.messages) == 1
    message = sender.messages[0]
    assert message["title"].startswith("🏆") and message["url"] == "/app?action=sport_gamification"

    session_id = created.json()["session"]["id"]
    assert client.patch(f"/api/v1/sport/session/id/{session_id}", json={"notes": "RAS"}).status_code == 200
    assert len(sender.messages) == 1


def test_planned_session_completed_later_notifies(sender):
    _subscribe()
    planned = client.post("/api/v1/sport/session", json={**CHRISTMAS, "statut": "Planifié"}).json()["session"]
    assert sender.messages == []
    client.patch(f"/api/v1/sport/session/id/{planned['id']}", json={"statut": "Réalisé"})
    assert len(sender.messages) == 1


def test_push_failure_never_fails_the_session(sender):
    _subscribe()
    sender.errors["https://push.example.com/tel"] = _failure(500)
    assert client.post("/api/v1/sport/session", json=CHRISTMAS).status_code == 201


def test_trophy_unlocked_while_talking_to_otis_notifies_too(sender):
    _subscribe()
    reply = client.post("/api/v1/interact", json={"query": "J'ai couru 10 km en 55 minutes aujourd'hui", "session_id": "t"}).json()
    assert reply["data"].get("trophees_debloques"), reply
    assert len(sender.messages) == 1


def test_without_registered_phone_nothing_is_sent(sender):
    assert client.post("/api/v1/sport/session", json=CHRISTMAS).status_code == 201
    assert sender.sent == []


def test_message_names_one_trophy_or_lists_several(sender):
    _subscribe()
    lutin = SimpleNamespace(id="lutin", title="Lutin Coureur 🎄", description="Courir un 25 décembre")
    dix = SimpleNamespace(id="dix", title="Premier Dix Bornes", description="10 km")
    push_new_trophies([lutin])
    push_new_trophies([lutin, dix])
    push_new_trophies([])
    one, several = sender.messages
    assert (one["title"], one["body"]) == ("🏆 Trophée débloqué", "Lutin Coureur 🎄 : Courir un 25 décembre")
    assert (several["title"], several["body"]) == ("🏆 2 trophées débloqués", "Lutin Coureur 🎄, Premier Dix Bornes")
    assert one["tag"] != several["tag"]
