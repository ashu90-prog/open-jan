---
name: infinite-loop
description: Diagnose a program that hangs.
triggers: program hangs, stuck in a loop, script not finishing, frozen script
tools: process_details, cpu_top, tail_log
category: Debugging
---

1. High CPU means looping, zero CPU means waiting.
2. Waiting: network with no timeout, input prompt, lock, full pipe.
3. Looping: print the loop variable, check it moves to the end condition.
4. Always set timeouts on network calls.
