"""Tables de la base. Toute donnée propre à un utilisateur porte user_id."""

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, LargeBinary, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_id() -> str:
    return uuid4().hex


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    first_name: Mapped[str] = mapped_column(String(100), default="")
    role: Mapped[str] = mapped_column(String(10), default="user")  # admin | user
    status: Mapped[str] = mapped_column(String(10), default="invited")  # invited | active | disabled
    native_language: Mapped[str] = mapped_column(String(10), default="fr")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    password: Mapped["Password | None"] = relationship(back_populates="user", cascade="all, delete-orphan")
    passkeys: Mapped[list["Passkey"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    tokens: Mapped[list["AuthToken"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    settings: Mapped["UserSettings | None"] = relationship(back_populates="user", cascade="all, delete-orphan")


class Password(Base):
    __tablename__ = "passwords"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    hash: Mapped[str] = mapped_column(String(200))
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    user: Mapped[User] = relationship(back_populates="password")


class Passkey(Base):
    __tablename__ = "passkeys"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    credential_id: Mapped[bytes] = mapped_column(LargeBinary, unique=True)
    public_key: Mapped[bytes] = mapped_column(LargeBinary)
    sign_count: Mapped[int] = mapped_column(Integer, default=0)
    transports: Mapped[list] = mapped_column(JSON, default=list)
    name: Mapped[str] = mapped_column(String(100), default="Appareil")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship(back_populates="passkeys")


class AuthToken(Base):
    """Jetons à usage limité : invitation, réinitialisation, renouvellement de session.
    Seul le hachage est stocké."""

    __tablename__ = "auth_tokens"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(10))  # invite | reset | refresh
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    user: Mapped[User] = relationship(back_populates="tokens")


class WebAuthnChallenge(Base):
    """Défi WebAuthn en cours (inscription ou connexion), à usage unique et de courte durée."""

    __tablename__ = "webauthn_challenges"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(10))  # register | login
    challenge: Mapped[bytes] = mapped_column(LargeBinary)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class UserSettings(Base):
    __tablename__ = "user_settings"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    # Réponses de l'accueil : vides tant que l'utilisateur n'a pas répondu
    explanation_lang: Mapped[str | None] = mapped_column(String(5))  # en | fr
    accent: Mapped[str | None] = mapped_column(String(5))  # us | uk
    themes: Mapped[list] = mapped_column(JSON, default=list)
    formality: Mapped[str] = mapped_column(String(10), default="neutral")  # formal | neutral
    auto_read: Mapped[bool] = mapped_column(Boolean, default=True)
    read_explanations: Mapped[bool] = mapped_column(Boolean, default=False)
    voice_rate: Mapped[float] = mapped_column(Float, default=1.0)
    pronunciation_rate: Mapped[float] = mapped_column(Float, default=0.9)
    session_minutes: Mapped[int] = mapped_column(Integer, default=15)
    # Mains libres : le micro s'arrête seul après un blanc, puis se relance après la réponse lue
    hands_free: Mapped[bool] = mapped_column(Boolean, default=False)
    silence_seconds: Mapped[float] = mapped_column(Float, default=2.0)
    stats_consent: Mapped[bool | None] = mapped_column(Boolean)  # None = pas encore demandé
    stats_consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    monthly_budget_usd: Mapped[float] = mapped_column(Float, default=5.0)

    user: Mapped[User] = relationship(back_populates="settings")


class LoginAttempt(Base):
    __tablename__ = "login_attempts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(320), index=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    success: Mapped[bool] = mapped_column(Boolean)


class AdminAudit(Base):
    __tablename__ = "admin_audit"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    admin_id: Mapped[str] = mapped_column(String(32))
    action: Mapped[str] = mapped_column(String(40))
    target_user_id: Mapped[str | None] = mapped_column(String(32))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    detail: Mapped[str] = mapped_column(Text, default="")


# ---------------------------------------------------------------- Apprentissage
# Chaque table porte user_id (supprimé en cascade avec le compte).

def _user_fk():
    return mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)


class StudySession(Base):
    """Une séance (Raconter, Fluidité…)."""

    __tablename__ = "sessions"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = _user_fk()
    kind: Mapped[str] = mapped_column(String(20))  # tell | fluency | roleplay | …
    theme: Mapped[str] = mapped_column(String(20))
    topic_id: Mapped[str] = mapped_column(String(40), default="")
    topic: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(10), default="open")  # open | done
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    metrics: Mapped[dict] = mapped_column(JSON, default=dict)


