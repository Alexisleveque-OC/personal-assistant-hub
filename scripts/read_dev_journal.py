"""Lecture du journal de prod par les sessions de développement, avec la clé de lecture (`DEV_READ_API_KEY`).

Affiche en Markdown les retours laissés sur les échanges, les notes « à dev » et bugs du second cerveau, puis les
conversations récentes. Lecture seule : la clé ne permet rien d'autre (app/core/dev_read_access.py).
Le contenu est personnel : ne jamais le recopier dans le dépôt (public), le journal ou une PR.

Usage :
    OTIS_BASE_URL=https://<service>.run.app python scripts/read_dev_journal.py [--limit 100] [--failures-only]

En session cloud, le proxy ajoute lui-même l'en-tête X-API-Key (secret réseau de l'environnement) ;
ailleurs, la clé est lue dans la variable DEV_READ_API_KEY.
"""
import argparse
import os
import sys
from typing import Any, Dict, List

import httpx

NOTE_SECTIONS = (("dev_idea", "Notes « à dev »"), ("bug_report", "Bugs"))


def _get(client: httpx.Client, path: str, **params: Any) -> Dict[str, Any]:
    response = client.get(path, params=params)
    if response.status_code != 200:
        raise RuntimeError(f"GET {path} refusé : HTTP {response.status_code} {response.text[:300]}")
    return response.json()


def _exchange(log: Dict[str, Any]) -> str:
    status = "✓" if log["success"] else "✗"
    line = f"{status} `{log['intent']}` — Vous : « {log['raw_query']} » → Otis : « {log['spoken_response']} »"
    if log.get("error_trace"):
        line += f" (erreur : {log['error_trace'].strip().splitlines()[-1]})"
    return line


def build_report(client: httpx.Client, limit: int, failures_only: bool) -> str:
    lines: List[str] = ["# Journal de prod (lecture développeur)", ""]

    feedbacks = _get(client, "/api/v1/system/conversation-feedbacks", limit=limit)
    lines += [f"## Retours ({feedbacks['total']})", ""]
    for fb in feedbacks["items"]:
        note = f" « {fb['user_note']} »" if fb.get("user_note") else ""
        lines.append(f"- [{fb['created_at']}] {fb['feedback_type']}{note} — {_exchange(fb['log'])}")
    lines.append("")

    for category, title in NOTE_SECTIONS:
        notes = _get(client, "/api/v1/second-brain/notes", category=category, limit=limit)
        lines += [f"## {title} ({notes['total']})", ""]
        lines += [f"- [{note['created_at']}] {note['content']}" for note in notes["items"]]
        lines.append("")

    params: Dict[str, Any] = {"limit": limit}
    if failures_only:
        params["success"] = "false"
    logs = _get(client, "/api/v1/system/conversation-logs", **params)
    if failures_only:
        lines += [f"## Conversations en échec ({logs['total']})", ""]
    else:
        failed = _get(client, "/api/v1/system/conversation-logs", limit=1, success="false")["total"]
        lines += [f"## Conversations ({logs['total']}, dont {failed} en échec)", ""]
    lines += [f"- [{log['created_at']}] {_exchange(log)}" for log in logs["items"]]
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--limit", type=int, default=100, help="nombre maximal d'éléments par section")
    parser.add_argument("--failures-only", action="store_true", help="conversations en échec seulement")
    args = parser.parse_args()

    base_url = os.environ.get("OTIS_BASE_URL", "").strip()
    if not base_url:
        print("OTIS_BASE_URL manquante (adresse du service Otis, ex. https://<service>.run.app).", file=sys.stderr)
        return 2
    headers = {}
    if os.environ.get("DEV_READ_API_KEY"):
        headers["X-API-Key"] = os.environ["DEV_READ_API_KEY"]
    # Délai large : la requête peut réveiller l'instance Cloud Run (démarrage à froid).
    with httpx.Client(base_url=base_url, headers=headers, timeout=90.0) as client:
        print(build_report(client, limit=args.limit, failures_only=args.failures_only))
    return 0


if __name__ == "__main__":
    sys.exit(main())
