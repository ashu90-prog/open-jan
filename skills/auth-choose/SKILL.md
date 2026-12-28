---
name: auth-choose
description: Add login safely.
triggers: add login, authentication for my app, sign in with google, jwt or session
tools: hash_text, decode_jwt, make_secret_key
category: Web building
---

1. Prefer a known library or provider over your own.
2. Sessions in httpOnly, Secure, SameSite cookies suit most sites.
3. Passwords only as argon2 or bcrypt.
4. Check permission on the server for each request, not in the menu.
