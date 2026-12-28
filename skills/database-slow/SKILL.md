---
name: database-slow
description: Speed up a slow query.
triggers: slow query, database slow, sql query slow
tools: build_query, check_sql, sqlite_query
category: Debugging
---

1. Get the plan with EXPLAIN; a full scan on a big table is the sign.
2. Index the columns filtered and joined, in the order used.
3. Do not wrap the column in a function.
4. Many small queries in a loop: join them.
