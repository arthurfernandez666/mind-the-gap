# Mind the Gap

**English** · [Français](README.fr.md)

[![Server tests](https://github.com/arthurfernandez666/mind-the-gap/actions/workflows/server-tests.yml/badge.svg)](https://github.com/arthurfernandez666/mind-the-gap/actions/workflows/server-tests.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-yellow.svg)](LICENSE)

A personal **spoken English coach**. It gets you talking, corrects your grammar, vocabulary and pronunciation, remembers your weak spots and brings them back until they stick. Every learner has their own private path.

It is built for French speakers first (explanations in French or simple English), and the design keeps the door open to other native languages.

## What it does

| Session | What you do |
|---|---|
| **Free conversation** | A real, open conversation with the AI. Each message gets a score, its mistakes and a corrected version; "Redo" lets you say it again. At the end, a review shows the kinds of mistakes you keep making. |
| **Tell** | Speak for 1–3 minutes on a topic, then get detailed feedback: corrections, a more natural version, pronunciation notes. |
| **4/3/2 fluency** | Tell the same story in 4, then 3, then 2 minutes; the app tracks speech rate, pauses and hesitations. |
| **Role-play** | A role play with the AI in a real situation (meeting, hotel, job interview…), with help on demand and a final review. |
| **Listen and retell** | Listen to a short passage sentence by sentence, answer questions, then summarise it out loud. |
| **Pronunciation** | Minimal pairs, word stress and shadowing on *your* difficult words. |
| **Vocabulary** | Active recall of words and set phrases, then reuse them in a sentence. |
| **Targeted grammar** | Short exercises built only from your recurring mistakes. |
| **Tailored lessons** | In the Lessons tab, the app groups your mistakes by underlying cause (e.g. present perfect used like the French *passé composé*) and proposes lessons ranked by priority; each one is written on demand, with exercises. |
| **Review** | Your mistakes become flashcards, scheduled with spaced repetition (FSRS). |

You can answer out loud or in writing, and change the voice speed. Each session type has its own line colour, metro-map style.

## How it works

```
 client/ (static PWA, GitHub Pages)  ──HTTPS──▶  server/ (FastAPI, your own machine)
 microphone, screens, reviews                    accounts, Whisper transcription,
                                                 Claude for analysis and exercises, SQLite
```

- **client/**: an installable web app (PWA) in plain HTML, CSS and JavaScript: no framework, no build step.
- **server/**: a Python API (FastAPI) that runs on your own computer or server. Speech is transcribed locally with [faster-whisper](https://github.com/SYSTRAN/faster-whisper); feedback and exercises come from the [Claude API](https://platform.claude.com) (Claude Opus for analysis, Claude Haiku for fast replies and exercise generation).
- Accounts are **invitation only**, with passwords and passkeys (Face ID / Touch ID).

More in [docs/en/architecture.md](docs/en/architecture.md).

## Status

Version 1, steps 1 to 4 are done: accounts, settings and admin; all session types above; review cards. Still to come in V1: the daily session, the placement test and the progress screen. The full specification (in French) is in [docs/SPEC.md](docs/SPEC.md).

## Quick start

You need [uv](https://docs.astral.sh/uv/) and Python 3.13, plus a Claude API key (or an Anthropic-compatible proxy).

```bash
cd server
cp .env.example .env    # fill in ADMIN_EMAIL, JWT_SECRET and ANTHROPIC_API_KEY
uv sync
uv run uvicorn app.main:app --port 8000
```

On first start, the server writes the admin activation link to its log. In another terminal:

```bash
python3 -m http.server 5173 --directory client
```

Then open http://localhost:5173 and follow the activation link.

## Documentation

- [Self-hosting](docs/en/self-hosting.md): install, phone access through Tailscale, emails, Claude proxy, updates.
- [Configuration](docs/en/configuration.md): every setting in `server/.env`.
- [Architecture](docs/en/architecture.md): code layout, data, privacy, AI calls.
- [User guide](docs/en/user-guide.md): sessions, reviews, settings.

## Privacy

Each learner's recordings, transcripts and mistakes are private to them. Audio is transcribed on the server and never sent to Claude; Claude receives the transcript, with neither the learner's name nor their email. Logs never contain transcripts, audio, passwords or tokens.

## Contributing

Contributions are welcome, in English or French: bug reports, ideas, code, prompts, translations. Start with [CONTRIBUTING.md](CONTRIBUTING.md) and the [code of conduct](CODE_OF_CONDUCT.md). Questions and ideas go to [Discussions](https://github.com/arthurfernandez666/mind-the-gap/discussions); security issues follow [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE).

The metro-map look is a tribute: Mind the Gap is not affiliated with or endorsed by Transport for London. It does not use their roundel or their Johnston typeface; it uses Gill Sans, available on Apple devices.
