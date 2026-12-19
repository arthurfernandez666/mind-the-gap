# Contribuer à Mind the Gap

[English](CONTRIBUTING.md) · **Français**

Merci de ton intérêt ! Issues, discussions et pull requests sont bienvenues **en français ou en anglais**. En participant, tu t'engages à respecter le [code de conduite](CODE_OF_CONDUCT.md).

## Comment aider

- **Essayer l'appli et signaler les problèmes** : ouvre un [signalement de bug](https://github.com/arthurfernandez666/mind-the-gap/issues/new?template=bug_report.yml).
- **Proposer des idées** : commence dans les [Discussions](https://github.com/arthurfernandez666/mind-the-gap/discussions), ou ouvre une [demande de fonctionnalité](https://github.com/arthurfernandez666/mind-the-gap/issues/new?template=feature_request.yml).
- **Améliorer la pédagogie** : les consignes de `server/prompts/`, la taxonomie de `server/taxonomy.yaml` et les sujets de `server/topics.yaml` sont du texte simple. Les profs de langue sont les bienvenus.
- **Traduire** : les textes de l'interface sont dans `client/js/i18n.js`.
- **Coder** : cherche les issues marquées `good first issue` ou `help wanted`.

Pour tout ce qui dépasse une petite correction, ouvre d'abord une issue ou une discussion pour qu'on s'accorde sur l'approche.

## Mise en place

Voir [docs/fr/self-hosting.md](docs/fr/self-hosting.md). En bref :

```bash
cd server && cp .env.example .env && uv sync
uv run uvicorn app.main:app --port 8000
python3 -m http.server 5173 --directory ../client
```

Lance les tests avant d'ouvrir une pull request :

```bash
cd server && uv run pytest -q
```

Les tests n'appellent jamais Claude : aucune clé nécessaire.

## Pull requests

1. Fais un fork du dépôt et crée une branche à partir de `main`.
2. Une pull request = un seul changement.
3. Ajoute ou mets à jour les tests pour tout changement du serveur.
4. Si tu modifies le client, augmente `VERSION` dans `client/service-worker.js` pour que les applis installées prennent le changement.
5. Mets à jour la doc (`docs/fr/` et `docs/en/`) quand le comportement change. Si tu ne peux écrire que dans une langue, dis-le dans la pull request : quelqu'un traduira.
6. Ouvre la pull request et remplis le modèle. Les tests doivent passer, et `main` n'accepte les changements que par pull request.

## Conventions

- **Client** : modules ES simples, sans framework ni compilation. Construis le DOM avec l'aide `h()` de `client/js/ui.js`. Chaque texte visible passe par `t()`, avec une entrée en anglais et en français.
- **Serveur** : Python 3.13, FastAPI, SQLAlchemy 2. Tout changement de base passe par une migration Alembic dans `server/migrations/versions/`.
- **Appels à Claude** : toujours avec une sortie structurée (schéma Pydantic), et via `server/app/tutor/claude.py`.
- **Commentaires et messages de commit** : français ou anglais, au choix.
- **Accessibilité** : garde un contraste de texte d'au moins 4,5:1, donne un libellé aux boutons-icônes et respecte `prefers-reduced-motion`.

## Confidentialité et secrets : non négociable

- Ne versionne jamais de secrets (`server/.env`, clés, jetons) ni de données personnelles. Utilise des exemples inventés (`example.com`).
- Ne mets jamais de transcription, d'audio, de mot de passe ni de jeton dans les journaux.
- N'envoie jamais le prénom ni l'e-mail d'un apprenant à Claude.
- Toute requête sur les données d'un apprenant doit être filtrée par l'utilisateur connecté.

## Licence

En contribuant, tu acceptes que tes contributions soient publiées sous [licence MIT](LICENSE).
