"""Actions réellement faites à chaque échange, rappelées à l'agent : le texte d'une réponse n'en est pas la preuve.

Sans ce rappel, Gemini imite une ancienne confirmation sans agir, ou nie une action pourtant faite.
"""
import json
from typing import Any, List, Mapping, Optional

from app.core.agent.action_claims import is_write_tool

_MAX_ARGS_CHARS = 200


def turn_actions(data: Mapping[str, Any]) -> Optional[List[str]]:
    """Actions d'un échange d'après ses données journalisées ; None si l'agent n'y a pas répondu (voie rapide)."""
    if "undone_action" in data:
        return ["dernière action annulée"]
    if "tool_calls" not in data:
        return None
    return [
        f"{call['name']} : ÉCHEC, rien n'a changé" if call.get("error")
        else f"{call['name']} {json.dumps(call.get('args') or {}, ensure_ascii=False)[:_MAX_ARGS_CHARS]}"
        for call in data["tool_calls"] if is_write_tool(call["name"])
    ]
