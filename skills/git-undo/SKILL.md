---
name: git-undo
description: Undo the right thing in git.
triggers: undo last commit, git undo, revert my changes, committed by mistake
tools: git_undo_help, git_status, git_find_lost
category: Debugging
---

1. Ask one thing: was it pushed?
2. Not pushed: soft reset keeps the work. Pushed: revert with a new commit.
3. Before anything that throws away work, make a branch.
4. Lost commits are usually in the reflog for weeks.
