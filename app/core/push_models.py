"""Contrats des notifications push : abonnement d'un téléphone et message affiché."""
import base64
import binascii
from typing import Optional
from urllib.parse import urlparse

from pydantic import BaseModel, Field, field_validator


def _decoded(value: str) -> bytes:
    try:
        return base64.b64decode(value + "=" * (-len(value) % 4), altchars=b"-_", validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("clé d'abonnement illisible (base64url attendu)") from exc


class PushKeys(BaseModel):
    """Clés de chiffrement fournies par le navigateur (le service de push ne peut pas lire le message)."""
    p256dh: str
    auth: str

    @field_validator("p256dh")
    @classmethod
    def _is_public_point(cls, value: str) -> str:
        raw = _decoded(value)
        if len(raw) != 65 or raw[0] != 4:
            raise ValueError("clé p256dh invalide : point P-256 non compressé attendu (65 octets)")
        return value

    @field_validator("auth")
    @classmethod
    def _is_secret(cls, value: str) -> str:
        if len(_decoded(value)) != 16:
            raise ValueError("clé auth invalide : 16 octets attendus")
        return value


class PushSubscription(BaseModel):
    """Abonnement d'un téléphone, tel que donné par `PushSubscription.toJSON()`."""
    endpoint: str = Field(max_length=2048)
    keys: PushKeys

    @field_validator("endpoint")
    @classmethod
    def _is_https(cls, value: str) -> str:
        url = urlparse(value)
        if url.scheme != "https" or not url.netloc:
            raise ValueError("adresse d'abonnement invalide : https attendu")
        return value


class PushMessage(BaseModel):
    title: str
    body: str
    url: str = Field(default="/app", description="Page ouverte quand on touche la notification")
    tag: Optional[str] = Field(default=None, description="Une notification de même étiquette remplace la précédente")
