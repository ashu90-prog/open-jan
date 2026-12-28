---
name: structured-output
description: Get reliable JSON from a model.
triggers: json from ai, structured output, ai returns invalid json
tools: validate_json_schema, json_repair, json_to_schema
category: AI building
---

1. Use the provider's schema mode if it has one.
2. Small flat schema with lists of allowed values.
3. Allow "unknown", or it will invent.
4. Validate, and on failure send the error back once.
