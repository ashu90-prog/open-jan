---
name: null-undefined
description: Fix undefined and null errors.
triggers: cannot read properties of undefined, is not a function, undefined is not an object
tools: describe_error, explain_code
category: Debugging
---

1. Name which exact thing is undefined and where it should have been set.
2. Data not loaded yet is the usual cause: handle the first render.
3. Check spelling and letter case of the key.
4. Optional chaining hides it, use it only when empty is valid.
