---
name: slow-code
description: Find and fix the slow part of code.
triggers: my code is slow, optimise this code, speed up my script
tools: time_tool, complexity_report, big_o_table, what_is_slow
category: Debugging
---

1. Measure first; guesses are usually wrong.
2. Look for a loop inside a loop, repeated queries, reading files again.
3. Better data structure beats small tricks: set lookup over list.
4. Time before and after with the same data.
