---
name: pwa-offline
description: Make a website installable and work offline.
triggers: pwa, install website as app, offline website, service worker
tools: make_web_manifest, make_service_worker, make_icons
category: Web building
---

1. Needs https, a manifest with 192 and 512 icons, and a service worker.
2. Cache the shell; go to network first for data.
3. Version the cache and delete old ones.
4. Plan the update message or users stay on old code.
