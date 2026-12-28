---
name: py-asyncio
description: Use asyncio in Python correctly.
triggers: python asyncio, asyncio in python
category: Python in practice
---

1. gather for many waits; a semaphore to limit.
2. Never block inside: to_thread.
3. Keep a reference to tasks.
4. Timeouts with asyncio.timeout.
