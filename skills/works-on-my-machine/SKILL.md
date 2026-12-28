---
name: works-on-my-machine
description: Fix code that runs here but not elsewhere.
triggers: works on my machine, works locally not in production, fails on server
tools: compare_env, env_vars, compare_versions, check_environment
category: Debugging
---

1. Compare versions, env vars, paths, letter case, time zone, permissions.
2. Windows to Linux: slashes, case, line endings.
3. Is the file really deployed? check a version marker.
4. Pin what differed so it cannot return.
