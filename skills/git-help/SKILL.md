---
name: git-help
description: Get out of git trouble without losing work.
triggers: git help, merge conflict, undo commit, git problem
tools: git_log, run_command
---

1. Look first: git status, git log --oneline -10, git stash list.
2. Make a safety branch before anything that rewrites history.
3. Prefer revert to reset, and a new commit to an amended one.
4. For a conflict, show both sides and explain what each wanted before choosing.
5. Never force-push, hard-reset or clean without the owner saying yes to that exact command.
