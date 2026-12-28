---
name: debug
description: Find the real cause of a bug before changing code.
triggers: debug, fix this bug, not working, error in my code, traceback
tools: read_traceback, grep_file, run_command
---

1. Read the whole error. State the exact line and what the program believed at that moment.
2. Reproduce it with the smallest input that fails.
3. List two or three causes and the quickest check that separates them. Run the check.
4. Change one thing. Run the failing case again, then the rest.
5. Say what was wrong, why, and what proved it. If it is not proven, say that.
