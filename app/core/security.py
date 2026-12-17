"""Module de sécurité et d'authentification par clé API."""
import secrets
from typing import Optional
from fastapi import HTTPException, Request, Security, status
from fastapi.security import APIKeyHeader

from app.config import settings
from app.core.dev_read_access import SCOPE_DESCRIPTION, is_dev_readable

api_key_header = APIKeyHeader(
    name="X-API-Key",
    auto_error=False,
    description="Clé secrète requise pour authentifier les requêtes distantes.",
)


def _matches(provided: str, configured: str) -> bool:
    return bool(provided) and bool(configured) and secrets.compare_digest(provided, configured)


async def verify_api_key(
    request: Request,
    api_key: Optional[str] = Security(api_key_header),
) -> Optional[str]:
    """Valide la présence et l'exactitude de la clé API.
    
    - Si `settings.api_key` est vide ou non définie : mode permissif (accès autorisé).
    - Si `settings.api_key` est définie : vérification stricte du header `X-API-Key`.
    - La clé de lecture développeur (`settings.dev_read_api_key`) n'ouvre que son périmètre
      (app/core/dev_read_access.py) : ailleurs, 403.
    """
    configured_key = settings.api_key.strip() if settings.api_key else ""
    if not configured_key:
        return None

    provided = api_key.strip() if api_key else ""
    if _matches(provided, configured_key):
        return api_key

    read_key = settings.dev_read_api_key.strip() if settings.dev_read_api_key else ""
    if _matches(provided, read_key):
        query = {name: request.query_params.getlist(name) for name in request.query_params.keys()}
        if is_dev_readable(request.method, request.url.path, query):
            return api_key
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"Clé de lecture développeur : {request.method} {request.url.path} hors de son périmètre "
                f"({SCOPE_DESCRIPTION})."
            ),
        )

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or missing API Key",
        headers={"WWW-Authenticate": "ApiKey"},
    )
