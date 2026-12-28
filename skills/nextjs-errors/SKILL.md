---
name: nextjs-errors
description: Solve common Next.js problems.
triggers: hydration error, next js error, use client error, nextjs build failed
tools: describe_error, why_build_failed, run_npm_script
category: Web building
---

1. Hydration: dates, random, window or bad HTML nesting differ on server; move them into an effect.
2. Hooks need "use client" at the top of that file only.
3. Public env vars need the NEXT_PUBLIC_ prefix and a rebuild.
4. Read the first error, not the last.
