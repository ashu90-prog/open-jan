---
name: rate-limit-client
description: Call an API without being blocked.
triggers: rate limit, api quota, too many api calls
tools: retry_until, make_api_client
category: Python and backend
---

1. Read the limit headers and Retry-After.
2. Wait longer each time with some randomness, at most a few tries.
3. Cache what does not change.
4. Batch where offered. Never use many accounts to pass a limit.
