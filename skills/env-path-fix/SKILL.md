---
name: env-path-fix
description: Fix "command not recognised".
triggers: not recognized as an internal or external command, add to path, path variable
tools: check_path, add_to_path, where_is
category: Windows and PC
---

1. Is it installed? find the exe.
2. Add its folder to the user PATH, not the whole system.
3. Open a new terminal.
4. Two versions: the first in PATH wins.
