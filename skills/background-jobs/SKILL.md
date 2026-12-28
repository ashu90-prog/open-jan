---
name: background-jobs
description: Run work in the background.
triggers: background job, task queue, run every hour, cron job
tools: make_cron, explain_cron, make_windows_task, make_systemd_service
category: Python and backend
---

1. Small needs: scheduler and a script with a lock so two never overlap.
2. Make jobs safe to run twice.
3. Log start, end, count.
4. Alert when it has not run, not only when it fails.
