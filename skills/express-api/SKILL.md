---
name: express-api
description: Build an Express API.
triggers: express js, node api, node backend
tools: make_express_app, make_zod_schema
category: Python and backend
---

1. Order matters: parsers, routes, 404, error handler with four arguments.
2. Async errors must reach next.
3. Validate the body with a schema.
4. Close the server on SIGTERM.
