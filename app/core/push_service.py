"""Envoi des notifications push (standard Web Push) aux téléphones abonnés.

Le message passe par le service du navigateur (Google pour Chrome), chiffré pour le téléphone. La clé d'envoi (VAPID) est
créée au premier besoin et gardée dans la base : la changer rendrait les abonnements existants inutilisables.
"""
import base64
import logging
from typing import Callable, Optional
from urllib.parse import urlparse

import requests
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from pywebpush import WebPushException, webpush

from app.core.database import DatabaseManager
from app.core.push_models import PushMessage, PushSubscription

logger = logging.getLogger(__name__)

# Contact exigé par le standard : adresse générique, aucune donnée personnelle envoyée au service de push.
VAPID_CONTACT = "mailto:otis@example.com"
MESSAGE_LIFETIME_SECONDS = 7 * 86400  # téléphone éteint ou hors réseau : le message l'attend une semaine
SEND_TIMEOUT_SECONDS = 10
GONE_STATUSES = (404, 410)  # abonnement supprimé par le navigateur

_sender: Optional[Callable] = None


def set_push_sender(sender: Optional[Callable]) -> None:
    """Remplace l'envoi réel (`pywebpush.webpush`) par une doublure, pour les tests ; None = envoi réel."""
    global _sender
    _sender = sender


def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _new_private_key() -> str:
    return _b64url(ec.generate_private_key(ec.SECP256R1()).private_numbers().private_value.to_bytes(32, "big"))


class PushService:
    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def _private_key(self) -> str:
        return self._db.get_or_create_vapid_key(_new_private_key())

    def public_key(self) -> str:
        """Clé publique donnée au navigateur lors de l'abonnement."""
        secret = int.from_bytes(base64.urlsafe_b64decode(self._private_key() + "="), "big")
        return _b64url(ec.derive_private_key(secret, ec.SECP256R1()).public_key().public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint,
        ))

    def broadcast(self, message: PushMessage) -> int:
        """Envoie à tous les téléphones abonnés ; renvoie le nombre d'envois acceptés."""
        return sum(self.send(subscription, message) for subscription in self._db.list_push_subscriptions())

    def send(self, subscription: PushSubscription, message: PushMessage) -> bool:
        """Un échec est journalisé sans être levé : une notification ne doit jamais faire échouer une séance."""
        host = urlparse(subscription.endpoint).netloc  # l'adresse complète permet d'écrire au téléphone : jamais journalisée
        try:
            (_sender or webpush)(
                subscription_info=subscription.model_dump(),
                data=message.model_dump_json(),
                vapid_private_key=self._private_key(),
                vapid_claims={"sub": VAPID_CONTACT},
                ttl=MESSAGE_LIFETIME_SECONDS,
                timeout=SEND_TIMEOUT_SECONDS,
                headers={"Urgency": "high"},
            )
        except WebPushException as exc:
            if exc.status_code in GONE_STATUSES:
                self._db.delete_push_subscription(subscription.endpoint)
                logger.info(f"Notification push : abonnement expiré chez {host} (HTTP {exc.status_code}), téléphone retiré.")
            else:
                logger.error(f"Notification push refusée par {host} (HTTP {exc.status_code}).")
            return False
        except requests.RequestException as exc:
            logger.error(f"Notification push non envoyée, {host} injoignable ({type(exc).__name__}).")
            return False
        return True
