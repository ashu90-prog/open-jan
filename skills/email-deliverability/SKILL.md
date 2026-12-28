---
name: email-deliverability
description: Stop mail from landing in spam.
triggers: emails going to spam, email deliverability, spf dkim
tools: email_setup_check, dns_records, domain_age
category: Marketing
---

1. Check SPF, DKIM and DMARC on the sending domain.
2. Warm a new domain slowly.
3. Remove bounced and silent addresses.
4. Avoid link shorteners and image-only mails. Test to three providers.