class Turn(Base):
    """Une prise de parole (ou un texte écrit). L'audio n'est pas conservé."""

    __tablename__ = "turns"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    session_id: Mapped[str] = mapped_column(ForeignKey("sessions.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str] = _user_fk()
    rank: Mapped[int] = mapped_column(Integer, default=1)
    role: Mapped[str] = mapped_column(String(10), default="user")  # user | assistant
    mode: Mapped[str] = mapped_column(String(10), default="voice")  # voice | text
    text: Mapped[str] = mapped_column(Text, default="")
    words: Mapped[list] = mapped_column(JSON, default=list)  # [{w, start, end, p}]
    metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Analysis(Base):
    """Résultat d'un appel à Claude sur un tour (repérage rapide ou analyse complète)."""

    __tablename__ = "analyses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    turn_id: Mapped[str] = mapped_column(ForeignKey("turns.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str] = _user_fk()
    kind: Mapped[str] = mapped_column(String(10))  # spots | full
    model: Mapped[str] = mapped_column(String(40))
    prompt_version: Mapped[str] = mapped_column(String(40))
    taxonomy_version: Mapped[str] = mapped_column(String(20))
    result: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Observation(Base):
    """Une erreur ou un emploi correct relevé, rattaché à une compétence de la taxonomie."""

    __tablename__ = "observations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = _user_fk()
    turn_id: Mapped[str] = mapped_column(ForeignKey("turns.id", ondelete="CASCADE"), index=True)
    skill_id: Mapped[str] = mapped_column(String(40), index=True)
    outcome: Mapped[str] = mapped_column(String(10))  # error | correct
    operation: Mapped[str] = mapped_column(String(10), default="")
    severity: Mapped[str] = mapped_column(String(12), default="")
    origin: Mapped[str] = mapped_column(String(20), default="")
    original: Mapped[str] = mapped_column(Text, default="")
    corrected: Mapped[str] = mapped_column(Text, default="")
    explanation: Mapped[str] = mapped_column(Text, default="")
    priority: Mapped[bool] = mapped_column(Boolean, default=False)
    contested: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Card(Base):
    """Fiche de révision planifiée par FSRS."""

    __tablename__ = "cards"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = _user_fk()
    skill_id: Mapped[str] = mapped_column(String(40))
    kind: Mapped[str] = mapped_column(String(15))  # word | expression | sentence | sound | grammar
    front: Mapped[str] = mapped_column(Text)
    back: Mapped[str] = mapped_column(Text)
    note: Mapped[str] = mapped_column(Text, default="")
    observation_id: Mapped[int | None] = mapped_column(ForeignKey("observations.id", ondelete="SET NULL"))
    fsrs: Mapped[dict] = mapped_column(JSON, default=dict)
    due: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    reps: Mapped[int] = mapped_column(Integer, default=0)
    lapses: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Review(Base):
    __tablename__ = "reviews"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    card_id: Mapped[str] = mapped_column(ForeignKey("cards.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str] = _user_fk()
    rating: Mapped[int] = mapped_column(Integer)  # 1 à revoir, 2 difficile, 3 bon, 4 facile
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    reviewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Usage(Base):
    """Consommation de l'API Claude (sert aux plafonds). Aucun contenu."""

    __tablename__ = "usage"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = _user_fk()
    call: Mapped[str] = mapped_column(String(20))
    model: Mapped[str] = mapped_column(String(40))
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cache_read_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cache_write_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class Lesson(Base):
    """Cours sur mesure : un type d'erreur récurrent, proposé puis rédigé à la demande."""

    __tablename__ = "lessons"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = _user_fk()
    rank: Mapped[int] = mapped_column(Integer, default=1)  # 1 = le plus prioritaire
    status: Mapped[str] = mapped_column(String(10), default="proposed")  # proposed | ready | done
    title: Mapped[str] = mapped_column(String(200))
    skill_ids: Mapped[list] = mapped_column(JSON, default=list)
    pattern: Mapped[str] = mapped_column(Text, default="")  # ce qui se passe, en une phrase
    why: Mapped[str] = mapped_column(Text, default="")  # pourquoi c'est prioritaire
    examples: Mapped[list] = mapped_column(JSON, default=list)  # [{original, corrected}]
    errors: Mapped[int] = mapped_column(Integer, default=0)  # erreurs relevées au moment de la proposition
    content: Mapped[dict] = mapped_column(JSON, default=dict)  # cours rédigé (vide tant que proposé)
    score: Mapped[float | None] = mapped_column(Float)  # réussite à l'entraînement (0 à 1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    generated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    practiced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
