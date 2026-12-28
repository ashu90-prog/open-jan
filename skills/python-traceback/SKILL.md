---
name: python-traceback
description: Fix a Python exception.
triggers: python error, traceback, typeerror, attributeerror, keyerror
tools: read_traceback, check_syntax, explain_code
category: Debugging
---

1. Last line is the what; the lowest line in the owner's file is the where.
2. NoneType has no attribute means an earlier call returned None; go there.
3. Print type and value before that line.
4. Fix the source of bad data, not only the crash.
