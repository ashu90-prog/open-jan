---
name: cors-fix
description: Solve CORS errors.
triggers: cors error, blocked by cors policy, access-control-allow-origin
tools: http_request, describe_error
category: Web building
---

1. The fix is on the server being called, not in fetch.
2. Look at the preflight OPTIONS answer: it needs origin, method and headers allowed.
3. With cookies the origin must be exact, not a star.
4. If the server is not yours, call it from your own backend.
