---
name: llm-cost-cut
description: Lower AI API costs.
triggers: reduce api cost, ai bill too high, token usage
tools: estimate_tokens, token_cost, compute_options
category: AI building
---

1. Find which call costs most.
2. Shorten history and tool lists, cache the fixed start.
3. Small model first, large only when a check fails.
4. Cap output length. Set a monthly limit.
