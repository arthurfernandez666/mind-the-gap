# Architecture

**English** · [Français](../fr/architecture.md)

The detailed design document, in French, is [docs/SPEC.md](../SPEC.md). This page is the short version.

## Overview

```
 GitHub Pages (HTTPS)                    Your server
 ┌──────────────────────────┐  HTTPS    ┌─────────────────────────────────────┐
 │ client/: static PWA      │ ───────▶  │ server/: FastAPI                     │
 │ microphone, screens,     │ JSON +    │  auth: invitations, passwords,      │
 │ reviews, browser voice   │ audio     │        passkeys, tokens             │
 │                          │ ◀───────  │  speech: faster-whisper (local)     │
 └──────────────────────────┘           │  tutor: Claude API                  │
                                        │  learner: skills, mistakes, FSRS    │
                                        │  SQLite                             │
                                        └─────────────────────────────────────┘
```

Client and server live on different domains, so:

- the server allows only the client's origin (CORS);
- there are no session cookies: a short access token (15 min) and a refresh token travel in the `Authorization` header;
- the server must be reachable over HTTPS (see [Self-hosting](self-hosting.md)).

## Repository layout

```
client/                 static PWA, no framework, no build
├─ index.html, styles.css, manifest.webmanifest, service-worker.js
└─ js/
   ├─ app.js            hash router, app state
   ├─ api.js            API calls, token refresh
   ├─ recorder.js       microphone recording
   ├─ voice.js          text-to-speech (browser speechSynthesis)
   ├─ answer.js         spoken or written answer box
   ├─ feedback.js       corrections display, shared by sessions
   ├─ i18n.js           English and French interface text
   └─ screens/          one module per screen
server/
├─ app/
│  ├─ api/              REST routes and request schemas
│  ├─ auth/             invitations, passwords, passkeys, tokens
│  ├─ speech/           transcription and speech metrics
│  ├─ tutor/            Claude calls, analysis, exercises, practice, sessions
│  ├─ learner/          taxonomy, learner profile, review cards
│  ├─ data/             models and database access
│  └─ ops/              email
├─ prompts/             instructions for Claude, as text
├─ migrations/          Alembic migrations
├─ taxonomy.yaml        skills and error categories
├─ topics.yaml          themes and topics
└─ tests/
```

## A session, step by step

Take a **Tell** session:

1. The client records audio and uploads it.
2. The server transcribes it with Whisper, word by word, keeping hesitations; it measures speech rate and pauses.
3. Claude Haiku spots the main issues quickly, so the learner sees something within seconds.
4. Claude Opus produces the full analysis: corrections tied to the taxonomy, a more natural version, pronunciation notes.
5. Each mistake becomes an observation in the learner's profile; the important ones become review cards, scheduled with FSRS.
6. Later exercises (vocabulary, grammar, pronunciation) are generated from the learner's weakest skills.

### Free conversation and tailored lessons

- During a **free conversation**, each message goes to Claude Haiku, which replies and assesses it (score, mistakes, corrected version). Those mistakes are stored as provisional observations; "Redo" removes the last exchange.
- The **review** at the end is done by Claude Opus on the whole conversation; its observations replace the provisional ones, so nothing is counted twice.
- **Lessons** (`app/tutor/lessons.py`, table `lessons`): Claude Opus reads the learner's recent grammar, vocabulary and discourse mistakes, groups them by underlying cause and proposes ranked lessons. A lesson's content is written by Opus the first time it is opened, then kept. Its exercises run as a grammar session linked to the lesson, which records the score.

All Claude outputs are validated against a schema (Pydantic) before use.

## Data and privacy

Main tables: `users`, `user_settings`, `passwords`, `passkeys`, `sessions`, `turns` (each spoken or written answer), `analyses`, `observations` (mistakes linked to the taxonomy), `cards` and `reviews` (spaced repetition), `usage` (tokens and cost per call).

- Every query on learner data is filtered by the signed-in user: one learner never sees another's data, and the admin sees only accounts and costs, not content.
- Audio is transcribed on the server and never sent to Claude. Claude receives transcripts, without the learner's name or email.
- Logs hold technical identifiers, durations, token counts and errors, never transcripts, audio, passwords or tokens.
- Secrets live only in `server/.env`, which is never committed.

## Tests

```bash
cd server && uv run pytest -q
```

Tests replace Claude with a fake, so they cost nothing and need no key. They run on GitHub Actions for every pull request.
