---
name: api-client-build
description: Write a client for an API.
triggers: use this api, api wrapper, integrate api
tools: make_api_client, curl_to_python, json_to_dataclass
category: More code
---

1. One call by curl first.
2. Timeouts, retry on 429 and 5xx only.
3. Pages: loop until empty.
4. Record a reply for tests.
