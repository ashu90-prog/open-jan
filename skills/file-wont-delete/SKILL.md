---
name: file-wont-delete
description: Delete a file that is in use or refused.
triggers: cannot delete file, file in use, access denied delete
tools: what_locks_file, file_attributes, stop_process
category: Windows and PC
---

1. Name the program holding it and close that.
2. Path too long or odd characters: rename from the parent.
3. Access denied in system folders: explain why it should stay.
4. Move to the bin, not permanent.
