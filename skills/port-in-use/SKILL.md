---
name: port-in-use
description: Free a busy port.
triggers: port already in use, address already in use, eaddrinuse
tools: whats_on_port, process_by_port, process_details
category: Debugging
---

1. Find the program on the port and what it is.
2. If it is an old copy of the owner's app, offer to stop it.
3. If it is a service or unknown, change the app's port instead.
4. Fix the app to close cleanly.
