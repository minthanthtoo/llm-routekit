# Security Policy

Do not commit raw API keys, `.env` files, local config with resolved
credentials, provider validation reports, runtime state, cooldown state, usage
counters, or raw provider responses.

`llm-routekit` treats provider/model/quota metadata as public and credentials,
runtime state, and account-specific validation as private. Route plans,
responses, errors, and logs must use redacted values only.

Report suspected secret leakage by opening a private security advisory or by
contacting the maintainer directly. Rotate any exposed provider credential
before publishing issue details.

