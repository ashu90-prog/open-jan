---
name: code-review
description: Review code for real defects, most serious first.
triggers: review my code, code review, check my code
tools: read_file, scan_for_secrets, check_syntax
---

- Read the whole file before commenting.
- Report only what can go wrong: the input, what happens, the fix. Give the line number.
- Order: security and data loss, wrong results, crashes, then speed.
- Leave style out unless asked.
- If it is good, say so and stop. Do not pad the list.
