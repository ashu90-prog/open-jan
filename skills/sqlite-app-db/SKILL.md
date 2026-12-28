---
name: sqlite-app-db
description: Use SQLite well in an app.
triggers: sqlite database, small database, database for my app
tools: sqlite_query, sqlite_tables, make_sqlalchemy_model
category: Python and backend
---

1. Turn on WAL and foreign keys, set a busy timeout.
2. One writer at a time, short transactions.
3. Real date text in ISO form.
4. Back up with the backup command, not by copying a live file.
