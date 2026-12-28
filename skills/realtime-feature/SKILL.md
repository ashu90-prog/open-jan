---
name: realtime-feature
description: Add live updates or chat.
triggers: websocket, real time updates, live chat feature
tools: make_express_app, explain_code
category: Web building
---

1. One way updates need only server-sent events.
2. Polling every 10 s is fine for small use.
3. Sockets need heartbeat, reconnect with backoff, and catch-up of missed messages.
4. Check permission on each message.
