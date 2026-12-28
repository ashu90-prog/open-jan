---
name: api-call-failing
description: Debug a failing API request.
triggers: api not working, 401 error, 403 forbidden, 400 bad request, 429 too many requests
tools: http_request, http_status, decode_jwt
category: Debugging
---

1. Repeat it with http_request outside the app.
2. 400 read the body, 401 who are you, 403 not allowed, 404 wrong path, 429 slow down, 5xx theirs.
3. Compare headers with the docs example.
4. Never paste a real key in a report.
