---
name: ship-website
description: Take a website folder live, checked from outside.
triggers: deploy my site, put my website online, publish my site, host my site
tools: run_npm_script, git_unpushed, git_leaked_secrets, is_site_down, certificate_expiry, share_preview
---

1. Build it and look at the built pages, not the source.
2. Check git_leaked_secrets and that .env is ignored before anything leaves the PC.
3. Use the hosting the project already has. Ask before creating an account or a public repository.
4. After it is up, check from outside: page opens, https, share_preview, phone width, 404 page.
5. Write down how to roll back.
