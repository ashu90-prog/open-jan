---
name: bug-bisect
description: Find which change broke something.
triggers: it was working yesterday, which commit broke, git bisect, stopped working after update
tools: git_log, git_compare, git_show_commit, recent_changes
category: Debugging
---

1. Find a version that worked and one that does not.
2. Test the middle, halve each time: 100 changes take 7 tests.
3. Not only code: check updates, config, data.
4. Read the found change before touching anything.
