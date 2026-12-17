"""Périmètre de la clé de lecture développeur (`DEV_READ_API_KEY`, accord d'Alexis le 17/12).

Les sessions de développement lisent en prod, sans rien pouvoir modifier : le journal des conversations (feuille
« Journal & feedback »), les retours laissés sur les échanges et les notes « à dev » / bugs du second cerveau.
Tout le reste (écritures, budget, repas, sport, notes personnelles, interaction avec Otis) est refusé.
"""
import re
from typing import Mapping, Sequence

READABLE_PATHS = (
    re.compile(r"^/api/v1/system/conversation-logs$"),
    re.compile(r"^/api/v1/system/conversation-logs/\d+$"),
    re.compile(r"^/api/v1/system/conversation-feedbacks$"),
)
NOTES_PATH = "/api/v1/second-brain/notes"
READABLE_NOTE_CATEGORIES = frozenset({"dev_idea", "bug_report"})

SCOPE_DESCRIPTION = (
    "lecture seule du journal des conversations, des retours et des notes « à dev » / bugs "
    "(second-brain/notes avec category=dev_idea ou bug_report)"
)


def is_dev_readable(method: str, path: str, query: Mapping[str, Sequence[str]]) -> bool:
    """`query` : chaque paramètre avec toutes ses valeurs (un paramètre répété ne doit pas élargir l'accès)."""
    if method != "GET":
        return False
    if any(pattern.match(path) for pattern in READABLE_PATHS):
        return True
    if path == NOTES_PATH:
        categories = list(query.get("category", []))
        return len(categories) == 1 and categories[0] in READABLE_NOTE_CATEGORIES
    return False
