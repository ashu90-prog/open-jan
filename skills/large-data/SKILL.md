---
name: large-data
description: Handle data too big for memory.
triggers: large csv, big data file, file too big to open
tools: stream_csv_filter, split_file, table_sample, table_to_database
category: More code
---

1. Look at 1000 rows first.
2. Load into SQLite or DuckDB and query.
3. Right types cut size a lot.
4. Work in chunks with a running total.
