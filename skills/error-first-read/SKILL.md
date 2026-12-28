---
name: error-first-read
description: Read any error message properly.
triggers: what does this error mean, got an error, explain this error
tools: describe_error, read_traceback, web_search
category: Debugging
---

1. Find the first error, the file and line that is the owner's code, not the library.
2. Say in plain words what the computer wanted and what it got.
3. One likely cause and one quick check for it.
4. Search the exact text without paths only if still unclear.
