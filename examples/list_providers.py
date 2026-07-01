from llm_routekit import Router, RouterConfig


router = Router(RouterConfig.all_builtin())

for provider in router.list_providers():
    key_note = "key required" if provider.requires_api_key else "no key"
    print(f"{provider.id}: {provider.name} ({provider.api_style}, {key_note})")

