"""Router FastAPI des notifications push : clé publique, abonnement et désabonnement d'un téléphone."""
from typing import Optional

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel

from app.core.database import get_database_manager
from app.core.push_models import PushMessage, PushSubscription
from app.core.push_service import PushService
from app.core.security import verify_api_key

router = APIRouter(prefix="/api/v1/push", tags=["Notifications"], dependencies=[Depends(verify_api_key)])

CONFIRMATION = PushMessage(
    title="Notifications activées", body="Otis te préviendra ici quand tu débloqueras un trophée.", tag="confirmation",
)


class SubscribeRequest(PushSubscription):
    confirm: bool = False  # vrai quand Alexis vient d'activer l'interrupteur : une notification d'essai part aussitôt


class SubscribeResponse(BaseModel):
    success: bool = True
    delivered: Optional[bool] = None  # notification d'essai acceptée ; None = non demandée


class UnsubscribeRequest(BaseModel):
    endpoint: str


class UnsubscribeResponse(BaseModel):
    success: bool = True
    removed: bool


class PublicKeyResponse(BaseModel):
    public_key: str


# Routes synchrones : FastAPI les exécute hors de la boucle asynchrone (l'envoi attend le réseau).
@router.get("/public-key", response_model=PublicKeyResponse)
def get_public_key():
    return PublicKeyResponse(public_key=PushService(get_database_manager()).public_key())


@router.post("/subscriptions", response_model=SubscribeResponse, status_code=status.HTTP_201_CREATED)
def subscribe(request: SubscribeRequest):
    db = get_database_manager()
    subscription = PushSubscription(endpoint=request.endpoint, keys=request.keys)
    db.save_push_subscription(subscription)
    return SubscribeResponse(delivered=PushService(db).send(subscription, CONFIRMATION) if request.confirm else None)


@router.delete("/subscriptions", response_model=UnsubscribeResponse)
def unsubscribe(request: UnsubscribeRequest):
    return UnsubscribeResponse(removed=get_database_manager().delete_push_subscription(request.endpoint))
