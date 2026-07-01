from __future__ import annotations

import argparse
import json
import sys

from .config import BUILTIN_PROVIDERS, RouterConfig
from .errors import NoRouteAvailable, ProviderRequestError, RouterError
from .models import ChatRequest, ModelDefinition
from .redaction import redact
from .router import Router


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Secret-safe multi-provider LLM routing.")
    sub = parser.add_subparsers(dest="command", required=True)
    providers = sub.add_parser("providers")
    providers.add_argument("--json", action="store_true")
    providers.add_argument("--configured", action="store_true", help="Show only providers selected by environment config.")

    models = sub.add_parser("models")
    models.add_argument("--provider", default=None)
    models.add_argument("--json", action="store_true")
    models.add_argument("--configured", action="store_true", help="Show only models selected by environment config.")

    for name in ("plan", "chat"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--provider", default="null")
        cmd.add_argument("--model", default="null-echo")
        cmd.add_argument("--prompt", required=True)
        cmd.add_argument("--json", action="store_true")
        cmd.add_argument("--temperature", type=float, default=None)
        cmd.add_argument("--max-output-tokens", type=int, default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command in {"providers", "models"}:
            config = RouterConfig.from_env() if args.configured else RouterConfig.all_builtin()
            router = Router(config)
            if args.command == "providers":
                payload = {
                    "providers": [
                        {
                            "id": provider.id,
                            "name": provider.name,
                            "api_style": provider.api_style,
                            "requires_api_key": provider.requires_api_key,
                            "env_vars": list(provider.env_vars),
                            "status": provider.status,
                        }
                        for provider in router.list_providers()
                    ]
                }
                if args.json:
                    print(json.dumps(payload, indent=2, ensure_ascii=True))
                else:
                    for provider in payload["providers"]:
                        key_note = "key required" if provider["requires_api_key"] else "no key"
                        print(f'{provider["id"]:<14} {provider["api_style"]:<18} {key_note:<12} {provider["name"]}')
                return 0
            payload = {
                "models": [
                    {"provider_id": model.provider_id, "id": model.id}
                    for model in router.list_models(provider=args.provider)
                ]
            }
            if args.json:
                print(json.dumps(payload, indent=2, ensure_ascii=True))
            else:
                for model in payload["models"]:
                    print(f'{model["provider_id"]:<14} {model["id"]}')
            return 0

        if args.provider not in BUILTIN_PROVIDERS:
            raise NoRouteAvailable(f"Unknown provider: {args.provider}")
        config = RouterConfig.from_env(provider_ids=(args.provider,), model_ids=(args.model,))
        if not config.models:
            config = RouterConfig(
                providers=config.providers,
                models=(ModelDefinition(provider_id=args.provider, id=args.model),),
                credentials=config.credentials,
                quotas=config.quotas,
                policy=config.policy,
            )
        router = Router(config)
        request = ChatRequest.user(
            args.prompt,
            provider=args.provider,
            model=args.model,
            temperature=args.temperature,
            max_output_tokens=args.max_output_tokens,
        )
        if args.command == "plan":
            plan = router.plan(request)
            if plan.primary is None:
                raise NoRouteAvailable("No route available.")
            payload = plan.to_dict()
        else:
            payload = router.chat(request).to_dict()
        if args.json:
            print(json.dumps(payload, indent=2, ensure_ascii=True))
        else:
            print(payload["text"] if "text" in payload else json.dumps(payload, indent=2, ensure_ascii=True))
        return 0
    except ProviderRequestError as exc:
        print(json.dumps(exc.to_public_dict(), ensure_ascii=True), file=sys.stderr)
        return 2
    except RouterError as exc:
        print(redact(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
