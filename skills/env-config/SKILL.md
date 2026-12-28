---
name: env-config
description: Manage settings and secrets of a project.
triggers: env file, environment variables, api key in code
tools: env_example, compare_env, make_gitignore, exposed_secret_files
category: Python and backend
---

1. Code reads env; .env stays out of git, .env.example goes in.
2. Fail at start naming the missing setting.
3. Different keys for test and live.
4. Rotate when someone leaves or a key shows.
