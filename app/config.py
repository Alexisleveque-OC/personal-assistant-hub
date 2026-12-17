"""Configuration de l'application via variables d'environnement (.env)."""
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Personal Assistant Hub"
    app_env: str = "development"
    debug: bool = True
    port: int = 8000

    # Sécurité & Accès distant
    api_key: str = ""
    # Clé de lecture des sessions de développement : journal, retours et notes « à dev » / bugs, rien d'autre
    # (app/core/dev_read_access.py). Vide = désactivée.
    dev_read_api_key: str = ""

    # Base de Données Locale SQLite (hub_data.db)
    sqlite_db_path: str = "hub_data.db"
    litestream_replica_url: str = ""

    # Google Sheets
    google_service_account_file: str = "credentials.json"
    google_service_account_info: str = ""
    spreadsheet_meals_shopping_id: str = ""
    spreadsheet_budget_id: str = ""
    spreadsheet_sport_id: str = ""

    # Google OAuth utilisateur (Agenda, Tasks) : jeton obtenu par scripts/google_oauth_login.py
    google_oauth_client_id: str = ""
    google_oauth_client_secret: str = ""
    google_oauth_refresh_token: str = ""

    # Google Gemini LLM
    gemini_api_key: str = ""
    gemini_model: str = "auto"
    gemini_max_daily_requests: int = 1000

    # Expert Claude (niveau 2 du cerveau en cascade, API payante)
    anthropic_api_key: str = ""
    claude_expert_model: str = "claude-sonnet-5-5"
    claude_monthly_budget_usd: float = 5.0

    # Compréhension des demandes : regex historiques (legacy) ou agent Gemini à outils (agent)
    nlu_mode: Literal["legacy", "agent"] = "legacy"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
