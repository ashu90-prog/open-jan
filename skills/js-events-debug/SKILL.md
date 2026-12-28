---
name: js-events-debug
description: Fix clicks and events that do nothing.
triggers: click not working javascript, event listener not firing, button does nothing
tools: browser_click, describe_error, browser_read
category: Web building
---

1. Check the console, then whether the element exists when the script runs.
2. Something may cover it: inspect at the point.
3. For added items listen on the parent.
4. A button in a form submits it; set type="button".
