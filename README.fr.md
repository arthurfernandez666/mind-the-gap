# Mind the Gap

[English](README.md) · **Français**

[![Tests du serveur](https://github.com/arthurfernandez666/mind-the-gap/actions/workflows/server-tests.yml/badge.svg)](https://github.com/arthurfernandez666/mind-the-gap/actions/workflows/server-tests.yml)
[![Licence : MIT](https://img.shields.io/badge/licence-MIT-yellow.svg)](LICENSE)

Un **coach personnel d'anglais oral**. Il te fait parler, corrige ta grammaire, ton vocabulaire et ta prononciation, retient tes points faibles et te les fait retravailler jusqu'à ce qu'ils soient acquis. Chaque apprenant a son propre parcours, privé.

Il est pensé d'abord pour les francophones (explications en français ou en anglais simple), et sa conception laisse la porte ouverte à d'autres langues maternelles.

## Ce qu'il fait

| Séance | Ce que tu fais |
|---|---|
| **Conversation libre** | Une vraie conversation ouverte avec l'IA. Chaque message reçoit un score, ses erreurs et une version corrigée ; « Refaire » permet de le redire. À la fin, un débrief montre les types d'erreurs qui reviennent. |
| **Raconter** | Tu parles 1 à 3 minutes sur un sujet, puis tu reçois un retour détaillé : corrections, version plus naturelle, remarques de prononciation. |
| **Fluidité 4/3/2** | Tu racontes la même histoire en 4, puis 3, puis 2 minutes ; l'appli mesure ton débit, tes pauses et tes hésitations. |
| **Jeu de rôle** | Un jeu de rôle avec l'IA dans une situation réelle (réunion, hôtel, entretien…), avec de l'aide à la demande et un bilan à la fin. |
| **Écouter et reformuler** | Tu écoutes un court texte phrase par phrase, tu réponds à des questions, puis tu le résumes à l'oral. |
| **Prononciation** | Paires minimales, accent de mot et *shadowing* sur *tes* mots difficiles. |
| **Vocabulaire** | Rappel actif de mots et d'expressions, puis réemploi dans une phrase. |
| **Grammaire ciblée** | Exercices courts construits uniquement à partir de tes erreurs récurrentes. |
| **Cours sur mesure** | Dans l'onglet Cours, l'appli regroupe tes erreurs par cause (par exemple le present perfect employé comme le passé composé) et propose des cours classés par priorité ; chacun est rédigé à la demande, avec des exercices. |
| **Réviser** | Tes erreurs deviennent des fiches, planifiées par répétition espacée (FSRS). |

Tu peux répondre à l'oral ou à l'écrit, et régler la vitesse de la voix. Chaque type de séance a sa couleur de ligne, façon plan de métro.

## Fonctionnement

```
 client/ (PWA statique, GitHub Pages)  ──HTTPS──▶  server/ (FastAPI, ta propre machine)
 micro, écrans, révisions                          comptes, transcription Whisper,
                                                   Claude pour l'analyse et les exercices, SQLite
```

- **client/** : une application web installable (PWA) en HTML, CSS et JavaScript simples, sans framework ni étape de compilation.
- **server/** : une API Python (FastAPI) qui tourne sur ton ordinateur ou ton serveur. La parole est transcrite sur place par [faster-whisper](https://github.com/SYSTRAN/faster-whisper) ; les retours et les exercices viennent de l'[API Claude](https://platform.claude.com) (Claude Opus pour l'analyse, Claude Haiku pour les réponses rapides et la génération d'exercices).
- Les comptes se créent **sur invitation**, avec mot de passe et passkeys (Face ID / Touch ID).

Plus de détails dans [docs/fr/architecture.md](docs/fr/architecture.md).

## État

Version 1, étapes 1 à 4 terminées : comptes, réglages et admin ; tous les types de séance ci-dessus ; fiches de révision. Reste à faire en V1 : la séance du jour, le test de positionnement et l'écran Progrès. Le cahier des charges complet est dans [docs/SPEC.md](docs/SPEC.md).

## Démarrage rapide

Il te faut [uv](https://docs.astral.sh/uv/) et Python 3.13, plus une clé de l'API Claude (ou un proxy compatible avec l'API d'Anthropic).

```bash
cd server
cp .env.example .env    # remplir ADMIN_EMAIL, JWT_SECRET et ANTHROPIC_API_KEY
uv sync
uv run uvicorn app.main:app --port 8000
```

Au premier démarrage, le serveur écrit dans son journal le lien d'activation du compte admin. Dans un autre terminal :

```bash
python3 -m http.server 5173 --directory client
```

Puis ouvre http://localhost:5173 et suis le lien d'activation.

## Documentation

- [Héberger le serveur](docs/fr/self-hosting.md) : installation, accès depuis le téléphone par Tailscale, e-mails, proxy pour Claude, mises à jour.
- [Configuration](docs/fr/configuration.md) : tous les réglages de `server/.env`.
- [Architecture](docs/fr/architecture.md) : organisation du code, données, confidentialité, appels à l'IA.
- [Guide d'utilisation](docs/fr/user-guide.md) : séances, révisions, réglages.

## Confidentialité

Les enregistrements, transcriptions et erreurs de chaque apprenant ne sont visibles que par lui. L'audio est transcrit sur le serveur et n'est jamais envoyé à Claude ; Claude reçoit la transcription, sans le prénom ni l'e-mail de l'apprenant. Les journaux ne contiennent jamais de transcription, d'audio, de mot de passe ni de jeton.

## Contribuer

Les contributions sont bienvenues, en français ou en anglais : signalements de bugs, idées, code, consignes pour l'IA, traductions. Commence par [CONTRIBUTING.fr.md](CONTRIBUTING.fr.md) et le [code de conduite](CODE_OF_CONDUCT.md). Les questions et idées vont dans les [Discussions](https://github.com/arthurfernandez666/mind-the-gap/discussions) ; les failles de sécurité suivent [SECURITY.md](SECURITY.md).

## Licence

[MIT](LICENSE).

Le style plan de métro est un clin d'œil : Mind the Gap n'est ni affilié à Transport for London ni approuvé par cette société. Il ne reprend ni son logo rond ni sa police Johnston ; il utilise Gill Sans, présente sur les appareils Apple.
