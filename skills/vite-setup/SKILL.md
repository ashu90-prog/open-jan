---
name: vite-setup
description: Set up or fix a Vite project.
triggers: vite project, vite error, vite not loading env
tools: run_npm_script, make_editor_settings
category: Web building
---

1. Env vars need the VITE_ prefix and are public.
2. On a subpath set base.
3. Case differences work on Windows and fail on Linux builds.
4. Check dist with the preview command before deploying.
