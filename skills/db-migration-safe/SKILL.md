---
name: db-migration-safe
description: Change a live database safely.
triggers: database migration, add a column, alter table
tools: sql_migration, sqlite_query, backup_folder
category: Python and backend
---

1. Back up and prove the backup opens.
2. Expand, move data, switch, then remove the old in a later release.
3. New column nullable or with a default.
4. Big tables: build indexes concurrently and fill in batches.
