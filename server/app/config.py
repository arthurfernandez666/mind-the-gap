"""Configuration du serveur, lue dans les variables d'environnement ou le fichier .env."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, EnvSettingsSource, SettingsConfigDict


class _EnvWithoutClaude(EnvSettingsSource):
    """Variables d'environnement, sauf les réglages de Claude (ANTHROPIC_*).

    Des outils (SDK, Claude Code) exportent parfois ANTHROPIC_BASE_URL ou ANTHROPIC_API_KEY :
    ils ne doivent jamais remplacer ceux du fichier .env, sinon un jeton de proxy partirait ailleurs.
    """

    def __call__(self):
        return {k: v for k, v in super().__call__().items() if not k.startswith("anthropic_")}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @classmethod
    def settings_customise_sources(cls, settings_cls, init_settings, env_settings, dotenv_settings, file_secret_settings):
        # Ordre habituel (environnement puis .env), mais les réglages ANTHROPIC_* ne viennent que du .env.
        return init_settings, _EnvWithoutClaude(settings_cls), dotenv_settings, file_secret_settings

    # Comptes
    admin_email: str = Field(description="E-mail du compte administrateur, créé au démarrage s'il n'existe pas.")
    jwt_secret: str = Field(min_length=32, description="Secret de signature des jetons d'accès.")
    access_token_minutes: int = 15
    refresh_token_days: int = 30
    invite_token_hours: int = 72
    reset_token_minutes: int = 30

    # Pages client autorisées (séparées par des virgules), ex. la page GitHub Pages et la page locale.
    # Les passkeys sont liées au domaine de la page qui les crée.
    client_origins: str = "http://localhost:5173"
    # Adresse du client mise dans les e-mails (invitation, réinitialisation)
    client_url: str = "http://localhost:5173/"
    # Adresse publique de ce serveur (ex. https://mon-mac.tailnet.ts.net), ajoutée aux liens envoyés
    # pour que le client sache quel serveur joindre. Vide = le client garde son adresse par défaut.
    server_public_url: str = ""
    rp_name: str = "Mind the Gap"
    # Transcription (faster-whisper, local) : tiny.en, base.en, small.en, medium.en, large-v3-turbo…
    whisper_model: str = "small.en"
    whisper_compute_type: str = "int8"
    max_audio_seconds: int = 240
    # Claude : clé de l'API (sinon la connexion `ant auth login` de la machine)
    anthropic_api_key: str = ""
    # Passer par un proxy d'entreprise compatible avec l'API Messages d'Anthropic :
    # adresse de base, jeton envoyé en « Authorization: Bearer » (au lieu de la clé),
    # et en-têtes supplémentaires au format « Nom: valeur; Autre-Nom: valeur ».
    anthropic_base_url: str = ""
    anthropic_auth_token: str = ""
    anthropic_extra_headers: str = ""
    # Certains proxys refusent la mise en cache des consignes : la désactiver ici.
    anthropic_prompt_caching: bool = True
    # Claude : modèles par type d'appel (docs/SPEC.md § 9 bis)
    model_analysis: str = "claude-opus-5-5"
    model_fast: str = "claude-haiku-5-5"
    analysis_effort: str = "medium"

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


    @property
    def allowed_origins(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.client_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
