# Mind the Gap

Un coach personnel d'anglais oral : il te fait parler, corrige ta grammaire, ton vocabulaire et ta prononciation, et retient tes points faibles pour te les faire retravailler. Chaque utilisateur a son propre parcours, privé.

- **Cahier des charges** : [docs/SPEC.md](docs/SPEC.md)
- **client/** : application web installable (PWA), HTML/CSS/JS sans framework, publiée sur GitHub Pages.
- **server/** : API Python (FastAPI) qui tourne sur un Mac relié par Tailscale : comptes, transcription, correction.

## État

Version 1, étapes 1 à 4 : comptes sur invitation, Face ID / Touch ID, réglages, admin ; séance « Raconter » (enregistrement, transcription locale par Whisper, repérage rapide par Claude Haiku, analyse complète par Claude Opus, version plus naturelle, prononciation) ; séances Vocabulaire, Grammaire ciblée et Prononciation, préparées par Claude Haiku d'après les erreurs relevées ; Fluidité 4/3/2, Écouter et reformuler, Conversation (jeu de rôle avec Claude Haiku, bilan par Claude Opus) ; fiches de révision planifiées par FSRS. Claude est appelé directement (`ANTHROPIC_API_KEY`) ou via un proxy d'entreprise (voir plus bas), réglé dans `server/.env`.

## Lancer en local

```bash
cd server
cp .env.example .env    # puis remplir ADMIN_EMAIL et JWT_SECRET
uv sync
uv run uvicorn app.main:app --port 8000
```

Au premier démarrage, le serveur écrit dans son journal le lien d'activation du compte admin.

Dans un autre terminal :

```bash
python3 -m http.server 5173 --directory client
```

Puis ouvrir http://localhost:5173.

## Accès depuis l'iPhone (Tailscale)

Le client en ligne (GitHub Pages) joint le serveur du Mac par Tailscale, en HTTPS :

1. Installer Tailscale sur le Mac et sur chaque appareil, même réseau Tailscale ; activer MagicDNS et les certificats HTTPS dans la console.
2. Publier le serveur dans le réseau Tailscale (pas sur Internet) :
   ```bash
   tailscale serve --bg 8000
   ```
3. Dans `server/.env` : `CLIENT_ORIGINS=https://<compte>.github.io,http://localhost:5173`, `CLIENT_URL=https://<compte>.github.io/mind-the-gap/`, `SERVER_PUBLIC_URL=https://<mac>.<tailnet>.ts.net`.

Les liens d'invitation contiennent l'adresse du serveur : la personne invitée n'a rien à régler.

## Passer par un proxy pour Claude

Les appels à Claude peuvent passer par un proxy d'entreprise compatible avec l'API Messages d'Anthropic : renseigner `ANTHROPIC_BASE_URL`, puis `ANTHROPIC_AUTH_TOKEN` (jeton Bearer) ou `ANTHROPIC_API_KEY`, et au besoin `ANTHROPIC_EXTRA_HEADERS` et les noms de modèles, dans `server/.env`. Vérifier ensuite :

```bash
cd server && uv run python -m app.tutor.check
```

## Tests

```bash
cd server && uv run pytest -q
```
