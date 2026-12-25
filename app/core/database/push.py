"""Notifications push : téléphones abonnés et clé d'envoi du serveur (accord d'Alexis du 25/12/2026)."""
import sqlite3
from typing import List

from app.core.database.base import SQLiteBase
from app.core.push_models import PushKeys, PushSubscription


class PushStore(SQLiteBase):
    """Tables push_subscriptions (un téléphone par ligne) et push_vapid_key (une seule ligne)."""

    @staticmethod
    def _create_push_schema(cursor: sqlite3.Cursor) -> None:
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS push_subscriptions (
                endpoint TEXT PRIMARY KEY,
                p256dh TEXT NOT NULL,
                auth TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS push_vapid_key (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                private_key TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """
        )

    def get_or_create_vapid_key(self, candidate: str) -> str:
        """Clé privée d'envoi ; `candidate` n'est gardée que s'il n'y en a pas encore (elle ne change plus ensuite)."""
        with self.get_connection() as conn:
            conn.execute("INSERT OR IGNORE INTO push_vapid_key (id, private_key) VALUES (1, ?)", (candidate,))
            return conn.execute("SELECT private_key FROM push_vapid_key WHERE id = 1").fetchone()[0]

    def save_push_subscription(self, subscription: PushSubscription) -> None:
        with self.get_connection() as conn:
            conn.execute(
                "INSERT INTO push_subscriptions (endpoint, p256dh, auth) VALUES (?, ?, ?) "
                "ON CONFLICT(endpoint) DO UPDATE SET p256dh = excluded.p256dh, auth = excluded.auth",
                (subscription.endpoint, subscription.keys.p256dh, subscription.keys.auth),
            )

    def delete_push_subscription(self, endpoint: str) -> bool:
        with self.get_connection() as conn:
            return conn.execute("DELETE FROM push_subscriptions WHERE endpoint = ?", (endpoint,)).rowcount > 0

    def list_push_subscriptions(self) -> List[PushSubscription]:
        with self.get_connection() as conn:
            rows = conn.execute("SELECT endpoint, p256dh, auth FROM push_subscriptions ORDER BY created_at, endpoint").fetchall()
        return [
            PushSubscription(endpoint=row["endpoint"], keys=PushKeys(p256dh=row["p256dh"], auth=row["auth"])) for row in rows
        ]
