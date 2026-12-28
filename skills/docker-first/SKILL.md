---
name: docker-first
description: Put an app into Docker.
triggers: dockerise, docker container, dockerfile for my app
tools: make_dockerfile, make_docker_compose
category: Python and backend
---

1. Copy the dependency list before the code so the cache works.
2. Slim base, non-root user, .dockerignore.
3. Listen on 0.0.0.0, not localhost.
4. One process per container; data in volumes.
