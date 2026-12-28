---
name: react-perf
description: Speed up a slow React screen.
triggers: react slow, react re-rendering, slow react app
tools: page_speed, explain_code
category: Web building
---

1. Measure with the profiler first.
2. Move state down to where it is used.
3. Memo only parents with heavy children and stable props.
4. Split large bundles by route. Verify in a production build, dev is slower.
