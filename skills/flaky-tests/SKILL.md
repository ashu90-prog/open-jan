---
name: flaky-tests
description: Fix tests that pass and fail at random.
triggers: flaky test, test fails sometimes, tests randomly fail
tools: run_tests, retry_until
category: Debugging
---

1. Run it alone and in random order; differing results mean shared state.
2. Replace sleeps with waiting for a condition.
3. Freeze time and random seeds.
4. Never just retry until green without noting the cause.
