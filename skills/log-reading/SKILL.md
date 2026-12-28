---
name: log-reading
description: Find the cause in a long log.
triggers: read this log, what went wrong in the log, analyse log file
tools: summarise_log, tail_log, recent_errors, grep_file
category: Debugging
---

1. Look for the first error in time, later ones are often fallout.
2. Look just before it for a restart, deploy or full disk.
3. Count messages by kind to see the odd one.
4. Give time, cause, proof line.
