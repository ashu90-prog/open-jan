---
name: browser-extension-build
description: Build a browser extension.
triggers: chrome extension, browser extension, make an extension
tools: make_browser_extension, make_icons
category: Web building
---

1. Manifest V3: content script touches pages, service worker holds events and sleeps.
2. Ask for the fewest permissions; activeTab covers much.
3. Load unpacked, test on three sites.
4. No remote code allowed in the store.
