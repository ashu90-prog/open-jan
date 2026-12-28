---
name: gd-docker-compose
description: Handle Docker Compose safely, step by step.
triggers: docker compose, docker compose help, how do i do docker compose
category: Git, databases and servers
---

1. One file for app and database.
2. Named volumes for data.
3. healthcheck with depends_on.
4. .env for settings; down -v deletes data.
