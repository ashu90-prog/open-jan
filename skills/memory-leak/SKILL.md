---
name: memory-leak
description: Find why a program keeps using more memory.
triggers: memory leak, memory keeps increasing, program eats ram
tools: watch_memory, memory_hogs, process_details
category: Debugging
---

1. Watch over time with a repeated action: a rise that never flattens is a leak.
2. Suspects: growing lists, caches with no limit, listeners never removed, open files.
3. Python: compare tracemalloc snapshots.
4. Fix, then run the same watch again.
