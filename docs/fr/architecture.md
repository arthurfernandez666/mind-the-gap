# Architecture

[English](../en/architecture.md) · **Français**

Le document de conception détaillé est [docs/SPEC.md](../SPEC.md). Cette page en est la version courte.

## Vue d'ensemble

```
 GitHub Pages (HTTPS)                    Ton serveur
 ┌──────────────────────────┐  HTTPS    ┌─────────────────────────────────────┐
 │ client/ : PWA statique   │ ───────▶  │ server/ : FastAPI                    │
 │ micro, écrans,           │ JSON +    │  auth : invitations, mots de passe, │
 │ révisions, voix du       │ audio     │         passkeys, jetons            │
 │ navigateur               │ ◀───────  │  speech : faster-whisper (local)    │
 └──────────────────────────┘           │  tutor : API Claude                 │
                                        │  learner : compétences, erreurs,    │
                                        │            FSRS                     │
                                        │  SQLite                             │
                                        └─────────────────────────────────────┘
```

Le client et le serveur sont sur deux domaines différents, donc :

- le serveur n'autorise que l'origine du client (CORS) ;
- pas de cookies de session : un jeton d'accès court (15 min) et un jeton de renouvellement passent dans l'en-tête `Authorization` ;
- le serveur doit être joignable en HTTPS (voir [Héberger le serveur](self-hosting.md)).

## Organisation du dépôt

```
client/                 PWA statique, sans framework ni compilation
├─ index.html, styles.css, manifest.webmanifest, service-worker.js
└─ js/
   ├─ app.js            routeur, état de l'appli
   ├─ api.js            appels à l'API, renouvellement des jetons
   ├─ recorder.js       enregistrement au micro
   ├─ voice.js          synthèse vocale (speechSynthesis du navigateur)
   ├─ answer.js         zone de réponse, à l'oral ou à l'écrit
   ├─ feedback.js       affichage des corrections, commun aux séances
   ├─ i18n.js           textes de l'interface en anglais et en français
   └─ screens/          un module par écran
server/
├─ app/
│  ├─ api/              routes REST et schémas des requêtes
│  ├─ auth/             invitations, mots de passe, passkeys, jetons
│  ├─ speech/           transcription et mesures de la parole
│  ├─ tutor/            appels à Claude, analyse, exercices, pratique, séances
│  ├─ learner/          taxonomie, profil de l'apprenant, fiches de révision
│  ├─ data/             modèles et accès à la base
│  └─ ops/              e-mails
├─ prompts/             consignes pour Claude, en texte
├─ migrations/          migrations Alembic
├─ taxonomy.yaml        compétences et catégories d'erreurs
├─ topics.yaml          thèmes et sujets
└─ tests/
```

## Une séance, pas à pas

Prenons une séance **Raconter** :

1. Le client enregistre l'audio et l'envoie.
2. Le serveur le transcrit avec Whisper, mot à mot, en gardant les hésitations ; il mesure le débit et les pauses.
3. Claude Haiku repère vite les principaux problèmes, pour que l'apprenant voie quelque chose en quelques secondes.
4. Claude Opus produit l'analyse complète : corrections rattachées à la taxonomie, version plus naturelle, remarques de prononciation.
5. Chaque erreur devient une observation dans le profil de l'apprenant ; les plus importantes deviennent des fiches de révision, planifiées par FSRS.
6. Les exercices suivants (vocabulaire, grammaire, prononciation) sont générés à partir des compétences les plus faibles de l'apprenant.

### Conversation libre et cours sur mesure

- Pendant une **conversation libre**, chaque message part chez Claude Haiku, qui répond et l'évalue (score, erreurs, version corrigée). Ces erreurs sont gardées comme observations provisoires ; « Refaire » retire le dernier échange.
- Le **débrief** de fin est fait par Claude Opus sur toute la conversation ; ses observations remplacent les provisoires, pour ne rien compter deux fois.
- **Cours** (`app/tutor/lessons.py`, table `lessons`) : Claude Opus lit les erreurs récentes de grammaire, de vocabulaire et de discours, les regroupe par cause et propose des cours classés. Le contenu d'un cours est rédigé par Opus à sa première ouverture, puis conservé. Ses exercices tournent comme une séance de grammaire liée au cours, qui enregistre la note.

Toutes les réponses de Claude sont validées par un schéma (Pydantic) avant usage.

## Données et confidentialité

Tables principales : `users`, `user_settings`, `passwords`, `passkeys`, `sessions`, `turns` (chaque réponse orale ou écrite), `analyses`, `observations` (erreurs rattachées à la taxonomie), `cards` et `reviews` (répétition espacée), `usage` (jetons et coût de chaque appel).

- Toute requête sur les données d'un apprenant est filtrée par l'utilisateur connecté : un apprenant ne voit jamais les données d'un autre, et l'admin ne voit que les comptes et les coûts, pas le contenu.
- L'audio est transcrit sur le serveur et n'est jamais envoyé à Claude. Claude reçoit les transcriptions, sans le prénom ni l'e-mail de l'apprenant.
- Les journaux contiennent des identifiants techniques, des durées, des nombres de jetons et des erreurs, jamais de transcription, d'audio, de mot de passe ni de jeton.
- Les secrets ne sont que dans `server/.env`, jamais versionné.

## Tests

```bash
cd server && uv run pytest -q
```

Les tests remplacent Claude par une imitation : ils ne coûtent rien et ne demandent aucune clé. Ils tournent sur GitHub Actions pour chaque pull request.
