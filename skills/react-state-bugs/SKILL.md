---
name: react-state-bugs
description: Fix React state that does not update or loops.
triggers: react state not updating, too many re-renders, useeffect infinite loop
tools: explain_code, make_react_hook
category: Web building
---

1. State shows on the next render; use the function form for changes based on the old value.
2. New object or array each time, never mutate.
3. Objects in dependency lists change each render and cause loops.
4. Values that can be computed do not need state or an effect.
