"""Serveur de test qui simule un démarrage à froid Cloud Run (tests E2E du lancement, ROADMAP.md du 16/12).

Tant que l'horodatage écrit dans le fichier `COLD_START_FLAG` n'est pas atteint, chaque requête HTTP attend, comme une
requête retenue pendant le démarrage d'une instance. Fichier absent ou « 0 » : serveur chaud.
"""
import asyncio
import os
import time
from pathlib import Path

from app.main import app as hub_app

FLAG = Path(os.environ["COLD_START_FLAG"])


def _wake_up_time() -> float:
    if not FLAG.exists():
        return 0.0
    return float(FLAG.read_text(encoding="utf-8").strip() or 0)


async def app(scope, receive, send):
    if scope["type"] == "http":
        delay = _wake_up_time() - time.time()
        if delay > 0:
            await asyncio.sleep(delay)
    await hub_app(scope, receive, send)
