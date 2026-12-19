"""Configuration du serveur, lue dans les variables d'environnement ou le fichier .env."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Comptes
    admin_email: str = Field(description="E-mail du compte administrateur, créé au démarrage s'il n'existe pas.")
    jwt_secret: str = Field(min_length=32, description="Secret de signature des jetons d'accès.")
    access_token_minutes: int = 15
    refresh_token_days: int = 30
    invite_token_hours: int = 72
    reset_token_minutes: int = 30

    # Client (page GitHub Pages) : origine autorisée et adresse publique
    client_origin: str = "http://localhost:5173"
    client_url: str = "http://localhost:5173/"
    # Passkeys : identifiant de site = domaine du client
    rp_id: str = "localhost"
    rp_name: str = "Mind the Gap"

    # Base de données
    database_url: str = "sqlite:///./data/app.db"

    # E-mails (SMTP, ex. Brevo). Sans hôte, les e-mails sont écrits dans le journal.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    mail_from: str = ""

    # Limitation des tentatives de connexion
    login_max_attempts: int = 5
    login_window_minutes: int = 15


@lru_cache
def get_settings() -> Settings:
    return Settings()
