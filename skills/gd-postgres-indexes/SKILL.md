---
name: gd-postgres-indexes
description: Handle database indexes safely, step by step.
triggers: database indexes, database indexes help, how do i do database indexes
category: Git, databases and servers
---

1. explain analyze first.
2. Equal columns first, then range.
3. Each index slows writes.
4. Function on a column needs an index on the function.
