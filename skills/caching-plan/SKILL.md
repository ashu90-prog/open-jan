---
name: caching-plan
description: Add caching where it helps.
triggers: add caching, cache api response, redis cache
tools: http_request, explain_http_header
category: Python and backend
---

1. Cache what is read often and may be slightly old.
2. Decide how it expires before adding it.
3. Key must include everything that changes the answer, like user and language.
4. Measure the hit rate.
