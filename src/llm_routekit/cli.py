from __future__ import annotations

import argparse
import json
import sys

from .config import RouterConfig
from .errors import ProviderRequestError, RouterError
from .models import ChatRequest, ModelDefinition
from .redaction import redact
from .router import Router


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Secret-safe multi-provider LLM routing.")
    sub = parser.add_subparsers(dest="command", required=True)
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
            payload = router.plan(request).to_dict()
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

