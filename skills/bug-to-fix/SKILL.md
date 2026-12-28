---
name: bug-to-fix
description: Take a bug from a report to a tested fix in the real project.
triggers: fix the bug in, fix this error in my project, my app crashes
tools: read_traceback, grep_file, find_definition, git_blame, run_tests, git_new_branch, git_diff
---

1. Make a branch. Reproduce the bug with one command and keep that command.
2. Follow the error to the first line of the project's own code. Read that whole function and who calls it.
3. Use git_blame to see when it changed and why.
4. Write a check that fails, fix the cause, and run it again with the full tests.
5. Show git_diff and explain in three lines. Commit only if asked.
