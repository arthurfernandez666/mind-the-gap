# Configuration

[English](../en/configuration.md) · **Français**

Le serveur lit ses réglages dans `server/.env` (modèle : [`server/.env.example`](../../server/.env.example)). Les variables d'environnement l'emportent sur `.env`, sauf les réglages `ANTHROPIC_*`, qui ne viennent que de `.env`.

## Comptes et sécurité

| Réglage | Par défaut | Rôle |
|---|---|---|
| `ADMIN_EMAIL` | (obligatoire) | Compte admin, créé au démarrage s'il n'existe pas. |
| `JWT_SECRET` | (obligatoire, ≥ 32 caractères) | Signe les jetons d'accès. |
| `ACCESS_TOKEN_MINUTES` | `15` | Durée de vie du jeton d'accès. |
| `REFRESH_TOKEN_DAYS` | `30` | Durée de vie du jeton de renouvellement. |
| `INVITE_TOKEN_HOURS` | `72` | Durée de validité d'un lien d'invitation. |
| `RESET_TOKEN_MINUTES` | `30` | Durée de validité d'un lien « mot de passe oublié ». |
| `LOGIN_MAX_ATTEMPTS` / `LOGIN_WINDOW_MINUTES` | `5` / `15` | Limite des tentatives de connexion. |

## Client et adresses

| Réglage | Par défaut | Rôle |
|---|---|---|
| `CLIENT_ORIGINS` | `http://localhost:5173` | Pages autorisées à appeler l'API (CORS), séparées par des virgules. |
| `CLIENT_URL` | `http://localhost:5173/` | Adresse du client mise dans les e-mails. |
| `SERVER_PUBLIC_URL` | vide | Adresse HTTPS de ce serveur, ajoutée aux liens d'invitation. |
| `RP_NAME` | `Mind the Gap` | Nom affiché à la création d'une passkey. |

## Parole

| Réglage | Par défaut | Rôle |
|---|---|---|
| `WHISPER_MODEL` | `small.en` | Modèle faster-whisper : `tiny.en`, `base.en`, `small.en`, `medium.en`, `large-v3-turbo`… Plus gros = plus précis et plus lent. |
| `WHISPER_COMPUTE_TYPE` | `int8` | Précision de calcul. |
| `MAX_AUDIO_SECONDS` | `240` | Durée maximale d'un enregistrement. |

## Claude

| Réglage | Par défaut | Rôle |
|---|---|---|
| `ANTHROPIC_API_KEY` | vide | Clé de l'API Claude. |
| `ANTHROPIC_BASE_URL` | vide | Adresse de base du proxy (un `/v1` final est retiré). |
| `ANTHROPIC_AUTH_TOKEN` | vide | Jeton du proxy, envoyé en `Authorization: Bearer`. Nécessite `ANTHROPIC_BASE_URL`. |
| `ANTHROPIC_EXTRA_HEADERS` | vide | En-têtes en plus, au format `Nom: valeur; Autre: valeur`. |
| `ANTHROPIC_PROMPT_CACHING` | `true` | Mise en cache des consignes ; à désactiver si le proxy la refuse. |
| `MODEL_ANALYSIS` | `claude-opus-5-5` | Modèle de l'analyse et des bilans. |
| `MODEL_FAST` | `claude-haiku-5-5` | Modèle des exercices, vérifications rapides et répliques de conversation. |
| `ANALYSIS_EFFORT` | `medium` | Niveau d'effort du modèle d'analyse. |

Vérifie la connexion avec `uv run python -m app.tutor.check`.

## Données et e-mail

| Réglage | Par défaut | Rôle |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./data/app.db` | Base SQLite. |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `MAIL_FROM` | vide, `587` | E-mails sortants. Sans hôte, les e-mails vont dans le journal. |

## Fichiers de contenu

Ces fichiers de `server/` sont du texte simple, faciles à améliorer sans toucher au code :

- `prompts/*.md` : consignes données à Claude pour chaque tâche.
- `taxonomy.yaml` : compétences et catégories d'erreurs utilisées pour suivre les progrès.
- `topics.yaml` : thèmes et sujets de prise de parole.
