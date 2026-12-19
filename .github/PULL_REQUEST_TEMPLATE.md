<!-- English or French are both fine · Français ou anglais, au choix -->

## What and why · Quoi et pourquoi

Closes #

## Checklist

- [ ] Tests pass (`cd server && uv run pytest -q`) · Les tests passent
- [ ] Client changed → `VERSION` bumped in `client/service-worker.js` · Client modifié → `VERSION` augmentée
- [ ] New interface text in English **and** French (`client/js/i18n.js`) · Nouveaux textes en anglais **et** en français
- [ ] Docs updated (`docs/en/`, `docs/fr/`) if behaviour changed · Doc mise à jour si le comportement change
- [ ] No secrets, personal data or transcripts in code, tests or logs · Aucun secret, donnée personnelle ni transcription
