---
name: site-is-down
description: Find why a website is down.
triggers: my site is down, website not opening, 502 error, 503 error, site not loading
tools: is_site_down, dns_lookup, certificate_expiry, http_status
category: Web building
---

1. Outside in: DNS, port, certificate, status code, app.
2. 502 means the proxy cannot reach the app; look if it runs and on which port.
3. 503 overloaded or starting.
4. Check last change first; roll back before deep repair.
