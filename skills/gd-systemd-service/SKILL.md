---
name: gd-systemd-service
description: Handle a systemd service safely, step by step.
triggers: a systemd service, a systemd service help, how do i do a systemd service, systemd service
category: Git, databases and servers
---

1. Unit with User, WorkingDirectory, ExecStart by full path, Restart=on-failure.
2. daemon-reload, enable --now.
3. journalctl -u name -f.
4. Env in a file with tight rights.
