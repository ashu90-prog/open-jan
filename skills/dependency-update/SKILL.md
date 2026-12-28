---
name: dependency-update
description: Update dependencies without breaking things.
triggers: update dependencies, outdated packages, npm audit
tools: outdated_packages, package_vulnerabilities, run_tests
category: Python and backend
---

1. Security fixes first, then patches together, majors alone.
2. Read the breaking changes section.
3. Run tests between groups.
4. A vulnerable tool used only in development is less urgent; say which.
