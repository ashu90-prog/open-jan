---
name: gd-db-design-many
description: Handle many-to-many tables safely, step by step.
triggers: many-to-many tables, many-to-many tables help, how do i do many-to-many tables
category: Git, databases and servers
---

1. A table between with both keys as primary key.
2. Extra facts live there.
3. Index the second key.
4. On delete decided on purpose.
