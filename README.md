# llm-routekit

Secret-safe multi-provider LLM routing, fallback, and quota-aware model selection.

`llm-routekit` is the provider-agnostic successor line to the Gemini-specific
`gemini-rotating-router`. It plans and executes chat requests across provider
adapters without putting raw credentials into route plans, responses, logs, or
runtime state.

## Status

Version `0.1.0` is an alpha implementation. It includes:

- provider/model/quota/secret data model
- quota-aware route planning
- local cooldown/circuit state
- redaction utilities
- `NullProvider` for no-network tests
- Gemini adapter
- OpenAI-compatible adapter for OpenAI, Groq, OpenRouter, and local servers
- CLI: `llm-route`
- local HTTP server: `llm-route-server`
- public release check scripts

Deferred until later: streaming, tool calling, embeddings, image/audio, and
distributed shared state.

## Install

For normal users after package publication:

```bash
python3 -m pip install llm-routekit
```

From a local wheel artifact:

```bash
python3 -m pip install dist/llm_routekit-0.1.0-py3-none-any.whl
```

For development from a checkout:

```bash
git clone https://github.com/minthanthtoo/llm-routekit.git
cd llm-routekit
python3 -m pip install -e ".[dev]"
```

If your shell has `python` instead of `python3`, either command form is fine.
Source and editable installs need build dependencies such as `setuptools` and
`build`; offline installs are easiest from the wheel artifact.

## Quick Start

No-key local smoke test:

```bash
llm-route providers
llm-route models
llm-route plan --provider null --model null-echo --prompt "hello"
llm-route chat --provider null --model null-echo --prompt "hello"
```

## Security Model

Keys are read from environment variables or local-only config. The router does
not store resolved keys in route plans, public responses, logs, or runtime
state. Public route metadata exposes provider id, model id, safe labels, and
short local fingerprints only.

Public-safe files:

- provider definitions
- model definitions
- public quota metadata with sources
- routing policy examples
- schemas, examples, tests, docs

Private/local files:

- `.env`
- local config with resolved credentials
- provider key validation reports
- runtime state
- cooldown state
- usage counters
- raw provider responses

The server binds to `127.0.0.1` by default. Binding to a public interface is
an explicit opt-in and prints a warning.

Environment variables must be exported into the shell that runs `llm-route`.
The project includes `.env.example` as a template, but `.env` files are not
loaded automatically.

## Built-In Providers

These providers are built into v0.1.0. Provider metadata is public-safe; actual
keys stay in your environment.

| Provider ID | Provider | API Style | Key Env Vars | Default Model |
| --- | --- | --- | --- | --- |
| `null` | Null Provider | local test adapter | none | `null-echo` |
| `gemini` | Google Gemini | Gemini REST | `GEMINI_API_KEY`, `GOOGLE_API_KEY`, `GOOGLE_GENERATIVE_AI_API_KEY` | `gemini-2.0-flash` |
| `openai` | OpenAI Compatible | OpenAI chat completions | `OPENAI_API_KEY` | `gpt-4o-mini` |
| `groq` | Groq | OpenAI-compatible chat completions | `GROQ_API_KEY` | `llama-3.1-8b-instant` |
| `openrouter` | OpenRouter | OpenAI-compatible chat completions | `OPENROUTER_API_KEY` | `openrouter/auto` |
| `local-openai` | Local OpenAI-compatible server | OpenAI chat completions | none | `llama3.1` |

The `openai`, `groq`, `openrouter`, and `local-openai` entries use the same
OpenAI-compatible adapter with different base URLs and credential rules.
The listed models are defaults, not an exhaustive live model catalog.

List providers:

```bash
llm-route providers
llm-route providers --json
```

List default models:

```bash
llm-route models
llm-route models --provider groq
llm-route models --json
```

## Python Usage

```python
from llm_routekit import ChatRequest, Router, RouterConfig
from llm_routekit.providers import NullProvider

config = RouterConfig.for_testing()
router = Router(config, providers={"null": NullProvider("ok")})

response = router.chat(ChatRequest.user("hello"))
print(response.text)
print(response.route.provider_id, response.route.model_id)
```

## CLI

List available providers:

```bash
llm-route providers
```

List known default models:

```bash
llm-route models
```

Plan without calling a provider:

```bash
llm-route plan --provider null --model null-echo --prompt "hello"
```

Chat:

```bash
llm-route chat --provider null --model null-echo --prompt "hello"
```

Gemini example:

The following commands make real provider calls and require valid credentials.
For no-network testing, use the `null` provider examples above.

```bash
export GEMINI_API_KEY="your-real-key"
llm-route chat --provider gemini --model gemini-2.0-flash --prompt "hello"
```

OpenAI-compatible example:

```bash
export OPENAI_API_KEY="your-real-key"
llm-route chat --provider openai --model gpt-4o-mini --prompt "hello"
```

Groq example:

```bash
export GROQ_API_KEY="your-real-key"
llm-route chat --provider groq --model llama-3.1-8b-instant --prompt "hello"
```

OpenRouter example:

```bash
export OPENROUTER_API_KEY="your-real-key"
llm-route chat --provider openrouter --model openrouter/auto --prompt "hello"
```

Local OpenAI-compatible example:

```bash
llm-route chat --provider local-openai --model llama3.1 --prompt "hello"
```

`local-openai` expects a local OpenAI-compatible server at
`http://127.0.0.1:11434/v1`, such as an Ollama-compatible endpoint. Without
that server, chat requests fail with a connection error.

## HTTP Server

```bash
llm-route-server --host 127.0.0.1 --port 8090
```

By default the server is null-only for no-key local testing. Configure real
providers with `LLM_ROUTE_PROVIDERS` and exported credentials:

```bash
export LLM_ROUTE_PROVIDERS=null,openai
export OPENAI_API_KEY="your-real-key"
llm-route-server --host 127.0.0.1 --port 8090
```

This server is a local development tool, not a production gateway. Add
authentication, TLS, rate limiting, and access controls before exposing it
beyond loopback.

Endpoints:

- `GET /health`
- `GET /providers`
- `GET /models`
- `GET /status`
- `POST /plan`
- `POST /chat`

`/status` returns only aggregate provider/model counts. It does not expose
runtime route state, fingerprints, prompts, completions, or provider payloads.

Example:

```bash
curl -s http://127.0.0.1:8090/plan \
  -H 'Content-Type: application/json' \
  -d '{"messages":[{"role":"user","content":"hello"}],"provider":"null","model":"null-echo"}'
```

## Development

```bash
python3 -m unittest discover -s tests
python3 -m compileall src
python3 scripts/check_public_release.py
python3 -m build
python3 scripts/check_dist_artifacts.py dist
```

## Current Limitations

- The built-in catalog lists one default model per provider.
- The package does not perform live model discovery yet.
- Multi-provider fallback policy is intentionally minimal in v0.1.0.
- Streaming, tool calling, embeddings, image/audio, and distributed shared
  state are not implemented yet.
- Raw provider payloads are disabled over HTTP and redacted when serialized by
  `ChatResponse.to_dict()`.
