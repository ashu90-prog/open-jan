---
name: web-security-basics
description: Close the common holes in a web app.
triggers: secure my website, xss, sql injection, website security
tools: security_headers_live, audit_security_headers, code_security_check, make_csp
category: Web building
---

1. Only test sites the owner runs.
2. Queries with parameters, output escaped, uploads checked.
3. Every record fetch checks it belongs to the user.
4. Headers: CSP, HSTS, nosniff. Secrets out of the repo and rotated if leaked.
