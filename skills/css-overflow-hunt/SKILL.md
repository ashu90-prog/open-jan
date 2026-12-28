---
name: css-overflow-hunt
description: Find what causes sideways scrolling.
triggers: horizontal scroll, page scrolls sideways, overflow issue css
tools: browser_screenshot, browser_read
category: Web building
---

1. List elements whose right edge passes the window with a console loop.
2. Usual causes: 100vw, negative margins, wide tables, pre blocks.
3. Fix that element; overflow hidden on body breaks sticky and only hides it.
4. In flex set min-width: 0 on the child.
