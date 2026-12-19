# Héberger le serveur

[English](../en/self-hosting.md) · **Français**

Mind the Gap a deux parties : un **client** statique (n'importe quel hébergement statique convient ; ce dépôt le publie sur GitHub Pages) et un **serveur** que tu fais tourner toi-même. Le serveur garde les comptes et les données, transcrit la parole sur place et appelle Claude.

## Prérequis

- macOS ou Linux, Python 3.13 et [uv](https://docs.astral.sh/uv/).
- Environ 2 Go de mémoire libre pour Whisper `small.en` (le modèle se télécharge au premier usage).
- Un accès à l'API Claude : une clé de la [Claude Console](https://platform.claude.com/settings/keys), ou un proxy d'entreprise compatible avec l'API Messages d'Anthropic. L'API est facturée à l'usage, à part des abonnements claude.ai ; compte environ 0,10 à 0,25 $ par séance.

## 1. Installer et lancer le serveur

```bash
git clone https://github.com/arthurfernandez666/mind-the-gap.git
cd mind-the-gap/server
cp .env.example .env
uv sync
```

Remplis `server/.env` (voir [Configuration](configuration.md)). Le minimum :

```ini
ADMIN_EMAIL=toi@example.com
JWT_SECRET=...            # python3 -c "import secrets; print(secrets.token_urlsafe(48))"
ANTHROPIC_API_KEY=...
```

`.env` est ignoré par git : ne le versionne jamais.

Lance le serveur :

```bash
uv run uvicorn app.main:app --port 8000
```

Les migrations de base s'appliquent au démarrage. La première fois, le serveur crée le compte admin et écrit son lien d'activation dans le journal (ou l'envoie par e-mail si le SMTP est réglé).

## 2. Lancer le client

En local :

```bash
python3 -m http.server 5173 --directory ../client
```

Ouvre http://localhost:5173, puis le lien d'activation. Le client retient l'adresse du serveur ; tu peux la changer sur l'écran de connexion (« Adresse du serveur »).

Pour publier ta propre copie, fais un fork du dépôt et active GitHub Pages avec « GitHub Actions » comme source : le workflow `pages.yml` publie `client/` à chaque modification de `main`.

## 3. Joindre le serveur depuis un téléphone

Le client est servi en HTTPS, donc les navigateurs (surtout sur iPhone) refusent d'appeler un serveur en HTTP simple. Le serveur a besoin d'une adresse HTTPS avec un certificat valide. L'option privée la plus simple est [Tailscale](https://tailscale.com) :

1. Installe Tailscale sur le serveur et sur chaque appareil, sur le même réseau Tailscale ; active MagicDNS et les certificats HTTPS dans la console d'administration.
2. Publie le serveur dans le réseau Tailscale seulement (rien n'est ouvert sur Internet) :
   ```bash
   tailscale serve --bg 8000
   ```
3. Dans `server/.env` :
   ```ini
   CLIENT_ORIGINS=https://<compte>.github.io,http://localhost:5173
   CLIENT_URL=https://<compte>.github.io/mind-the-gap/
   SERVER_PUBLIC_URL=https://<machine>.<tailnet>.ts.net
   ```

Les liens d'invitation contiennent l'adresse du serveur : les personnes invitées n'ont rien à régler. Elles doivent en revanche être dans ton réseau Tailscale (partage-leur la machine dans Tailscale).

Pour ouvrir l'appli à des personnes hors de ton réseau Tailscale, place plutôt le serveur derrière une adresse HTTPS publique (Cloudflare Tunnel, ou un VPS avec Caddy).

## 4. E-mails (facultatif)

Sans SMTP, les e-mails (invitations, mots de passe oubliés) sont écrits dans le journal du serveur, ce qui suffit pour une personne seule. Pour de vrais e-mails, remplis `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD` et `MAIL_FROM` (n'importe quel fournisseur SMTP convient, par exemple Brevo).

## 5. Passer par un proxy pour Claude (facultatif)

Pour faire passer les appels à Claude par un proxy d'entreprise compatible avec l'API Messages d'Anthropic, renseigne `ANTHROPIC_BASE_URL`, puis `ANTHROPIC_AUTH_TOKEN` (envoyé comme jeton Bearer) ou `ANTHROPIC_API_KEY`, et au besoin `ANTHROPIC_EXTRA_HEADERS` et les noms de modèles (`MODEL_ANALYSIS`, `MODEL_FAST`) du proxy. Vérifie ensuite la connexion :

```bash
uv run python -m app.tutor.check
```

Les réglages `ANTHROPIC_*` ne sont lus que dans `server/.env` : une variable exportée dans ton terminal ne peut pas envoyer par erreur ton jeton de proxy ailleurs.

## 6. Le garder en marche

- Un portable qui sert de serveur s'endort capot fermé. Sur macOS, `caffeinate -s` le garde éveillé tant qu'il est sur secteur.
- Sauvegarde régulièrement `server/data/app.db` et chiffre les sauvegardes : la base contient des données personnelles (transcriptions).
- Pour mettre à jour : `git pull`, `uv sync`, puis redémarre le serveur (les migrations s'appliquent au démarrage). Les clients installés prennent une nouvelle version du client après une ou deux réouvertures (cache du service worker).
