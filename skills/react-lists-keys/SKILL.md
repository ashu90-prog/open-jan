---
name: react-lists-keys
description: Fix wrong rows, lost input or focus in React lists.
triggers: react key warning, list item wrong, input loses focus react
tools: explain_code
category: Web building
---

1. Use a stable id, not the index, when order can change.
2. A component defined inside another remounts each render and loses focus; move it out.
3. Reset on purpose by changing the key.
4. Long lists over a few hundred need windowing.
