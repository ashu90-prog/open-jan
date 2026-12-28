---
name: typescript-errors
description: Read and fix TypeScript errors.
triggers: typescript error, type is not assignable, ts error, property does not exist on type
tools: describe_error, json_to_typescript
category: Web building
---

1. Read from the bottom, where the real mismatch is.
2. "possibly undefined" wants a check, not an exclamation mark.
3. Prefer unknown and narrowing over any.
4. Generate types for API data with json_to_typescript and validate at the edge.
