---
name: search-feature
description: Add search to an app.
triggers: add search, search feature, full text search
tools: build_query, sqlite_query
category: Web building
---

1. Under a few thousand items filter in the browser.
2. SQLite FTS5 or Postgres tsvector carry most apps.
3. Wait 200 ms after typing and drop stale answers.
4. Handle typos and show something useful for no results.
