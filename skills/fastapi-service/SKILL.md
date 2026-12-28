---
name: fastapi-service
description: Build a small FastAPI service.
triggers: fastapi, python api, build an api in python
tools: make_fastapi_app, make_pydantic_model, make_dockerfile
category: Python and backend
---

1. Models for input and output, so mistakes stop at the door.
2. def for blocking work, async def only with async libraries.
3. Settings from env.
4. Add a health route, one test per route, and limits on size and rate.
