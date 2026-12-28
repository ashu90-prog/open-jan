---
name: js-fetch-data
description: Load data from an API in the browser.
triggers: fetch api javascript, load data from api, async await fetch
tools: http_request, make_api_client
category: Web building
---

1. Handle four states: loading, empty, error, data.
2. fetch does not throw on 404, check response.ok.
3. Abort old requests when input changes.
4. Never put a secret key in browser code.
