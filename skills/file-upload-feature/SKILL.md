---
name: file-upload-feature
description: Add file uploads to an app.
triggers: file upload feature, upload image in my app
tools: make_fastapi_app, file_signatures
category: Web building
---

1. Limit size at the proxy and app.
2. Check the real type from its bytes, not the name.
3. Store under a random name outside the web root.
4. Big files go straight to storage with a signed link.
