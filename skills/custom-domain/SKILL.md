---
name: custom-domain
description: Connect a domain to a site.
triggers: connect domain, custom domain, dns settings for my site
tools: dns_records, domain_expiry, certificate_check
category: Web building
---

1. Root uses A or ALIAS, www uses CNAME.
2. Look at what is there before changing; keep the mail MX records.
3. Wait for the old TTL.
4. Then choose one of root or www and redirect the other.
