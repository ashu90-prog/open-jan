---
name: npm-problems
description: Fix npm install and dependency errors.
triggers: npm install error, eresolve, npm err, node modules problem
tools: describe_error, npm_package, outdated_packages
category: Web building
---

1. Read the first "npm ERR!" with a code.
2. ERESOLVE: find which package wants which peer version and align them; --force hides it.
3. Delete node_modules and the lock file only after checking the lock is in git.
4. Check Node version against engines.
