---
name: bug-reproduce
description: Make a bug happen on demand.
triggers: cannot reproduce bug, random bug, bug happens sometimes
tools: recent_errors, retry_until, git_log
category: Debugging
---

1. Write exact steps, data, version, machine.
2. Random usually means time, order, leftover state or memory; run it 50 times and count.
3. Shrink the input until removing anything makes it vanish.
4. Keep that small case as a test.
