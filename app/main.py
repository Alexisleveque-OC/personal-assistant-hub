"""Point d'entrée principal de l'application FastAPI Personal Assistant Hub.

Ce module orchestre l'application, configure les middlewares, le cycle de vie
(préchauffage asynchrone des caches au démarrage) et assemble les sous-routeurs modulaires.
"""
import asyncio
from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings

# Import des routeurs modulaires
from app.routers.system import router as system_router
from app.routers.interact import (
    router as interact_router,
    interact,
    parse_intent,
    intent_parser,
)
from app.routers.mobile import router as mobile_router, mobile_interact
from app.routers.meals import router as meals_router
from app.routers.recipes import router as recipes_router
from app.routers.sport import router as sport_router
from app.routers.sport_screenshot import router as sport_screenshot_router
from app.routers.strava import router as strava_router
from app.routers.second_brain import router as second_brain_router
from app.routers.home import router as home_router
from app.routers.pwa import router as pwa_router, mount_static_files
from app.routers.wake_word import router as wake_word_router
from app.routers.tasks import router as tasks_router
from app.routers.budget import router as budget_router
from app.routers.push import router as push_router
from app.routers.budget_swile import router as budget_swile_router


# Réexports rétrocompatibles des dépendances et singletons pour les tests
from app.core.dependencies import (
    get_meals_connector,
    set_meals_connector,
    get_sport_connector,
    set_sport_connector,
    get_sport_connector_error,
    get_sessions_store,
    clear_sessions,
    _SESSIONS,
    get_database_manager,
    set_database_manager,
)
from app.core.database import DatabaseManager
from app.core.llm.nlu_service import (
    GeminiNLUService,
    get_nlu_service,
    set_nlu_service,
)

logger = logging.getLogger(__name__)


def _auto_migrate_sport_sheets(force: bool = False) -> None:
    """Importe automatiquement les séances historiques si la base SQLite est vierge."""
    import os
    if not force and os.environ.get("PYTEST_CURRENT_TEST"):
        return

    try:
        db = get_database_manager()
        sessions = db.get_sport_sessions(limit=1)
        sport_sheet_id = getattr(settings, "spreadsheet_sport_id", None)
        if not sessions and sport_sheet_id and str(sport_sheet_id).strip():
            logger.info("Base SQLite vierge détectée pour le sport : synchronisation automatique depuis Google Sheets...")
            from app.connectors.sheets.sport_connector import SportConnector
            from scripts.migrate_sport_sheets_to_sqlite import migrate_sheets_to_sqlite

            sheet_conn = SportConnector()
            report = migrate_sheets_to_sqlite(sheet_conn, db, dry_run=False)
            logger.info(
                f"Auto-migration sport terminée : {report.get('sessions_migrated', 0)} séance(s), "
                f"{report.get('summaries_migrated', 0)} synthèse(s) importée(s)."
            )
    except Exception as exc:
        logger.warning(f"Auto-migration sport ignorée ou échouée : {exc}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Cycle de vie FastAPI : initialise SQLite et préchauffe les caches mémoire en arrière-plan."""
    try:
        get_database_manager().init_db()
    except Exception as exc:
        logger.warning(f"Impossible d'initialiser la base SQLite : {exc}")

    # Auto-migration en tâche de fond si base vierge
    try:
        asyncio.create_task(asyncio.to_thread(_auto_migrate_sport_sheets))
    except Exception as exc:
        logger.warning(f"Impossible de lancer l'auto-migration sport : {exc}")

    connector = get_meals_connector()
    if connector and hasattr(connector, "warmup_cache"):
        try:
            asyncio.create_task(asyncio.to_thread(connector.warmup_cache))
        except Exception as exc:
            logger.warning(f"Impossible de lancer le préchauffage initial du cache repas : {exc}")

    sport_conn = get_sport_connector()
    if sport_conn and hasattr(sport_conn, "warmup_cache"):
        try:
            asyncio.create_task(asyncio.to_thread(sport_conn.warmup_cache))
        except Exception as exc:
            logger.warning(f"Impossible de lancer le préchauffage initial du cache sport : {exc}")
    yield



app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="Hub d'assistant personnel connecté à Google Sheets, Google Tasks, Gmail et Domotique.",
    lifespan=lifespan,
)

# CORS pour autoriser l'accès depuis une PWA, un widget ou un frontend local
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Enregistrement des sous-routeurs métier découplés
app.include_router(system_router)
app.include_router(interact_router)
app.include_router(mobile_router)
app.include_router(meals_router)
app.include_router(recipes_router)
app.include_router(tasks_router)
app.include_router(budget_router)
app.include_router(budget_swile_router)
app.include_router(sport_router)
app.include_router(sport_screenshot_router)
app.include_router(strava_router)
app.include_router(second_brain_router)
app.include_router(push_router)
app.include_router(home_router)
app.include_router(pwa_router)
app.include_router(wake_word_router)


# Montage des fichiers statiques PWA
mount_static_files(app)
