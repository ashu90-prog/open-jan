---
name: webhook-receiver
description: Receive webhooks reliably.
triggers: webhook, receive webhook
tools: make_fastapi_app, hmac_sign
category: Python and backend
---

1. Verify the signature on the raw body.
2. Answer 200 quickly, work afterwards.
3. Store the event id and ignore repeats.
4. Order is not promised; fetch the latest state if it matters.
