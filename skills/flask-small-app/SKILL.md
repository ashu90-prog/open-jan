---
name: flask-small-app
description: Build a small Flask app.
triggers: flask app, flask website
tools: make_flask_form, make_pytest
category: Python and backend
---

1. App factory plus one blueprint keeps it testable.
2. Never run debug mode in public.
3. Use parameters in SQL and escape templates.
4. Serve with waitress on Windows, gunicorn on Linux.
