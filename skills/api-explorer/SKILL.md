---
name: api-explorer
description: Learn an unknown API and get one real call working.
triggers: use this api, connect to api, api integration
tools: web_search, read_page, http_request, query_json, write_file
---

1. Read the official docs for: address, login, limits, price. Note the version.
2. Make the smallest harmless GET with http_request. Show the real reply.
3. Keep keys in a .env file. Never print one or put one in an address.
4. Write a small client with timeouts, retry on 429 and clear errors. Test it on one bad input.
