---
name: gd-postgres-transactions
description: Handle database transactions safely, step by step.
triggers: database transactions, database transactions help, how do i do database transactions
category: Git, databases and servers
---

1. Short, all or nothing.
2. select for update when read decides write.
3. Same lock order everywhere.
4. Retry on serialization errors.
