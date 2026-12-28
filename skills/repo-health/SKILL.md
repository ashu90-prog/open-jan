---
name: repo-health
description: Give an honest health check of a code project.
triggers: check my repo, is my code good, project health check, review my project
tools: project_health, git_overview, git_leaked_secrets, git_big_files, outdated_packages, unused_code, long_functions, run_tests
---

1. Run project_health, git_overview, git_leaked_secrets, outdated_packages, unused_code, long_functions and run_tests.
2. Put leaked secrets first. The key must be replaced at the provider, because deleting the line is not enough.
3. Then: does it start from a clean copy, do the tests pass, what breaks if one file is wrong.
4. Give five fixes at most, each with the file, the reason and the minutes it takes. Offer to do the quick ones.
