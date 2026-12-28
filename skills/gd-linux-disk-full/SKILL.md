---
name: gd-linux-disk-full
description: Handle a full disk on Linux safely, step by step.
triggers: a full disk on linux, a full disk on linux help, how do i do a full disk on linux, full disk on linux
category: Git, databases and servers
---

1. df -h, then du -xh --max-depth=1 sorted.
2. Deleted but open files: lsof +L1.
3. journalctl --vacuum.
4. Rotate logs.
