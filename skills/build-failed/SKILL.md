---
name: build-failed
description: Fix a failing build or CI run.
triggers: build failed, ci failing, github action failed, pipeline failed
tools: why_build_failed, describe_error, build_status
category: Debugging
---

1. Read the first failing step, not the summary.
2. Compare with the last green run: what changed?
3. Reproduce with the same command and version locally.
4. Usual: missing secret, unpinned version, letter case.
