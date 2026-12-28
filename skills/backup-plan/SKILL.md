---
name: backup-plan
description: Set up a backup that would really work when needed.
triggers: back up my, backup my files, i might lose my files
tools: backup_folder, list_backups, zip_files, compare_folder_sizes, schedule_task
---

1. Find what cannot be replaced: school work, code not pushed, photos, documents. Check git_unpushed.
2. Copy it to another disk with backup_folder. A copy on the same disk is not a backup; say so.
3. Prove it: open one file from the backup and compare sizes.
4. Make it regular with schedule_task, with keys and passwords left out or locked.
