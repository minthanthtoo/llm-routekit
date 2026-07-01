from __future__ import annotations

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import sys
from typing import Any
from urllib.parse import urlparse

from .config import RouterConfig, ServerConfig
from .errors import NoRouteAvailable, ProviderRequestError, RouterError
from .models import ChatRequest
from .redaction import redact
from .router import Router


def _json_response(handler: BaseHTTPRequestHandler, status: int, payload: dict[str, Any]) -> None:
    data = json.dumps(payload, ensure_ascii=True).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Content-Length", str(len(data)))
    handler.end_headers()
    handler.wfile.write(data)


def _read_json(handler: BaseHTTPRequestHandler) -> dict[str, Any]:
    length = int(handler.headers.get("Content-Length", "0"))
    if length <= 0:
        return {}
    return json.loads(handler.rfile.read(length).decode("utf-8"))


class RouteKitHandler(BaseHTTPRequestHandler):
    router: Router

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path.rstrip("/") or "/"
        if path == "/health":
            _json_response(self, 200, {"status": "ok"})
            return
        if path == "/providers":
            _json_response(self, 200, {"providers": [provider.id for provider in self.router.list_providers()]})
            return
        if path == "/models":
            _json_response(
                self,
                200,
                {"models": [{"provider_id": model.provider_id, "id": model.id} for model in self.router.list_models()]},
            )
            return
        if path == "/status":
            _json_response(self, 200, {"status": "ok", "providers": len(self.router.list_providers()), "models": len(self.router.list_models())})
            return
        _json_response(self, 404, {"error": "not_found"})

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path.rstrip("/") or "/"
        if path not in {"/plan", "/chat"}:
            _json_response(self, 404, {"error": "not_found"})
            return
        try:
            payload = _read_json(self)
        except json.JSONDecodeError:
            _json_response(self, 400, {"error": "invalid_json"})
            return
        try:
            request = ChatRequest.from_dict(payload)
            object.__setattr__(request, "include_raw", False)
            if not request.messages or not request.text_prompt().strip():
                _json_response(self, 400, {"error": "prompt_required"})
                return
            if path == "/plan":
                plan = self.router.plan(request)
                if plan.primary is None:
                    _json_response(self, 400, {"error": "no_route_available", "plan": plan.to_dict()})
                    return
                _json_response(self, 200, plan.to_dict())
            else:
                _json_response(self, 200, self.router.chat(request).to_dict())
        except ProviderRequestError as exc:
            _json_response(self, 502, exc.to_public_dict())
        except RouterError as exc:
            _json_response(self, 400, {"error": "router_error", "message": redact(exc)})
        except Exception as exc:  # pragma: no cover
            _json_response(self, 500, {"error": "request_failed", "message": redact(exc)})

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A003
        return


def run_server(host: str, port: int) -> None:
    config = RouterConfig.from_env()
    RouteKitHandler.router = Router(config)
    server = ThreadingHTTPServer((host, port), RouteKitHandler)
    print(
        f"llm-route-server listening on http://{host}:{port} "
        f"providers={','.join(provider.id for provider in config.providers)} "
        f"models={','.join(model.id for model in config.models)}"
    )
    server.serve_forever()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="llm-routekit local HTTP server")
    parser.add_argument("--host", default=None)
    parser.add_argument("--port", type=int, default=None)
    args = parser.parse_args(argv)
    env_config = ServerConfig.from_env()
    host = args.host or env_config.host
    port = args.port or env_config.port
    if host not in {"127.0.0.1", "localhost", "::1"}:
        print("Warning: llm-route-server is binding to a non-loopback interface.", file=sys.stderr)
    try:
        run_server(host, port)
    except KeyboardInterrupt:
        return 0
    except RouterError as exc:
        print(redact(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
