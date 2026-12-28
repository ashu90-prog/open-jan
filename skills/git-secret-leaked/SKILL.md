---
name: git-secret-leaked
description: Handle a key pushed to GitHub.
triggers: pushed my api key, leaked key in git, secret in repo
tools: git_leaked_secrets, scan_for_secrets, make_gitignore
category: Debugging
---

1. Revoke or rotate the key now, before cleaning; bots find keys in minutes.
2. Then move it to an ignored env file.
3. Rewriting history is optional and never replaces rotation.
4. Check usage logs for abuse.
