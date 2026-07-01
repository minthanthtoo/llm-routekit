from llm_routekit import ChatRequest, Router, RouterConfig
from llm_routekit.providers import NullProvider


router = Router(RouterConfig.for_testing(), providers={"null": NullProvider("example response")})
response = router.chat(ChatRequest.user("hello"))
print(response.text)
