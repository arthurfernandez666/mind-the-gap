"""Test de connexion à Claude (directement ou via le proxy) : `uv run python -m app.tutor.check`.

Envoie une toute petite demande à chaque modèle configuré, avec sortie structurée comme l'appli,
et affiche le résultat, la durée et le coût. N'affiche jamais la clé ni le jeton.
"""

import time
from urllib.parse import urlparse

import anthropic
from pydantic import BaseModel

from app.config import get_settings
from app.tutor import claude


class Echo(BaseModel):
    corrected: str


def main() -> int:
    s = get_settings()
    try:
        opts = claude.client_options()
    except claude.TutorUnavailable as exc:
        print(f"Configuration refusée : {exc}")
        return 1
    host = urlparse(opts.get("base_url", "https://api.anthropic.com")).netloc
    auth = "jeton (Bearer)" if "auth_token" in opts else "clé d'API" if "api_key" in opts else "connexion de la machine"
    print(f"Point d'accès : {host} · authentification : {auth} · en-têtes en plus : {len(opts.get('default_headers', {}))}")
    print(f"Mise en cache des consignes : {'oui' if s.anthropic_prompt_caching else 'non'}")
    ok = True
    for label, model, fast in (("rapide", s.model_fast, True), ("analyse", s.model_analysis, False)):
        extra = {"thinking": {"type": "disabled"}, "output_config": {"effort": "low"}} if fast else {"output_config": {"effort": "low"}}
        system = {"type": "text", "text": "Correct the learner's English sentence."}
        if s.anthropic_prompt_caching:
            system["cache_control"] = {"type": "ephemeral"}
        start = time.monotonic()
        try:
            r = claude.client().messages.parse(
                model=model, max_tokens=2000, system=[system],
                messages=[{"role": "user", "content": "Yesterday I have went to the office."}],
                output_format=Echo, **extra,
            )
        except anthropic.APIStatusError as exc:
            ok = False
            print(f"  ✗ {label} ({model}) : erreur {exc.status_code} : {str(exc.message)[:300]}")
            continue
        except (anthropic.AnthropicError, TypeError) as exc:
            ok = False
            print(f"  ✗ {label} ({model}) : {type(exc).__name__} : {str(exc)[:300]}")
            continue
        took = time.monotonic() - start
        print(f"  ✓ {label} ({model}) : « {r.parsed_output.corrected} » en {took:.1f} s, "
              f"{r.usage.input_tokens}+{r.usage.output_tokens} jetons, ~{claude.cost(model, r.usage) * 100:.3f} centimes $")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
