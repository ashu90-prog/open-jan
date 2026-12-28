---
name: js-async-bugs
description: Fix promises and ordering bugs.
triggers: promise pending, undefined after fetch, async bug, race condition javascript
tools: explain_code, describe_error
category: Web building
---

1. A function with await returns a promise; the caller must await too.
2. forEach does not wait, use for...of or Promise.all.
3. Answers may come out of order: ignore stale ones by an id.
4. Catch errors at one place, not everywhere.
