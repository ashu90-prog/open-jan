---
name: css-responsive
description: Make a page work from phone to desktop.
triggers: responsive design, looks bad on mobile, mobile view broken, media query
tools: css_fluid_size, css_layout, browser_screenshot
category: Web building
---

1. Check the viewport meta tag first.
2. Start from the narrow layout and add min-width queries where it breaks.
3. Find overflow by outlining all elements; usual cause is a fixed width or long word.
4. Test 360, 768 and 1280 wide.
