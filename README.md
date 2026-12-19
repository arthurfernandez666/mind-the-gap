# Mind the Gap

Un coach personnel d'anglais oral : il te fait parler, corrige ta grammaire, ton vocabulaire et ta prononciation, et retient tes points faibles pour te les faire retravailler. Chaque utilisateur a son propre parcours, privé.

- **Cahier des charges** : [docs/SPEC.md](docs/SPEC.md)
- **client/** : application web installable (PWA), HTML/CSS/JS sans framework, publiée sur GitHub Pages.
- **server/** : API Python (FastAPI) qui tourne sur un Mac relié par Tailscale : comptes, transcription, correction.

## État

Version 1, étape 1 (socle) : comptes sur invitation, mot de passe généré, Face ID / Touch ID (passkeys), accueil, réglages, écran admin. Les séances arrivent à l'étape 2.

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

## Tests

```bash
cd server && uv run pytest -q
```
