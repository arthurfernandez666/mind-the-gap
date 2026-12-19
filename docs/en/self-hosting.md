# Self-hosting

**English** · [Français](../fr/self-hosting.md)

Mind the Gap has two parts: a static **client** (any static host works; this repository publishes it on GitHub Pages) and a **server** you run yourself. The server holds accounts and data, transcribes speech locally and calls Claude.

## Requirements

- macOS or Linux, Python 3.13 and [uv](https://docs.astral.sh/uv/).
- About 2 GB of free memory for Whisper `small.en` (the model downloads on first use).
- Access to the Claude API: an API key from the [Claude Console](https://platform.claude.com/settings/keys), or a company proxy that speaks the Anthropic Messages API. The API is billed per use, separately from claude.ai subscriptions; expect roughly US$0.10–0.25 per session.

## 1. Install and run the server

```bash
git clone https://github.com/arthurfernandez666/mind-the-gap.git
cd mind-the-gap/server
cp .env.example .env
uv sync
```

Fill in `server/.env` (see [Configuration](configuration.md)). The minimum:

```ini
ADMIN_EMAIL=you@example.com
JWT_SECRET=...            # python3 -c "import secrets; print(secrets.token_urlsafe(48))"
ANTHROPIC_API_KEY=...
```

`.env` is ignored by git: never commit it.

Start the server:

```bash
uv run uvicorn app.main:app --port 8000
```

Database migrations run on startup. The first time, the server creates the admin account and writes its activation link to the log (or emails it if SMTP is set).

## 2. Run the client

Locally:

```bash
python3 -m http.server 5173 --directory ../client
```

Open http://localhost:5173, then the activation link. The client remembers the server address; you can change it on the sign-in screen ("Server address").

To publish your own copy, fork the repository and enable GitHub Pages with "GitHub Actions" as the source: the `pages.yml` workflow publishes `client/` on every change to `main`.

## 3. Reach the server from a phone

The client is served over HTTPS, so browsers (iPhones especially) refuse to call a plain-HTTP server. The server needs an HTTPS address with a valid certificate. The simplest private option is [Tailscale](https://tailscale.com):

1. Install Tailscale on the server and on each device, on the same tailnet; enable MagicDNS and HTTPS certificates in the admin console.
2. Publish the server inside the tailnet only (nothing is opened to the Internet):
   ```bash
   tailscale serve --bg 8000
   ```
3. In `server/.env`:
   ```ini
   CLIENT_ORIGINS=https://<account>.github.io,http://localhost:5173
   CLIENT_URL=https://<account>.github.io/mind-the-gap/
   SERVER_PUBLIC_URL=https://<machine>.<tailnet>.ts.net
   ```

Invitation links carry the server address, so invited people have nothing to configure. They do need to be on your tailnet (share the machine with them in Tailscale).

To open the app to people outside your tailnet, put the server behind a public HTTPS endpoint instead (Cloudflare Tunnel, or a VPS with Caddy).

## 4. Emails (optional)

Without SMTP, emails (invitations, password resets) are written to the server log, which is fine for a single user. For real emails, fill in `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD` and `MAIL_FROM` (any SMTP provider works, e.g. Brevo).

## 5. Use a proxy for Claude (optional)

To route Claude calls through a company proxy compatible with the Anthropic Messages API, set `ANTHROPIC_BASE_URL`, then `ANTHROPIC_AUTH_TOKEN` (sent as a Bearer token) or `ANTHROPIC_API_KEY`, and if needed `ANTHROPIC_EXTRA_HEADERS` and the model names (`MODEL_ANALYSIS`, `MODEL_FAST`) used by the proxy. Then check the connection:

```bash
uv run python -m app.tutor.check
```

`ANTHROPIC_*` settings are read only from `server/.env`, so a variable exported in your shell cannot send your proxy token somewhere else by mistake.

## 6. Keep it running

- A laptop server sleeps when its lid is closed. On macOS, `caffeinate -s` keeps it awake while on power.
- Back up `server/data/app.db` regularly and keep backups encrypted: it holds personal data (transcripts).
- To update: `git pull`, `uv sync`, then restart the server (migrations run on startup). Installed clients pick up a new client version after being reopened once or twice (service worker cache).
